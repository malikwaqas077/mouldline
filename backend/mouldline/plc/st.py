"""A small interpreter for IEC 61131-3 Structured Text, enough to run the cell program scan by scan.

Supported: BOOL, INT, REAL and TIME variables, constants, assignments, IF, CASE, the usual operators, and the standard blocks TON, TOF,
R_TRIG, F_TRIG and CTU. Anything else is refused with a line number. The same program also compiles with MATIEC, an independent
open-source IEC compiler, and research/ checks that both give the same outputs.
"""

import re
from dataclasses import dataclass, field

WORD = {"IF", "THEN", "ELSIF", "ELSE", "END_IF", "CASE", "OF", "END_CASE", "AND", "OR", "XOR", "NOT", "MOD", "TRUE", "FALSE", "PROGRAM", "END_PROGRAM", "VAR",
        "VAR_INPUT", "VAR_OUTPUT", "END_VAR", "CONSTANT"}
RESERVED = {"MOVE", "SEL", "MAX", "MIN", "LIMIT", "MUX", "ABS", "SQRT", "ADD", "SUB", "MUL", "DIV", "GT", "GE", "EQ", "LE", "LT", "NE", "SHL", "SHR", "ROL", "ROR",
            "LEN", "LEFT", "RIGHT", "MID", "CONCAT", "INSERT", "DELETE", "REPLACE", "FIND", "STEP", "ACTION", "TASK", "ON", "BY", "TO", "DO", "FOR", "WHILE", "REPEAT",
            "UNTIL", "EXIT", "RETURN", "FUNCTION", "TYPE", "ARRAY", "STRUCT", "RETAIN", "AT", "WITH"}
TYPES = {"BOOL": False, "INT": 0, "REAL": 0.0, "TIME": 0}
TOKEN = re.compile(r"""(?P<skip>\s+|\(\*.*?\*\)|//[^\n]*)|(?P<time>T\#(?:\d+(?:\.\d+)?(?:ms|s|m|h))+)|(?P<real>\d+\.\d+)|(?P<int>\d+)
    |(?P<name>[A-Za-z_]\w*)|(?P<op>:=|<=|>=|<>|=>|\.\.|[-+*/()=<>;:,.])""", re.X | re.S | re.I)
UNIT = {"ms": 1, "s": 1000, "m": 60000, "h": 3600000}


class StError(ValueError):
    pass


def tokens(text):
    out, at, line = [], 0, 1
    while at < len(text):
        m = TOKEN.match(text, at)
        if not m:
            raise StError(f"Line {line}: cannot read '{text[at:at + 12].splitlines()[0]}'.")
        kind, s = m.lastgroup, m.group()
        if kind == "name" and s.upper() in WORD:
            kind, s = "word", s.upper()
        if kind != "skip":
            out.append((kind, s, line))
        line += s.count("\n")
        at = m.end()
    return [*out, ("end", "", line)]


# Standard blocks. Time is in milliseconds and comes from the scan clock.
class Ton:
    ins, outs = {"IN": "BOOL", "PT": "TIME"}, {"Q": "BOOL", "ET": "TIME"}

    def __init__(self):
        self.Q, self.ET, self.since = False, 0, None

    def run(self, now, IN=False, PT=0):
        if not IN:
            self.since, self.ET = None, 0
        else:
            self.since = now if self.since is None else self.since
            self.ET = min(now - self.since, PT)
        self.Q = IN and self.ET >= PT


class Tof:
    ins, outs = Ton.ins, Ton.outs

    def __init__(self):
        self.Q, self.ET, self.since, self.was = False, 0, None, False

    def run(self, now, IN=False, PT=0):
        if IN:
            self.Q, self.ET, self.since = True, 0, None
        elif self.Q:
            self.since = now if self.since is None else self.since
            self.ET = min(now - self.since, PT)
            self.Q = self.ET < PT


class RTrig:
    ins, outs = {"CLK": "BOOL"}, {"Q": "BOOL"}

    def __init__(self):
        self.Q, self.m = False, False

    def run(self, now, CLK=False):
        self.Q, self.m = CLK and not self.m, CLK


