"""Forecasting models: baselines first, then statistical and machine-learning models.

All models share one interface: .fit(train_df) then .predict(df) -> expected daily count.
Baselines only look up past values that the features already contain (lag_1, ...),
so they're leakage-safe by construction.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor


# ----------------------------------------------------------------- baselines
class Baseline:
    """Simple benchmark forecasts. They need no fitting except the weekday profile."""
    def __init__(self, kind: str):
        self.kind = kind            # 'previous_day' | 'seasonal_naive_7' | 'same_weekday_4w' | 'train_weekday_mean'
        self.name = {"previous_day": "Baseline: previous day", "seasonal_naive_7": "Baseline: same day last week",
                     "same_weekday_4w": "Baseline: same weekday, last 4 weeks",
                     "train_weekday_mean": "Baseline: training weekday average"}[kind]

    def fit(self, train: pd.DataFrame, target: str = "incidents"):
        self.weekday_mean_ = train.groupby("weekday_num")[target].mean()
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        if self.kind == "previous_day":
            return df["lag_1"].to_numpy()
        if self.kind == "seasonal_naive_7":
            return df["lag_7"].to_numpy()
        if self.kind == "same_weekday_4w":
            return df["same_weekday_4w"].to_numpy()
        return df["weekday_num"].map(self.weekday_mean_).to_numpy()


# ------------------------------------------------------------- count GLMs
class CountGLM:
    """Poisson or negative binomial regression on log-scale level features.

    Why log(roll_28) and log(lag_7) as inputs? The model works on the log scale
    (expected count = exp(linear predictor)). Feeding the log of the recent level
    lets it learn 'tomorrow ≈ recent level × weekday effect × weather effect',
    which is how transit counts behave: effects are multiplicative.
    """
    def __init__(self, family: str = "negbin", weather: bool = True, name: str | None = None):
        self.family, self.weather = family, weather
        self.name = name or f"{'Neg. binomial' if family == 'negbin' else 'Poisson'} GLM" + ("" if weather else " (no same-day weather)")

    def _X(self, df: pd.DataFrame) -> pd.DataFrame:
        X = pd.DataFrame({"log_roll_28": np.log1p(df["roll_28"]), "log_lag_7": np.log1p(df["lag_7"]),
                          "log_lag_1": np.log1p(df["lag_1"]), "is_holiday": df["is_holiday"], "aftermath": df["aftermath"]},
                         index=df.index)
        for d in range(1, 7):                                   # weekday dummies (Monday = reference)
            X[f"wd_{d}"] = (df["weekday_num"] == d).astype(int)
        if self.weather:
            for c in ["heavy_snow", "extreme_cold", "heavy_rain", "heat"]:
                X[c] = df[c]
        return sm.add_constant(X, has_constant="add")

    def fit(self, train: pd.DataFrame, target: str = "incidents"):
        X, y = self._X(train), train[target]
        # A feature that never varies in the training data (e.g. no heat day before June)
        # has no estimable effect: drop it for this fit, so its effect is neutral (x1) in forecasts.
        constant = [c for c in X.columns if c != "const" and X[c].nunique() <= 1]
        self.dropped_ = constant
        X = X.drop(columns=constant)
        if self.family == "poisson":
            self.res_ = sm.GLM(y, X, family=sm.families.Poisson()).fit()
            self.alpha_ = 0.0
        else:
            self.res_ = sm.NegativeBinomial(y, X).fit(disp=0, maxiter=500)
            self.alpha_ = float(self.res_.params["alpha"])
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        X = self._X(df)
        params = self.res_.params.drop("alpha", errors="ignore")
        return np.exp(X[params.index].to_numpy() @ params.to_numpy())

    def interval(self, df: pd.DataFrame, level: float = 0.9) -> tuple[np.ndarray, np.ndarray]:
        """Prediction interval from the fitted count distribution.

        NB2: variance = mu + alpha * mu^2. scipy's nbinom uses (n, p) with
        n = 1/alpha and p = n / (n + mu).
        """
        mu = self.predict(df)
        lo_q, hi_q = (1 - level) / 2, 1 - (1 - level) / 2
        if self.alpha_ <= 0:
            return stats.poisson.ppf(lo_q, mu), stats.poisson.ppf(hi_q, mu)
        n = 1 / self.alpha_
        p = n / (n + mu)
        return stats.nbinom.ppf(lo_q, n, p), stats.nbinom.ppf(hi_q, n, p)

    def irr(self) -> pd.DataFrame:
        ci = self.res_.conf_int().drop("alpha", errors="ignore")
        p = self.res_.params.drop("alpha", errors="ignore")
        return pd.DataFrame({"IRR": np.exp(p), "ci_low": np.exp(ci[0]), "ci_high": np.exp(ci[1]),
                             "p_value": self.res_.pvalues.drop("alpha", errors="ignore")})


# ------------------------------------------------------------- tree models
class TreeModel:
    """Random forest or gradient boosting on the raw features.

    Trees can learn non-linear effects and interactions (e.g. snow mattering more
    in some weekdays) without us specifying them. The cost is that they can't
    extrapolate beyond the range seen in training, and they need more data to
    be reliable. With one training year, that's a real limitation.
    """
    def __init__(self, kind: str, features: list[str], name: str | None = None, **params):
        self.kind, self.features, self.params = kind, features, params
        self.name = name or {"rf": "Random forest", "gbm": "Gradient boosting (Poisson loss)"}[kind]

    def fit(self, train: pd.DataFrame, target: str = "incidents"):
        if self.kind == "rf":
            self.model_ = RandomForestRegressor(n_estimators=500, min_samples_leaf=self.params.get("min_samples_leaf", 5),
                                                max_features=self.params.get("max_features", 0.5), random_state=42, n_jobs=1)   # single-threaded: small data, avoids joblib warnings
        else:
            # Poisson loss: the model predicts log(expected count), suitable for counts
            self.model_ = HistGradientBoostingRegressor(loss="poisson", learning_rate=self.params.get("learning_rate", 0.05),
                                                        max_iter=self.params.get("max_iter", 300), max_depth=self.params.get("max_depth", 3),
                                                        min_samples_leaf=self.params.get("min_samples_leaf", 20),
                                                        l2_regularization=1.0, random_state=42)
        self.model_.fit(train[self.features], train[target])
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return self.model_.predict(df[self.features])
