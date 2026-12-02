"""Statistical helpers for TransitIQ Phase 4.

Every function returns an *effect size* alongside the p-value. With ~190,000
incidents almost any difference is "statistically significant", so the effect
size is what tells us whether a difference is large enough to matter.

Effect sizes used
-----------------
- epsilon-squared (ε²) for Kruskal–Wallis: share of rank variance explained by
  the grouping (0 = none, 1 = all). Rough guide: ~0.01 small, ~0.08 medium, ~0.26 large.
- Cliff's delta (δ) for two groups: P(X > Y) − P(X < Y), from −1 to +1.
  Rough guide (Romano et al.): |δ| < 0.147 negligible, < 0.33 small, < 0.474 medium, else large.
  These cut-offs are conventions, not laws.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint


def cliffs_delta(x: np.ndarray, y: np.ndarray) -> float:
    """Cliff's delta via the Mann–Whitney U statistic: δ = 2U/(n_x n_y) − 1."""
    u = stats.mannwhitneyu(x, y, alternative="two-sided").statistic
    return 2 * u / (len(x) * len(y)) - 1


def delta_magnitude(d: float) -> str:
    a = abs(d)
    return "negligible" if a < 0.147 else "small" if a < 0.33 else "medium" if a < 0.474 else "large"


def kruskal_with_effect(df: pd.DataFrame, value: str, group: str) -> dict:
    """Kruskal–Wallis H test with epsilon-squared effect size.

    Why Kruskal–Wallis and not ANOVA? Delays are heavily skewed, with extreme
    outliers. ANOVA compares means and assumes roughly normal residuals with
    equal variances, which doesn't hold here. Kruskal–Wallis compares rank
    distributions and doesn't need normality.
    """
    groups = [g[value].to_numpy() for _, g in df.groupby(group, observed=True)]
    h, p = stats.kruskal(*groups)
    n, k = sum(len(g) for g in groups), len(groups)
    return {"H": h, "df": k - 1, "p_value": p, "epsilon_sq": (h - k + 1) / (n - k), "n": n, "groups": k}


def pairwise_mannwhitney(df: pd.DataFrame, value: str, group: str, method: str = "holm") -> pd.DataFrame:
    """All pairwise Mann–Whitney tests with Holm-corrected p-values and Cliff's delta.

    Why correct? Running many tests multiplies the chance of a false positive.
    Holm's method controls the family-wise error rate and is uniformly more
    powerful than plain Bonferroni.
    """
    rows = []
    levels = [k for k, _ in df.groupby(group, observed=True)]
    for a, b in combinations(levels, 2):
        x = df.loc[df[group] == a, value].to_numpy()
        y = df.loc[df[group] == b, value].to_numpy()
        p = stats.mannwhitneyu(x, y, alternative="two-sided").pvalue
        d = cliffs_delta(x, y)
        rows.append({"group_a": a, "group_b": b, "median_a": np.median(x), "median_b": np.median(y),
                     "p_raw": p, "cliffs_delta": d, "magnitude": delta_magnitude(d)})
    out = pd.DataFrame(rows)
    out["p_adj"] = multipletests(out["p_raw"], method=method)[1]
    return out


def rate_with_ci(successes: int, n: int, alpha: float = 0.05) -> tuple[float, float, float]:
    """Proportion with a Wilson confidence interval (in %).

    The Wilson interval behaves well even for small or extreme proportions,
    unlike the textbook normal approximation.
    """
    lo, hi = proportion_confint(successes, n, alpha=alpha, method="wilson")
    return successes / n * 100, lo * 100, hi * 100


def irr_table(result, terms: list[str] | None = None) -> pd.DataFrame:
    """Turn a count-model result into incidence rate ratios (IRR) with 95 % CIs.

    IRR = exp(coefficient): the multiplicative change in the expected daily
    count. IRR 1.30 means +30 %, all else held equal.
    """
    params, ci = result.params, result.conf_int()
    names = terms or [t for t in params.index if t not in ("Intercept", "alpha")]
    return pd.DataFrame({"IRR": np.exp(params[names]), "ci_low": np.exp(ci.loc[names, 0]),
                         "ci_high": np.exp(ci.loc[names, 1]), "p_value": result.pvalues[names]})
