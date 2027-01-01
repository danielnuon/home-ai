"""A calculator that evaluates mathematical expressions from hostile input.

Parses expressions as AST, walks the tree, and evaluates numeric
expressions with Decimal precision. Never uses eval, exec, or compile.
"""

import ast
import decimal
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Any

# Module constants used by CalcError
CANT = "That line can't be worked out."
TOO_BIG = "A number in that line is too large."
BAD_DATE = "Write a date as 2026-12-31, in quotes."

WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


class CalcError(ValueError):
    """Error raised when a calculation expression is rejected."""

    pass


def _count_nodes(tree: ast.AST) -> int:
    """Count all nodes in an AST."""
    count = 0
    for _node in ast.walk(tree):
        count += 1
    return count


def _get_segment(source: str, node: ast.AST) -> str | None:
    """Get the source segment for a node."""
    try:
        return ast.get_source_segment(source, node)
    except (AttributeError, TypeError):
        return None


def _validate_number_literal(node: ast.AST, source: str) -> Decimal:
    """Validate a number literal node and return its Decimal value."""
    if not isinstance(node, ast.Constant):
        raise CalcError(CANT)
    val = node.value
    if isinstance(val, bool):
        raise CalcError(CANT)
    if not isinstance(val, (int, float)):
        raise CalcError(CANT)
    if isinstance(val, complex):
        raise CalcError(CANT)
    segment = _get_segment(source, node)
    if segment is None:
        segment = str(val)
    segment = segment.replace("_", "")
    if len(segment) > 30:
        raise CalcError(CANT)
    _refuse_prefix(segment)
    return Decimal(segment)


def _refuse_prefix(segment: str) -> None:
    """Refuse hex, octal, and binary prefixes."""
    lower = segment.lower()
    prefixes = ("0x", "0o", "0b")
    if any(lower.startswith(p) for p in prefixes):
        raise CalcError(CANT)
    signed_prefixes = ("+0x", "+0o", "+0b", "-0x", "-0o", "-0b")
    if any(segment.startswith(p) for p in signed_prefixes):
        raise CalcError(CANT)


def _whole(value: Decimal) -> int:
    """Refuse anything but a whole Decimal; return as int."""
    if not isinstance(value, Decimal):
        raise CalcError(CANT)
    integral = value.to_integral_value()
    if value != integral:
        raise CalcError(CANT)
    return int(integral)


def _parse_date_string(val: str) -> date:
    """Parse a date string in YYYY-MM-DD format."""
    try:
        return date.fromisoformat(val)
    except (ValueError, AttributeError):
        raise CalcError(BAD_DATE) from None


def _eval_unary(op: ast.unaryop, operand: Decimal, ctx: Any) -> Decimal:
    """Evaluate a unary operation."""
    if not isinstance(operand, Decimal):
        raise CalcError(CANT)
    if isinstance(op, ast.UAdd):
        return +operand
    if isinstance(op, ast.USub):
        return -operand
    raise CalcError(CANT)


def _floor_and_rest(a: Decimal, b: Decimal) -> tuple[Decimal, Decimal]:
    """Floor and rest as Python gives them, exact; refused when 28 digits can't hold them."""
    with localcontext() as exact:
        exact.traps[decimal.Inexact] = True
        try:
            quotient, rest = a // b, a % b
            if rest and (rest < 0) != (b < 0):
                quotient, rest = quotient - 1, rest + b
        except (decimal.Inexact, decimal.InvalidOperation):
            raise CalcError(TOO_BIG) from None
    return quotient, rest


def _python_floor_div(a: Decimal, b: Decimal) -> Decimal:
    """Python-style floor division (towards negative infinity)."""
    return _floor_and_rest(a, b)[0]


def _python_mod(a: Decimal, b: Decimal) -> Decimal:
    """Python-style modulo (same sign as divisor)."""
    return _floor_and_rest(a, b)[1]


def _eval_binop(left: Decimal, op: ast.operator, right: Decimal, ctx: Any) -> Decimal:
    """Evaluate a binary operation; text and dates have none."""
    if not isinstance(left, Decimal) or not isinstance(right, Decimal):
        raise CalcError(CANT)
    if isinstance(op, (ast.Add, ast.Sub, ast.Mult)):
        return _eval_simple_binop(left, op, right)
    if isinstance(op, (ast.Div, ast.FloorDiv, ast.Mod)):
        return _eval_div_binop(left, op, right)
    if isinstance(op, ast.Pow):
        return _eval_pow(left, right)
    raise CalcError(CANT)


def _eval_simple_binop(left: Decimal, op: ast.operator, right: Decimal) -> Decimal:
    """Evaluate simple binary operations."""
    if isinstance(op, ast.Add):
        return left + right
    if isinstance(op, ast.Sub):
        return left - right
    return left * right


