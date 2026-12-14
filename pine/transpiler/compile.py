"""Pine v5/v6 → panel Python 轉換器。

產生一個 Python 原始碼字串，內容是 build(env) → step(M)：每根 K 線呼叫一次 step，
所有 series 都是 (N,) 向量（N = 股票數），if 區塊用遮罩實作。
用法：
    src, meta = transpile(pine_code)
    step = load(src, env)
"""
import math
import re

import pynescript.ast as A
from pynescript.ast import parse

from pine.engine.runtime import Unsupported
from pine.engine import ta as TAm

# ------------------------------------------------------------------ 簽名表
TA_SIG = {
    "sma": ["source", "length"], "ema": ["source", "length"], "rma": ["source", "length"], "wma": ["source", "length"],
    "vwma": ["source", "length"], "hma": ["source", "length"], "swma": ["source"],
    "alma": ["series", "length", "offset", "sigma", "floor"],
    "stdev": ["source", "length", "biased"], "variance": ["source", "length", "biased"], "dev": ["source", "length"],
    "change": ["source", "length"], "mom": ["source", "length"], "roc": ["source", "length"],
    "rsi": ["source", "length"], "atr": ["length"], "tr": ["handle_na"],
    "highest": ["source", "length"], "lowest": ["source", "length"], "highestbars": ["source", "length"],
    "lowestbars": ["source", "length"], "range": ["source", "length"],
    "crossover": ["source1", "source2"], "crossunder": ["source1", "source2"], "cross": ["source1", "source2"],
    "rising": ["source", "length"], "falling": ["source", "length"],
    "macd": ["source", "fastlen", "slowlen", "siglen"], "stoch": ["source", "high", "low", "length"],
    "bb": ["series", "length", "mult"], "bbw": ["series", "length", "mult"],
    "kc": ["series", "length", "mult", "useTrueRange"], "kcw": ["series", "length", "mult", "useTrueRange"],
    "cci": ["source", "length"], "supertrend": ["factor", "atrPeriod"], "barssince": ["condition"],
    "valuewhen": ["condition", "source", "occurrence"], "pivothigh": ["source", "leftbars", "rightbars"],
    "pivotlow": ["source", "leftbars", "rightbars"], "dmi": ["diLength", "adxSmoothing"],
    "linreg": ["source", "length", "offset"], "cum": ["source"], "mfi": ["series", "length"], "wpr": ["length"],
    "percentrank": ["source", "length"], "percentile_linear_interpolation": ["source", "length", "percentage"],
    "percentile_nearest_rank": ["source", "length", "percentage"], "median": ["source", "length"], "max": ["source"], "min": ["source"],
    "cmo": ["series", "length"], "tsi": ["source", "short_length", "long_length"],
    "correlation": ["source1", "source2", "length"], "sar": ["start", "inc", "max"],
}
STRAT_SIG = {
    "entry": ["id", "direction", "qty", "limit", "stop", "oca_name", "oca_type", "comment", "alert_message",
              "disable_alert"],
    "exit": ["id", "from_entry", "qty", "qty_percent", "profit", "limit", "loss", "stop", "trail_price",
             "trail_points", "trail_offset", "oca_name", "comment", "comment_profit", "comment_loss",
             "comment_trailing", "alert_message", "alert_profit", "alert_loss", "alert_trailing", "disable_alert"],
    "close": ["id", "comment", "qty", "qty_percent", "alert_message", "immediately", "disable_alert"],
    "close_all": ["comment", "alert_message", "immediately", "disable_alert"],
    "cancel": ["id"], "cancel_all": [],
    "order": ["id", "direction", "qty", "limit", "stop", "oca_name", "oca_type", "comment", "alert_message",
              "disable_alert"],
}
BROKER_KW = {"id", "direction", "qty", "limit", "stop", "oca_name", "oca_type", "comment", "alert_message",
             "disable_alert", "from_entry", "qty_percent", "profit", "loss", "trail_price", "trail_points",
             "trail_offset", "immediately", "when"}

# 顏色以數值表示（RGB<<8 | 透明度），讓策略邏輯中的顏色比較（tcolor == color.red）能運作（移植自 pine-panel-run2）
TV_COLORS = {"aqua": 0x00BCD4, "black": 0x363A45, "blue": 0x2196F3, "fuchsia": 0xE040FB, "gray": 0x787B86,
             "green": 0x4CAF50, "lime": 0x00E676, "maroon": 0x880E4F, "navy": 0x311B92, "olive": 0x808000,
             "orange": 0xFF9800, "purple": 0x9C27B0, "red": 0xFF5252, "silver": 0xB2B5BE, "teal": 0x00897B,
             "white": 0xFFFFFF, "yellow": 0xFFEB3B}


