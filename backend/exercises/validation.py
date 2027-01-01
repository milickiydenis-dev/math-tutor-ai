"""Bounded grammar for rational numbers and affine expressions in x."""
import re
from math import gcd

from sympy import Rational, Symbol
from .contract import Exercise

X = Symbol("x")


def expression(raw: str):
    if not 0 < len(raw) <= 96:
        raise ValueError
    tokens = re.findall(r"[0-9]+(?:[.,][0-9]+)?|[^\s]", raw.replace("−", "-").replace("·", "*"))
    if not tokens or len(tokens) > 40:
        raise ValueError
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else ""

    def parse(priority=0):
        nonlocal pos
        token = peek()
        pos += 1
        if token == "(":
            value = parse()
            if peek() != ")":
                raise ValueError
            pos += 1
        elif token in ("+", "-"):
            value = parse(3) * (-1 if token == "-" else 1)
        elif token == "x":
            value = X
        elif re.fullmatch(r"[0-9]{1,9}(?:[.,][0-9]{1,6})?", token):
            value = Rational(token.replace(",", "."))
        else:
            raise ValueError
        while peek():
            op = peek()
            order = {"+":1, "-":1, "*":2, "/":2, "x":2}.get(op, 0)
            if order <= priority:
                break
            if op != "x":
                pos += 1
            right = parse(order)
            if op == "/":
                if right.has(X) or right == 0:
                    raise ValueError
                value /= right
            elif op in ("*", "x"):
                if right.has(X) and value.has(X):
                    raise ValueError
                value = (value * right).expand()
            else:
                value += right if op == "+" else -right
        return value

    result = parse()
    if pos != len(tokens):
        raise ValueError
    return result.expand()


def accepts(q: Exercise, raw: str, step: str = "") -> bool:
    if len(raw) > 96 or len(step) > 96:
        return False
    value = raw.strip().replace("−", "-")
    try:
        if step.strip() and (not q.intermediate or expression(step) != expression(q.intermediate)):
            return False
        if q.answer_type == "choice":
            return value in q.solutions
        target = q.solutions[0]
        if q.answer_type == "unit":
            number, unit = target.split()
            units = {"cm²":("cm²","см²","cm2","см2"),"cm":("cm","см"),
                     "cm³":("cm³","см³","cm3","см3"),"km":("km","км")}.get(
                         unit.replace("см","cm").replace("км","km"),())
            match = re.fullmatch(r"([0-9]{1,9})\s*(\S+)", value)
            return bool(match and match[2] in units and int(match[1]) == int(number))
        if q.answer_type == "ratio":
            match = re.fullmatch(r"([0-9]{1,9})\s*:\s*([0-9]{1,9})", value)
            if not match:
                return False
            a, b = map(int, match.groups())
            return b > 0 and gcd(a, b) == 1 and f"{a}:{b}" == target
        if q.answer_type == "decimal" and not re.fullmatch(r"[0-9]{1,9}[.,][0-9]{2}", value):
            return False
        if q.answer_type == "fraction" and not re.fullmatch(r"[+-]?[0-9]{1,9}(?:\s*/\s*[0-9]{1,9})?", value):
            return False
        if q.answer_type == "integer" and not re.fullmatch(r"[+-]?[0-9]{1,9}", value):
            return False
        if q.skill=="equiv":
            parts=value.split("/")
            if len(parts)!=2 or gcd(int(parts[0]),int(parts[1]))!=1:return False
        return expression(value) == expression(target)
    except (ValueError, ArithmeticError):
        return False


def verify(q: Exercise):
    if q.skill == "area":
        a,b = q.render["sides"]
        if min(a,b) <= 0 or int(q.solutions[0].split()[0]) != a*b:
            raise ValueError("Invalid rectangle")
    if q.skill == "optimize":
        costs = dict(zip("ABC",map(sum,q.render["paths"]),strict=True))
        if set(q.solutions) != {k for k,v in costs.items() if v == min(costs.values())}:
            raise ValueError("Invalid route solution")
    if q.skill == "turn":
        a,b = q.render["coordinates"]
        if q.solutions[0] not in (str((b,-a)),str((-b,a))):
            raise ValueError("Invalid rotation")
    if (len(set(q.hints)) != len(q.hints) or len(set(q.options)) != len(q.options)
            or len(set(q.solutions)) != len(q.solutions)
            or (q.skill != "optimize" and len(q.solutions) != 1)
            or not all(accepts(q, s, q.intermediate or "") for s in q.solutions)
            or (q.answer_type == "choice" and
                (not set(q.solutions) < set(q.options) or len(q.options) < 3))):
        raise ValueError("Invalid exercise")
    return q