def _eval_div_binop(left: Decimal, op: ast.operator, right: Decimal) -> Decimal:
    """Evaluate division-like binary operations."""
    if right == 0:
        raise CalcError(CANT)
    if isinstance(op, ast.Div):
        return left / right
    if isinstance(op, ast.FloorDiv):
        return _python_floor_div(left, right)
    return _python_mod(left, right)


def _eval_pow(left: Decimal, right: Decimal) -> Decimal:
    """Evaluate power with exponent constraints."""
    if not isinstance(right, Decimal):
        raise CalcError(CANT)
    integral = right.to_integral_value()
    if right != integral:
        raise CalcError(CANT)
    exponent = int(integral)
    if exponent < -64 or exponent > 64:
        raise CalcError(CANT)
    return left**exponent


def _check_result(val: Decimal) -> Decimal:
    """Check that the result is valid (finite, not too large)."""
    if isinstance(val, Decimal):
        if not val.is_finite():
            raise CalcError(TOO_BIG)
        if not val:
            return Decimal(0)
        try:
            adjusted = val.adjusted()
            if adjusted > 27 or adjusted < -30:  # 28 digits is what the sums keep exactly
                raise CalcError(TOO_BIG)
        except (decimal.Overflow, decimal.InvalidOperation):
            raise CalcError(TOO_BIG) from None
    return val


def _format_result(val: Decimal | date) -> str:
    """Format the result: number without trailing zeros or date as YYYY-MM-DD."""
    if isinstance(val, date) and not isinstance(val, bool):
        return val.isoformat()
    if isinstance(val, Decimal):
        # Normalize to remove trailing zeros
        normalized = val.normalize()
        # Handle -0: check sign bit
        if normalized == 0 and normalized.as_tuple().sign:
            return "0"
        # Convert to plain string
        return _to_plain_string(normalized)
    return str(val)


def _to_plain_string(val: Decimal) -> str:
    """Convert a Decimal to plain notation without scientific notation."""
    t = val.as_tuple()
    sign = int(t.sign)
    digits = tuple(int(d) for d in t.digits)
    exp = int(t.exponent)
    if exp >= 0:
        num_str = "".join(str(d) for d in digits) + "0" * exp
        if sign:
            num_str = "-" + num_str
        return num_str
    else:
        digit_list: list[int] = list(digits)
        while len(digit_list) < -exp:
            digit_list.insert(0, 0)
        int_part = "".join(str(d) for d in digit_list[:exp]) or "0"
        frac_part = "".join(str(d) for d in digit_list[exp:])
        frac_part = frac_part.rstrip("0")
        result = int_part if not frac_part else f"{int_part}.{frac_part}"
        if sign:
            result = "-" + result
        return result


def _check_and_return(val: Any, ctx: Any) -> Any:
    """Check Decimal result and return, or pass through."""
    if isinstance(val, Decimal):
        with localcontext() as ctx2:
            ctx2.prec = 28
            return _check_result(val)
    return val