def hex_color(v):
    h = v[1:]
    rgb = int(h[:6], 16)
    t = round((255 - int(h[6:8], 16)) / 255 * 100) if len(h) == 8 else 0
    return float(rgb * 256 + t)


IGNORE_NS = {"plot", "plotshape", "plotchar", "plotarrow", "plotcandle", "plotbar", "bgcolor", "barcolor", "fill",
             "hline", "alertcondition", "alert", "label", "line", "box", "table", "linefill", "polyline", "chart",
             "color", "log", "runtime", "indicator", "library", "max_bars_back"}
CONST_NS = {"location", "shape", "size", "display", "extend", "xloc", "yloc", "text", "position", "font", "format",
            "scale", "currency", "alert", "adjustment", "session", "barmerge", "order", "plot", "hline", "line",
            "label", "color", "dividends", "earnings", "splits", "settlement_as_close", "backadjustment"}
MATH1 = {"abs": "np.abs", "sqrt": "np.sqrt", "log": "np.log", "log10": "np.log10", "exp": "np.exp",
         "sign": "np.sign", "floor": "np.floor", "ceil": "np.ceil", "sin": "np.sin", "cos": "np.cos",
         "tan": "np.tan", "asin": "np.arcsin", "acos": "np.arccos", "atan": "np.arctan",
         "todegrees": "np.degrees", "toradians": "np.radians"}
BUILTIN_SERIES = {"open", "high", "low", "close", "volume", "hl2", "hlc3", "ohlc4", "hlcc4", "bar_index", "time",
                  "time_close", "year", "month", "dayofmonth", "dayofweek", "weekofyear", "hour", "minute",
                  "second", "last_bar_index", "timenow", "time_tradingday"}
DYN_CAP = 1000


def dotted(e):
    if isinstance(e, A.Name):
        return e.id
    if isinstance(e, A.Attribute):
        b = dotted(e.value)
        return None if b is None else b + "." + e.attr
    return None


def has_brk(stmts):
    for s in stmts:
        for n in A.walk(s) if hasattr(A, "walk") else _walk(s):
            if isinstance(n, (A.Break, A.Continue)):
                return True
    return False


def _walk(node):
    yield node
    for f in getattr(node, "_fields", ()):
        v = getattr(node, f, None)
        if isinstance(v, list):
            for x in v:
                if isinstance(x, A.AST):
                    yield from _walk(x)
        elif isinstance(v, A.AST):
            yield from _walk(v)


def contains_brk(node):
    return any(isinstance(n, (A.Break, A.Continue)) for n in _walk(node))


