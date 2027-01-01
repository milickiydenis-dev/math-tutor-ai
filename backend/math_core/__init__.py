"""Символьное ядро. Не передавать пользовательский ввод в sympify."""

from sympy import Integer


def self_test() -> None:
    if Integer(2) ** 3 != 8:
        raise RuntimeError("SymPy self-test failed")

