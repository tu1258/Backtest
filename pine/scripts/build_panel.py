"""把 history/*.parquet 轉成寬表 panel（日期 × 股票），存成 /tmp/panel/panel.npz。
欄位：O,H,L,C（分割調整）、A（含股息調整收盤）、V、dates、tick，以及指數 qqq/spy（調整收盤）。
剔除資料疑似錯誤的股票：調整後單日報酬絕對值 >100% 的天數 ≥3。
"""
import glob, os, numpy as np, pandas as pd
H_DIR = os.environ.get("HIST_DIR", "/tmp/history"); OUT = os.environ.get("PANEL_DIR", "/tmp/panel")
IDX = ['^GSPC', '^NDX', '^RUT', '^VIX', 'SPY', 'QQQ', 'IWM']
d = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{H_DIR}/part_*.parquet"))])
d['date'] = pd.to_datetime(d['date']).dt.tz_localize(None).dt.normalize()
w = {c: d.pivot_table(index='date', columns='ticker', values=c, aggfunc='last') for c in ['open','high','low','close','adj_close','volume']}
A = w['adj_close']; idx = {k: A[k].values for k in IDX if k in A}
stk = [c for c in A.columns if c not in IDX]
R = A[stk].pct_change(fill_method=None); bad = ((R.abs() > 1).sum() >= 3)
stk = [s for s in stk if not bad[s]]
os.makedirs(OUT, exist_ok=True)
np.savez_compressed(f"{OUT}/panel.npz",
    O=w['open'][stk].values.astype('float32'), H=w['high'][stk].values.astype('float32'),
    L=w['low'][stk].values.astype('float32'), C=w['close'][stk].values.astype('float32'),
    A=A[stk].values.astype('float32'), V=w['volume'][stk].values.astype('float32'),
    dates=A.index.values.astype('datetime64[D]'), tick=np.array(stk),
    qqq=idx.get('QQQ'), spy=idx.get('SPY'))
print('panel', len(A), 'days x', len(stk), 'stocks; removed bad', int(bad.sum()))
