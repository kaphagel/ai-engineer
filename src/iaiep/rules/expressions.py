"""Restricted expressions for engineering rules (ADR-0007; v4 §9.4).

A rule's formula is parsed into a Python syntax tree and evaluated by walking that tree. Only arithmetic,
comparisons, logic, conditionals, lists, list comprehensions (one ``for``, an optional ``if``), indexing and a fixed
set of functions are allowed; there is no
``eval``, no attribute access on values and no user-defined functions. Names refer to parameters (letters,
digits, underscores and dots, for example ``plate_thickness_mm`` or ``door.opening_width_mm``).

Values are plain numbers in the unit the parameter declares; the expression does no unit algebra. Angles in
the trigonometric functions are in radians, as in Python (use ``radians`` and ``degrees``).
"""

import ast
import fnmatch
import itertools
import math
import operator
from collections import ChainMap
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

Value = float | int | bool | str | list[Any]

MAX_LENGTH = 2000
MAX_EXPONENT = 64
MAX_ITEMS = 10000  # longest list ``range`` may make


class ExpressionError(ValueError):
    """An expression is not allowed, refers to an unknown name, or cannot be evaluated."""


def _cumsum(values: Sequence[float]) -> list[float]:
    return list(itertools.accumulate(values))


def _ceil(x: float) -> int:
    return math.ceil(x)


def _floor(x: float) -> int:
    return math.floor(x)


def _linspace(start: float, stop: float, count: int) -> list[float]:
    if count < 2:
        raise ValueError("linspace needs at least 2 points")
    return [start + (stop - start) * k / (count - 1) for k in range(count)]


def _sign(x: float) -> float:
    return math.copysign(1.0, x)


def _grid(a: Sequence[Any], b: Sequence[Any]) -> list[list[Any]]:
    """Every pair [x, y] of x in ``a`` and y in ``b``, row by row (for ``each`` over a grid of positions)."""
    return [[x, y] for y in b for x in a]


def _matches(pattern: Any, key: Any) -> bool:
    if pattern == "*":
        return True
    if isinstance(pattern, list):
        if len(pattern) != 2 or isinstance(key, bool) or not isinstance(key, int | float):
            return False
        return bool(pattern[0] <= key <= pattern[1])
    if isinstance(pattern, str) and isinstance(key, str):
        return fnmatch.fnmatchcase(key, pattern)
    return bool(pattern == key)


def _range(*args: int) -> list[int]:
    result = range(*(int(a) for a in args))
    if len(result) > MAX_ITEMS:
        raise ValueError(f"range of more than {MAX_ITEMS} items")
    return list(result)


def _zip(*lists: Sequence[Any]) -> list[list[Any]]:
    if len({len(x) for x in lists}) > 1:
        raise ValueError("zip of lists of different lengths")
    return [list(items) for items in zip(*lists, strict=True)]


