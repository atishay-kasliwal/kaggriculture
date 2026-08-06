"""Pure-Python re-implementation of README's Price Function table, so
tools/market_probe.py can compare the live engine against the documented
formula. Also doubles as an early draft of what becomes sim/mechanics.py
in Phase 3.

price(inv) = base + sign * amp * f(|inv - I0|)
  sign = +1 if inv < I0 (scarcity -> price up), -1 if inv > I0 (glut -> down)
  amp  = target * base / f(T)
  f in {linear, sq, sqrt, log}  (log uses ln(1+x), so f(0) = 0)
Floored at $1, rounded to the nearest dollar.
"""
import math

MARKET_PARAMS = {
    "WHEAT":      {"base": 25,  "I0": 10000, "T": 400, "below_func": "sqrt",   "below_target": 0.80, "above_func": "log",  "above_target": 0.20},
    "CARROT":     {"base": 35,  "I0": 10000, "T": 450, "below_func": "log",    "below_target": 0.20, "above_func": "sqrt", "above_target": 0.70},
    "TOMATO":     {"base": 60,  "I0": 10000, "T": 200, "below_func": "linear", "below_target": 0.40, "above_func": "sqrt", "above_target": 0.60},
    "STRAWBERRY": {"base": 120, "I0": 10000, "T": 100, "below_func": "sqrt",   "below_target": 0.70, "above_func": "linear", "above_target": 1.60},
    "MELON":      {"base": 250, "I0": 10000, "T": 300, "below_func": "log",    "below_target": 0.20, "above_func": "sq",   "above_target": 3.60},
    "EGG":        {"base": 50,  "I0": 10000, "T": 332, "below_func": "linear", "below_target": 0.40, "above_func": "log",  "above_target": 0.20},
    "MILK":       {"base": 160, "I0": 10000, "T": 122, "below_func": "sqrt",   "below_target": 0.60, "above_func": "linear", "above_target": 1.60},
    "WOOL":       {"base": 200, "I0": 10000, "T": 105, "below_func": "log",    "below_target": 0.20, "above_func": "sq",   "above_target": 3.20},
    "FERTILIZER": {"base": 100, "I0": 10000, "T": 200, "below_func": "linear", "below_target": 0.40, "above_func": "linear", "above_target": 0.40},
}


def _f(name, x):
    if name == "linear":
        return x
    if name == "sq":
        return x * x
    if name == "sqrt":
        return math.sqrt(x)
    if name == "log":
        return math.log(1 + x)
    raise ValueError(f"unknown shape function {name}")


def predict_price(resource, inv):
    p = MARKET_PARAMS[resource]
    base, I0, T = p["base"], p["I0"], p["T"]
    if inv < I0:
        func, target, sign = p["below_func"], p["below_target"], 1
    else:
        func, target, sign = p["above_func"], p["above_target"], -1
    amp = target * base / _f(func, T)
    price = base + sign * amp * _f(func, abs(inv - I0))
    return max(1, round(price))
