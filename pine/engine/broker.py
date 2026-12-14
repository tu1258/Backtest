"""撮合引擎（panel 版）：每檔股票一個淨部位，最多 P 個 lot（pyramiding）。

每根 K 線的順序（與 TradingView 預設相近）：
 1. 上一根腳本送出的市價平倉 → 本根開盤成交
 2. 進場單：市價 → 開盤；限價/停損 → 用本根 OHLC 判斷（跳空以開盤價成交）
 3. strategy.exit 的停損/停利/移動停損：用本根 OHLC 判斷；同根兩者都碰到 →
    conservative=True 一律先算停損；否則依 TV 規則（開盤較接近高點 → 先走高點）
 4. 執行腳本（產生新訂單）；process_orders_on_close=true 時市價單在本根收盤成交

數量：照 TV 規則追蹤（qty 參數 / default_qty_type fixed|cash|percent_of_equity），
只用來讓 position_size、openprofit、equity 等狀態與 TV 一致，以及部分出場（qty_percent）。
回測報酬以每筆交易的 % 計（權重 w = 本次平倉數量 / 該 lot 原始數量）。
不模擬保證金、資金不足拒單、手續費與滑價（成本在分析階段統一扣）。
"""
import numpy as np
from .runtime import nan, num, tb, isarr, Unsupported

ALL = -1
EPS = 1e-9


def _arr(x, N, fill=nan):
    if x is None:
        return np.full(N, fill)
    x = num(x)
    if isarr(x):
        return x.astype(float)
    try:
        return np.full(N, float(x))
    except (TypeError, ValueError):
        return np.full(N, fill)


def grid(px, up, tick):
    """把價格放到最小跳動格（PineTS roundOrderLevel：up=True 往上取）。"""
    t = px / tick
    return np.where(up, np.ceil(t - 1e-4), np.floor(t + 1e-4)) * tick