class Compiler:
    def __init__(self, code):
        self.code = code
        _v = re.search(r"@version\s*=\s*(\d+)", code)
        self.ver = int(_v.group(1)) if _v else 5
        try:
            self.tree = parse(code)
        except Exception as ex:  # noqa
            raise Unsupported("parse: " + str(ex).split("\n")[0][:80])
        self.L = []
        self.ind = 2
        self.k = 0
        self.ta_sites = []  # (name)
        self.hist = {}  # key -> (cap, value_expr)
        self.vkeys = set()
        self.varinit = set()
        self.funcs = {}
        self.scopes = [{}]
        self.consts = [{}]
        self.strategy_args = {}
        self.loops = []
        self.finst = 0
        self.notes = set()

    # ---------------------------------------------------------- utils
    def emit(self, s):
        self.L.append("    " * self.ind + s)

    def tmp(self, p="_t"):
        self.k += 1
        return f"{p}{self.k}"

    def lookup(self, name):
        for sc in reversed(self.scopes):
            if name in sc:
                return sc[name]
        return None

    def const_of(self, name):
        for sc in reversed(self.consts):
            if name in sc:
                return sc[name]
        return None

    def declare(self, name):
        key = name if len(self.scopes) == 1 and name not in self.vkeys else f"{name}__{self.tmp('')}"
        self.scopes[-1][name] = key
        self.vkeys.add(key)
        return key

    # ---------------------------------------------------------- top
    def compile(self):
        body = self.tree.body
        for s in body:
            if isinstance(s, A.FunctionDef):
                if s.method:
                    raise Unsupported("method def")
                self.funcs[s.name] = s
        self.block(body, "M")
        hist_lines = []
        for key, (cap, val) in self.hist.items():
            hist_lines.append(f"        Hs[{key!r}].push({val}, M)")
        src = ["def build(env):",
               "    import numpy as np",
               "    from numpy import nan",
               "    from pine.engine.runtime import tb, NOT, AND, OR, num, iff, assign, div, mod, eq, ne, na, nz, to_int",
               "    from pine.engine import lib as R",
               "    V, VI, B, T, Hs, S = env.V, env.VI, env.B, env.T, env.Hs, env.S",
               "    def step(M):"]
        src += self.L or ["        pass"]
        src += hist_lines
        src += ["    return step"]
        return "\n".join(src)

    def meta(self):
        return dict(ta_sites=self.ta_sites, hist={k: v[0] for k, v in self.hist.items()}, vkeys=sorted(self.vkeys),
                    varinit=sorted(self.varinit), strategy=self.strategy_args, notes=sorted(self.notes),
                    has_order=getattr(self, "has_order", False), ver=self.ver)

    # ---------------------------------------------------------- statements
    def block(self, stmts, m, value=False):
        """編譯一串敘述；value=True 時回傳最後一個運算式的值（python 運算式字串）。"""
        last = None
        for i, s in enumerate(stmts):
            is_last = i == len(stmts) - 1
            r = self.stmt(s, m, want_value=value and is_last)
            if value and is_last:
                last = r
                if r is None and isinstance(s, (A.Assign, A.ReAssign, A.AugAssign)) and isinstance(s.target, A.Name):
                    k = self.lookup(s.target.id)
                    if k is not None:
                        t = self.tmp()
                        self.emit(f"{t} = V[{k!r}]")
                        last = t
            if self.loops and contains_brk(s) and not is_last:
                lp = self.loops[-1]
                self.emit(f"{m} = {m} & ~{lp[0]} & ~{lp[1]}")
        return last

    def stmt(self, s, m, want_value=False):
        if isinstance(s, A.FunctionDef):
            if len(self.scopes) > 1:
                raise Unsupported("nested function def")
            return None
        if isinstance(s, (A.TypeDef, A.Import, A.EnumDef)):
            raise Unsupported(type(s).__name__)
        if isinstance(s, A.Assign):
            return self.assign(s, m)
        if isinstance(s, A.ReAssign):
            return self.reassign(s.target, s.value, m)
        if isinstance(s, A.AugAssign):
            return self.reassign(s.target, A.BinOp(left=s.target, op=s.op, right=s.value), m)
        if isinstance(s, A.Expr):
            v = s.value
            if isinstance(v, A.If):
                return self.if_(v, m, want_value)
            if isinstance(v, A.Switch):
                return self.switch(v, m, want_value)
            if isinstance(v, A.ForTo):
                return self.forto(v, m)
            if isinstance(v, (A.ForIn, A.While)):
                raise Unsupported(type(v).__name__)
            if isinstance(v, A.Call):
                dn = dotted(v.func)
                if dn == "strategy":
                    self.strategy_decl(v)
                    return None
            e = self.expr(v, m)
            if want_value:
                t = self.tmp()
                self.emit(f"{t} = {e}")
                return t
            if e not in ("None", "nan") and not re.fullmatch(r"V\[[^\]]+\]|[\w.]+|'[^']*'", e):
                self.emit(e)
            return None
        if isinstance(s, A.Break):
            self.emit(f"{self.loops[-1][0]} |= {m}")
            return None
        if isinstance(s, A.Continue):
            self.emit(f"{self.loops[-1][1]} |= {m}")
            return None
        if isinstance(s, A.If):
            return self.if_(s, m, want_value)
        if isinstance(s, A.Comment):
            return None
        raise Unsupported("stmt " + type(s).__name__)

    def strategy_decl(self, call):
        for i, a in enumerate(call.args):
            if not a.name:
                continue
            if isinstance(a.value, A.Constant):
                self.strategy_args[a.name] = a.value.value
            elif isinstance(a.value, A.Attribute):
                dn = dotted(a.value)
                if dn and dn.startswith("strategy."):
                    self.strategy_args[a.name] = dn.split(".")[-1]
            else:
                c = self.try_const(a.value)
                if c is not None:
                    self.strategy_args[a.name] = c

    def assign(self, s, m):
        mode = s.mode
        if isinstance(s.target, A.Tuple):
            if mode is not None:
                raise Unsupported("var tuple")
            e = self.expr(s.value, m)
            t = self.tmp()
            self.emit(f"{t} = {e}")
            for i, el in enumerate(s.target.elts):
                if el.id == "_":
                    continue
                key = self.declare(el.id)
                self.emit(f"V[{key!r}] = {t}[{i}]")
            return None
        name = s.target.id
        if mode is not None and isinstance(mode, A.VarIp):
            self.notes.add("varip as var")
        if mode is not None:
            key = self.declare(name)
            self.varinit.add(key)
            n = self.tmp("_n")
            self.emit(f"{n} = {m} & ~VI[{key!r}]")
            self.emit(f"if {n}.any():")
            self.ind += 1
            e = self.expr(s.value, n)
            self.emit(f"V[{key!r}] = assign({n}, {e}, V[{key!r}])")
            self.emit(f"VI[{key!r}] |= {n}")
            self.ind -= 1
            return None
        c = self.try_const(s.value)
        e = self.expr(s.value, m)
        key = self.declare(name)
        if c is not None:
            self.consts[-1][name] = c
        self.emit(f"V[{key!r}] = {e}")
        return None

    def try_const(self, e):
        """常數折疊（給 pyramiding、x[len] 的長度用）。"""
        try:
            if isinstance(e, A.Constant):
                return e.value if isinstance(e.value, (int, float)) and not isinstance(e.value, bool) else None
            if isinstance(e, A.Name):
                return self.const_of(e.id)
            if isinstance(e, A.Call):
                dn = dotted(e.func)
                if dn and (dn == "input" or dn.startswith("input.")):
                    v = self._input_default(e)
                    return self.try_const(v) if v is not None else None
            if isinstance(e, A.BinOp):
                a, b = self.try_const(e.left), self.try_const(e.right)
                if a is None or b is None:
                    return None
                op = type(e.op).__name__
                return {"Add": a + b, "Sub": a - b, "Mult": a * b, "Div": a / b if b else None}.get(op)
            if isinstance(e, A.UnaryOp) and isinstance(e.op, A.USub):
                a = self.try_const(e.operand)
                return None if a is None else -a
        except Exception:
            return None
        return None

    def reassign(self, target, value, m):
        if isinstance(target, A.Tuple):
            raise Unsupported("tuple reassign")
        if not isinstance(target, A.Name):
            raise Unsupported("reassign target " + type(target).__name__)
        key = self.lookup(target.id)
        if key is None:
            raise Unsupported(f"reassign undeclared {target.id}")
        for sc in self.consts:
            sc.pop(target.id, None)
        e = self.expr(value, m)
        self.emit(f"V[{key!r}] = assign({m}, {e}, V[{key!r}])")
        return None

    def if_(self, s, m, want_value):
        c = self.tmp("_c")
        self.emit(f"{c} = tb({self.expr(s.test, m)})")
        mi = self.tmp("M")
        res = None
        if want_value:
            res = self.tmp("_r")
            self.emit(f"{res} = nan")
        self.emit(f"{mi} = {m} & {c}")
        self.emit(f"if np.any({mi}):")
        self.ind += 1
        self.scopes.append({})
        self.consts.append({})
        v = self.block(s.body, mi, value=want_value)
        if want_value and v is not None:
            self.emit(f"{res} = assign({mi}, {v}, {res})")
        self.emit("pass")
        self.scopes.pop()
        self.consts.pop()
        self.ind -= 1
        if s.orelse:
            me = self.tmp("M")
            self.emit(f"{me} = {m} & ~{c}")
            self.emit(f"if np.any({me}):")
            self.ind += 1
            self.scopes.append({})
            self.consts.append({})
            v = self.block(s.orelse, me, value=want_value)
            if want_value and v is not None:
                self.emit(f"{res} = assign({me}, {v}, {res})")
            self.emit("pass")
            self.scopes.pop()
            self.consts.pop()
            self.ind -= 1
        return res

    def switch(self, s, m, want_value):
        subj = None
        if s.subject is not None:
            subj = self.tmp()
            self.emit(f"{subj} = {self.expr(s.subject, m)}")
        rest = self.tmp("M")
        self.emit(f"{rest} = {m} & True")
        res = None
        if want_value:
            res = self.tmp("_r")
            self.emit(f"{res} = nan")
        for case in s.cases:
            mc = self.tmp("M")
            if case.pattern is None:
                self.emit(f"{mc} = {rest}")
            else:
                p = self.expr(case.pattern, rest)
                cond = f"eq({subj}, {p})" if subj else f"tb({p})"
                self.emit(f"{mc} = {rest} & {cond}")
            self.emit(f"{rest} = {rest} & ~{mc}")
            self.emit(f"if np.any({mc}):")
            self.ind += 1
            self.scopes.append({})
            self.consts.append({})
            v = self.block(case.body, mc, value=want_value)
            if want_value and v is not None:
                self.emit(f"{res} = assign({mc}, {v}, {res})")
            self.emit("pass")
            self.scopes.pop()
            self.consts.pop()
            self.ind -= 1
        return res

    def forto(self, s, m):
        st = self.expr(s.start, m)
        en = self.expr(s.end, m)
        sp = self.expr(s.step, m) if s.step is not None else "None"
        brk, cont = self.tmp("_brk"), self.tmp("_cont")
        it, im = self.tmp("_i"), self.tmp("_im")
        ml = self.tmp("M")
        self.emit(f"{brk} = np.zeros_like({m}, dtype=bool) if isinstance({m}, np.ndarray) else False")
        self.emit(f"for {it}, {im} in R.forto({st}, {en}, {sp}):")
        self.ind += 1
        self.emit(f"{cont} = False")
        self.emit(f"{ml} = {m} & {im} & ~{brk}")
        self.emit(f"if not np.any({ml}): break")
        self.scopes.append({})
        self.consts.append({})
        key = self.declare(s.target.id)
        self.emit(f"V[{key!r}] = {it}")
        self.loops.append((brk, cont))
        self.block(s.body, ml)
        self.loops.pop()
        self.scopes.pop()
        self.consts.pop()
        self.emit("pass")
        self.ind -= 1
        return None

    # ---------------------------------------------------------- expressions
    def expr(self, e, m):
        if isinstance(e, A.Constant):
            v = e.value
            if isinstance(v, bool):
                return "True" if v else "False"
            if isinstance(v, (int, float)):
                return repr(v)
            if v is None:
                return "nan"
            if getattr(e, "kind", None) == "#" and re.fullmatch(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", str(v)):
                return repr(hex_color(v))
            return repr(v)
        if isinstance(e, A.Name):
            return self.name(e.id)
        if isinstance(e, A.Attribute):
            return self.attribute(e, m)
        if isinstance(e, A.BinOp):
            a, b = self.expr(e.left, m), self.expr(e.right, m)
            op = type(e.op).__name__
            if op == "Div":
                return f"div({a}, {b})"
            if op == "Mod":
                return f"mod({a}, {b})"
            sym = {"Add": "+", "Sub": "-", "Mult": "*"}[op]
            if op == "Add":
                return f"R.add({a}, {b})"
            return f"(num({a}) {sym} num({b}))"
        if isinstance(e, A.UnaryOp):
            a = self.expr(e.operand, m)
            if isinstance(e.op, A.Not):
                return f"NOT({a})"
            if isinstance(e.op, A.USub):
                return f"(-num({a}))"
            return a
        if isinstance(e, A.BoolOp):
            vs = ", ".join(self.expr(v, m) for v in e.values)
            return f"AND({vs})" if isinstance(e.op, A.And) else f"OR({vs})"
        if isinstance(e, A.Compare):
            parts = []
            left = self.expr(e.left, m)
            for op, c in zip(e.ops, e.comparators):
                right = self.expr(c, m)
                o = type(op).__name__
                if o == "Eq":
                    parts.append(f"eq({left}, {right})")
                elif o == "NotEq":
                    parts.append(f"ne({left}, {right})")
                else:
                    sym = {"Lt": "<", "LtE": "<=", "Gt": ">", "GtE": ">="}[o]
                    parts.append(f"(num({left}) {sym} num({right}))")
                left = right
            return parts[0] if len(parts) == 1 else f"AND({', '.join(parts)})"
        if isinstance(e, A.Conditional):
            return f"iff({self.expr(e.test, m)}, {self.expr(e.body, m)}, {self.expr(e.orelse, m)})"
        if isinstance(e, A.Subscript):
            return self.subscript(e, m)
        if isinstance(e, A.Call):
            return self.call(e, m)
        if isinstance(e, A.Tuple):
            return "(" + ", ".join(self.expr(x, m) for x in e.elts) + ",)"
        if isinstance(e, A.If):
            r = self.if_(e, m, True)
            return r or "nan"
        if isinstance(e, A.Switch):
            r = self.switch(e, m, True)
            return r or "nan"
        if isinstance(e, (A.Qualify, A.Specialize)):
            return self.expr(e.value, m)
        raise Unsupported("expr " + type(e).__name__)

    def name(self, n):
        key = self.lookup(n)
        if key is not None:
            return f"V[{key!r}]"
        if n == "na":
            return "nan"
        if n in ("true", "false"):
            return "True" if n == "true" else "False"
        if n in BUILTIN_SERIES:
            return f"B[{n!r}]"
        if n in self.funcs:
            raise Unsupported("function as value")
        raise Unsupported(f"name {n}")

    def attribute(self, e, m="M"):
        dn = dotted(e)
        if dn is None:
            raise Unsupported("attribute on expression (method/UDT)")
        head = dn.split(".")[0]
        consts = {
            "strategy.long": "1", "strategy.short": "-1", "math.pi": repr(math.pi), "math.e": repr(math.e),
            "math.phi": repr((1 + 5 ** 0.5) / 2), "math.rphi": repr(2 / (1 + 5 ** 0.5)),
            "syminfo.mintick": "0.01", "syminfo.minmove": "1", "syminfo.pricescale": "100",
            "syminfo.basecurrency": "''", "syminfo.volumetype": "'base'", "syminfo.mincontract": "1",
            "strategy.commission.percent": "'percent'", "strategy.commission.cash_per_contract": "'cpc'",
            "strategy.commission.cash_per_order": "'cpo'", "strategy.oca.cancel": "'cancel'",
            "strategy.oca.reduce": "'reduce'", "strategy.oca.none": "'none'", "syminfo.pointvalue": "1.0", "syminfo.ticker": "''", "syminfo.tickerid": "''",
            "syminfo.timezone": "'UTC'", "syminfo.currency": "'USD'", "syminfo.type": "'stock'",
            "syminfo.session": "'regular'", "syminfo.prefix": "''", "syminfo.root": "''", "syminfo.description": "''",
            "timeframe.period": "'D'", "timeframe.isintraday": "False", "timeframe.isdaily": "True",
            "timeframe.isweekly": "False", "timeframe.ismonthly": "False", "timeframe.isdwm": "True",
            "timeframe.isminutes": "False", "timeframe.isseconds": "False", "timeframe.multiplier": "1",
            "timeframe.main_period": "'D'",
            "barstate.isconfirmed": "True", "barstate.isrealtime": "False", "barstate.ishistory": "True",
            "barstate.isnew": "True", "barstate.islast": "B['islast']", "barstate.isfirst": "B['isfirst']",
            "barstate.islastconfirmedhistory": "B['islast']",
            "strategy.fixed": "'fixed'", "strategy.cash": "'cash'", "strategy.percent_of_equity": "'percent_of_equity'",
            "strategy.direction.long": "'long'", "strategy.direction.short": "'short'", "strategy.direction.all": "'all'",
            "strategy.position_size": "S.position_size()", "strategy.position_avg_price": "S.position_avg_price()",
            "strategy.opentrades": "S.opentrades()", "strategy.closedtrades": "S.closedtrades()",
            "strategy.netprofit": "S.netprofit()", "strategy.grossprofit": "S.grossprofit()", "strategy.grossloss": "S.grossloss()", "strategy.openprofit": "S.openprofit()",
            "strategy.equity": "S.equity()", "strategy.initial_capital": "S.cap0",
            "strategy.wintrades": "S.nwin.astype(float)", "strategy.losstrades": "S.nloss.astype(float)",
            "strategy.eventrades": "(S.nclosed - S.nwin - S.nloss).astype(float)",
            "dayofweek.sunday": "1", "dayofweek.monday": "2", "dayofweek.tuesday": "3", "dayofweek.wednesday": "4",
            "dayofweek.thursday": "5", "dayofweek.friday": "6", "dayofweek.saturday": "7",
            "ta.vwap": "B['hlc3']", "ta.accdist": "B['ta_accdist']", "ta.iii": "B['ta_iii']", "ta.nvi": "B['ta_nvi']",
            "ta.pvi": "B['ta_pvi']", "ta.pvt": "B['ta_pvt']", "ta.wad": "B['ta_wad']", "ta.wvad": "B['ta_wvad']",
        }
        if dn in ("timeframe.period", "timeframe.main_period"):
            return "'1D'" if self.ver >= 6 else "'D'"  # TV v6 起 timeframe.period 帶倍數
        if head == "color" and dn.split(".")[-1] in TV_COLORS:
            return repr(float(TV_COLORS[dn.split(".")[-1]] * 256))
        if dn in consts:
            if consts[dn] is None:
                raise Unsupported(dn)
            return consts[dn]
        if dn in ("ta.tr", "ta.obv"):
            return self.ta_site(dn[3:], ["False"] if dn == "ta.tr" else [], m)
        if head in CONST_NS or head in IGNORE_NS:
            return "None"
        raise Unsupported(f"attr {dn}")

    def subscript(self, e, m):
        idx = e.slice
        c = self.try_const(idx)
        if c is not None and c == 0:
            return self.expr(e.value, m)
        if c is not None:
            n = repr(int(c))
            cap = int(c) + 1
        else:
            n = self.expr(idx, m)
            cap = DYN_CAP
        v = e.value
        if isinstance(v, A.Name) and (self.lookup(v.id) is not None or v.id in BUILTIN_SERIES):
            cur = self.name(v.id)
            key = self.lookup(v.id) or ("b:" + v.id)
        else:
            t = self.tmp("_h")
            key = "e:" + t
            self.vkeys.add(key)
            self.emit(f"V[{key!r}] = {self.expr(v, m)}")
            cur = f"V[{key!r}]"
        old = self.hist.get(key)
        self.hist[key] = (max(cap, old[0] if old else 0), cur)
        if c is not None:
            return f"Hs[{key!r}].get({n})"
        return f"R.hget(Hs[{key!r}], {cur}, {n})"

    # ---------------------------------------------------------- calls
    def args_map(self, call, sig, m, fname):
        pos, kw = [], {}
        for a in call.args:
            if a.name:
                kw[a.name] = a.value
            else:
                pos.append(a.value)
        out = {}
        for i, v in enumerate(pos):
            if i >= len(sig):
                raise Unsupported(f"too many args {fname}")
            out[sig[i]] = v
        out.update(kw)
        return out

    def ta_site(self, fname, args, m, kwargs=None):
        if fname not in TAm.TA_FUNCS and fname not in TAm.STATEFUL_GLOBAL and fname not in ("tr", "obv"):
            raise Unsupported(f"ta.{fname}")
        i = len(self.ta_sites)
        self.ta_sites.append(fname)
        a = ", ".join([m] + list(args) + [f"{k}={v}" for k, v in (kwargs or {}).items()])
        return f"T[{i}]({a})"

    def _input_default(self, call):
        for a in call.args:
            if a.name == "defval":
                return a.value
        for a in call.args:
            if not a.name:
                return a.value
        return None

    def call(self, e, m):
        dn = dotted(e.func)
        if dn is None:
            raise Unsupported("call on expression")
        parts = dn.split(".")
        head = parts[0]
        # 使用者函式
        if dn in self.funcs:
            return self.inline(self.funcs[dn], e, m)
        if dn == "input" or head == "input":
            d = self._input_default(e)
            if d is None:
                return "nan"
            return self.expr(d, m)
        if dn == "ta.vwap":  # 日線：當根 session VWAP 近似為 source（預設 hlc3）
            d = self._input_default(e)
            return self.expr(d, m) if d is not None else "B['hlc3']"
        if head == "ta" and len(parts) == 2:
            f = parts[1]
            if f not in TA_SIG:
                raise Unsupported(f"ta.{f}")
            amap = self.args_map(e, TA_SIG[f], m, dn)
            sig = TA_SIG[f]
            pos = []
            for k in sig:
                if k in amap:
                    pos.append(self.expr(amap[k], m))
                else:
                    break
            extra = set(amap) - set(sig[:len(pos)])
            if extra:
                raise Unsupported(f"ta.{f} kw {sorted(extra)}")
            if f == "tr" and not pos:
                pos = ["False"]
            if f == "obv":
                pos = []
            return self.ta_site(f, pos, m)
        if dn in ("fixnan", "math.sum"):
            sig = ["source", "length"] if dn == "math.sum" else ["source"]
            amap = self.args_map(e, sig, m, dn)
            return self.ta_site(dn, [self.expr(amap[k], m) for k in sig if k in amap], m)
        if head == "strategy":
            return self.strategy_call(parts, e, m)
        if head in ("array", "matrix", "map", "request", "ticker"):
            raise Unsupported(dn)
        if dn in ("color.rgb", "color.new"):
            sig = ["red", "green", "blue", "transp"] if dn == "color.rgb" else ["color", "transp"]
            amap = self.args_map(e, sig, m, dn)
            a = [f"num({self.expr(amap[k], m)})" if k in amap else "0.0" for k in sig]
            if dn == "color.rgb":
                return f"(np.round({a[0]}) * 16777216.0 + np.round({a[1]}) * 65536.0 + np.round({a[2]}) * 256.0 + np.round({a[3]}))"
            return f"(np.floor({a[0]} / 256.0) * 256.0 + np.round({a[1]}))"
        if dn in ("color.r", "color.g", "color.b", "color.t", "color.from_gradient"):
            return "nan"
        if head in IGNORE_NS:
            return "None"
        if head == "str":
            if parts[1] in ("tostring", "format", "replace_all", "replace", "upper", "lower", "substring", "trim"):
                return "''"
            if parts[1] in ("tonumber",):
                raise Unsupported(dn)
            if parts[1] in ("contains", "startswith", "endswith"):
                return "False"
            if parts[1] == "length":
                return "0"
            raise Unsupported(dn)
        args = [self.expr(a.value, m) for a in e.args if not a.name]
        kws = {a.name: self.expr(a.value, m) for a in e.args if a.name}
        if head == "math":
            f = parts[1]
            if f in MATH1:
                return f"{MATH1[f]}(num({args[0]}))"
            if f in ("max", "min"):
                fn = "np.maximum" if f == "max" else "np.minimum"
                r = f"num({args[0]})"
                for x in args[1:]:
                    r = f"{fn}({r}, num({x}))"
                return r
            if f == "avg":
                return "((" + " + ".join(f"num({x})" for x in args) + f") / {len(args)})"
            if f == "pow":
                return f"np.power(num({args[0]}), num({args[1]}))"
            if f == "round":
                return f"R.round_({', '.join(args)})"
            if f == "round_to_mintick":
                return f"R.round_({args[0]}, 2)"
            if f == "atan2":
                return f"np.arctan2(num({args[0]}), num({args[1]}))"
            if f == "random":
                raise Unsupported("math.random")
            raise Unsupported(dn)
        simple = {"nz": "nz", "na": "na", "int": "to_int", "float": "num", "bool": "tb"}
        if dn in simple:
            if dn == "nz" and "replacement" in kws:
                args.append(kws["replacement"])
            return f"{simple[dn]}({', '.join(args)})"
        if dn in ("timestamp",):
            return f"R.timestamp({', '.join(args)})"
        if dn in ("year", "month", "dayofmonth", "dayofweek", "weekofyear", "hour", "minute", "second"):
            return f"R.tpart({dn!r}, {args[0]})"
        if dn in ("time", "time_close"):
            if len(args) >= 2 or "session" in kws:
                # 盤中時段策略：日線上 TV/PineTS 多半回傳 na（不在時段內），對日線無意義 → 跳過
                raise Unsupported("time() with session (intraday)")
            return f"B[{dn!r}]"
        if dn == "timeframe.in_seconds":
            return "86400"
        if dn == "timeframe.change":
            raise Unsupported(dn)
        if dn in ("max_bars_back", "runtime.error"):
            return "None"
        raise Unsupported(f"call {dn}")

    def strategy_call(self, parts, e, m):
        f = ".".join(parts[1:])
        if f == "order":
            self.has_order = True
        if f in STRAT_SIG:
            amap = self.args_map(e, STRAT_SIG[f], m, "strategy." + f)
            kws = []
            for k, v in amap.items():
                if k not in BROKER_KW:
                    continue
                kws.append(f"{k}={self.expr(v, m)}")
            return f"S.{f}({m}{''.join(', ' + x for x in kws)})"
        args = [self.expr(a.value, m) for a in e.args]
        if f == "opentrades.entry_price":
            return f"S.ot_entry_price({args[0]})"
        if f == "opentrades.entry_bar_index":
            return f"S.ot_entry_bar_index({args[0]})"
        if f == "opentrades.size":
            return f"S.ot_size({args[0]})"
        if f == "opentrades.entry_time":
            return f"S.ot_entry_time({args[0]})"
        if f == "opentrades.profit":
            return f"S.ot_profit({args[0]})"
        if f.startswith("closedtrades.") and f.count(".") == 1 and args:
            return f"S.ct_get({f.split('.')[1]!r}, {args[0]})"
        if f == "risk.allow_entry_in":
            return f"S.set_allow({args[0]})"
        if f.startswith("risk."):
            raise Unsupported("strategy.risk")
        raise Unsupported(f"strategy.{f}")

    def inline(self, fd, call, m):
        if any(isinstance(n, A.FunctionDef) for n in fd.body):
            raise Unsupported("nested def")
        self.finst += 1
        if self.finst > 400:
            raise Unsupported("too many inlined calls")
        params = [p.name for p in fd.args]
        pos = [a.value for a in call.args if not a.name]
        kw = {a.name: a.value for a in call.args if a.name}
        vals = []
        for i, p in enumerate(fd.args):
            if i < len(pos):
                vals.append(self.expr(pos[i], m))
            elif p.name in kw:
                vals.append(self.expr(kw[p.name], m))
            elif p.default is not None:
                vals.append(self.expr(p.default, m))
            else:
                raise Unsupported("missing arg")
        saved = self.scopes
        saved_c = self.consts
        self.scopes = [saved[0], {}]  # 函式只看得到全域 + 自己
        self.consts = [saved_c[0], {}]
        for p, v in zip(params, vals):
            key = self.declare(p)
            self.emit(f"V[{key!r}] = {v}")
        body = fd.body
        r = self.block(body, m, value=True)
        self.scopes = saved
        self.consts = saved_c
        return r or "nan"


def transpile(code):
    c = Compiler(code)
    src = c.compile()
    return src, c.meta()
