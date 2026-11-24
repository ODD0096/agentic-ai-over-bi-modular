"""A safe, typed formula language for planning measures, compiled to a dependency DAG.

Spec L3 ("typed, safe expressions ... forbidden arbitrary eval; compile dependencies to a DAG; reject cycles with
path, unknown dimensions or cross-unit/currency calculation"). Rules it keeps:

- User text is only ever tokenised and parsed by the recursive-descent parser below. Nothing here calls ``eval``,
  ``exec``, ``compile`` or ``ast``; strings, attributes, subscripts, keywords and unknown functions are refused,
  so text like ``__import__('os')`` or ``().__class__`` is a ``FormulaError``, never code.
- Grammar: numbers, measure names, ``+ - * /``, parentheses, comparisons (``< <= > >= == !=``) inside
  ``if(cond, a, b)``, and the functions ``min``, ``max``, ``abs``, ``lag(x, n)``, ``lead(x, n)``,
  ``rolling_sum(x, n)`` (``n`` a whole-number literal).
- Units are checked at compile time. ``+``, ``-``, comparisons, ``min``/``max`` and the two branches of ``if`` need
  the same unit; ``*`` and ``/`` compose units (``units x EUR/unit = EUR``); adding or comparing two currencies is a
  currency-mix error. ``%`` is dimensionless (5 = 5 %: divide by 100 in the formula). A bare number takes the unit
  of the other side in ``+``/``-``/comparisons and is a pure number in ``*``/``/``. A measure's formula must
  produce its declared unit.
- A measure without a formula is an input. Every reference must be a declared measure; cycles are refused with the
  cycle path (references through lag/lead count too: recurrences belong to the statements engine).
- Evaluation is per period. A value that cannot be computed (lag before the first period, lead after the last,
  division by zero) is ``None`` and listed in ``unavailable``: never silently zero.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

MAX_FORMULA_LENGTH = 2_000
MAX_DEPTH = 64
CURRENCY = re.compile(r"^[A-Z]{3}$")
DIMENSIONLESS = frozenset({"", "1", "%", "ratio", "x", "pct", "number"})
_ALIASES = {"units": "unit", "days": "day", "months": "month", "hours": "hour", "ftes": "FTE", "fte": "FTE",
            "years": "year", "pieces": "piece", "barrels": "barrel", "tonnes": "tonne"}
FUNCTIONS = {"if": 3, "min": -2, "max": -2, "abs": 1, "lag": 2, "lead": 2, "rolling_sum": 2}  # -k = at least k
_COMPARISONS = ("<=", ">=", "==", "!=", "<", ">")


class FormulaError(ValueError):
    """A formula or model the compiler refuses; ``code`` is PARSE, UNKNOWN_REF, UNKNOWN_FUNCTION, ARITY, UNIT,
    CURRENCY_MIX, CYCLE or INPUT, ``measure`` the measure concerned and ``path`` the cycle path when there is one."""

    def __init__(self, message: str, *, code: str = "PARSE", measure: str | None = None,
                 path: list[str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.measure = measure
        self.path = path or []


# --------------------------------------------------------------------------- units


Unit = tuple[tuple[str, int], ...]  # sorted (factor, exponent) pairs; () is dimensionless
ANY: None = None  # the unit of a bare number until context gives it one


def parse_unit(text: str) -> Unit:
    """'EUR/unit' -> (('EUR', 1), ('unit', -1)); '%', '1', 'ratio' -> (). Factors split on '*', '·' and '/'."""
    if not isinstance(text, str):
        raise FormulaError(f"unit must be text, got {text!r}", code="UNIT")
    text = text.strip()
    if text in DIMENSIONLESS:
        return ()
    powers: dict[str, int] = {}
    for i, part in enumerate(re.split(r"/", text)):
        for factor in re.split(r"[*·]", part):
            factor = factor.strip()
            if not factor or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", factor):
                raise FormulaError(f"unit {text!r} has an invalid factor {factor!r}", code="UNIT")
            factor = _ALIASES.get(factor, factor)
            if factor in DIMENSIONLESS:
                continue
            powers[factor] = powers.get(factor, 0) + (1 if i == 0 else -1)
    return tuple(sorted((k, v) for k, v in powers.items() if v != 0))


def format_unit(unit: Unit | None) -> str:
    if unit is None:
        return "number"
    if not unit:
        return "1"
    num = [k if v == 1 else f"{k}^{v}" for k, v in unit if v > 0]
    den = [k if v == -1 else f"{k}^{-v}" for k, v in unit if v < 0]
    return ("*".join(num) or "1") + ("/" + "/".join(den) if den else "")


def _combine(a: Unit, b: Unit, sign: int) -> Unit:
    powers = dict(a)
    for k, v in b:
        powers[k] = powers.get(k, 0) + sign * v
    return tuple(sorted((k, v) for k, v in powers.items() if v != 0))


def _currencies(unit: Unit) -> set[str]:
    return {k for k, _ in unit if CURRENCY.match(k)}


# --------------------------------------------------------------------------- tokens and AST

_TOKEN = re.compile(r"\s*(?:(?P<num>\d+\.\d*|\.\d+|\d+)|(?P<name>[A-Za-z][A-Za-z0-9_]*)"
                    r"|(?P<op><=|>=|==|!=|[-+*/(),<>]))")


@dataclass(frozen=True)
class Token:
    kind: str  # num | name | op | end
    text: str
    pos: int


def tokenize(text: str) -> list[Token]:
    """Split a formula into numbers, names and operators; anything else is a parse error at its position."""
    if not isinstance(text, str):
        raise FormulaError("a formula must be text")
    if len(text) > MAX_FORMULA_LENGTH:
        raise FormulaError(f"formula longer than {MAX_FORMULA_LENGTH} characters")
    tokens: list[Token] = []
    pos = 0
    while pos < len(text):
        if text[pos:].strip() == "":
            break
        match = _TOKEN.match(text, pos)
        if not match:
            start = pos + len(text[pos:]) - len(text[pos:].lstrip())
            raise FormulaError(f"unexpected character {text[start]!r} at position {start}")
        kind = match.lastgroup or "op"
        tokens.append(Token(kind, match.group(kind), match.start(kind)))
        pos = match.end()
    tokens.append(Token("end", "", len(text)))
    return tokens


@dataclass(frozen=True)
class Num:
    value: float


@dataclass(frozen=True)
class Ref:
    name: str


@dataclass(frozen=True)
class Neg:
    operand: Any


@dataclass(frozen=True)
class Bin:
    op: str
    left: Any
    right: Any


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[Any, ...]


class _Parser:
    def __init__(self, text: str) -> None:
        self.tokens = tokenize(text)
        self.i = 0
        self.depth = 0

    def peek(self) -> Token:
        return self.tokens[self.i]

    def take(self, text: str | None = None) -> Token:
        tok = self.tokens[self.i]
        if text is not None and tok.text != text:
            found = tok.text or "end of formula"
            raise FormulaError(f"expected {text!r} at position {tok.pos}, found {found!r}")
        self.i += 1
        return tok

    def parse(self) -> Any:
        node = self.comparison()
        tok = self.peek()
        if tok.kind != "end":
            raise FormulaError(f"unexpected {tok.text!r} at position {tok.pos}")
        return node

    def _nest(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError(f"formula nested deeper than {MAX_DEPTH}")

    def comparison(self) -> Any:
        left = self.additive()
        if self.peek().text in _COMPARISONS:
            op = self.take().text
            left = Bin(op, left, self.additive())
            if self.peek().text in _COMPARISONS:
                raise FormulaError(f"chained comparison at position {self.peek().pos}")
        return left

    def additive(self) -> Any:
        node = self.term()
        while self.peek().text in ("+", "-"):
            op = self.take().text
            node = Bin(op, node, self.term())
        return node

    def term(self) -> Any:
        node = self.unary()
        while self.peek().text in ("*", "/"):
            op = self.take().text
            node = Bin(op, node, self.unary())
        return node

    def unary(self) -> Any:
        if self.peek().text in ("-", "+"):
            op = self.take().text
            self._nest()
            operand = self.unary()
            self.depth -= 1
            return Neg(operand) if op == "-" else operand
        return self.primary()

    def primary(self) -> Any:
        tok = self.take()
        if tok.kind == "num":
            return Num(float(tok.text))
        if tok.kind == "name":
            if self.peek().text == "(":
                return self.call(tok)
            if tok.text in FUNCTIONS:
                raise FormulaError(f"function {tok.text!r} at position {tok.pos} needs arguments in parentheses")
            return Ref(tok.text)
        if tok.text == "(":
            self._nest()
            if self.peek().text == ")":
                raise FormulaError(f"empty parentheses at position {tok.pos}")
            node = self.comparison()
            self.take(")")
            self.depth -= 1
            return node
        found = tok.text or "end of formula"
        raise FormulaError(f"unexpected {found!r} at position {tok.pos}")

    def call(self, name_tok: Token) -> Any:
        name = name_tok.text
        if name not in FUNCTIONS:
            raise FormulaError(f"unknown function {name!r} at position {name_tok.pos}", code="UNKNOWN_FUNCTION")
        self.take("(")
        self._nest()
        args = [self.comparison()]
        while self.peek().text == ",":
            self.take(",")
            args.append(self.comparison())
        self.take(")")
        self.depth -= 1
        arity = FUNCTIONS[name]
        if (arity >= 0 and len(args) != arity) or (arity < 0 and len(args) < -arity):
            want = arity if arity >= 0 else f"at least {-arity}"
            raise FormulaError(f"{name}() takes {want} arguments, got {len(args)}", code="ARITY")
        if name in ("lag", "lead", "rolling_sum"):
            n = args[1]
            if not isinstance(n, Num) or n.value != int(n.value) or n.value < (1 if name == "rolling_sum" else 0):
                raise FormulaError(f"{name}(): the second argument must be a whole-number literal", code="ARITY")
        return Call(name, tuple(args))


def parse(text: str) -> Any:
    """Parse one formula into an AST (no evaluation)."""
    return _Parser(text).parse()


def references(node: Any) -> set[str]:
    """Every measure name a formula refers to."""
    if isinstance(node, Ref):
        return {node.name}
    if isinstance(node, Neg):
        return references(node.operand)
    if isinstance(node, Bin):
        return references(node.left) | references(node.right)
    if isinstance(node, Call):
        out: set[str] = set()
        for arg in node.args:
            out |= references(arg)
        return out
    return set()


# --------------------------------------------------------------------------- unit inference

_BOOL = "bool"


def _same(a: Unit | None, b: Unit | None, what: str, measure: str) -> Unit | None:
    if a is None:
        return b
    if b is None or a == b:
        return a
    ca, cb = _currencies(a), _currencies(b)
    if ca and cb and ca != cb:
        raise FormulaError(f"{measure}: {what} mixes currencies {format_unit(a)} and {format_unit(b)}",
                           code="CURRENCY_MIX", measure=measure)
    raise FormulaError(f"{measure}: {what} needs the same unit on both sides, got {format_unit(a)} and "
                       f"{format_unit(b)}", code="UNIT", measure=measure)


def _infer(node: Any, units: Mapping[str, Unit], measure: str) -> Unit | None | str:
    if isinstance(node, Num):
        return ANY
    if isinstance(node, Ref):
        return units[node.name]
    if isinstance(node, Neg):
        inner = _infer(node.operand, units, measure)
        if inner == _BOOL:
            raise FormulaError(f"{measure}: cannot negate a condition", code="UNIT", measure=measure)
        return inner
    if isinstance(node, Bin):
        left, right = _infer(node.left, units, measure), _infer(node.right, units, measure)
        if _BOOL in (left, right):
            raise FormulaError(f"{measure}: a condition can only be used inside if()", code="UNIT", measure=measure)
        if node.op in ("+", "-"):
            return _same(left, right, f"'{node.op}'", measure)
        if node.op in _COMPARISONS:
            _same(left, right, f"comparison '{node.op}'", measure)
            return _BOOL
        if left is None and right is None:
            return ANY
        # '*' and '/' compose (an FX rate AED/EUR times EUR gives AED); the declared unit is checked at the end
        return _combine(left or (), right or (), 1 if node.op == "*" else -1)
    if isinstance(node, Call):
        args = [_infer(a, units, measure) for a in node.args]
        if node.name == "if":
            if args[0] != _BOOL:
                raise FormulaError(f"{measure}: the first argument of if() must be a comparison", code="UNIT",
                                   measure=measure)
            if _BOOL in args[1:]:
                raise FormulaError(f"{measure}: if() branches must be values", code="UNIT", measure=measure)
            return _same(args[1], args[2], "if() branches", measure)
        if _BOOL in args:
            raise FormulaError(f"{measure}: {node.name}() takes values, not conditions", code="UNIT", measure=measure)
        if node.name in ("min", "max"):
            unit = args[0]
            for other in args[1:]:
                unit = _same(unit, other, f"{node.name}()", measure)
            return unit
        return args[0]  # abs, lag, lead, rolling_sum keep the unit of x
    raise FormulaError(f"{measure}: unsupported expression")  # pragma: no cover - parser never builds others


# --------------------------------------------------------------------------- model


@dataclass
class CompiledModel:
    """Measures in topological order with their parsed formulas and units (inputs have no formula)."""

    order: list[str]
    units: dict[str, Unit]
    unit_text: dict[str, str]
    formulas: dict[str, str | None]
    ast: dict[str, Any] = field(repr=False)
    inputs: list[str] = field(default_factory=list)
    depends_on: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"order": list(self.order), "inputs": list(self.inputs), "units": dict(self.unit_text),
                "formulas": dict(self.formulas), "depends_on": {k: list(v) for k, v in self.depends_on.items()}}


def _cycle(graph: Mapping[str, list[str]]) -> list[str] | None:
    """A cycle path (first node repeated at the end) or None."""
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                return stack[stack.index(nxt):] + [nxt]
            if state.get(nxt) is None:
                found = visit(nxt)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for node in sorted(graph):
        if state.get(node) is None:
            found = visit(node)
            if found:
                return found
    return None


def compile_model(measures: Mapping[str, Mapping[str, Any]]) -> CompiledModel:
    """Parse every measure, check references and units, reject cycles (with their path) and return the
    topological order. ``measures``: ``{name: {"formula": text | None, "unit": "EUR"}}``; no formula = input."""
    if not measures:
        raise FormulaError("no measures", code="INPUT")
    units: dict[str, Unit] = {}
    for name, spec in measures.items():
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", str(name)) or name in FUNCTIONS:
            raise FormulaError(f"invalid measure name {name!r}", code="INPUT", measure=str(name))
        if "unit" not in spec:
            raise FormulaError(f"measure {name} has no unit", code="UNIT", measure=name)
        units[name] = parse_unit(spec["unit"])
    asts: dict[str, Any] = {}
    graph: dict[str, list[str]] = {}
    for name, spec in measures.items():
        formula = spec.get("formula")
        if formula is None or (isinstance(formula, str) and not formula.strip()):
            graph[name] = []
            continue
        try:
            asts[name] = parse(formula)
        except FormulaError as exc:
            raise FormulaError(f"{name}: {exc}", code=exc.code, measure=name) from None
        refs = references(asts[name])
        unknown = sorted(refs - set(measures))
        if unknown:
            raise FormulaError(f"{name}: unknown reference(s) {', '.join(unknown)}", code="UNKNOWN_REF",
                               measure=name)
        graph[name] = sorted(refs)
    path = _cycle(graph)
    if path:
        raise FormulaError(f"cycle: {' -> '.join(path)}", code="CYCLE", measure=path[0], path=path)
    for name, node in asts.items():
        got = _infer(node, units, name)
        if got == _BOOL:
            raise FormulaError(f"{name}: a measure cannot be a bare comparison; use if()", code="UNIT", measure=name)
        if got is not None and got != units[name]:
            if _currencies(got) and _currencies(units[name]) and _currencies(got) != _currencies(units[name]):
                raise FormulaError(f"{name}: formula gives {format_unit(got)} but the measure is "
                                   f"{format_unit(units[name])}", code="CURRENCY_MIX", measure=name)
            raise FormulaError(f"{name}: formula gives {format_unit(got)} but the measure is declared "
                               f"{format_unit(units[name])}", code="UNIT", measure=name)
    order: list[str] = []
    done: set[str] = set()

    def place(node: str) -> None:
        if node in done:
            return
        for dep in graph[node]:
            place(dep)
        done.add(node)
        order.append(node)

    for name in sorted(graph):
        place(name)
    return CompiledModel(order=order, units=units, unit_text={k: str(measures[k]["unit"]) for k in measures},
                         formulas={k: measures[k].get("formula") for k in measures}, ast=asts,
                         inputs=[k for k in order if k not in asts], depends_on=graph)


# --------------------------------------------------------------------------- evaluation


@dataclass
class FormulaResult:
    values: dict[str, list[float | None]]
    order: list[str]
    unavailable: list[dict[str, Any]]


def _eval(node: Any, t: int, values: Mapping[str, list[float | None]], n: int) -> float | bool | None:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Ref):
        return values[node.name][t] if 0 <= t < n else None
    if isinstance(node, Neg):
        inner = _eval(node.operand, t, values, n)
        return None if inner is None else -inner
    if isinstance(node, Bin):
        a, b = _eval(node.left, t, values, n), _eval(node.right, t, values, n)
        if a is None or b is None:
            return None
        op = node.op
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return None if b == 0 else a / b
        return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "==": a == b, "!=": a != b}[op]
    if isinstance(node, Call):
        name = node.name
        if name == "if":
            cond = _eval(node.args[0], t, values, n)
            if cond is None:
                return None
            return _eval(node.args[1] if cond else node.args[2], t, values, n)
        if name in ("lag", "lead"):
            shift = int(node.args[1].value)
            target = t - shift if name == "lag" else t + shift
            return _eval(node.args[0], target, values, n) if 0 <= target < n else None
        if name == "rolling_sum":
            window = int(node.args[1].value)
            if t - window + 1 < 0:
                return None
            parts = [_eval(node.args[0], s, values, n) for s in range(t - window + 1, t + 1)]
            return None if any(p is None for p in parts) else float(sum(parts))
        args = [_eval(a, t, values, n) for a in node.args]
        if any(a is None for a in args):
            return None
        if name == "min":
            return min(args)
        if name == "max":
            return max(args)
        return abs(args[0])
    raise FormulaError("unsupported expression")  # pragma: no cover


def evaluate(model: CompiledModel, inputs: Mapping[str, Sequence[float]]) -> FormulaResult:
    """Compute every measure per period from the input series (all inputs required, equal lengths, finite)."""
    missing = [k for k in model.inputs if k not in inputs]
    if missing:
        raise FormulaError(f"missing input series: {', '.join(missing)}", code="INPUT")
    extra = sorted(set(inputs) - set(model.inputs))
    if extra:
        raise FormulaError(f"series given for measures that have a formula or are unknown: {', '.join(extra)}",
                           code="INPUT")
    lengths = {len(inputs[k]) for k in model.inputs}
    if len(lengths) > 1:
        raise FormulaError("input series must have the same number of periods", code="INPUT")
    n = lengths.pop() if lengths else 0
    values: dict[str, list[float | None]] = {}
    for name in model.inputs:
        series = []
        for i, v in enumerate(inputs[name]):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                raise FormulaError(f"input {name}[{i}] must be a finite number, got {v!r}", code="INPUT",
                                   measure=name)
            series.append(float(v))
        values[name] = series
    unavailable: list[dict[str, Any]] = []
    for name in model.order:
        if name in values:
            continue
        series = []
        for t in range(n):
            value = _eval(model.ast[name], t, values, n)
            if value is None:
                unavailable.append({"measure": name, "period_index": t})
            series.append(None if value is None else float(value))
        values[name] = series
    return FormulaResult(values=values, order=list(model.order), unavailable=unavailable)
