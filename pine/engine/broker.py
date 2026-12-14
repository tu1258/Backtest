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
                 qty_type="fixed", qty_value=1.0, has_order=False, version=5, snap=False):
        self.rt = rt
        N = self.N = rt.N
        self.pyr = int(max(1, min(int(pyramiding or 1), 20)))
        self.snap = bool(snap)  # 成交價放到最小跳動格（PineTS/TV 驗證用；回測用原始價格）
        self.v5 = int(version or 5) <= 5  # v5：價格腿（limit/stop/trail_price）優先於 tick 腿
        # 容量：strategy.order 不受 pyramiding 限制，給較大的 lot 容量
        self.P = P = max(self.pyr, 20) if has_order else self.pyr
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
        self.nloss = np.zeros(N, np.int64)
        self.profit = np.zeros(N)
        self.gprof = np.zeros(N)
        self.gloss = np.zeros(N)
        self.allow = "all"  # strategy.risk.allow_entry_in
        self.ar = np.arange(N)
        self.notes = set()
        self.no_tp = np.zeros(N, bool)
        # 最近 K 筆已平倉交易（strategy.closedtrades.*），[:,0] 最新
        self.CK = 8
        self.ct = {k: np.full((N, self.CK), nan) for k in
                   ("entry_price", "exit_price", "profit", "entry_bar_index", "exit_bar_index", "size",
                    "entry_time", "exit_time")}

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

    def _close_lots(self, sel, px, t, frac=None):
        """sel: (N,P) 要平的 lot；px: (N,) 成交價；frac: (N,) 平掉所選 lot 總量的比例（None = 全部）。"""
        if not sel.any():
            return
        if self.snap:
            px = np.round(px / self.tick) * self.tick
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
        self._ct_push(r, dict(entry_price=self.lpx[r, c], exit_price=p, profit=pr,
                              entry_bar_index=self.lbk[r, c].astype(float), exit_bar_index=self.rt.bi[r].astype(float),
                              size=d * qq, entry_time=self.rt.tms[self.lt[r, c]],
                              exit_time=np.full(len(r), self.rt.tms[t])))
        np.add.at(self.profit, r, pr)
        np.add.at(self.gprof, r, np.where(pr > 0, pr, 0.0))
        np.add.at(self.gloss, r, np.where(pr < 0, -pr, 0.0))
        np.add.at(self.nclosed, r, 1)
        np.add.at(self.nwin, r, (pr > 0).astype(np.int64))
        np.add.at(self.nloss, r, (pr < 0).astype(np.int64))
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

    def _ct_push(self, r, vals):
        # 同一根 K 線同一檔可能平多個 lot：依序推入（先平的先推）
        for k in range(len(r)):
            i = r[k]
            for f, v in vals.items():
                a = self.ct[f]
                a[i, 1:] = a[i, :-1]
                a[i, 0] = v[k]

    def ct_get(self, field, i):
        if field not in self.ct:
            raise Unsupported("strategy.closedtrades." + field)
        i = _arr(i, self.N, nan)
        off = self.nclosed - 1 - np.where(np.isnan(i), -1, i)
        ok = ~np.isnan(i) & (off >= 0) & (off < self.CK) & (i >= 0)
        if np.any(~np.isnan(i) & (i >= 0) & (off >= self.CK) & (i < self.nclosed)):
            self.notes.add("closedtrades index older than %d" % self.CK)
        o = np.clip(np.where(ok, off, 0), 0, self.CK - 1).astype(np.int64)
        return np.where(ok, self.ct[field][self.ar, o], nan)

    def _default_qty(self, px):
        if self.qtype == "cash":
            return self.qval / px
        if self.qtype == "percent_of_equity":
            return self.equity_at(px) * self.qval / 100 / px
        return np.full(self.N, self.qval)

    def _fill(self, o, m, px, code, t):
        dirn = o["dir"].astype(np.int64)
        if o.get("kind") == "order":
            self._order_fill(m, dirn, px, code, t, o["qty"])
        else:
            self._open(m, dirn, px, code, t, o["qty"])

    def _order_fill(self, m, dirn, px, code, t, qty):
        """strategy.order：與現有部位淨額相抵（FIFO 平倉），剩餘數量才開新倉；不受 pyramiding 限制。"""
        if not m.any():
            return
        q = np.where(np.isnan(qty), self._default_qty(px), qty)
        q = np.where((q > 0) & np.isfinite(q), q, 1.0)
        opp = m & (self.n > 0) & (self.d != dirn)
        rem = q.copy()
        if opp.any():
            pos = np.where(self.lot_valid(), self.lq, 0).sum(1)
            frac = np.where(opp, np.minimum(q / np.where(pos > 0, pos, 1), 1.0), 0)
            self._close_lots(self.lot_valid() & opp[:, None], px, t, frac)
            rem = np.where(opp, q - pos, q)
        op = m & (rem > EPS)
        if op.any():
            self._open(op, dirn, px, code, t, rem, is_order=True)

    def _open(self, m, dirn, px, code, t, qty=None, is_order=False):
        if not m.any():
            return
        rev = m & (self.n > 0) & (self.d != dirn)
        if rev.any():
            self._close_lots(self.lot_valid() & rev[:, None], px, t)
        m = m & (self.n < (self.P if is_order else self.pyr))
        q = qty if qty is not None else np.full(self.N, nan)
        q = np.where(np.isnan(q), self._default_qty(px), q)
        q = np.where((q > 0) & np.isfinite(q), q, 1.0)
        r = np.nonzero(m)[0]
        j = self.n[r]
        if self.snap:
            px = np.round(px / self.tick) * self.tick
        self.lpx[r, j] = px[r]
        self.lq[r, j] = q[r]
        self.lq0[r, j] = q[r]
        self.lt[r, j] = t
        self.lbk[r, j] = self.rt.bi[r]
        self.lid[r, j] = code
        self.n[r] += 1
        self.d[r] = dirn[r]

    # ------------------------------------------------ 每根 K 線開始：撮合
    def process_bar(self, t, O, H, L, C, valid):
        # 保守模式：本根由「盤中」限價單進場（不是開盤成交）的股票，本根不算停利（限價出場）——
        # 日線看不出先碰低點進場、再碰高點停利的先後；停損仍照算（保守）。
        self.no_tp = np.zeros(self.N, bool)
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
            if self.cons:
                self.no_tp |= hit2 & np.where(buy, lim < O, lim > O)
            if f.any():
                self._fill(o, f, px, code, t)
                o["act"][f] = False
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
                o["act"][mk] = False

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
            sl_t = epx - d * e["loss"] * tick
            tp_t = epx + d * e["profit"] * tick
            if self.v5:
                stop = np.where(np.isnan(e["stop"]), sl_t, e["stop"])
                lim = np.where(np.isnan(e["limit"]), tp_t, e["limit"])
            else:
                stop = np.where(lng, np.fmax(e["stop"], sl_t), np.fmin(e["stop"], sl_t))
                lim = np.where(lng, np.fmin(e["limit"], tp_t), np.fmax(e["limit"], tp_t))
            stop = grid(stop, ~lng, tick)
            lim = grid(lim, lng, tick)
            trail = a & ~np.isnan(e["toff"])
            plain = a & ~trail
            if plain.any():
                self._exit_fixed(e, key, plain, t, O, H, L, C, stop, lim, lng)
            if trail.any():
                self._exit_trail(e, key, trail, t, O, H, L, C, stop, lim, epx, d)

    def _arm_price(self, e, epx, d):
        byp = epx + d * e["tpts"] * self.tick
        tpx = e["tpx"]
        if self.v5:
            return np.where(np.isnan(tpx), byp, tpx)
        return np.where(d > 0, np.fmin(tpx, byp), np.fmax(tpx, byp))

    def _fill_exit(self, e, key, f, px, t):
        sel = self.lots_of(key)
        ss = sel & f[:, None]
        self._close_lots(ss, px, t, self._frac(ss, e["qp"], e["qa"]))
        e["act"][f] = False
        e["done"][f] = True

    def _exit_fixed(self, e, key, a, t, O, H, L, C, stop, lim, lng):
        s_hit = a & np.where(lng, L <= stop, H >= stop)
        l_hit = a & np.where(lng, H >= lim, L <= lim)
        if self.cons:
            l_hit &= ~self.no_tp | np.where(lng, O >= lim, O <= lim)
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
            self._fill_exit(e, key, f, px, t)

    def _exit_trail(self, e, key, a, t, O, H, L, C, stop, lim, epx, d):
        """含移動停損的 exit：沿 K 線內路徑（TV 假設：開→較近的極值→另一極值→收）逐段模擬。
        轉到「多方座標」y = d·價格：停損在下、限價在上、移動停損 = 最佳 y − 偏移。"""
        if self.cons:
            return self._exit_trail_cons(e, key, a, t, O, H, L, C, stop, lim, epx, d)
        tick = self.tick
        y = lambda p: d * p
        yO, yH, yL, yC = y(O), np.where(d > 0, H, -L), np.where(d > 0, L, -H), y(C)  # yH = 有利極值
        high_first = (H - O) < (O - L)  # 價格上先到高點
        fav_first = np.where(d > 0, high_first, ~high_first)
        if self.cons:
            fav_first = np.zeros(self.N, bool)  # 保守：先走不利方向
        p1 = np.where(fav_first, yH, yL)
        p2 = np.where(fav_first, yL, yH)
        ys = y(stop)
        yl = y(lim)
        off = e["toff"] * tick
        yact = y(self._arm_price(e, epx, d))
        armed = e["armed"].copy()
        best = y(e["best"])
        done = ~a
        out = np.full(self.N, nan)

        def tstop():
            return np.where(armed, best - off, nan)

        # 開盤：跳空
        lvl = np.fmax(ys, tstop())
        g = ~done & (yO <= lvl)
        out = np.where(g, d * yO, out)
        done |= g
        g = ~done & (yO >= yl)
        out = np.where(g, d * yO, out)
        done |= g
        arm0 = ~done & ~armed & (yO >= yact)
        armed |= arm0
        best = np.where(arm0, yO, best)
        best = np.where(~done & armed, np.fmax(best, yO), best)
        prev = yO
        for nxt in (p1, p2, yC):
            up = nxt >= prev
            # 上行段：先看限價，再看啟動、更新最佳價
            g = ~done & up & (nxt >= yl)
            out = np.where(g, d * yl, out)
            done |= g
            arm = ~done & up & ~armed & (nxt >= yact)
            armed |= arm
            best = np.where(arm, np.fmax(yact, prev), best)
            z = arm & (off <= 0)  # 偏移 0：一啟動就在啟動價成交（TV/PineTS）
            out = np.where(z, d * np.fmax(yact, prev), out)
            done |= z
            best = np.where(~done & up & armed, np.fmax(best, nxt), best)
            # 下行段：停損（固定或移動）
            lvl = np.fmax(ys, tstop())
            g = ~done & ~up & (nxt <= lvl)
            out = np.where(g, d * np.minimum(lvl, prev), out)
            done |= g
            prev = nxt
        f = a & ~np.isnan(out)
        e["armed"] = np.where(a, armed, e["armed"])
        e["best"] = np.where(a & armed, d * best, e["best"])
        if f.any():
            self._fill_exit(e, key, f, out, t)

    def _exit_trail_cons(self, e, key, a, t, O, H, L, C, stop, lim, epx, d):
        """保守版移動停損（回測用）：日線看不到 K 線內先後，所以本根用「前一根為止」的移動停損價判斷，
        本根的有利極值只在判斷完之後才更新最佳價（下一根起生效）。同根停損與限價都碰到 → 先算停損。
        否則 O→L→H→C 路徑會讓極小的 trail_offset 在高點附近出場（每天都賺到 K 線的大半段，假 edge）。"""
        tick = self.tick
        yO = d * O
        yF = np.where(d > 0, H, -L)  # 有利極值
        yA = np.where(d > 0, L, -H)  # 不利極值
        ys = d * stop
        yl = d * lim
        off = e["toff"] * tick
        yact = d * self._arm_price(e, epx, d)
        armed = e["armed"].copy()
        best = d * e["best"]
        lvl = np.fmax(ys, np.where(armed, best - off, nan))
        out = np.full(self.N, nan)
        g = a & (yO <= lvl)
        out = np.where(g, O, out)
        done = ~a | g
        g = ~done & (yA <= lvl)
        out = np.where(g, d * np.minimum(lvl, yO), out)
        done |= g
        g = ~done & (yO >= yl)
        out = np.where(g, O, out)
        done |= g
        g = ~done & (yF >= yl) & ~self.no_tp
        out = np.where(g, d * yl, out)
        done |= g
        # 判斷完才更新：啟動與最佳價（偏移 0 的「一啟動就成交」也延到下一根，以下一根的價格判斷）
        arm = ~done & ~armed & (yF >= yact)
        best = np.where(arm, np.fmax(yact, yO), best)
        armed |= arm
        best = np.where(~done & armed, np.fmax(best, yF), best)
        f = a & ~np.isnan(out)
        e["armed"] = np.where(a, armed, e["armed"])
        e["best"] = np.where(a & armed, d * best, e["best"])
        if f.any():
            self._fill_exit(e, key, f, out, t)

    def _cleanup(self):
        for (_, key), e in self.exits.items():
            has = self.lots_of(key).any(1)
            pend = np.zeros(self.N, bool)
            for code, o in self.pent.items():
                if key == ALL or code == key:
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
                    o["act"][f] = False
            # 收盤成交模式：本根新掛（或更新）的 exit 若在收盤價已可成交，也在收盤成交
            self.no_tp = np.zeros(self.N, bool)
            self._exits(t, C, C, C, C, valid)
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
        if self.allow != "all":
            ok = 1 if self.allow == "long" else -1
            bad = m & (dr != ok)
            if bad.any():
                # TV：不允許方向的 entry 只會平掉現有部位，不會開新倉
                self.close_all(bad & (self.d == ok))
                m = m & ~bad
                if not m.any():
                    return
        blocked = (self.d == dr) & (self.n >= self.pyr)
        m = m & ~blocked
        o = self.pent.get(code)
        if o is None:
            o = self.pent[code] = dict(act=np.zeros(self.N, bool), dir=np.zeros(self.N), lim=np.full(self.N, nan),
                                       stp=np.full(self.N, nan), qty=np.full(self.N, nan))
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
        o["kind"] = "entry"

    def order(self, m, id, direction=1, qty=None, limit=None, stop=None, oca_name=None, oca_type=None,
              comment=None, when=None, alert_message=None, disable_alert=None, **kw):
        if when is not None:
            m = m & tb(when)
        m = m & np.ones(self.N, bool)
        if not m.any():
            return
        code = self.code(id)
        dr = _arr(direction, self.N)
        o = self.pent.get(code)
        if o is None:
            o = self.pent[code] = dict(act=np.zeros(self.N, bool), dir=np.zeros(self.N), lim=np.full(self.N, nan),
                                       stp=np.full(self.N, nan), qty=np.full(self.N, nan))
        if o.get("kind", "order") != "order":
            raise Unsupported("same id used by entry and order")
        o["kind"] = "order"
        buy = dr > 0
        o["act"][m] = True
        o["dir"][m] = dr[m]
        o["lim"][m] = grid(_arr(limit, self.N), ~buy, self.tick)[m]
        o["stp"][m] = grid(_arr(stop, self.N), buy, self.tick)[m]
        q = _arr(qty, self.N)
        if self.qtype in ("percent_of_equity", "cash"):
            ref = np.where(~np.isnan(o["stp"]), o["stp"], np.where(~np.isnan(o["lim"]), o["lim"], self.rt.cur["close"]))
            q = np.where(np.isnan(q), self._default_qty(ref), q)
        o["qty"][m] = q[m]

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
        # tick 數：profit/loss 取整（遠離進場價方向），trail_offset 截去小數（TV/PineTS）
        arrs["profit"] = np.ceil(arrs["profit"] - 1e-9)
        arrs["loss"] = np.ceil(arrs["loss"] - 1e-9)
        arrs["toff"] = np.trunc(arrs["toff"] + np.sign(arrs["toff"]) * 1e-9)
        C = self.rt.cur["close"]
        tp = arrs["tpx"]
        arrs["tpx"] = np.where(tp > C, grid(tp, True, self.tick), np.where(tp < C, grid(tp, False, self.tick), tp))
        # 沒有任何出場價位的 exit 不會建立委託（TV）；移動停損需要啟動價（trail_price 或 trail_points）
        anyleg = np.zeros(self.N, bool)
        for k in ("stop", "limit", "profit", "loss"):
            anyleg |= ~np.isnan(arrs[k])
        anyleg |= ~np.isnan(arrs["toff"]) & ~(np.isnan(arrs["tpx"]) & np.isnan(arrs["tpts"]))
        # from_entry 指定的進場既沒有部位也沒有掛單時，exit 不會建立（PineTS/TV）
        code = key[1]
        has = self.lots_of(code).any(1)
        pend = np.zeros(self.N, bool)
        for c_, o in self.pent.items():
            if code == ALL or c_ == code:
                pend |= o["act"]
        m = m & anyleg & ~e["done"] & (has | pend)  # 已成交過的 exit（同一部位）不會再成交（TV）
        # 更新移動停損設定：啟動價改變時重新開始
        chg = m & ~((arrs["tpx"] == e["tpx"]) | (np.isnan(arrs["tpx"]) & np.isnan(e["tpx"])))
        chg |= m & ~((arrs["tpts"] == e["tpts"]) | (np.isnan(arrs["tpts"]) & np.isnan(e["tpts"])))
        e["act"][m] = True
        for k, v in arrs.items():
            e[k][m] = v[m]
        e["armed"][chg] = False
        e["best"][chg] = nan
        # 下單時收盤價已達啟動價 → 立即啟動，最佳價 = 收盤價
        tr = m & has & ~np.isnan(e["toff"]) & ~e["armed"]
        if tr.any():
            j = np.argmax(self.lots_of(code), 1)
            epx = self.lpx[self.ar, j]
            d = self.d.astype(float)
            arm = tr & (d * (C - self._arm_price(e, epx, d)) >= 0)
            e["armed"] |= arm
            e["best"] = np.where(arm, C, e["best"])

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

    def _lot(self, arr, i, fill=nan):
        i = np.clip(_arr(i, self.N, 0).astype(np.int64), 0, self.P - 1)
        return np.where(i < self.n, arr[self.ar, i].astype(float), fill)

    def ot_entry_price(self, i):
        return self._lot(self.lpx, i)

    def ot_entry_bar_index(self, i):
        return self._lot(self.lbk, i)

    def ot_size(self, i):
        return self._lot(self.lq * self.d[:, None], i)

    def ot_entry_time(self, i):
        lt = self._lot(self.lt, i, fill=-1)
        return np.where(lt >= 0, self.rt.tms[np.clip(lt, 0, None).astype(np.int64)], nan)

    def ot_profit(self, i):
        c = self.rt.cur["close"]
        return self._lot((c[:, None] - self.lpx) * self.d[:, None] * self.lq, i)

    def netprofit(self):
        return self.profit.copy()

    def grossprofit(self):
        return self.gprof.copy()

    def grossloss(self):
        return self.gloss.copy()

    def set_allow(self, v):
        self.allow = str(v) if v in ("long", "short", "all") else "all"

    def openprofit_at(self, c):
        v = self.lot_valid()
        return (np.where(v, (c[:, None] - self.lpx) * self.d[:, None] * self.lq, 0)).sum(1)

    def openprofit(self):
        return self.openprofit_at(self.rt.cur["close"])

    def equity_at(self, px):
        return self.cap0 + self.profit + self.openprofit_at(px)

    def equity(self):
        return self.cap0 + self.profit + self.openprofit()

    def open_result(self, last_t, last_px):
        """期末仍未平倉的 lot，當作在該股最後一根有效 K 線收盤平倉（last_t, last_px: (N,)）。
        回測用來避免「只算已平倉交易」的偏差（不認賠的策略只會留下賺錢的已平倉交易）。"""
        names = ["s", "t_in", "t_out", "dir", "px_in", "px_out", "id", "w"]
        v = self.lot_valid() & (self.lq > EPS)
        r, c = np.nonzero(v)
        w = self.lq[r, c] / np.where(self.lq0[r, c] > 0, self.lq0[r, c], 1)
        vals = [r, self.lt[r, c], last_t[r], self.d[r], self.lpx[r, c], last_px[r], self.lid[r, c], w]
        return {k: np.asarray(x) for k, x in zip(names, vals)}

    def result(self):
        names = ["s", "t_in", "t_out", "dir", "px_in", "px_out", "id", "w"]
        if not self.trades:
            z = np.zeros(0, np.int64)
            return {k: (np.zeros(0) if k in ("px_in", "px_out", "w") else z) for k in names}
        cols = list(zip(*self.trades))
        return {k: np.concatenate(v) for k, v in zip(names, cols)}