def _str(value: Any) -> str:
    """A number as text for names ("Frame-" + str(2)): whole numbers without decimals."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"str of {type(value).__name__}")
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _interp(x: float, xs: Sequence[float], ys: Sequence[float]) -> float:
    """Linear interpolation of ``ys`` over increasing ``xs`` at ``x`` (inside the range only)."""
    if len(xs) != len(ys) or len(xs) < 2 or any(b <= a for a, b in itertools.pairwise(xs)):
        raise ValueError("interp needs increasing xs and one y per x")
    if not xs[0] <= x <= xs[-1]:
        raise ValueError(f"interp: {x} is outside {xs[0]}..{xs[-1]}")
    for (x0, y0), (x1, y1) in itertools.pairwise(zip(xs, ys, strict=True)):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


def _lookup(table: Sequence[Sequence[Any]], *keys: Any) -> Any:
    """The result of the first row of ``table`` whose keys match ``keys``. A row is its keys followed by its result;
    a key in a row matches as ``"*"`` (anything), ``[low, high]`` (a number in that closed range), a text pattern
    with ``*`` and ``?`` wildcards, or an equal value. Rows are tried in order, so a fallback row goes last."""
    for row in table:
        if len(row) != len(keys) + 1:
            raise ValueError(f"lookup with {len(keys)} keys, but a table row has {len(row) - 1}")
        if all(_matches(p, k) for p, k in zip(row[:-1], keys, strict=True)):
            return row[-1]
    raise ValueError(f"no table row matches {list(keys)!r}")


FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,
    "sum": sum,
    "len": len,
    "cumsum": _cumsum,
    "sqrt": math.sqrt,
    "hypot": math.hypot,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "degrees": math.degrees,
    "radians": math.radians,
    "ceil": _ceil,
    "floor": _floor,
    "linspace": _linspace,
    "sign": _sign,
    "grid": _grid,
    "lookup": _lookup,
    "range": _range,
    "zip": _zip,
    "any": any,
    "all": all,
    "sorted": sorted,
    "interp": _interp,
    "str": _str,
}
CONSTANTS: dict[str, float] = {"pi": math.pi}
# Functions an expression may name that its caller provides (``evaluate(..., functions)``): an EKM record gives
# ``section(name, field)``, a catalogue section's dimension (``EkmRecord.functions``).
HOST_FUNCTIONS = frozenset({"section"})

_BINARY: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_COMPARE: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


@dataclass(frozen=True)
class Expression:
    text: str
    tree: ast.Expression
    names: frozenset[str]  # parameter names the expression reads


def parse(text: str, functions: frozenset[str] = frozenset()) -> Expression:
    if len(text) > MAX_LENGTH:
        raise ExpressionError(f"expression longer than {MAX_LENGTH} characters")
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"{text!r}: {exc.msg}") from exc
    names: set[str] = set()
    _check(tree.body, names, text, functions)
    return Expression(text, tree, frozenset(names))


def evaluate(
    expression: Expression | str,
    values: Mapping[str, Value],
    functions: Mapping[str, Callable[..., Any]] | None = None,
) -> Value:
    """``functions``: extra functions a capability provides in its local context (for example ``wall(z)``)."""
    extra = dict(functions or {})
    expr = parse(expression, frozenset(extra)) if isinstance(expression, str) else expression
    try:
        result: Value = _eval(expr.tree.body, values, extra)
    except ExpressionError:
        raise
    except (ArithmeticError, TypeError, ValueError, IndexError) as exc:
        raise ExpressionError(f"{expr.text!r}: {exc}") from exc
    return result


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return None if base is None else f"{base}.{node.attr}"
    return None


def _check(node: ast.expr, names: set[str], text: str, functions: frozenset[str] = frozenset()) -> None:
    def bad(what: str) -> ExpressionError:
        return ExpressionError(f"{text!r}: {what} is not allowed in a rule expression")

    match node:
        case ast.Constant(value=value):
            if not isinstance(value, bool | int | float | str):
                raise bad(f"constant {value!r}")
        case ast.Name() | ast.Attribute():
            dotted = _dotted(node)
            if dotted is None:
                raise bad("attribute access")
            if dotted not in CONSTANTS:
                names.add(dotted)
        case ast.BinOp(left=left, op=op, right=right):
            if type(op) not in _BINARY:
                raise bad(f"operator {type(op).__name__}")
            _check(left, names, text, functions)
            _check(right, names, text, functions)
        case ast.UnaryOp(op=op, operand=operand):
            if not isinstance(op, ast.USub | ast.UAdd | ast.Not):
                raise bad(f"operator {type(op).__name__}")
            _check(operand, names, text, functions)
        case ast.BoolOp(values=operands):
            for v in operands:
                _check(v, names, text, functions)
        case ast.Compare(left=left, ops=ops, comparators=comparators):
            if any(type(o) not in _COMPARE for o in ops):
                raise bad("this comparison")
            for v in [left, *comparators]:
                _check(v, names, text, functions)
        case ast.IfExp(test=test, body=body, orelse=orelse):
            for v in (test, body, orelse):
                _check(v, names, text, functions)
        case ast.Call(func=ast.Name(id=func), args=args, keywords=[]):
            if func not in FUNCTIONS and func not in functions and func not in HOST_FUNCTIONS:
                raise bad(f"function {func!r}")
            for v in args:
                if isinstance(v, ast.Starred):
                    raise bad("argument unpacking")
                _check(v, names, text, functions)
        case ast.List(elts=elts) | ast.Tuple(elts=elts):
            for v in elts:
                if isinstance(v, ast.Starred):
                    raise bad("unpacking")
                _check(v, names, text, functions)
        case ast.Subscript(value=value, slice=index):
            _check(value, names, text, functions)
            if isinstance(index, ast.Slice):
                for part in (index.lower, index.upper, index.step):
                    if part is not None:
                        _check(part, names, text, functions)
            else:
                _check(index, names, text, functions)
        case ast.ListComp(elt=elt, generators=[ast.comprehension(target=target, iter=source, ifs=ifs, is_async=0)]):
            # One ``for`` with an optional ``if``; the loop names are local, not parameters the rule reads.
            local = _targets(target)
            if local is None:
                raise bad("this loop target")
            _check(source, names, text, functions)
            inner: set[str] = set()
            for v in [elt, *ifs]:
                _check(v, inner, text, functions)
            names.update(inner - local)
        case _:
            raise bad(type(node).__name__)


def _targets(target: ast.expr) -> set[str] | None:
    """The names a comprehension binds: a name or a flat tuple of names."""
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, ast.Tuple) and all(isinstance(t, ast.Name) for t in target.elts):
        return {t.id for t in target.elts if isinstance(t, ast.Name)}
    return None


def _bind(target: ast.expr, item: Any) -> dict[str, Any]:
    if isinstance(target, ast.Name):
        return {target.id: item}
    names = [t.id for t in target.elts if isinstance(t, ast.Name)]  # type: ignore[attr-defined]
    if not isinstance(item, list | tuple) or len(item) != len(names):
        raise ExpressionError(f"cannot unpack {item!r} into {', '.join(names)}")
    return dict(zip(names, item, strict=True))


def _eval(node: ast.expr, values: Mapping[str, Value], extra: Mapping[str, Callable[..., Any]]) -> Any:
    match node:
        case ast.Constant(value=value):
            return value
        case ast.Name() | ast.Attribute():
            name = _dotted(node)
            assert name is not None
            if name in CONSTANTS:
                return CONSTANTS[name]
            if name not in values:
                raise ExpressionError(f"unknown parameter {name!r}")
            return values[name]
        case ast.BinOp(left=left, op=op, right=right):
            a, b = _eval(left, values, extra), _eval(right, values, extra)
            if isinstance(op, ast.Pow) and isinstance(b, int | float) and abs(b) > MAX_EXPONENT:
                raise ExpressionError(f"exponent {b} larger than {MAX_EXPONENT}")
            return _BINARY[type(op)](a, b)
        case ast.UnaryOp(op=op, operand=operand):
            v = _eval(operand, values, extra)
            if isinstance(op, ast.Not):
                return not v
            return -v if isinstance(op, ast.USub) else +v
        case ast.BoolOp(op=op, values=operands):
            if isinstance(op, ast.And):
                return all(_eval(v, values, extra) for v in operands)
            return any(_eval(v, values, extra) for v in operands)
        case ast.Compare(left=left, ops=ops, comparators=comparators):
            a = _eval(left, values, extra)
            for o, c in zip(ops, comparators, strict=True):
                b = _eval(c, values, extra)
                if not _COMPARE[type(o)](a, b):
                    return False
                a = b
            return True
        case ast.IfExp(test=test, body=body, orelse=orelse):
            return _eval(body, values, extra) if _eval(test, values, extra) else _eval(orelse, values, extra)
        case ast.Call(func=ast.Name(id=func), args=args):
            fn = FUNCTIONS.get(func) or extra.get(func)
            if fn is None:
                raise ExpressionError(f"{func}() is not available here")
            return fn(*[_eval(a, values, extra) for a in args])
        case ast.List(elts=elts) | ast.Tuple(elts=elts):
            return [_eval(v, values, extra) for v in elts]
        case ast.Subscript(value=value, slice=index):
            seq = _eval(value, values, extra)
            if isinstance(index, ast.Slice):
                lower, upper, step = (
                    None if p is None else _eval(p, values, extra) for p in (index.lower, index.upper, index.step)
                )
                return seq[lower:upper:step]
            return seq[_eval(index, values, extra)]
        case ast.ListComp(elt=elt, generators=[ast.comprehension(target=target, iter=source, ifs=ifs)]):
            result = []
            outer = dict(values)
            for item in _eval(source, values, extra):
                scope = ChainMap(_bind(target, item), outer)
                if all(_eval(c, scope, extra) for c in ifs):
                    result.append(_eval(elt, scope, extra))
            return result
    raise ExpressionError(f"cannot evaluate {type(node).__name__}")