def _eval_node(node: ast.AST, source: str, ctx: Any) -> Any:
    """Evaluate an AST node."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, source, ctx)
    if isinstance(node, ast.Constant):
        return _check_and_return(_eval_constant(node, source, ctx), ctx)
    if isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand, source, ctx)
        result = _eval_unary(node.op, operand, ctx)
        return _check_and_return(result, ctx)
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, source, ctx)
        right = _eval_node(node.right, source, ctx)
        result = _eval_binop(left, node.op, right, ctx)
        return _check_and_return(result, ctx)
    if isinstance(node, ast.Call):
        return _eval_call(node, source, ctx)
    raise CalcError(CANT)


def _eval_constant(node: ast.AST, source: str, ctx: Any) -> Decimal | str:
    """Evaluate a constant node."""
    if isinstance(node, ast.Constant):
        val = node.value
    else:
        raise CalcError(CANT)
    if isinstance(val, str):
        return val
    if isinstance(val, bool):
        raise CalcError(CANT)
    if isinstance(val, (int, float)):
        return _validate_number_literal(node, source)
    raise CalcError(CANT)


def _eval_call(node: ast.Call, source: str, ctx: Any) -> Decimal | date:
    """Evaluate a function call."""
    func = node.func
    if not isinstance(func, ast.Name):
        raise CalcError(CANT)
    name = func.id
    args_list: list[Any] = []
    if node.args:
        args_list = [_eval_node(a, source, ctx) for a in node.args]
    if node.keywords:
        raise CalcError(CANT)
    result: Decimal | date = _dispatch_call(name, args_list)
    if isinstance(result, (Decimal, date)) and not isinstance(result, bool):
        with localcontext() as ctx2:
            ctx2.prec = 28
            if isinstance(result, Decimal):
                result = _check_result(result)
    return result


def _dispatch_call(name: str, args: list[Any]) -> Any:
    """Dispatch a function call by name."""
    dispatch = {
        "round": _call_round,
        "abs": _call_abs,
        "min": _call_min,
        "max": _call_max,
        "sqrt": _call_sqrt,
        "days": _call_days,
        "add_days": _call_add_days,
        "weekday": _call_weekday,
    }
    func = dispatch.get(name)
    if func is None:
        raise CalcError(CANT)
    return func(args)


def _call_round(args: list[Any]) -> Decimal:
    """Call round function."""
    if len(args) < 1 or len(args) > 2:
        raise CalcError(CANT)
    x = args[0]
    if not isinstance(x, Decimal):
        raise CalcError(CANT)
    n = 0
    if len(args) == 2:
        n = _whole(args[1])
    if not 0 <= n <= 10:
        raise CalcError(CANT)
    return x.quantize(Decimal(10) ** -n, rounding=ROUND_HALF_UP)


def _call_abs(args: list[Any]) -> Decimal:
    """Call abs function."""
    if len(args) != 1:
        raise CalcError(CANT)
    x = args[0]
    if not isinstance(x, Decimal):
        raise CalcError(CANT)
    return abs(x)


def _call_min(args: list[Any]) -> Decimal:
    """Call min function."""
    if len(args) < 2:
        raise CalcError(CANT)
    for a in args:
        if not isinstance(a, Decimal):
            raise CalcError(CANT)
    return Decimal(str(min(args)))


def _call_max(args: list[Any]) -> Decimal:
    """Call max function."""
    if len(args) < 2:
        raise CalcError(CANT)
    for a in args:
        if not isinstance(a, Decimal):
            raise CalcError(CANT)
    return Decimal(str(max(args)))


def _call_sqrt(args: list[Any]) -> Decimal:
    """Call sqrt function."""
    if len(args) != 1:
        raise CalcError(CANT)
    x = args[0]
    if not isinstance(x, Decimal):
        raise CalcError(CANT)
    if x < 0:
        raise CalcError(CANT)
    return x.sqrt()


def _call_days(args: list[Any]) -> Decimal:
    """Call days function."""
    if len(args) != 2:
        raise CalcError(CANT)
    d1, d2 = args[0], args[1]
    if isinstance(d1, str):
        d1 = _parse_date_string(d1)
    if isinstance(d2, str):
        d2 = _parse_date_string(d2)
    if not isinstance(d1, date) or not isinstance(d2, date):
        raise CalcError(CANT)
    return Decimal((d2 - d1).days)


def _call_add_days(args: list[Any]) -> date:
    """Call add_days function."""
    if len(args) != 2:
        raise CalcError(CANT)
    d, n = args[0], args[1]
    if isinstance(d, str):
        d = _parse_date_string(d)
    if not isinstance(d, date):
        raise CalcError(CANT)
    n = _whole(n)
    return d + timedelta(days=n)


def _call_weekday(args: list[Any]) -> str:
    """Call weekday function."""
    if len(args) != 1:
        raise CalcError(CANT)
    d = args[0]
    if isinstance(d, str):
        d = _parse_date_string(d)
    if not isinstance(d, date):
        raise CalcError(CANT)
    return WEEKDAYS[d.weekday()]


def work_out(line: str) -> str:
    """Evaluate a mathematical expression and return the result as a string.

    Parses the line as an AST, walks the tree, and evaluates numeric
    expressions with Decimal precision.
    """
    stripped = line.strip()

    # Refuse NUL before parsing
    nul_char = chr(0)
    if nul_char in stripped:
        raise CalcError(CANT)

    # Refuse line over 200 characters
    if len(stripped) > 200:
        raise CalcError(CANT)

    # Parse
    try:
        tree = ast.parse(stripped, mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise CalcError(CANT) from None  # a chained error would show the line in a log

    # Check node count
    node_count = _count_nodes(tree)
    if node_count > 60:
        raise CalcError(CANT)

    # Refuse a line that is only a constant string
    if isinstance(tree.body, ast.Constant) and isinstance(tree.body.value, str):
        raise CalcError(CANT)

    # Evaluate with decimal precision 28
    with localcontext() as ctx:
        ctx.prec = 28
        try:
            result = _eval_node(tree.body, stripped, ctx)
        except CalcError:
            raise
        except (ValueError, TypeError, RecursionError, MemoryError, OverflowError):
            raise CalcError(CANT) from None
        except decimal.DecimalException:
            raise CalcError(CANT) from None

    return _format_result(result)
