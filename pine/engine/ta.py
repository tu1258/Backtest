"""ta.* 函式（逐日、跨股票向量化、帶遮罩的狀態物件）。語意盡量對齊 PineTS 0.13。"""
import numpy as np
from .runtime import nan, num, tb, isarr, Win, Ring, scalar_len, _vec, Unsupported


class TA:
    """所有 ta 物件的基底。rt 提供 N、bi、cur（目前 bar 的 OHLCV）、pc（前一根收盤）。"""

    def __init__(self, rt):
        self.rt = rt
        self.N = rt.N
        self.st = None

    def v(self, x):
        return _vec(x, self.N)


# ---------- 視窗類（最近 L 個非 na 值）
class _WinTA(TA):
    def win(self, L):
        if self.st is None or self.st.L != L:
            self.st = Win(self.N, L)
        return self.st


class sma(_WinTA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        return np.where(w.cnt >= L, w.sum / L, nan)


class msum(_WinTA):  # math.sum
    def __call__(self, m, src, L):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        return np.where(w.cnt >= L, w.sum, nan)


class wma(_WinTA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        wt = np.arange(L, 0, -1, dtype=float)[:, None]
        r = (w.ordered() * wt).sum(0) / wt.sum()
        return np.where(w.cnt >= L, r, nan)


class swma(_WinTA):
    def __call__(self, m, src):
        w = self.win(4)
        w.push(self.v(src), m)
        wt = np.array([1, 2, 2, 1], float)[:, None] / 6
        return np.where(w.cnt >= 4, (w.ordered() * wt).sum(0), nan)


class stdev(_WinTA):
    def __call__(self, m, src, L, biased=True):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        x = w.ordered()
        mu = w.sum / L
        d = L if tb(biased) else L - 1
        r = np.sqrt(((x - mu) ** 2).sum(0) / d)
        return np.where(w.cnt >= L, r, nan)


class variance(_WinTA):
    def __call__(self, m, src, L, biased=True):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        x = w.ordered()
        mu = w.sum / L
        d = L if tb(biased) else L - 1
        return np.where(w.cnt >= L, ((x - mu) ** 2).sum(0) / d, nan)


class dev(_WinTA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        mu = w.sum / L
        return np.where(w.cnt >= L, np.abs(w.ordered() - mu).sum(0) / L, nan)


class _Ext(_WinTA):
    """highest/lowest 系列：PineTS 'bars' gate：bi >= L-1 且至少 1 個值，取 min(L, size) 個。"""
    fn = None
    dflt = "high"

    def calc(self, m, args):
        if len(args) == 1:
            src, L = self.rt.cur[self.dflt], args[0]
        else:
            src, L = args[0], args[1]
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        ok = (self.rt.bi >= L - 1) & (w.cnt > 0)
        return w, ok


class highest(_Ext):
    def __call__(self, m, *a):
        w, ok = self.calc(m, a)
        return np.where(ok, np.nanmax(w.ordered(), 0), nan)


class lowest(_Ext):
    dflt = "low"

    def __call__(self, m, *a):
        w, ok = self.calc(m, a)
        return np.where(ok, np.nanmin(w.ordered(), 0), nan)


class highestbars(_Ext):
    def __call__(self, m, *a):
        w, ok = self.calc(m, a)
        x = w.ordered()
        x = np.where(np.isnan(x), -np.inf, x)
        return np.where(ok, -np.argmax(x, 0).astype(float), nan)


class lowestbars(_Ext):
    dflt = "low"

    def __call__(self, m, *a):
        w, ok = self.calc(m, a)
        x = w.ordered()
        x = np.where(np.isnan(x), np.inf, x)
        return np.where(ok, -np.argmin(x, 0).astype(float), nan)


class trange(TA):  # ta.range
    def __init__(self, rt):
        super().__init__(rt)
        self.h, self.l = highest(rt), lowest(rt)

    def __call__(self, m, src, L):
        return self.h(m, src, L) - self.l(m, src, L)


# ---------- 遞迴平均
class _Rec(TA):
    """EMA/RMA：前 L 個非 na 值取 SMA 當種子，之後遞迴；na 輸入跳過。"""

    def __call__(self, m, src, L):
        L = scalar_len(L)
        if self.st is None:
            self.st = dict(val=np.full(self.N, nan), s=np.zeros(self.N), c=np.zeros(self.N, np.int64))
        S = self.st
        x = self.v(src)
        mm = m & ~np.isnan(x)
        a = self.alpha(L)
        init = mm & (S["c"] < L)
        S["s"][init] += x[init]
        S["c"][init] += 1
        seed = init & (S["c"] == L)
        S["val"][seed] = S["s"][seed] / L
        rec = mm & ~init
        S["val"][rec] = a * x[rec] + (1 - a) * S["val"][rec]
        return np.where(np.isnan(x) | (S["c"] < L), nan, S["val"])


class ema(_Rec):
    @staticmethod
    def alpha(L):
        return 2.0 / (L + 1)


class rma(_Rec):
    @staticmethod
    def alpha(L):
        return 1.0 / L


class rsi(TA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        if self.st is None:
            self.st = dict(prev=np.full(self.N, nan), g=np.zeros(self.N), l=np.zeros(self.N),
                           c=np.zeros(self.N, np.int64))
        S = self.st
        x = self.v(src)
        mm = m & ~np.isnan(x)
        has = mm & ~np.isnan(S["prev"])
        d = x - S["prev"]
        g = np.where(d > 0, d, 0.0)
        lo = np.where(d < 0, -d, 0.0)
        init = has & (S["c"] < L)
        S["g"][init] += g[init]
        S["l"][init] += lo[init]
        S["c"][init] += 1
        seed = init & (S["c"] == L)
        S["g"][seed] /= L
        S["l"][seed] /= L
        rec = has & ~init
        S["g"][rec] = (S["g"][rec] * (L - 1) + g[rec]) / L
        S["l"][rec] = (S["l"][rec] * (L - 1) + lo[rec]) / L
        S["prev"][m] = x[m]
        r = np.where(S["l"] == 0, 100.0, 100 - 100 / (1 + S["g"] / np.where(S["l"] == 0, 1, S["l"])))
        return np.where(np.isnan(x) | (S["c"] < L), nan, r)


def _tr(rt, handle_na=True):
    c = rt.cur
    pc = rt.pc
    t = np.maximum(c["high"] - c["low"], np.maximum(np.abs(c["high"] - pc), np.abs(c["low"] - pc)))
    if handle_na:
        return np.where(np.isnan(pc), c["high"] - c["low"], t)
    return t


class tr(TA):
    def __call__(self, m, handle_na=False):
        return _tr(self.rt, tb(handle_na))


class atr(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.r = rma(rt)

    def __call__(self, m, L):
        return self.r(m, _tr(self.rt, True), L)


class vwma(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.a, self.b = sma(rt), sma(rt)

    def __call__(self, m, src, L):
        v = self.rt.cur["volume"]
        return self.a(m, num(src) * v, L) / self.b(m, v, L)


class hma(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.w1, self.w2, self.w3 = wma(rt), wma(rt), wma(rt)

    def __call__(self, m, src, L):
        L = scalar_len(L)
        x = 2 * self.w1(m, src, L // 2) - self.w2(m, src, L)
        return self.w3(m, x, int(np.floor(np.sqrt(L))))


# ---------- 差分 / 交叉
class change(TA):
    def __call__(self, m, src, L=1):
        L = scalar_len(L)
        if self.st is None:
            self.st = Ring(self.N, L + 1)
        x = self.v(src)
        prev = self.st.get(L)
        self.st.push(x, m)
        if isinstance(src, np.ndarray) and src.dtype == bool:
            return x != prev
        return x - prev


class mom(change):
    pass


class roc(TA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        if self.st is None:
            self.st = Ring(self.N, L + 1)
        x = self.v(src)
        prev = self.st.get(L)
        self.st.push(x, m)
        return 100 * (x - prev) / prev


class _Cross(TA):
    def __call__(self, m, a, b):
        a, b = self.v(a), self.v(b)
        if self.st is None:
            self.st = [np.full(self.N, nan), np.full(self.N, nan)]
        pa, pb = self.st
        r = self.test(a, b, pa, pb)
        pa[m] = a[m]
        pb[m] = b[m]
        return r


class crossover(_Cross):
    @staticmethod
    def test(a, b, pa, pb):
        return (pa <= pb) & (a > b)


class crossunder(_Cross):
    @staticmethod
    def test(a, b, pa, pb):
        return (pa >= pb) & (a < b)


class cross(_Cross):
    @staticmethod
    def test(a, b, pa, pb):
        return ((pa <= pb) & (a > b)) | ((pa >= pb) & (a < b))


class rising(TA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        if self.st is None:
            self.st = Ring(self.N, L + 1)
        x = self.v(src)
        ok = np.ones(self.N, bool)
        for i in range(1, L + 1):
            ok &= x > self.st.get(i)
        self.st.push(x, m)
        return ok


class falling(TA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        if self.st is None:
            self.st = Ring(self.N, L + 1)
        x = self.v(src)
        ok = np.ones(self.N, bool)
        for i in range(1, L + 1):
            ok &= x < self.st.get(i)
        self.st.push(x, m)
        return ok


# ---------- 組合指標
class macd(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.f, self.s, self.g = ema(rt), ema(rt), ema(rt)

    def __call__(self, m, src, fl, sl, sig):
        line = self.f(m, src, fl) - self.s(m, src, sl)
        sg = self.g(m & ~np.isnan(line), line, sig)
        sg = np.where(np.isnan(line), nan, sg)
        return (line, sg, line - sg)


class stoch(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.h, self.l = highest(rt), lowest(rt)
        self.prev = np.full(rt.N, nan)

    def __call__(self, m, src, hi, lo, L):
        H = self.h(m, hi, L)
        Lo = self.l(m, lo, L)
        rg = H - Lo
        r = 100 * (self.v(src) - Lo) / rg
        r = np.where(rg == 0, nan, r)
        r = np.where(np.isnan(r), self.prev, r)  # PineTS：無法計算時沿用前值
        self.prev[m] = r[m]
        return r


class bb(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.a, self.d = sma(rt), stdev(rt)

    def __call__(self, m, src, L, mult):
        b = self.a(m, src, L)
        d = num(mult) * self.d(m, src, L)
        return (b, b + d, b - d)


class bbw(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.b = bb(rt)

    def __call__(self, m, src, L, mult):
        b, u, l = self.b(m, src, L, mult)
        return 100 * (u - l) / b


class kc(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.a, self.r = ema(rt), ema(rt)

    def __call__(self, m, src, L, mult, useTrueRange=True):
        b = self.a(m, src, L)
        rng = _tr(self.rt, True) if tb(useTrueRange) else self.rt.cur["high"] - self.rt.cur["low"]
        r = self.r(m, rng, L)
        return (b, b + num(mult) * r, b - num(mult) * r)


class kcw(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.k = kc(rt)

    def __call__(self, m, src, L, mult, useTrueRange=True):
        b, u, l = self.k(m, src, L, mult, useTrueRange)
        return (u - l) / b


class cci(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.w = None

    def __call__(self, m, src, L):
        L = scalar_len(L)
        if self.w is None:
            self.w = Win(self.N, L)
        self.w.push(self.v(src), m)
        mu = self.w.sum / L
        md = np.abs(self.w.ordered() - mu).sum(0) / L
        r = (self.v(src) - mu) / (0.015 * md)
        return np.where(self.w.cnt >= L, r, nan)


class supertrend(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.a = atr(rt)
        N = rt.N
        self.lo = np.full(N, nan)
        self.up = np.full(N, nan)
        self.stv = np.full(N, nan)
        self.patr = np.full(N, nan)

    def __call__(self, m, factor, L):
        c = self.rt.cur
        a = self.a(m, L)
        src = (c["high"] + c["low"]) / 2
        up = src + num(factor) * a
        lo = src - num(factor) * a
        pc = self.rt.pc
        plo = np.nan_to_num(self.lo)
        pup = np.nan_to_num(self.up)
        lo = np.where((lo > plo) | (pc < plo), lo, plo)
        up = np.where((up < pup) | (pc > pup), up, pup)
        d = np.where(np.isnan(self.patr), 1.0,
                     np.where(self.stv == self.up, np.where(c["close"] > up, -1.0, 1.0),
                              np.where(c["close"] < lo, 1.0, -1.0)))
        st = np.where(d == -1, lo, up)
        self.lo = np.where(m, lo, self.lo)
        self.up = np.where(m, up, self.up)
        self.stv = np.where(m, st, self.stv)
        self.patr = np.where(m, a, self.patr)
        return (st, d)


class barssince(TA):
    def __call__(self, m, cond):
        if self.st is None:
            self.st = np.full(self.N, nan)
        c = tb(cond) & m
        self.st[c] = self.rt.bi[c]
        return self.rt.bi - self.st


class valuewhen(TA):
    def __call__(self, m, cond, src, occ=0):
        occ = scalar_len(occ + 1) - 1 if not isarr(occ) else scalar_len(occ + 1) - 1
        if self.st is None:
            self.st = Ring(self.N, occ + 2)
        c = tb(cond) & m
        x = self.v(src)
        self.st.push(x, c)
        return self.st.get(occ + 1)


class _Pivot(TA):
    dflt = "high"

    def __call__(self, m, *a):
        if len(a) == 2:
            src, lb, rb = self.rt.cur[self.dflt], a[0], a[1]
        else:
            src, lb, rb = a
        lb, rb = scalar_len(lb), int(num(rb))
        if self.st is None:
            self.st = Ring(self.N, lb + rb + 2)
        self.st.push(self.v(src), m)
        c = self.st.get(rb + 1)
        ok = ~np.isnan(c)
        for i in range(1, rb + 1):  # 右邊（較新）
            ok &= self.cmp_r(c, self.st.get(i))
        for i in range(rb + 2, rb + lb + 2):  # 左邊（較舊）
            ok &= self.cmp_l(c, self.st.get(i))
        return np.where(ok, c, nan)


class pivothigh(_Pivot):
    @staticmethod
    def cmp_l(c, x):
        return c > x

    @staticmethod
    def cmp_r(c, x):
        return c >= x


class pivotlow(_Pivot):
    dflt = "low"

    @staticmethod
    def cmp_l(c, x):
        return c < x

    @staticmethod
    def cmp_r(c, x):
        return c <= x


class dmi(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.t, self.p, self.n, self.a = rma(rt), rma(rt), rma(rt), rma(rt)
        self.ph = np.full(rt.N, nan)
        self.pl = np.full(rt.N, nan)

    def __call__(self, m, dl, al):
        c = self.rt.cur
        up = c["high"] - self.ph
        dn = self.pl - c["low"]
        pdm = np.where((up > dn) & (up > 0), up, 0.0)
        mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
        pdm = np.where(np.isnan(up), nan, pdm)
        mdm = np.where(np.isnan(dn), nan, mdm)
        self.ph[m] = c["high"][m]
        self.pl[m] = c["low"][m]
        trr = self.t(m, _tr(self.rt, False), dl)
        plus = 100 * self.p(m, pdm, dl) / trr
        minus = 100 * self.n(m, mdm, dl) / trr
        s = plus + minus
        adx = 100 * self.a(m, np.abs(plus - minus) / np.where(s == 0, 1, s), al)
        return (plus, minus, adx)


class linreg(_WinTA):
    def __call__(self, m, src, L, off=0):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        y = w.ordered()[::-1]  # 舊到新
        x = np.arange(L, dtype=float)[:, None]
        xm = x.mean()
        ym = y.mean(0)
        slope = ((x - xm) * (y - ym)).sum(0) / ((x - xm) ** 2).sum()
        icpt = ym - slope * xm
        return np.where(w.cnt >= L, icpt + slope * (L - 1 - num(off)), nan)


class cum(TA):
    def __call__(self, m, src):
        if self.st is None:
            self.st = np.zeros(self.N)
        x = np.nan_to_num(self.v(src))
        self.st[m] += x[m]
        return self.st.copy()


class obv(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.c = cum(rt)

    def __call__(self, m):
        c = self.rt.cur
        return self.c(m, np.sign(c["close"] - self.rt.pc) * c["volume"])


class mfi(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.u, self.d = msum(rt), msum(rt)
        self.prev = np.full(rt.N, nan)

    def __call__(self, m, src, L):
        x = self.v(src)
        ch = x - self.prev
        self.prev[m] = x[m]
        mf = self.rt.cur["volume"] * x
        u = self.u(m, np.where(ch <= 0, 0.0, mf), L)
        d = self.d(m, np.where(ch >= 0, 0.0, mf), L)
        return 100 - 100 / (1 + u / d)


class wpr(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.h, self.l = highest(rt), lowest(rt)

    def __call__(self, m, L):
        c = self.rt.cur
        H = self.h(m, c["high"], L)
        Lo = self.l(m, c["low"], L)
        return 100 * (c["close"] - H) / (H - Lo)


class percentrank(_WinTA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        w = self.win(L + 1)
        x = self.v(src)
        w.push(x, m)
        o = w.ordered()[1:]
        return np.where(w.cnt >= L + 1, 100 * (o <= x).sum(0) / L, nan)


class _pctl(TA):
    """ta.percentile_*：最近 L 次呼叫的值（含 na 的位置，排序時去掉 na），呼叫次數 < L 時為 na（PineTS 語意）。"""
    mode = "linear"

    def __call__(self, m, src, L, pct):
        L = scalar_len(L)
        pct = float(np.nanmean(num(pct))) if isarr(num(pct)) else float(pct)
        if self.st is None or self.st[0].shape[0] != L:
            self.st = (np.full((L, self.N), nan), np.zeros(self.N, np.int64))
        buf, cnt = self.st
        x = self.v(src)
        mm = np.asarray(m, bool) & np.ones(self.N, bool)
        idx = (cnt % L)[mm]
        buf[idx, np.nonzero(mm)[0]] = x[mm]
        cnt[mm] += 1
        a = np.sort(buf, 0)  # nan 排在最後
        n = (~np.isnan(buf)).sum(0)
        ar = np.arange(self.N)
        if self.mode == "linear":
            index = np.clip(pct / 100 * n - 0.5, 0, np.maximum(n - 1, 0))
            lo = np.floor(index).astype(np.int64)
            hi = np.minimum(lo + 1, np.maximum(n - 1, 0))
            v = a[lo, ar] + (index - lo) * (a[hi, ar] - a[lo, ar])
            v = np.where(lo >= n - 1, a[np.maximum(n - 1, 0), ar], v)
        else:
            index = np.clip(np.ceil(pct / 100 * n) - 1, 0, np.maximum(n - 1, 0)).astype(np.int64)
            v = a[index, ar]
        return np.where((cnt >= L) & (n > 0), v, nan)


class pct_linear(_pctl):
    mode = "linear"


class pct_nearest(_pctl):
    mode = "nearest"


class median(_WinTA):
    def __call__(self, m, src, L):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        return np.where(w.cnt >= L, np.median(w.ordered(), 0), nan)


class tmax(TA):  # ta.max
    def __call__(self, m, src):
        if self.st is None:
            self.st = np.full(self.N, nan)
        self.st = np.where(m, np.fmax(self.st, self.v(src)), self.st)
        return self.st.copy()


class tmin(TA):
    def __call__(self, m, src):
        if self.st is None:
            self.st = np.full(self.N, nan)
        self.st = np.where(m, np.fmin(self.st, self.v(src)), self.st)
        return self.st.copy()


class fixnan(TA):
    def __call__(self, m, src):
        if self.st is None:
            self.st = np.full(self.N, nan)
        x = self.v(src)
        u = m & ~np.isnan(x)
        self.st[u] = x[u]
        return self.st.copy()


class correlation(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.a = None

    def __call__(self, m, x, y, L):
        L = scalar_len(L)
        if self.a is None:
            self.a, self.b = Ring(self.N, L + 1), Ring(self.N, L + 1)
            self.c = np.zeros(self.N, np.int64)
        x, y = self.v(x), self.v(y)
        self.a.push(x, m)
        self.b.push(y, m)
        X = np.stack([self.a.get(i) for i in range(1, L + 1)])
        Y = np.stack([self.b.get(i) for i in range(1, L + 1)])
        xm, ym = X.mean(0), Y.mean(0)
        cv = ((X - xm) * (Y - ym)).mean(0)
        return cv / (X.std(0) * Y.std(0))


class alma(_WinTA):
    def __call__(self, m, src, L, offset=0.85, sigma=6, floor=False):
        L = scalar_len(L)
        w = self.win(L)
        w.push(self.v(src), m)
        mm = num(offset) * (L - 1)
        if tb(floor):
            mm = np.floor(mm)
        s = L / num(sigma)
        i = np.arange(L, dtype=float)
        wt = np.exp(-((i - mm) ** 2) / (2 * s * s))
        x = w.ordered()[::-1]
        return np.where(w.cnt >= L, (x * wt[:, None]).sum(0) / wt.sum(), nan)


class cmo(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.ch, self.u, self.d = change(rt), msum(rt), msum(rt)

    def __call__(self, m, src, L):
        mo = self.ch(m, src)
        u = self.u(m, np.where(mo >= 0, mo, 0.0), L)
        d = self.d(m, np.where(mo >= 0, 0.0, -mo), L)
        return 100 * (u - d) / (u + d)


class tsi(TA):
    def __init__(self, rt):
        super().__init__(rt)
        self.ch = change(rt)
        self.e = [ema(rt) for _ in range(4)]

    def __call__(self, m, src, s, l):
        pc = self.ch(m, src)
        a = self.e[1](m, self.e[0](m, pc, l), s)
        b = self.e[3](m, self.e[2](m, np.abs(pc), l), s)
        return a / b


class sar(TA):
    """Parabolic SAR（照 Pine 文件的 pine_sar 參考實作）。"""

    def __init__(self, rt):
        super().__init__(rt)
        N = rt.N
        self.res = np.full(N, nan)
        self.mm = np.full(N, nan)
        self.acc = np.full(N, nan)
        self.below = np.zeros(N, bool)
        self.h1 = np.full(N, nan)
        self.h2 = np.full(N, nan)
        self.l1 = np.full(N, nan)
        self.l2 = np.full(N, nan)

    def __call__(self, m, start, inc, mx):
        c = self.rt.cur
        H, L, C = c["high"], c["low"], c["close"]
        bi = self.rt.bi
        start, inc, mx = float(num(start)), float(num(inc)), float(num(mx))
        res, mm, acc, below = self.res.copy(), self.mm.copy(), self.acc.copy(), self.below.copy()
        first = bi == 1
        up = C > self.rt.pc
        below = np.where(first, up, below)
        mm = np.where(first, np.where(up, H, L), mm)
        res = np.where(first, np.where(up, self.l1, self.h1), res)
        acc = np.where(first, start, acc)
        ftb = first.copy()
        res = res + acc * (mm - res)
        flip_dn = below & (res > L)
        flip_up = ~below & (res < H)
        res = np.where(flip_dn, np.maximum(H, mm), np.where(flip_up, np.minimum(L, mm), res))
        mm2 = np.where(flip_dn, L, np.where(flip_up, H, mm))
        acc = np.where(flip_dn | flip_up, start, acc)
        ftb = ftb | flip_dn | flip_up
        below = np.where(flip_dn, False, np.where(flip_up, True, below))
        mm = mm2
        nb = ~ftb & below & (H > mm)
        ns = ~ftb & ~below & (L < mm)
        mm = np.where(nb, H, np.where(ns, L, mm))
        acc = np.where(nb | ns, np.minimum(acc + inc, mx), acc)
        r1 = np.where(below, np.minimum(res, self.l1), np.maximum(res, self.h1))
        r2 = np.where(below, np.minimum(r1, self.l2), np.maximum(r1, self.h2))
        res = np.where(bi > 1, r2, r1)
        res = np.where(bi < 1, nan, res)
        self.res = np.where(m, res, self.res)
        self.mm = np.where(m, mm, self.mm)
        self.acc = np.where(m, acc, self.acc)
        self.below = np.where(m, below, self.below)
        self.h2 = np.where(m, self.h1, self.h2)
        self.l2 = np.where(m, self.l1, self.l2)
        self.h1 = np.where(m, H, self.h1)
        self.l1 = np.where(m, L, self.l1)
        return res


TA_FUNCS = {
    "sma": sma, "ema": ema, "rma": rma, "wma": wma, "swma": swma, "vwma": vwma, "hma": hma, "alma": alma,
    "rsi": rsi, "atr": atr, "tr": tr, "stdev": stdev, "variance": variance, "dev": dev,
    "highest": highest, "lowest": lowest, "highestbars": highestbars, "lowestbars": lowestbars, "range": trange,
    "change": change, "mom": mom, "roc": roc, "crossover": crossover, "crossunder": crossunder, "cross": cross,
    "rising": rising, "falling": falling, "macd": macd, "stoch": stoch, "bb": bb, "bbw": bbw, "kc": kc, "kcw": kcw,
    "cci": cci, "supertrend": supertrend, "barssince": barssince, "valuewhen": valuewhen,
    "pivothigh": pivothigh, "pivotlow": pivotlow, "dmi": dmi, "linreg": linreg, "cum": cum, "mfi": mfi,
    "wpr": wpr, "percentrank": percentrank, "percentile_linear_interpolation": pct_linear,
    "percentile_nearest_rank": pct_nearest, "median": median, "max": tmax, "min": tmin, "cmo": cmo, "tsi": tsi,
    "correlation": correlation, "sar": sar,
}
# 不是 ta 命名空間但需要狀態的
STATEFUL_GLOBAL = {"fixnan": fixnan, "math.sum": msum}
# 當變數用的 ta.xxx（不帶括號）
TA_VARS = {"tr": (tr, ()), "obv": (obv, ())}
