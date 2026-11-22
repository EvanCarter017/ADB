"""Bayesian Gamma-Poisson probabilities, volatility, and Spearman rank correlation for Phase C gating."""
from __future__ import annotations

import math


def gammainc_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("shape must be positive")
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1:
        ap, term = a, 1.0 / a
        total = term
        for _ in range(1000):
            ap += 1
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-13:
                break
        return max(0.0, min(1.0, 1.0 - total * math.exp(log_prefix)))
    tiny = 1e-300
    b = x + 1 - a
    c = 1.0 / tiny
    dd = 1.0 / b
    h = dd
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        dd = an * dd + b
        if abs(dd) < tiny:
            dd = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        dd = 1.0 / dd
        step = dd * c
        h *= step
        if abs(step - 1.0) < 1e-13:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def prob_cpa_at_most(
    purchases: float,
    spend: float,
    cpa_threshold: float,
    prior_cpa: float,
    prior_strength: float = 1.0,
) -> float | None:
    if not cpa_threshold or cpa_threshold <= 0 or not prior_cpa or prior_cpa <= 0:
        return None
    shape = prior_strength + max(0.0, float(purchases or 0.0))
    rate = prior_strength * prior_cpa + max(0.0, float(spend or 0.0))
    return gammainc_q(shape, rate / cpa_threshold)


def _average_ranks(values: list[float]) -> list[float]:
    n = len(values)
    indexed = sorted(enumerate(values), key=lambda kv: kv[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j + 2) / 2.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def spearman_rho(xs: list[float], ys: list[float]) -> float | None:
    """Compute Spearman rank correlation rho in [-1.0, 1.0] without scipy."""
    if len(xs) != len(ys) or len(xs) < 4:
        return None
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    mx = sum(rx) / len(rx)
    my = sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den_x = math.sqrt(sum((a - mx) ** 2 for a in rx))
    den_y = math.sqrt(sum((b - my) ** 2 for b in ry))
    if den_x <= 1e-12 or den_y <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, num / (den_x * den_y)))
