"""
下載全部美股長期日線，存成 history/*.parquet，給回測用。
- 股票清單：stock_ticker.csv（選股器每天更新的那份）+ 幾個指數／ETF
- 期間：2005-01-01 到今天
- 欄位：ticker, date, open, high, low, close, adj_close, volume
  （open/high/low/close 已做分割調整；adj_close 另外含股息調整）
- 每個檔案 < 90MB，才能放進 GitHub
"""
import os, time
import pandas as pd
import yfinance as yf

START = "2005-01-01"
BATCH = 80
OUT = os.environ.get("HIST_DIR","/tmp/history")
EXTRA = ["^GSPC", "^NDX", "^RUT", "^VIX", "SPY", "QQQ", "IWM"]

def get_batch(tks, tries=4):
    for k in range(tries):
        try:
            df = yf.download(tks, start=START, auto_adjust=False, actions=False,
                             group_by="ticker", threads=True, progress=False)
            if df is not None and not df.empty:
                return df
        except Exception as e:
            print("  錯誤：", e, flush=True)
        time.sleep(20 * (k + 1))
    return None

def to_long(df, tks):
    out = []
    for t in tks:
        try:
            d = df[t] if isinstance(df.columns, pd.MultiIndex) else df
        except KeyError:
            continue
        d = d.dropna(subset=["Close"])
        if d.empty:
            continue
        d = d.reset_index().rename(columns={"Date": "date", "Open": "open", "High": "high", "Low": "low",
                                            "Close": "close", "Adj Close": "adj_close", "Volume": "volume"})
        d["ticker"] = t
        out.append(d[["ticker", "date", "open", "high", "low", "close", "adj_close", "volume"]])
    return out

def main():
    t0 = time.time()
    tickers = pd.read_csv(os.environ.get("TICKERS","data/stock_ticker.csv"))["ticker"].dropna().astype(str).tolist()
    tickers = [t.replace(".", "-") for t in tickers] + EXTRA
    tickers = list(dict.fromkeys(tickers))
    print(f"共 {len(tickers)} 檔", flush=True)
    os.makedirs(OUT, exist_ok=True)
    parts, rows, fail, part_no = [], 0, [], 0
    def flush():
        nonlocal parts, rows, part_no
        if not parts:
            return
        d = pd.concat(parts, ignore_index=True)
        for c in ["open", "high", "low", "close", "adj_close"]:
            d[c] = d[c].astype("float32")
        d["volume"] = d["volume"].fillna(0).astype("int64")
        d.to_parquet(f"{OUT}/part_{part_no:03d}.parquet", compression="zstd", index=False)
        print(f"  寫入 part_{part_no:03d}，{len(d)} 列", flush=True)
        part_no += 1; parts = []; rows = 0
    for i in range(0, len(tickers), BATCH):
        tks = tickers[i:i + BATCH]
        df = get_batch(tks)
        got = to_long(df, tks) if df is not None else []
        ok = {g.ticker.iloc[0] for g in got}
        fail += [t for t in tks if t not in ok]
        parts += got; rows += sum(len(g) for g in got)
        print(f"[{i + len(tks)}/{len(tickers)}] 成功 {len(ok)}，累計 {time.time() - t0:.0f}s", flush=True)
        if rows > 2_500_000:
            flush()
        time.sleep(1)
    flush()
    pd.DataFrame({"ticker": fail}).to_csv(f"{OUT}/failed.csv", index=False)
    print(f"完成，失敗 {len(fail)} 檔，總耗時 {time.time() - t0:.0f}s")

if __name__ == "__main__":
    main()
