"""撮合引擎（panel 版）：每檔股票一個淨部位，最多 P 個 lot（pyramiding）。

每根 K 線的順序（與 TradingView 預設相近）：
 1. 上一根腳本送出的市價平倉 → 本根開盤成交
 2. 進場單：市價 → 開盤；限價/停損 → 用本根 OHLC 判斷（跳空以開盤價成交）
 3. strategy.exit 的停損/停利/移動停損：用本根 OHLC 判斷；同根兩者都碰到 →
    conservative=True 一律先算停損；否則依 TV 規則（開盤較接近高點 → 先走高點）
 4. 執行腳本（產生新訂單）；process_orders_on_close=true 時市價單在本根收盤成交
數量（qty）一律忽略：每筆 entry 視為 1 單位資金，交易報酬以 % 計。
"""
import numpy as np
from .runtime import nan, num, tb, isarr, Unsupported

ALL = -1


def _arr(x, N, fill=nan):
    if x is None:
        return np.full(N, fill)
    x = num(x)
    if isarr(x):
        return x.astype(float)
    return np.full(N, float(x))


def grid(px, up, tick):
    """把價格放到最小跳動格（PineTS roundOrderLevel：up=True 往上取）。"""
    t = px / tick
    return np.where(up, np.ceil(t - 1e-4), np.floor(t + 1e-4)) * tick


