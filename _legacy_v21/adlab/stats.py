"""The statistics behind "do we know enough to act?".

Three tools, all deliberately simple enough to explain to a trainee:

1. ``prob_cpa_at_most``  - how likely is it that this ad set's TRUE cost per purchase beats a threshold,
                           given how little data we may have?
2. ``volatility``        - is the day-to-day swing bigger than luck alone would produce?
3. ``response_curve``    - do extra dollars buy fewer purchases (diminishing returns)?
"""
from __future__ import annotations

import math


def gammainc_q(a: float, x: float) -> float:
    """Regularised upper incomplete gamma function Q(a, x) = P(G >= x) for G ~ Gamma(shape=a, scale=1)."""
    if a <= 0:
        raise ValueError("shape must be positive")
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1:
        # series for P, then Q = 1 - P
        ap, term = a, 1.0 / a
        total = term
        for _ in range(1000):
            ap += 1
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-13:
                break
        return max(0.0, min(1.0, 1.0 - total * math.exp(log_prefix)))
    # continued fraction for Q (modified Lentz)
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


def prob_cpa_at_most(purchases: float, spend: float, cpa_threshold: float,
                     prior_cpa: float, prior_strength: float = 1.0) -> float | None:
    """P(true CPA <= cpa_threshold) under a Gamma-Poisson model.

    Model: purchases ~ Poisson(rate x spend), where rate = purchases per dollar.
    Prior: "we have already seen `prior_strength` purchases at `prior_cpa` each" - a weak pull
    toward the account average that fades as real data arrives.
    Posterior: rate ~ Gamma(shape = prior_strength + purchases, rate = prior_strength*prior_cpa + spend).
    CPA <= T  <=>  rate >= 1/T.
    """
    if cpa_threshold is None or cpa_threshold <= 0 or prior_cpa is None or prior_cpa <= 0:
        return None
    shape = prior_strength + max(0.0, purchases or 0.0)
    rate = prior_strength * prior_cpa + max(0.0, spend or 0.0)
    return gammainc_q(shape, rate / cpa_threshold)


def volatility(spend: list[float], purchases: list[float]) -> float | None:
    """How bumpy are daily purchases compared with pure luck? (1.0 = exactly as bumpy as luck.)

    If cost per purchase were perfectly steady, each day's purchases would be Poisson around
    (that day's spend / overall CPA). We compare the observed scatter with that expectation
    (Pearson chi-square divided by its degrees of freedom). ~1 means "only luck"; above ~2 means
    something real is moving performance around (edits, fatigue, tracking, auction changes).
    """
    pairs = [(s, p) for s, p in zip(spend, purchases) if s and s > 0]
    total_s = sum(s for s, _ in pairs)
    total_p = sum(p for _, p in pairs)
    if len(pairs) < 5 or total_p < 5 or total_s <= 0:
        return None
    chi = 0.0
    for s, p in pairs:
        expected = total_p * s / total_s
        if expected > 0:
            chi += (p - expected) ** 2 / expected
    return chi / (len(pairs) - 1)


def response_curve(spend: list[float], purchases: list[float]) -> dict | None:
    """Fit purchases = a * spend^b on daily points (log-log least squares).

    b < 1 means diminishing returns: the next dollar buys less than the average dollar.
    Returns None unless there are enough days AND enough variation in spend to say anything.
    This is observational data, so treat the result as a direction to test, never as a forecast.
    """
    pts = [(math.log(s), math.log(p)) for s, p in zip(spend, purchases) if s and s > 0 and p and p > 0]
    if len(pts) < 10:
        return None
    xs = [x for x, _ in pts]
    ys = [y for _, y in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0:
        return None
    spend_vals = [math.exp(x) for x in xs]
    mean_s = sum(spend_vals) / len(spend_vals)
    sd_s = math.sqrt(sum((s - mean_s) ** 2 for s in spend_vals) / len(spend_vals))
    if mean_s <= 0 or sd_s / mean_s < 0.15:
        return None  # spend barely moved: nothing to learn about elasticity
    sxy = sum((x - mx) * (y - my) for x, y in pts)
    b = sxy / sxx
    log_a = my - b * mx
    syy = sum((y - my) ** 2 for y in ys)
    r2 = 0.0 if syy <= 0 else max(0.0, 1 - sum((y - (log_a + b * x)) ** 2 for x, y in pts) / syy)
    return {"a": math.exp(log_a), "b": b, "r2": r2, "n": len(pts), "mean_spend": mean_s}


def profit_max_spend(curve: dict, aov: float, margin: float) -> float | None:
    """Daily spend at which the NEXT dollar just breaks even (marginal ROAS = breakeven ROAS).

    profit(s) = aov*margin*a*s^b - s   ->   maximum where aov*margin*a*b*s^(b-1) = 1.
    Only meaningful for 0 < b < 1.
    """
    a, b = curve["a"], curve["b"]
    if not (0 < b < 1) or aov <= 0 or margin <= 0 or a <= 0:
        return None
    return (aov * margin * a * b) ** (1.0 / (1.0 - b))
