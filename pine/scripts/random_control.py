"""隨機對照組（PLAN 第 3 節）：產生「跟真實策略同樣交易頻率／持有天數分布／多空比例」的隨機進出場策略。

每個隨機策略模仿一個隨機挑選的真實策略（樣板）：
  - 交易筆數 = 樣板在 ≥2,500 萬股票池內的交易數（每年的筆數分布照樣板的進場日分布：隨機打散進場日）
  - 每筆：從樣板交易中抽一筆，沿用它的進場日 t_in、持有天數、方向；股票改成當天（前一日）股票池內隨機一檔
  - 進場價 = 當日開盤，出場價 = 出場日收盤（持有 0 天就是當日開→收）
這樣保留了樣板的「時間分布」（市況曝險）與持有長度，只把「選哪檔股票」換成隨機 → 衡量選股訊號有沒有用。
另做 time-shuffle 版本：進場日也隨機（同一年內），衡量擇時有沒有用。

用法（函式）：random_trades(template_trades, P, U25, rng, shuffle_time=False)
"""
import numpy as np


def random_trades(tr, P, U, rng, shuffle_time=False):
    ti = tr["t_in"].astype(np.int64)
    to = tr["t_out"].astype(np.int64)
    hold = to - ti
    T = P["C"].shape[0]
    if shuffle_time:
        # 同一年內隨機換日期（保留每年筆數）
        d = P["dates"]
        yr = d.astype("datetime64[Y]").astype(int)
        ystart = np.searchsorted(yr, yr[ti])
        yend = np.searchsorted(yr, yr[ti], side="right")
        ti = ystart + (rng.random(len(ti)) * (yend - ystart)).astype(np.int64)
    ti = np.clip(ti, 1, T - 2)
    to = np.clip(ti + hold, ti, T - 2)
    # 每個進場日：在前一天股票池內抽股票
    sig = ti - 1
    s = np.empty(len(ti), np.int64)
    ok = np.ones(len(ti), bool)
    order = np.argsort(sig, kind="stable")
    sg = sig[order]
    bounds = np.flatnonzero(np.r_[True, sg[1:] != sg[:-1], True])
    for a, b in zip(bounds[:-1], bounds[1:]):
        t = sg[a]
        pool = np.flatnonzero(U[t])
        idx = order[a:b]
        if len(pool) == 0:
            ok[idx] = False
            s[idx] = 0
            continue
        s[idx] = pool[rng.integers(0, len(pool), b - a)]
    O, C = P["O"], P["C"]
    px_in = O[ti, s].astype(np.float64)
    px_out = C[to, s].astype(np.float64)
    ok &= np.isfinite(px_in) & np.isfinite(px_out) & (px_in > 0)
    return dict(s=s[ok], t_in=ti[ok], t_out=to[ok], dir=tr["dir"][ok], px_in=px_in[ok], px_out=px_out[ok],
                w=tr["w"][ok].astype(np.float64))
