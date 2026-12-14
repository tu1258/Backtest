"""Pine 執行期（panel 版）：每個 series 是長度 N（股票數）的向量，逐日迴圈。

設計：
- 每檔股票有自己的 bar 計數 `bi`（只在有資料的日子 +1），歷史參照 x[n] 依各股自己的 bar 對齊。
- 每個 ta.* 呼叫點有自己的狀態物件；更新時傳入遮罩 m（只更新 m 為 True 的股票），
  這樣 if 區塊內的 ta 呼叫語意與 Pine 一致（只在該區塊執行的 bar 更新）。
- 數值一律 float64；布林以 bool 陣列；na = NaN。
"""
import numpy as np

nan = np.nan
np.seterr(all="ignore")
import warnings
warnings.filterwarnings("ignore", category=RuntimeWarning)


class Unsupported(Exception):
    pass


# ---------------------------------------------------------------- helpers
def isarr(x):
    return isinstance(x, np.ndarray) and x.ndim > 0


def tb(x):
    """Pine 布林化：na/0 → False。"""
    if isinstance(x, np.ndarray):
        if x.dtype == bool:
            return x
        if x.dtype.kind in "fiu":
            return (x != 0) & ~np.isnan(x) if x.dtype.kind == "f" else x != 0
        return np.zeros(x.shape, bool)
    # 純量一律回傳 np.bool_：產生的程式碼會用 `M & ~c` 組遮罩，Python bool 的 ~ 會變成 -1/-2（整數）而出錯
    if x is None:
        return np.False_
    if isinstance(x, (bool, np.bool_)):
        return np.bool_(x)
    if isinstance(x, (int, float, np.integer, np.floating)):
        return np.bool_(x == x and x != 0)
    return np.bool_(bool(x))


def NOT(x):
    v = tb(x)
    return ~v if isinstance(v, np.ndarray) else np.bool_(not v)


def AND(*xs):
    r = tb(xs[0])
    for x in xs[1:]:
        r = r & tb(x)
    return r


def OR(*xs):
    r = tb(xs[0])
    for x in xs[1:]:
        r = r | tb(x)
    return r


def num(x):
    """轉成數值（bool → 0/1）。"""
    if isinstance(x, np.ndarray):
        return x.astype(np.float64) if x.dtype == bool else x
    if isinstance(x, (bool, np.bool_)):
        return float(x)
    if x is None:
        return nan
    return x


def iff(c, a, b):
    c = tb(c)
    if not isinstance(c, np.ndarray) and not isarr(a) and not isarr(b):
        return a if c else b
    a = nan if a is None else a
    b = nan if b is None else b
    if isinstance(a, str) or isinstance(b, str):
        return np.where(c, a, b)
    if (isinstance(a, np.ndarray) and a.dtype == bool) and (isinstance(b, np.ndarray) and b.dtype == bool or isinstance(b, (bool, np.bool_))):
        return np.where(c, a, b)
    if isinstance(a, (bool, np.bool_)) and isinstance(b, (bool, np.bool_)):
        return np.where(c, a, b)
    if isinstance(a, (bool, np.bool_)) and isinstance(b, np.ndarray) and b.dtype == bool:
        return np.where(c, a, b)
    return np.where(c, num(a), num(b))


def assign(m, new, old):
    """在遮罩 m 下賦值（Pine 的 := 在 if 區塊裡）。"""
    if m is True:
        return new
    if old is None:
        old = nan
    if isinstance(new, str) or isinstance(old, str):
        return new
    if isinstance(new, np.ndarray) and new.dtype.kind in "US" or isinstance(old, np.ndarray) and old.dtype.kind in "US":
        return np.where(m, new, old)
    if isinstance(new, np.ndarray) and new.dtype == bool and (isinstance(old, np.ndarray) and old.dtype == bool or isinstance(old, (bool, np.bool_))):
        return np.where(m, new, old)
    if isinstance(new, (bool, np.bool_)) and (isinstance(old, np.ndarray) and old.dtype == bool or isinstance(old, (bool, np.bool_))):
        return np.where(m, new, old)
    return np.where(m, num(new), num(old))


def div(a, b):
    a, b = num(a), num(b)
    if not isarr(a) and not isarr(b):
        try:
            if b == 0 or a != a or b != b:
                return nan
            return a / b
        except TypeError:
            return nan
    r = np.divide(a, b)
    return np.where(np.isfinite(r), r, nan) if isinstance(r, np.ndarray) else r