class Broker:
    def __init__(self, rt, pyramiding=1, pooc=False, mintick=0.01, conservative=True, initial_capital=1e6):
        self.rt = rt
        N = self.N = rt.N
        self.P = P = int(max(1, min(int(pyramiding or 1), 20)))
        self.pooc = bool(pooc)
        self.tick = mintick
        self.cons = conservative
        self.cap0 = initial_capital
        self.lpx = np.full((N, P), nan)
        self.lt = np.full((N, P), -1, np.int64)
        self.lbk = np.full((N, P), -1, np.int64)
        self.lid = np.full((N, P), -9, np.int64)
        self.n = np.zeros(N, np.int64)
        self.d = np.zeros(N, np.int64)
        self.ids = {}
        self.pent = {}
        self.pclose = {}
        self.exits = {}
        self.trades = []
        self.nclosed = np.zeros(N, np.int64)
        self.nwin = np.zeros(N, np.int64)
        self.profit = np.zeros(N)
        self.ar = np.arange(N)
        self.notes = set()

    # ------------------------------------------------ ids / lots
    def code(self, id_):
        if isarr(id_):
            raise Unsupported("dynamic order id")
        id_ = str(id_)
        if id_ not in self.ids:
            self.ids[id_] = len(self.ids)
        return self.ids[id_]

    def lot_valid(self):
        return np.arange(self.P)[None, :] < self.n[:, None]

    def lots_of(self, code):
        v = self.lot_valid()
        return v if code == ALL else v & (self.lid == code)

    def _close_lots(self, sel, px, t):
        """sel: (N,P) 要平的 lot；px: (N,) 成交價。"""
        if not sel.any():
            return
        r, c = np.nonzero(sel)
        p = px[r]
        d = self.d[r]
        self.trades.append((r, self.lt[r, c], np.full(len(r), t), d, self.lpx[r, c], p, self.lid[r, c]))
        pr = (p - self.lpx[r, c]) * d
        np.add.at(self.profit, r, pr)
        np.add.at(self.nclosed, r, 1)
        np.add.at(self.nwin, r, (pr > 0).astype(np.int64))
        keep = self.lot_valid() & ~sel
        order = np.argsort(~keep, axis=1, kind="stable")
        for a in ("lpx", "lt", "lbk", "lid"):
            setattr(self, a, np.take_along_axis(getattr(self, a), order, 1))
        self.n = keep.sum(1)
        v = self.lot_valid()
        self.lpx[~v] = nan
        self.lt[~v] = -1
        self.lbk[~v] = -1
        self.lid[~v] = -9
        self.d[self.n == 0] = 0

    def _open(self, m, dirn, px, code, t):
        if not m.any():
            return
        rev = m & (self.n > 0) & (self.d != dirn)
        if rev.any():
            self._close_lots(self.lot_valid() & rev[:, None], px, t)
        m = m & (self.n < self.P)
        r = np.nonzero(m)[0]
        j = self.n[r]
        self.lpx[r, j] = px[r]
        self.lt[r, j] = t
        self.lbk[r, j] = self.rt.bi[r]
        self.lid[r, j] = code
        self.n[r] += 1
        self.d[r] = dirn[r]

    # ------------------------------------------------ 每根 K 線開始：撮合
    def process_bar(self, t, O, H, L, C, valid):
        self._market(t, O, valid)
        for code, o in self.pent.items():
            a = o["act"] & valid
            if not a.any():
                continue
            lim, stp, dr = o["lim"], o["stp"], o["dir"]
            mk = np.isnan(lim) & np.isnan(stp)
            if (a & mk).any():
                pass  # 市價已在 _market 處理
            px = np.full(self.N, nan)
            # 停損進場
            s = a & ~np.isnan(stp)
            buy = dr > 0
            hit = s & np.where(buy, H >= stp, L <= stp)
            px = np.where(hit, np.where(buy, np.maximum(O, stp), np.minimum(O, stp)), px)
            l_ = a & np.isnan(stp) & ~np.isnan(lim)
            hit2 = l_ & np.where(buy, L <= lim, H >= lim)
            px = np.where(hit2, np.where(buy, np.minimum(O, lim), np.maximum(O, lim)), px)
            f = hit | hit2
            if f.any():
                self._open(f, dr.astype(np.int64), px, code, t)
                o["act"][f] = False
        self._exits(t, O, H, L, C, valid)
        self._cleanup()

    def _market(self, t, px, valid):
        # 平倉
        newp = {}
        for code, m in self.pclose.items():
            mv = m & valid
            if mv.any():
                self._close_lots(self.lots_of(code) & mv[:, None], px, t)
            rest = m & ~valid
            if rest.any():
                newp[code] = rest
        self.pclose = newp
        for code, o in self.pent.items():
            mk = o["act"] & valid & np.isnan(o["lim"]) & np.isnan(o["stp"])
            if mk.any():
                self._open(mk, o["dir"].astype(np.int64), px, code, t)
                o["act"][mk] = False

    def _exits(self, t, O, H, L, C, valid):
        tick = self.tick
        for key, e in self.exits.items():
            sel = self.lots_of(key)
            has = sel.any(1)
            a = e["act"] & valid & has
            if not a.any():
                continue
            j = np.argmax(sel, 1)
            epx = self.lpx[self.ar, j]
            d = self.d.astype(float)
            lng = d > 0
            # 停損價候選
            cands = [e["stop"], epx - d * e["loss"] * tick]
            tr_ok = ~np.isnan(e["toff"]) & e["armed"]
            cands.append(np.where(tr_ok, e["best"] - d * e["toff"] * tick, nan))
            S = np.stack(cands)
            stop = grid(np.where(lng, np.nanmax(S, 0), np.nanmin(S, 0)), ~lng, tick)
            Lm = np.stack([e["limit"], epx + d * e["profit"] * tick])
            lim = grid(np.where(lng, np.nanmin(Lm, 0), np.nanmax(Lm, 0)), lng, tick)
            s_hit = a & np.where(lng, L <= stop, H >= stop)
            l_hit = a & np.where(lng, H >= lim, L <= lim)
            s_px = np.where(lng, np.minimum(O, stop), np.maximum(O, stop))
            l_px = np.where(lng, np.maximum(O, lim), np.minimum(O, lim))
            both = s_hit & l_hit
            take_l = l_hit & ~s_hit
            if both.any():
                if self.cons:
                    pass
                else:
                    gap_s = np.where(lng, O <= stop, O >= stop)
                    gap_l = np.where(lng, O >= lim, O <= lim)
                    high_first = (H - O) < (O - L)
                    lim_first = np.where(gap_l, True, np.where(gap_s, False, np.where(lng, high_first, ~high_first)))
                    take_l = take_l | (both & lim_first)
            take_s = s_hit & ~take_l
            px = np.where(take_l, l_px, np.where(take_s, s_px, nan))
            f = take_l | take_s
            if f.any():
                self._close_lots(sel & f[:, None], px, t)
            # 移動停損：啟動與最佳價更新（本根結束後）
            if not np.isnan(e["toff"]).all():
                still = a & ~f
                actp = np.where(np.isnan(e["tpx"]), epx + d * e["tpts"] * tick, e["tpx"])
                arm = still & np.where(lng, H >= actp, L <= actp)
                e["armed"] |= arm
                bx = np.where(lng, np.fmax(e["best"], H), np.fmin(e["best"], L))
                e["best"] = np.where(still & e["armed"], bx, e["best"])

    def _cleanup(self):
        for key, e in self.exits.items():
            has = self.lots_of(key).any(1)
            pend = np.zeros(self.N, bool)
            for code, o in self.pent.items():
                if key == ALL or code == key:
                    pend |= o["act"]
            dead = e["act"] & ~has & ~pend
            if dead.any():
                e["act"][dead] = False
            flat = ~has
            e["armed"][flat] = False
            e["best"][flat] = nan

    def after_script(self, t, C, valid):
        if self.pooc:
            self._market(t, C, valid)
            self._cleanup()

    # ------------------------------------------------ 策略 API
    def entry(self, m, id, direction=1, qty=None, limit=None, stop=None, oca_name=None, oca_type=None,
              comment=None, when=None, alert_message=None, disable_alert=None, **kw):
        if when is not None:
            m = m & tb(when)
        m = m & np.ones(self.N, bool)
        if not m.any():
            return
        code = self.code(id)
        dr = _arr(direction, self.N)
        blocked = (self.d == dr) & (self.n >= self.P)
        m = m & ~blocked
        o = self.pent.get(code)
        if o is None:
            o = self.pent[code] = dict(act=np.zeros(self.N, bool), dir=np.zeros(self.N), lim=np.full(self.N, nan),
                                       stp=np.full(self.N, nan))
        o["act"][m] = True
        o["dir"][m] = dr[m]
        buy = dr > 0
        o["lim"][m] = grid(_arr(limit, self.N), ~buy, self.tick)[m]
        o["stp"][m] = grid(_arr(stop, self.N), buy, self.tick)[m]

    def order(self, m, *a, **k):
        raise Unsupported("strategy.order")

    def close(self, m, id, when=None, comment=None, qty=None, qty_percent=None, alert_message=None,
              immediately=False, disable_alert=None, **kw):
        if when is not None:
            m = m & tb(when)
        if qty is not None or qty_percent is not None:
            self.notes.add("partial close ignored")
        if str(id) not in self.ids:
            return
        code = self.ids[str(id)]
        m = m & self.lots_of(code).any(1)
        if not np.any(m):
            return
        if tb(immediately):
            self._close_lots(self.lots_of(code) & m[:, None], self.rt.cur["close"], self.rt.t)
            return
        self.pclose[code] = self.pclose.get(code, np.zeros(self.N, bool)) | m

    def close_all(self, m, when=None, comment=None, alert_message=None, immediately=False, **kw):
        if when is not None:
            m = m & tb(when)
        m = m & (self.n > 0)
        if not np.any(m):
            return
        if tb(immediately):
            self._close_lots(self.lot_valid() & m[:, None], self.rt.cur["close"], self.rt.t)
            return
        self.pclose[ALL] = self.pclose.get(ALL, np.zeros(self.N, bool)) | m

    def exit(self, m, id, from_entry="", qty=None, qty_percent=None, profit=None, limit=None, loss=None,
             stop=None, trail_price=None, trail_points=None, trail_offset=None, oca_name=None, comment=None,
             when=None, **kw):
        if when is not None:
            m = m & tb(when)
        m = m & np.ones(self.N, bool)
        if qty is not None or (qty_percent is not None and num(qty_percent) != 100):
            self.notes.add("partial exit ignored")
        if not m.any():
            return
        key = ALL if (from_entry is None or str(from_entry) == "") else self.code(from_entry)
        e = self.exits.get(key)
        if e is None:
            N = self.N
            e = self.exits[key] = dict(act=np.zeros(N, bool), armed=np.zeros(N, bool), best=np.full(N, nan),
                                       **{k: np.full(N, nan) for k in
                                          ("stop", "limit", "profit", "loss", "tpts", "toff", "tpx")})
        e["act"][m] = True
        for k, v in (("stop", stop), ("limit", limit), ("profit", profit), ("loss", loss), ("tpts", trail_points),
                     ("toff", trail_offset), ("tpx", trail_price)):
            e[k][m] = _arr(v, self.N)[m]

    def cancel(self, m, id, when=None, **kw):
        if when is not None:
            m = m & tb(when)
        c = self.ids.get(str(id))
        if c is not None and c in self.pent:
            self.pent[c]["act"][m & np.ones(self.N, bool)] = False

    def cancel_all(self, m, when=None, **kw):
        if when is not None:
            m = m & tb(when)
        for o in self.pent.values():
            o["act"][m & np.ones(self.N, bool)] = False

    # ------------------------------------------------ 狀態變數
    def position_size(self):
        return (self.d * self.n).astype(float)

    def position_avg_price(self):
        v = self.lot_valid()
        s = np.where(v, self.lpx, 0).sum(1)
        return np.where(self.n > 0, s / np.maximum(self.n, 1), nan)

    def opentrades(self):
        return self.n.astype(float)

    def closedtrades(self):
        return self.nclosed.astype(float)

    def ot_entry_price(self, i):
        i = np.clip(_arr(i, self.N, 0).astype(np.int64), 0, self.P - 1)
        return np.where(i < self.n, self.lpx[self.ar, i], nan)

    def ot_entry_bar_index(self, i):
        i = np.clip(_arr(i, self.N, 0).astype(np.int64), 0, self.P - 1)
        return np.where(i < self.n, self.lbk[self.ar, i].astype(float), nan)

    def ot_size(self, i):
        i = np.clip(_arr(i, self.N, 0).astype(np.int64), 0, self.P - 1)
        return np.where(i < self.n, self.d.astype(float), nan)

    def netprofit(self):
        return self.profit.copy()

    def openprofit(self):
        v = self.lot_valid()
        c = self.rt.cur["close"]
        return (np.where(v, (c[:, None] - self.lpx) * self.d[:, None], 0)).sum(1)

    def equity(self):
        return self.cap0 + self.profit + self.openprofit()

    def result(self):
        if not self.trades:
            z = np.zeros(0, np.int64)
            return dict(s=z, t_in=z, t_out=z, dir=z, px_in=np.zeros(0), px_out=np.zeros(0), id=z)
        cols = list(zip(*self.trades))
        names = ["s", "t_in", "t_out", "dir", "px_in", "px_out", "id"]
        return {k: np.concatenate(v) for k, v in zip(names, cols)}
