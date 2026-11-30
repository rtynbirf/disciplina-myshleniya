from __future__ import annotations
import math
from statistics import mean, median, variance, stdev


def describe_numeric(values):
    """Descriptive sample statistics only; does not infer a population parameter."""
    xs = [float(x) for x in values]
    if not xs:
        raise ValueError("at least one observation is required")
    if not all(math.isfinite(x) for x in xs):
        raise ValueError("observations must be finite")
    n = len(xs)
    return {
        "n": n,
        "mean": mean(xs),
        "median": median(xs),
        "sample_variance": variance(xs) if n > 1 else None,
        "sample_sd": stdev(xs) if n > 1 else None,
        "min": min(xs),
        "max": max(xs),
        "inference": "NOT_PERFORMED",
        "warning": "Описательные характеристики выборки не являются автоматически оценкой генеральной совокупности; нужен дизайн отбора и целевой параметр.",
    }


def describe_binary(values):
    xs = list(values)
    if not xs or any(x not in (0, 1, False, True) for x in xs):
        raise ValueError("binary data must be a non-empty sequence of 0/1")
    n = len(xs); k = sum(int(x) for x in xs); p = k / n
    # Wilson score interval for a binomial proportion; z=1.95996 is the conventional 95% normal quantile.
    z = 1.959963984540054
    den = 1 + z*z/n
    center = (p + z*z/(2*n)) / den
    half = z * math.sqrt((p*(1-p)/n) + z*z/(4*n*n)) / den
    return {"n": n, "successes": k, "sample_proportion": p,
            "wilson_95": [max(0.0, center-half), min(1.0, center+half)],
            "inference": "CONDITIONAL_BINOMIAL_INTERVAL",
            "warning": "Интервал предполагает биномиальную схему наблюдений; кластерный, стратифицированный, зависимый или смещённый отбор требует другой процедуры."}