class Broker:
    def __init__(self, rt, pyramiding=1, pooc=False, mintick=0.01, conservative=True, initial_capital=1e6,
                 qty_type="fixed", qty_value=1.0, width=None):
        self.rt = rt
        N = self.N = rt.N
        self.P = int(max(1, min(int(pyramiding or 1), 20)))
        # 陣列寬度（最多同時幾個 lot）；strategy.order 不受 pyramiding 限制，需要較寬
        self.W = P = int(max(self.P, width or 0))
        self.pooc = bool(pooc)
        self.tick = mintick
        self.cons = conservative
        self.cap0 = float(initial_capital)
        self.qtype = qty_type if qty_type in ("fixed", "cash", "percent_of_equity") else "fixed"
        self.qval = float(qty_value) if qty_value is not None else 1.0
        self.lpx = np.full((N, P), nan)
        self.lq = np.zeros((N, P))
        self.lq0 = np.zeros((N, P))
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
        self.gprof = np.zeros(N)
        self.gloss = np.zeros(N)
        self.neven = np.zeros(N, np.int64)
        self.allow = "all"  # strategy.risk.allow_entry_in
        self.track_ct = False  # strategy.closedtrades.*：每檔保留最近 CTK 筆已平倉交易
        self.CTK = 32
        self.ct = None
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
        return np.arange(self.W)[None, :] < self.n[:, None]

    def lots_of(self, code):
        v = self.lot_valid()
        return v if code == ALL else v & (self.lid == code)

    def _close_lots(self, sel, px, t, frac=None):
        """sel: (N,P) 要平的 lot；px: (N,) 成交價；frac: (N,) 平掉所選 lot 總量的比例（None = 全部）。"""
        if not sel.any():
            return
        if frac is not None:
            frac = np.clip(np.where(np.isnan(frac), 1.0, frac), 0, 1)
            # 依 FIFO 從所選 lot 中平掉 frac × 所選總量
            need = (np.where(sel, self.lq, 0).sum(1)) * frac
            cum = np.cumsum(np.where(sel, self.lq, 0), 1)
            prev = cum - np.where(sel, self.lq, 0)
            q = np.clip(need[:, None] - prev, 0, None)
            q = np.where(sel, np.minimum(q, self.lq), 0)
        else:
            q = np.where(sel, self.lq, 0)
        hit = sel & (q > EPS)
        if not hit.any():
            return
        r, c = np.nonzero(hit)
        p = px[r]
        d = self.d[r]
        qq = q[r, c]
        w = qq / np.where(self.lq0[r, c] > 0, self.lq0[r, c], 1)
        self.trades.append((r, self.lt[r, c], np.full(len(r), t), d, self.lpx[r, c], p, self.lid[r, c], w))
        pr = (p - self.lpx[r, c]) * d * qq
        np.add.at(self.profit, r, pr)
        np.add.at(self.gprof, r, np.where(pr > 0, pr, 0.0))
        np.add.at(self.gloss, r, np.where(pr < 0, -pr, 0.0))
        np.add.at(self.neven, r, (pr == 0).astype(np.int64))
        if self.track_ct:
            if self.ct is None:
                self.ct = {k: np.full((self.N, self.CTK), nan) for k in
                           ("profit", "entry_price", "exit_price", "entry_time", "exit_time", "entry_bar_index",
                            "exit_bar_index", "size")}
            K = self.CTK
            tms = self.rt.tms
            vals = dict(profit=pr, entry_price=self.lpx[r, c], exit_price=p, entry_time=tms[self.lt[r, c]],
                        exit_time=np.full(len(r), tms[t]), entry_bar_index=self.lbk[r, c].astype(float),
                        exit_bar_index=self.rt.bi[r].astype(float), size=d * qq)
            cnt = self.nclosed.copy()
            for k in range(len(r)):  # 依序寫入環狀緩衝（同一檔同一根可能平多個 lot）
                rr = r[k]
                slot = cnt[rr] % K
                for nm, v in vals.items():
                    self.ct[nm][rr, slot] = v[k]
                cnt[rr] += 1
        np.add.at(self.nclosed, r, 1)
        np.add.at(self.nwin, r, (pr > 0).astype(np.int64))
        self.lq = self.lq - q
        keep = self.lot_valid() & (self.lq > EPS)
        order = np.argsort(~keep, axis=1, kind="stable")
        for a in ("lpx", "lq", "lq0", "lt", "lbk", "lid"):
            setattr(self, a, np.take_along_axis(getattr(self, a), order, 1))
        self.n = keep.sum(1)
        v = self.lot_valid()
        self.lpx[~v] = nan
        self.lq[~v] = 0
        self.lq0[~v] = 0
        self.lt[~v] = -1
        self.lbk[~v] = -1
        self.lid[~v] = -9
        self.d[self.n == 0] = 0

    def _default_qty(self, px):
        if self.qtype == "cash":
            return self.qval / px
        if self.qtype == "percent_of_equity":
            return self.equity_at(px) * self.qval / 100 / px
        return np.full(self.N, self.qval)

    def _open(self, m, dirn, px, code, t, qty=None):
        if not m.any():
            return
        rev = m & (self.n > 0) & (self.d != dirn)
        if rev.any():
            self._close_lots(self.lot_valid() & rev[:, None], px, t)
        m = m & (self.n < self.P)
        q = qty if qty is not None else np.full(self.N, nan)
        q = np.where(np.isnan(q), self._default_qty(px), q)
        q = np.where((q > 0) & np.isfinite(q), q, 1.0)
        r = np.nonzero(m)[0]
        j = self.n[r]
        self.lpx[r, j] = px[r]
        self.lq[r, j] = q[r]
        self.lq0[r, j] = q[r]
        self.lt[r, j] = t
        self.lbk[r, j] = self.rt.bi[r]
        self.lid[r, j] = code
        self.n[r] += 1
        self.d[r] = dirn[r]

    def _fill(self, o, f, px, code, t):
        dr = o["dir"].astype(np.int64)
        if o.get("ord"):
            self._order_fill(f, dr, px, code, t, o["qty"])
        else:
            self._open(f, dr, px, code, t, o["qty"])
        o["act"][f] = False

    def _order_fill(self, m, dirn, px, code, t, qty):
        """strategy.order：以淨部位計算。反向部位先依 FIFO 減倉，多出的數量才開新倉；不受 pyramiding 限制。"""
        q = qty if qty is not None else np.full(self.N, nan)
        q = np.where(np.isnan(q), self._default_qty(px), q)
        q = np.where((q > 0) & np.isfinite(q), q, 1.0)
        opp = m & (self.n > 0) & (self.d != dirn)
        rem = np.where(m, q, 0.0)
        if opp.any():
            tot = np.where(self.lot_valid(), self.lq, 0).sum(1)
            qc = np.where(opp, np.minimum(q, tot), 0.0)
            sel = self.lot_valid() & opp[:, None]
            self._close_lots(sel, px, t, np.where(opp, qc / np.where(tot > 0, tot, 1), nan))
            rem = np.where(opp, q - qc, rem)
        op = m & (rem > EPS)
        full = op & (self.n >= self.W)
        if full.any():
            self.notes.add("order lots overflow")
        op = op & ~full
        if not op.any():
            return
        r = np.nonzero(op)[0]
        j = self.n[r]
        self.lpx[r, j] = px[r]
        self.lq[r, j] = rem[r]
        self.lq0[r, j] = rem[r]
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
            px = np.full(self.N, nan)
            s = a & ~np.isnan(stp)
            buy = dr > 0
            hit = s & np.where(buy, H >= stp, L <= stp)
            px = np.where(hit, np.where(buy, np.maximum(O, stp), np.minimum(O, stp)), px)
            l_ = a & np.isnan(stp) & ~np.isnan(lim)
            hit2 = l_ & np.where(buy, L <= lim, H >= lim)
            px = np.where(hit2, np.where(buy, np.minimum(O, lim), np.maximum(O, lim)), px)
            f = hit | hit2
            if f.any():
                self._fill(o, f, px, code, t)
        self._exits(t, O, H, L, C, valid)
        self._cleanup()

    def _frac(self, sel, qp, qa):
        tot = np.where(sel, self.lq, 0).sum(1)
        f = np.where(~np.isnan(qa), qa / np.where(tot > 0, tot, 1), np.where(~np.isnan(qp), qp / 100, 1.0))
        return f

    def _market(self, t, px, valid):
        newp = {}
        for code, pc in self.pclose.items():
            mv = pc["m"] & valid
            if mv.any():
                sel = self.lots_of(code) & mv[:, None]
                self._close_lots(sel, px, t, self._frac(sel, pc["qp"], pc["qa"]))
            rest = pc["m"] & ~valid
            if rest.any():
                pc["m"] = rest
                newp[code] = pc
        self.pclose = newp
        for code, o in self.pent.items():
            mk = o["act"] & valid & np.isnan(o["lim"]) & np.isnan(o["stp"])
            if mk.any():
                self._fill(o, mk, px, code, t)

    def _exits(self, t, O, H, L, C, valid):
        tick = self.tick
        for (_, key), e in self.exits.items():
            sel = self.lots_of(key)
            has = sel.any(1)
            a = e["act"] & valid & has
            if not a.any():
                continue
            j = np.argmax(sel, 1)
            epx = self.lpx[self.ar, j]
            d = self.d.astype(float)
            lng = d > 0
            cands = [e["stop"], epx - d * e["loss"] * tick]
            tr_ok = ~np.isnan(e["toff"]) & e["armed"]
            cands.append(np.where(tr_ok, e["best"] - d * e["toff"] * tick, nan))
            S = np.stack(cands)
            stop = grid(np.where(lng, np.nanmax(S, 0), np.nanmin(S, 0)), ~lng, tick)
            Lm = np.stack([e["limit"], epx + d * e["profit"] * tick])
            lim = grid(np.where(lng, np.nanmin(Lm, 0), np.nanmax(Lm, 0)), lng, tick)
            trows = a & ~np.isnan(e["toff"])  # 有移動停損的部位改用下方的 K 線內路徑模擬
            ar_ = a & ~trows
            s_hit = ar_ & np.where(lng, L <= stop, H >= stop)
            l_hit = ar_ & np.where(lng, H >= lim, L <= lim)
            s_px = np.where(lng, np.minimum(O, stop), np.maximum(O, stop))
            l_px = np.where(lng, np.maximum(O, lim), np.minimum(O, lim))
            both = s_hit & l_hit
            take_l = l_hit & ~s_hit
            if both.any() and not self.cons:
                gap_s = np.where(lng, O <= stop, O >= stop)
                gap_l = np.where(lng, O >= lim, O <= lim)
                high_first = (H - O) < (O - L)
                lim_first = np.where(gap_l, True, np.where(gap_s, False, np.where(lng, high_first, ~high_first)))
                take_l = take_l | (both & lim_first)
            take_s = s_hit & ~take_l
            px = np.where(take_l, l_px, np.where(take_s, s_px, nan))
            f = take_l | take_s
            if f.any():
                ss = sel & f[:, None]
                self._close_lots(ss, px, t, self._frac(ss, e["qp"], e["qa"]))
                e["act"][f] = False
                e["done"][f] = True
            # 移動停損：依 TV 的 K 線內路徑（開盤離高點近 → O→H→L→C，否則 O→L→H→C）逐段模擬：
            # 價格到達啟動價才開始追蹤；有利方向先檢查限價、更新最佳價；不利方向檢查 max(固定停損, 最佳價 − offset)
            if trows.any():
                still = trows
                fstop = np.where(lng, np.nanmax(S[:2], 0), np.nanmin(S[:2], 0))
                actp = np.where(np.isnan(e["tpx"]), epx + d * e["tpts"] * tick, e["tpx"])
                high_first = (H - O) < (O - L)
                pts = [O, np.where(high_first, H, L), np.where(high_first, L, H), C]
                armed = e["armed"].copy()
                best = e["best"].copy()
                hit = np.zeros(self.N, bool)
                hpx = np.full(self.N, nan)
                for k in range(4):
                    p1 = pts[k]
                    live = still & ~hit
                    trl = np.where(armed, best - d * e["toff"] * tick, nan)
                    stp = grid(np.where(lng, np.fmax(fstop, trl), np.fmin(fstop, trl)), ~lng, tick)
                    if k == 0:
                        hs = live & np.where(lng, p1 <= stp, p1 >= stp)
                        hl = live & ~hs & np.where(lng, p1 >= lim, p1 <= lim)
                        hpx = np.where(hs | hl, p1, hpx)
                        hit |= hs | hl
                    else:
                        p0 = pts[k - 1]
                        adverse = np.where(lng, p1 < p0, p1 > p0)
                        hs = live & adverse & np.where(lng, p1 <= stp, p1 >= stp)
                        hl = live & ~adverse & np.where(lng, p1 >= lim, p1 <= lim)
                        hpx = np.where(hs, np.where(lng, np.minimum(stp, p0), np.maximum(stp, p0)), hpx)
                        hpx = np.where(hl, np.where(lng, np.maximum(lim, p0), np.minimum(lim, p0)), hpx)
                        hit |= hs | hl
                    live = live & ~hit
                    reach = np.where(lng, p1 >= actp, p1 <= actp)
                    newarm = live & ~armed & reach
                    best = np.where(newarm, actp if k > 0 else p1, best) if k > 0 else np.where(newarm, p1, best)
                    armed = armed | newarm
                    best = np.where(live & armed, np.where(lng, np.fmax(best, p1), np.fmin(best, p1)), best)
                e["armed"] = np.where(still, armed, e["armed"])
                e["best"] = np.where(still, best, e["best"])
                if hit.any():
                    sel = self.lots_of(key)
                    ss = sel & hit[:, None]
                    self._close_lots(ss, hpx, t, self._frac(ss, e["qp"], e["qa"]))
                    e["act"][hit] = False
                    e["done"][hit] = True

    def _cleanup(self):
        for (_, key), e in self.exits.items():
            has = self.lots_of(key).any(1)
            pend = np.zeros(self.N, bool)
            for code, o in self.pent.items():
                if (key == ALL or code == key) and not o.get("ord"):  # strategy.order 的待成交單不保留 exit
                    pend |= o["act"]
            dead = e["act"] & ~has & ~pend
            if dead.any():
                e["act"][dead] = False
            flat = ~has
            e["done"][flat] = False  # 部位平掉後，同 id 的 exit 可再次使用
            e["armed"][flat] = False
            e["best"][flat] = nan

    def after_script(self, t, C, valid):
        if self.pooc:
            self._market(t, C, valid)
            # 收盤成交模式：可成交的限價/停損進場單也在收盤價成交
            for code, o in self.pent.items():
                a = o["act"] & valid
                if not a.any():
                    continue
                buy = o["dir"] > 0
                ok_l = ~np.isnan(o["lim"]) & np.where(buy, C <= o["lim"], C >= o["lim"])
                ok_s = ~np.isnan(o["stp"]) & np.where(buy, C >= o["stp"], C <= o["stp"])
                f = a & (ok_l | ok_s)
                if f.any():
                    self._fill(o, f, C, code, t)
            # 收盤成交模式：本根新下的 exit 若以收盤價已可成交，也在收盤成交（TV）
            self._exits(t, C, C, C, C, valid)
            self._cleanup()

    # ------------------------------------------------ 策略 API
    def entry(self, m, id, direction=1, qty=None, limit=None, stop=None, oca_name=None, oca_type=None,
              comment=None, when=None, alert_message=None, disable_alert=None, _ord=False, **kw):
        if when is not None:
            m = m & tb(when)
        m = m & np.ones(self.N, bool)
        if not m.any():
            return
        code = self.code(id)
        dr = _arr(direction, self.N)
        if self.allow != "all" and not _ord:
            ok = 1 if self.allow == "long" else -1
            bad = m & (dr != ok)
            if bad.any():
                # TV：不允許的方向的 entry 只會平掉現有部位，不會開新倉
                self.close_all(bad & (self.d == ok))
                m = m & ~bad
                if not m.any():
                    return
        if not _ord:
            blocked = (self.d == dr) & (self.n >= self.P)
            m = m & ~blocked
        o = self.pent.get(code)
        if o is None:
            o = self.pent[code] = dict(act=np.zeros(self.N, bool), dir=np.zeros(self.N), lim=np.full(self.N, nan),
                                       stp=np.full(self.N, nan), qty=np.full(self.N, nan), ord=_ord)
        buy = dr > 0
        o["act"][m] = True
        o["dir"][m] = dr[m]
        o["lim"][m] = grid(_arr(limit, self.N), ~buy, self.tick)[m]
        o["stp"][m] = grid(_arr(stop, self.N), buy, self.tick)[m]
        q = _arr(qty, self.N)
        if self.qtype == "percent_of_equity" or self.qtype == "cash":
            # TV：數量在下單時用收盤價（或限價/停損價）計算
            ref = np.where(~np.isnan(o["stp"]), o["stp"], np.where(~np.isnan(o["lim"]), o["lim"], self.rt.cur["close"]))
            q = np.where(np.isnan(q), self._default_qty(ref), q)
        o["qty"][m] = q[m]

    def order(self, m, id, direction=1, qty=None, limit=None, stop=None, **k):
        self.entry(m, id, direction, qty, limit, stop, _ord=True, **k)

    def close(self, m, id, when=None, comment=None, qty=None, qty_percent=None, alert_message=None,
              immediately=False, disable_alert=None, **kw):
        if when is not None:
            m = m & tb(when)
        if str(id) not in self.ids:
            return
        code = self.ids[str(id)]
        m = m & self.lots_of(code).any(1)
        if not np.any(m):
            return
        qp, qa = _arr(qty_percent, self.N), _arr(qty, self.N)
        if tb(immediately):
            sel = self.lots_of(code) & m[:, None]
            self._close_lots(sel, self.rt.cur["close"], self.rt.t, self._frac(sel, qp, qa))
            return
        pc = self.pclose.get(code)
        if pc is None:
            pc = self.pclose[code] = dict(m=np.zeros(self.N, bool), qp=np.full(self.N, nan), qa=np.full(self.N, nan))
        pc["m"] = pc["m"] | m
        pc["qp"][m] = qp[m]
        pc["qa"][m] = qa[m]

    def close_all(self, m, when=None, comment=None, alert_message=None, immediately=False, **kw):
        if when is not None:
            m = m & tb(when)
        m = m & (self.n > 0)
        if not np.any(m):
            return
        if tb(immediately):
            self._close_lots(self.lot_valid() & m[:, None], self.rt.cur["close"], self.rt.t)
            return
        pc = self.pclose.get(ALL)
        if pc is None:
            pc = self.pclose[ALL] = dict(m=np.zeros(self.N, bool), qp=np.full(self.N, nan), qa=np.full(self.N, nan))
        pc["m"] = pc["m"] | m
        pc["qp"][m] = nan
        pc["qa"][m] = nan

    def exit(self, m, id, from_entry="", qty=None, qty_percent=None, profit=None, limit=None, loss=None,
             stop=None, trail_price=None, trail_points=None, trail_offset=None, oca_name=None, comment=None,
             when=None, **kw):
        if when is not None:
            m = m & tb(when)
        m = m & np.ones(self.N, bool)
        if not m.any():
            return
        key = (str(id), ALL if (from_entry is None or str(from_entry) == "") else self.code(from_entry))
        e = self.exits.get(key)
        if e is None:
            N = self.N
            e = self.exits[key] = dict(act=np.zeros(N, bool), armed=np.zeros(N, bool), best=np.full(N, nan),
                                       done=np.zeros(N, bool),
                                       **{k: np.full(N, nan) for k in
                                          ("stop", "limit", "profit", "loss", "tpts", "toff", "tpx", "qp", "qa")})
        vals = (("stop", stop), ("limit", limit), ("profit", profit), ("loss", loss), ("tpts", trail_points),
                ("toff", trail_offset), ("tpx", trail_price), ("qp", qty_percent), ("qa", qty))
        arrs = {k: _arr(v, self.N) for k, v in vals}
        # 沒有任何出場價位的 exit 不會建立委託（TV）
        anyleg = np.zeros(self.N, bool)
        for k in ("stop", "limit", "profit", "loss", "toff"):
            anyleg |= ~np.isnan(arrs[k])
        m = m & anyleg & ~e["done"]  # 已成交過的 exit（同一部位）不會再成交（TV）
        e["act"][m] = True
        for k, v in arrs.items():
            e[k][m] = v[m]

    def cancel(self, m, id, when=None, **kw):
        if when is not None:
            m = m & tb(when)
        c = self.ids.get(str(id))
        if c is not None and c in self.pent:
            self.pent[c]["act"][m & np.ones(self.N, bool)] = False
        for (eid, _), e in self.exits.items():
            if eid == str(id):
                e["act"][m & np.ones(self.N, bool)] = False

    def cancel_all(self, m, when=None, **kw):
        if when is not None:
            m = m & tb(when)
        for o in self.pent.values():
            o["act"][m & np.ones(self.N, bool)] = False
        for e in self.exits.values():
            e["act"][m & np.ones(self.N, bool)] = False

    # ------------------------------------------------ 狀態變數
    def position_size(self):
        return self.d * self.lq.sum(1)

    def position_avg_price(self):
        v = self.lot_valid()
        q = np.where(v, self.lq, 0)
        s = (np.where(v, self.lpx, 0) * q).sum(1)
        tq = q.sum(1)
        return np.where(self.n > 0, s / np.where(tq > 0, tq, 1), nan)

    def opentrades(self):
        return self.n.astype(float)

    def closedtrades(self):
        return self.nclosed.astype(float)

    def ct_get(self, name, i):
        """strategy.closedtrades.<name>(i)；只保留每檔最近 CTK 筆，更早的回傳 na。"""
        if self.ct is None:
            return np.full(self.N, nan)
        i = _arr(i, self.N, nan)
        ok = ~np.isnan(i) & (i >= 0) & (i < self.nclosed) & (self.nclosed - i <= self.CTK)
        ii = np.where(ok, i, 0).astype(np.int64)
        out = self.ct[name][self.ar, ii % self.CTK]
        return np.where(ok, out, nan)

    def ot_entry_time(self, i):
        lt = self._lot(self.lt, i, -1)
        ok = lt >= 0
        return np.where(ok, self.rt.tms[np.where(ok, lt, 0).astype(np.int64)], nan)

    def ot_profit(self, i):
        v = (self.rt.cur["close"][:, None] - self.lpx) * self.d[:, None] * self.lq
        return self._lot(v, i)

    def set_allow(self, v):
        self.allow = str(v) if v in ("long", "short", "all") else "all"

    def grossprofit(self):
        return self.gprof.copy()

    def grossloss(self):
        return self.gloss.copy()

    def _lot(self, arr, i, fill=nan):
        i = np.clip(_arr(i, self.N, 0).astype(np.int64), 0, self.W - 1)
        return np.where(i < self.n, arr[self.ar, i].astype(float), fill)

    def ot_entry_price(self, i):
        return self._lot(self.lpx, i)

    def ot_entry_bar_index(self, i):
        return self._lot(self.lbk, i)

    def ot_size(self, i):
        return self._lot(self.lq * self.d[:, None], i)

    def netprofit(self):
        return self.profit.copy()

    def openprofit_at(self, c):
        v = self.lot_valid()
        return (np.where(v, (c[:, None] - self.lpx) * self.d[:, None] * self.lq, 0)).sum(1)

    def openprofit(self):
        return self.openprofit_at(self.rt.cur["close"])

    def equity_at(self, px):
        return self.cap0 + self.profit + self.openprofit_at(px)

    def equity(self):
        return self.cap0 + self.profit + self.openprofit()

    def result(self):
        names = ["s", "t_in", "t_out", "dir", "px_in", "px_out", "id", "w"]
        if not self.trades:
            z = np.zeros(0, np.int64)
            return {k: (np.zeros(0) if k in ("px_in", "px_out", "w") else z) for k in names}
        cols = list(zip(*self.trades))
        return {k: np.concatenate(v) for k, v in zip(names, cols)}
