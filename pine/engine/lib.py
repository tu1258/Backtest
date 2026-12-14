"""產生的程式碼用到的小工具（R.xxx）。"""
import numpy as np
from .runtime import num, isarr, nan, Unsupported

DAY_MS = 86400000.0


def add(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return (a if isinstance(a, str) else "") + (b if isinstance(b, str) else "")
    if a is None or b is None:
        return nan
    return num(a) + num(b)


def round_(x, p=None):
    x = num(x)
    if p is None:
        r = np.sign(x) * np.floor(np.abs(x) + 0.5)
    else:
        k = 10.0 ** int(num(p))
        r = np.sign(x) * np.floor(np.abs(x) * k + 0.5) / k
    return r


def hget(ring, cur, n):
    """x[n]，n 為動態（純量或向量）。"""
    if isarr(n):
        z = n == 0
        r = ring.get(np.where(z, 1, n))
        return np.where(z, num(cur), r)
    if n != n:
        return nan
    n = int(n)
    if n == 0:
        return cur
    if n < 0:
        return nan
    return ring.get(n)


def forto(st, en, sp=None):
    """Pine for i = st to en [by sp]（含 en）；邊界是向量時用遮罩。"""
    if not isarr(st) and not isarr(en) and not isarr(sp):
        st, en = num(st), num(en)
        if st != st or en != en:
            return
        step = abs(num(sp)) if sp is not None else 1
        if step == 0 or step != step:
            return
        if isinstance(st, float) and st.is_integer():
            st = int(st)
        if isinstance(en, float) and en.is_integer():
            en = int(en)
        i = st
        k = 0
        if en >= st:
            while i <= en and k < 100000:
                yield i, True
                i += step
                k += 1
        else:
            while i >= en and k < 100000:
                yield i, True
                i -= step
                k += 1
        return
    st = num(st)
    en = num(en)
    step = abs(num(sp)) if sp is not None else 1
    if isarr(step):
        raise Unsupported("vector for-step")
    lo = np.nanmin(np.minimum(st, en))
    hi = np.nanmax(np.maximum(st, en))
    if lo != lo or hi != hi:
        return
    up = en >= st
    i = lo
    k = 0
    while i <= hi and k < 5000:
        mk = np.where(up, (i >= st) & (i <= en), (i <= st) & (i >= en))
        yield float(i), mk
        i += step
        k += 1


def timestamp(*a):
    a = list(a)
    if len(a) == 1 and isinstance(a[0], str):
        import pandas as pd
        return float(pd.Timestamp(a[0]).tz_localize(None).value // 10 ** 6)
    if a and isinstance(a[0], str):
        a = a[1:]
    if any(np.ndim(num(x)) > 0 for x in a):  # 參數是 series：逐元素向量計算（na → na）
        arrs = np.broadcast_arrays(*[np.asarray(num(x), float) for x in a] + [np.zeros(1)] * (6 - len(a)))
        y, mo, d, h, mi, s = arrs[:6]
        ok = ~(np.isnan(y) | np.isnan(mo) | np.isnan(d))
        yy = np.where(ok, y, 1970).astype(np.int64)
        mm = np.where(ok, mo, 1).astype(np.int64)
        dd = np.where(ok, d, 1).astype(np.int64)
        months = (yy - 1970) * 12 + (mm - 1)
        dt = months.astype("datetime64[M]").astype("datetime64[D]") + (dd - 1)
        ms = dt.astype("datetime64[ms]").astype(np.int64).astype(float)
        ms = ms + np.nan_to_num(h) * 3600000 + np.nan_to_num(mi) * 60000 + np.nan_to_num(s) * 1000
        return np.where(ok, ms, np.nan)
    a = [int(num(x)) for x in a] + [0] * (6 - len(a))
    y, mo, d, h, mi, s = a[:6]
    base = np.datetime64(f"{y:04d}-01-01") + np.timedelta64(0, "D")
    dt = (base.astype("datetime64[M]") + (mo - 1)).astype("datetime64[D]") + (d - 1)
    return float(dt.astype("datetime64[ms]").astype(np.int64)) + h * 3600000 + mi * 60000 + s * 1000


def tpart(name, t):
    t = num(t)
    arr = np.atleast_1d(np.asarray(t, float))
    ok = ~np.isnan(arr)
    d = np.where(ok, arr, 0).astype("int64").astype("datetime64[ms]")
    if name == "year":
        r = d.astype("datetime64[Y]").astype(int) + 1970
    elif name == "month":
        r = d.astype("datetime64[M]").astype(int) % 12 + 1
    elif name == "dayofmonth":
        r = (d.astype("datetime64[D]") - d.astype("datetime64[M]").astype("datetime64[D]")).astype(int) + 1
    elif name == "dayofweek":
        r = (d.astype("datetime64[D]").astype(int) + 4) % 7 + 1  # 1970-01-01 是週四(5)
    elif name == "weekofyear":
        import pandas as pd
        r = pd.DatetimeIndex(d).isocalendar().week.values.astype(int)
    else:
        r = np.zeros(len(arr), int)
    r = np.where(ok, r.astype(float), nan)
    return r if isarr(t) else float(r[0])
