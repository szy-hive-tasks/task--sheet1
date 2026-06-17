import re

_TOKEN_RE = re.compile(
    r"\s*(?:"
    r"(?P<number>\d+\.\d+|\.\d+|\d+\.|\d+)"
    r"|(?P<cell>[A-Za-z]+\d+)"
    r"|(?P<name>[A-Za-z]+)"
    r"|(?P<op>[+\-*/(),:])"
    r")"
)

_FUNCS = {
    "SUM": sum,
    "AVG": lambda xs: sum(xs) / len(xs) if xs else 0.0,
    "MIN": min,
    "MAX": max,
}


def _tokenize(text):
    tokens = []
    pos = 0
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        m = _TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            raise ValueError(f"bad token at {pos}: {text[pos:]!r}")
        pos = m.end()
        if m.lastgroup == "number":
            tokens.append(("number", float(m.group("number"))))
        elif m.lastgroup == "cell":
            tokens.append(("cell", m.group("cell").upper()))
        elif m.lastgroup == "name":
            tokens.append(("func", m.group("name").upper()))
        else:
            tokens.append(("op", m.group("op")))
    tokens.append(("end", None))
    return tokens


class _Parser:
    def __init__(self, tokens, resolve):
        self.tokens = tokens
        self.i = 0
        self.resolve = resolve

    def _peek(self):
        return self.tokens[self.i]

    def _next(self):
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def _expect(self, kind, value=None):
        tok = self._next()
        if tok[0] != kind or (value is not None and tok[1] != value):
            raise ValueError(f"expected {value or kind}, got {tok}")
        return tok

    def parse(self):
        value = self._expr()
        if self._peek()[0] != "end":
            raise ValueError(f"unexpected trailing token {self._peek()}")
        return value

    def _expr(self):
        value = self._term()
        while self._peek() == ("op", "+") or self._peek() == ("op", "-"):
            op = self._next()[1]
            rhs = self._term()
            value = value + rhs if op == "+" else value - rhs
        return value

    def _term(self):
        value = self._factor()
        while self._peek() == ("op", "*") or self._peek() == ("op", "/"):
            op = self._next()[1]
            rhs = self._factor()
            if op == "*":
                value = value * rhs
            else:
                if rhs == 0:
                    raise ZeroDivisionError("division by zero")
                value = value / rhs
        return value

    def _factor(self):
        if self._peek() == ("op", "-"):
            self._next()
            return -self._factor()
        if self._peek() == ("op", "+"):
            self._next()
            return self._factor()
        return self._primary()

    def _primary(self):
        tok = self._peek()
        if tok[0] == "number":
            return self._next()[1]
        if tok[0] == "cell":
            return self.resolve(self._next()[1])
        if tok == ("op", "("):
            self._next()
            value = self._expr()
            self._expect("op", ")")
            return value
        if tok[0] == "func":
            return self._function()
        raise ValueError(f"unexpected token {tok}")

    def _function(self):
        name = self._next()[1]
        if name not in _FUNCS:
            raise ValueError(f"unknown function {name}")
        self._expect("op", "(")
        start = self._expect("cell")[1]
        self._expect("op", ":")
        end = self._expect("cell")[1]
        self._expect("op", ")")
        values = [self.resolve(c) for c in _expand_range(start, end)]
        return float(_FUNCS[name](values))


_CELL_RE = re.compile(r"([A-Z]+)(\d+)")


def _split_cell(cell):
    m = _CELL_RE.fullmatch(cell)
    if not m:
        raise ValueError(f"bad cell {cell}")
    col = 0
    for ch in m.group(1):
        col = col * 26 + (ord(ch) - ord("A") + 1)
    return col, int(m.group(2))


def _col_name(col):
    name = ""
    while col > 0:
        col, rem = divmod(col - 1, 26)
        name = chr(ord("A") + rem) + name
    return name


def _expand_range(start, end):
    c1, r1 = _split_cell(start)
    c2, r2 = _split_cell(end)
    cells = []
    for col in range(min(c1, c2), max(c1, c2) + 1):
        for row in range(min(r1, r2), max(r1, r2) + 1):
            cells.append(f"{_col_name(col)}{row}")
    return cells


class Sheet:
    def __init__(self):
        self._cells = {}

    def set(self, cell, value):
        self._cells[cell.upper()] = value

    def get(self, cell):
        return self._eval(cell.upper(), set())

    def _eval(self, cell, stack):
        if cell in stack:
            raise ValueError(f"circular reference at {cell}")
        value = self._cells.get(cell)
        if value is None:
            return 0.0
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("="):
                inner = stack | {cell}
                resolve = lambda c: self._eval(c, inner)
                return _Parser(_tokenize(text[1:]), resolve).parse()
            return float(text)
        return float(value)