def mod(a, b):
    a, b = num(a), num(b)
    if not isarr(a) and not isarr(b):
        if b == 0 or a != a or b != b:
            return nan
        return np.fmod(a, b)
    return np.fmod(a, b)


def eq(a, b):
    if isinstance(a, str) or isinstance(b, str) or a is None or b is None:
        return a == b
    return num(a) == num(b)


def ne(a, b):
    if isinstance(a, str) or isinstance(b, str) or a is None or b is None:
        return a != b
    return num(a) != num(b)


def na(x):
    if x is None:
        return True
    if isinstance(x, np.ndarray):
        return np.isnan(x) if x.dtype.kind == "f" else np.zeros(x.shape, bool)
    if isinstance(x, float):
        return x != x
    return False


def nz(x, y=0.0):
    if isinstance(x, np.ndarray):
        if x.dtype.kind != "f":
            return x
        return np.where(np.isnan(x), y, x)
    if x is None or (isinstance(x, float) and x != x):
        return y
    return x


def to_int(x):
    x = num(x)
    if isarr(x):
        return np.trunc(x)
    if x != x:
        return nan
    return int(x)


def scalar_len(x, name="length"):
    """視窗長度要是純量；若是陣列（每檔不同）取眾數。"""
    if isarr(x):
        v = x[~np.isnan(x)] if x.dtype.kind == "f" else x
        if len(v) == 0:
            return 1
        u, c = np.unique(v, return_counts=True)
        x = u[np.argmax(c)]
    if x != x:
        return 1
    return max(1, int(round(float(x))))


# ---------------------------------------------------------------- history ring
class Ring:
    """每檔股票各自的環狀緩衝，get(n) = n 次 push 之前的值（n>=1）。"""

    def __init__(self, N, cap):
        self.cap = int(cap)
        self.buf = np.full((self.cap, N), nan)
        self.cnt = np.zeros(N, np.int64)
        self.ar = np.arange(N)

    def push(self, v, m):
        v = num(v)
        if isinstance(v, np.ndarray) and v.dtype.kind not in "fiub":
            v = nan
        idx = self.cnt % self.cap
        if isarr(v):
            self.buf[idx[m], self.ar[m]] = v[m]
        else:
            self.buf[idx[m], self.ar[m]] = v
        self.cnt[m] += 1

    def get(self, n):
        if isarr(n):
            n = np.where(np.isnan(n), 10 ** 9, n).astype(np.int64)
        else:
            n = int(n)
        pos = self.cnt - n
        r = self.buf[pos % self.cap, self.ar]
        bad = (pos < 0) | (n > self.cap) | (n < 1)
        return np.where(bad, nan, r)


class Win:
    """最近 L 個非 na 值（PineTS nonNaWindow 語意）。"""

    def __init__(self, N, L):
        self.L = L
        self.buf = np.full((L, N), nan)
        self.cnt = np.zeros(N, np.int64)
        self.ar = np.arange(N)
        self.sum = np.zeros(N)
        self.k = 0

    def push(self, v, m):
        v = num(v)
        if not isarr(v):
            v = np.full(len(self.cnt), v, float)
        mm = m & ~np.isnan(v)
        idx = (self.cnt % self.L)[mm]
        cols = self.ar[mm]
        old = self.buf[idx, cols]
        self.sum[mm] += v[mm] - np.where(np.isnan(old), 0, old)
        self.buf[idx, cols] = v[mm]
        self.cnt[mm] += 1
        self.k += 1
        if self.k % 500 == 0:  # 避免累加誤差
            self.sum = np.nansum(self.buf, 0)

    def size(self):
        return np.minimum(self.cnt, self.L)

    def ordered(self, n=None):
        """(n, N) 由新到舊；不足的位置為 nan。"""
        n = self.L if n is None else n
        j = np.arange(n)[:, None]
        pos = self.cnt[None, :] - 1 - j
        r = self.buf[pos % self.L, self.ar[None, :]]
        return np.where(pos >= 0, r, nan)


def _vec(x, N):
    x = num(x)
    if isarr(x):
        return x.astype(np.float64, copy=False)
    return np.full(N, nan if x is None else float(x))