class FTrig(RTrig):
    def __init__(self):
        self.Q, self.m = False, False                                     # as in the standard: no edge on the first scan after start

    def run(self, now, CLK=False):
        self.Q, self.m = not CLK and self.m, CLK


class Ctu:
    ins, outs = {"CU": "BOOL", "R": "BOOL", "PV": "INT"}, {"Q": "BOOL", "CV": "INT"}

    def __init__(self):
        self.Q, self.CV, self.m = False, 0, False

    def run(self, now, CU=False, R=False, PV=0):
        if R:
            self.CV = 0
        elif CU and not self.m and self.CV < 32767:
            self.CV += 1
        self.m, self.Q = CU, self.CV >= PV


BLOCKS = {"TON": Ton, "TOF": Tof, "R_TRIG": RTrig, "F_TRIG": FTrig, "CTU": Ctu}


@dataclass
class Program:
    name: str
    types: dict = field(default_factory=dict)
    start: dict = field(default_factory=dict)
    kind: dict = field(default_factory=dict)                              # input, output, own or constant
    body: list = field(default_factory=list)


class Parser:
    def __init__(self, text):
        self.t, self.i, self.seen = tokens(text), 0, {}
        self.deep = 0

    def peek(self, *s):
        k, v, _ = self.t[self.i]
        return k in ("word", "op") and v in s

    def fail(self, want):
        _, v, line = self.t[self.i]
        raise StError(f"Line {line}: expected {want}, found '{v or 'the end'}'.")

    def take(self, *s):
        if not self.peek(*s):
            self.fail(" or ".join(s))
        self.i += 1
        return self.t[self.i - 1][1]

    def got(self, *s):
        if self.peek(*s):
            self.i += 1
            return self.t[self.i - 1][1]
        return None

    def name(self):
        k, v, _ = self.t[self.i]
        if k != "name":
            self.fail("a name")
        self.i += 1
        return self.seen.setdefault(v.upper(), v)                         # the language does not tell capitals from small letters

    def program(self):
        self.take("PROGRAM")
        self.p = p = Program(self.name())
        while part := self.got("VAR", "VAR_INPUT", "VAR_OUTPUT"):
            fixed = bool(self.got("CONSTANT"))
            while not self.got("END_VAR"):
                names = [self.name()]
                while self.got(","):
                    names.append(self.name())
                self.take(":")
                line, type_ = self.t[self.i][2], self.name().upper()
                if type_ not in TYPES and type_ not in BLOCKS:
                    raise StError(f"Line {line}: the type {type_} is not supported.")
                value = TYPES.get(type_)
                if self.got(":="):
                    t, e = self.expr()
                    value = run_expr(e, {}, {})
                    if t != type_ and not (t == "INT" and type_ == "REAL"):
                        raise StError(f"Line {line}: a {type_} cannot start as a {t}.")
                self.take(";")
                for n in names:
                    if n.upper() in RESERVED | set(TYPES) | set(BLOCKS):
                        raise StError(f"Line {line}: {n} is a word the standard keeps for itself.")
                    if n in p.types:
                        raise StError(f"Line {line}: {n} is declared twice.")
                    p.types[n], p.start[n] = type_, value
                    p.kind[n] = "constant" if fixed else {"VAR": "own", "VAR_INPUT": "input", "VAR_OUTPUT": "output"}[part]
        p.body = self.block("END_PROGRAM")
        self.take("END_PROGRAM")
        if self.t[self.i][0] != "end":
            self.fail("nothing after END_PROGRAM")
        return p

    def block(self, *ends):
        out = []
        self.nest = getattr(self, "nest", 0) + 1
        if self.nest > 20:
            raise StError(f"Line {self.t[self.i][2]}: too many levels of IF and CASE.")
        while not self.peek(*ends):
            out.append(self.statement())
        self.nest -= 1
        return out

    def statement(self):
        line = self.t[self.i][2]
        if self.got("IF"):
            arms = [(self.boolean(), self.take("THEN") and self.block("ELSIF", "ELSE", "END_IF"))]
            while self.got("ELSIF"):
                arms.append((self.boolean(), self.take("THEN") and self.block("ELSIF", "ELSE", "END_IF")))
            other = self.block("END_IF") if self.got("ELSE") else []
            self.take("END_IF")
            self.take(";")
            return ("if", line, arms, other)
        if self.got("CASE"):
            t, e = self.expr()
            if t != "INT":
                raise StError(f"Line {line}: CASE needs an INT.")
            self.take("OF")
            arms, other = [], []
            while not self.peek("ELSE", "END_CASE"):
                labels = [self.label()]
                while self.got(","):
                    labels.append(self.label())
                self.take(":")
                body = []
                while not (self.peek("ELSE", "END_CASE") or self.at_label()):
                    body.append(self.statement())
                arms.append((labels, body))
            if self.got("ELSE"):
                other = self.block("END_CASE")
            self.take("END_CASE")
            self.take(";")
            return ("case", line, e, arms, other)
        n = self.name()
        type_ = self.p.types.get(n)
        if type_ is None:
            raise StError(f"Line {line}: {n} is not declared.")
        if type_ in BLOCKS:
            self.take("(")
            args = {}
            while not self.got(")"):
                a = self.name().upper()
                want = BLOCKS[type_].ins.get(a)
                if want is None:
                    raise StError(f"Line {line}: {type_} has no input {a}.")
                self.take(":=")
                t, args[a] = self.expr()
                if t != want:
                    raise StError(f"Line {line}: {a} must be a {want}.")
                self.got(",")
            self.take(";")
            return ("call", line, n, args)
        self.take(":=")
        t, e = self.expr()
        if self.p.kind[n] in ("constant", "input"):
            raise StError(f"Line {line}: {n} is {'a constant' if self.p.kind[n] == 'constant' else 'an input'} and cannot be written.")
        if t != type_ and not (t == "INT" and type_ == "REAL"):
            raise StError(f"Line {line}: {n} is {type_}, but the value is {t}.")
        self.take(";")
        return ("set", line, n, e)

    def at_label(self):
        return self.t[self.i][0] == "int"

    def label(self):
        if not self.at_label():
            self.fail("a whole number")
        self.i += 1
        low = int(self.t[self.i - 1][1])
        if self.got(".."):
            if not self.at_label():
                self.fail("a whole number")
            self.i += 1
            return low, int(self.t[self.i - 1][1])
        return low, low

    def boolean(self):
        line = self.t[self.i][2]
        t, e = self.expr()
        if t != "BOOL":
            raise StError(f"Line {line}: the condition must be a BOOL.")
        return e

    LEVELS = (("OR",), ("XOR",), ("AND",), ("=", "<>"), ("<", ">", "<=", ">="), ("+", "-"), ("*", "/", "MOD"))

    def expr(self, level=0):
        if level == 0:
            self.deep += 1
            if self.deep > 40:
                raise StError(f"Line {self.t[self.i][2]}: too many brackets inside each other.")
            try:
                return self.binary(0)
            finally:
                self.deep -= 1
        return self.binary(level)

    def binary(self, level):
        if level == len(self.LEVELS):
            return self.unary()
        t, e = self.expr(level + 1)
        while op := self.got(*self.LEVELS[level]):
            line = self.t[self.i][2]
            t2, e2 = self.expr(level + 1)
            both = {t, t2}
            if op in ("OR", "XOR", "AND"):
                good, res = both == {"BOOL"}, "BOOL"
            elif op in ("=", "<>", "<", ">", "<=", ">="):
                good, res = len(both) == 1 or both == {"INT", "REAL"}, "BOOL"
            else:
                good, res = both <= {"INT", "REAL"} or op in "+-" and both == {"TIME"}, "REAL" if "REAL" in both else t
            if not good:
                raise StError(f"Line {line}: {op} cannot join {t} and {t2}.")
            t, e = res, ("bin", op, e, e2, res)
        return t, e

    def unary(self):
        k, v, line = self.t[self.i]
        if self.got("NOT"):
            if self.peek("NOT", "-"):
                raise StError(f"Line {line}: use brackets after NOT.")
            t, e = self.unary()
            if t != "BOOL":
                raise StError(f"Line {line}: NOT needs a BOOL.")
            return t, ("not", e)
        if self.got("-"):
            if self.peek("NOT", "-"):
                raise StError(f"Line {line}: use brackets after a minus.")
            t, e = self.unary()
            if t not in ("INT", "REAL"):
                raise StError(f"Line {line}: minus needs a number.")
            return t, ("neg", e)
        if self.got("("):
            r = self.expr()
            self.take(")")
            return r
        self.i += 1
        if k == "word" and v in ("TRUE", "FALSE"):
            return "BOOL", ("lit", v == "TRUE")
        if k == "int":
            if len(v) > 5 or int(v) > 32767:
                raise StError(f"Line {line}: {v[:12]} does not fit in an INT.")
            return "INT", ("lit", int(v))
        if k == "real":
            return "REAL", ("lit", float(v))
        if k == "time":
            return "TIME", ("lit", round(sum(float(a) * UNIT[u.lower()] for a, u in re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", v[2:], re.I))))
        if k == "name":
            v = self.seen.setdefault(v.upper(), v)
            type_ = self.p.types.get(v)
            if type_ is None:
                raise StError(f"Line {line}: {v} is not declared.")
            if type_ in BLOCKS:
                self.take(".")
                o = self.name().upper()
                if o not in BLOCKS[type_].outs:
                    raise StError(f"Line {line}: {type_} has no output {o}.")
                return BLOCKS[type_].outs[o], ("out", v, o)
            return type_, ("var", v)
        self.i -= 1
        self.fail("a value")


def run_expr(e, v, b):
    k = e[0]
    if k == "lit":
        return e[1]
    if k == "var":
        return v[e[1]]
    if k == "out":
        return getattr(b[e[1]], e[2])
    if k == "not":
        return not run_expr(e[1], v, b)
    if k == "neg":
        return -run_expr(e[1], v, b)
    _, op, x, y, res = e
    x, y = run_expr(x, v, b), run_expr(y, v, b)
    if op == "AND":
        return x and y
    if op == "OR":
        return x or y
    if op in ("XOR", "<>"):
        return x != y
    if op == "=":
        return x == y
    if op in ("<", ">", "<=", ">="):
        return {"<": x < y, ">": x > y, "<=": x <= y, ">=": x >= y}[op]
    if op in ("/", "MOD"):
        if y == 0:
            raise StError("Division by zero.")
        if res == "REAL":
            return x / y
        q = abs(x) // abs(y) * (1 if (x < 0) == (y < 0) else -1)
        return q if op == "/" else x - q * y
    r = x + y if op == "+" else x - y if op == "-" else x * y
    return (r + 32768) % 65536 - 32768 if res == "INT" else r             # INT is 16 bits and wraps


class Machine:
    """Runs a program one scan at a time, like a PLC: read inputs, run the code, write outputs."""

    def __init__(self, text):
        self.p = Parser(text).program()
        self.v = {n: x for n, x in self.p.start.items() if self.p.types[n] not in BLOCKS}
        self.b = {n: BLOCKS[t]() for n, t in self.p.types.items() if t in BLOCKS}
        self.now, self.lines = 0, set()

    def scan(self, ms, **inputs):
        for n, x in inputs.items():
            if self.p.kind.get(n) != "input":
                raise StError(f"{n} is not an input.")
            self.v[n] = x
        self.lines = set()
        self.run(self.p.body)
        self.now += ms
        return {n: self.v[n] for n, k in self.p.kind.items() if k == "output"}

    def run(self, body):
        v, b = self.v, self.b
        for s in body:
            self.lines.add(s[1])
            if s[0] == "set":
                x = run_expr(s[3], v, b)
                v[s[2]] = float(x) if self.p.types[s[2]] == "REAL" else x
            elif s[0] == "call":
                b[s[2]].run(self.now, **{a: run_expr(e, v, b) for a, e in s[3].items()})
            elif s[0] == "if":
                self.run(next((arm for c, arm in s[2] if run_expr(c, v, b)), s[3]))
            else:
                x = run_expr(s[2], v, b)
                self.run(next((arm for labels, arm in s[3] if any(lo <= x <= hi for lo, hi in labels)), s[4]))
