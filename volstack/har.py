"""HAR model for short-horizon BTC variance.

For each horizon tau (minutes) we fit, by OLS:

    ln( RV_fwd(tau) / tau ) = b0 + sum_k b_k ln(RV_k / k) [+ hour-of-day + weekend]

which is the tweet's ln(v_tau) = b0 + b1 ln RV1 + b5 ln RV5 + b15 ln RV15,
written per minute so different lags and horizons share a scale. Because
E[exp(eps)] != 1, the variance forecast uses Duan's smearing factor per horizon:

    v_tau = tau * exp(X b) * mean(exp(residuals))

Predictions between fitted integer horizons are interpolated in log space, so the
live bot can ask for any tau in seconds.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np

from .features import RATE_FLOOR, calendar_features, cumsum0, lag_lnrates


@dataclass
class HARSpec:
    lags: tuple = (1, 5, 15)
    calendar: bool = False  # hour-of-day dummies + weekend flag

    @property
    def name(self) -> str:
        s = "HAR(" + ",".join(str(k) for k in self.lags) + ")"
        return s + ("+cal" if self.calendar else "")


def design_matrix(spec: HARSpec, lnr: dict, cal: dict | None) -> np.ndarray:
    cols = [np.ones_like(next(iter(lnr.values())))]
    cols += [lnr[k] for k in spec.lags]
    if spec.calendar:
        hour = cal["hour"]
        for h in range(1, 24):  # hour 0 is the baseline
            cols.append((hour == h).astype(float))
        cols.append(cal["weekend"])
    return np.column_stack(cols)


@dataclass
class HARModel:
    spec: HARSpec
    taus: list = field(default_factory=list)
    coefs: dict = field(default_factory=dict)  # tau -> list
    smear: dict = field(default_factory=dict)  # tau -> float
    r2: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ fit
    @classmethod
    def fit(cls, m: np.ndarray, index, spec: HARSpec, taus, train_mask=None, stride: int = 2):
        """Fit on per-minute variances `m` (aligned to `index`).

        train_mask: boolean array over minutes allowed as forecast origins.
        The forward window [i+1, i+tau] must also lie inside the training span
        (enforced by the caller passing a mask that stops tau minutes early).
        """
        C = cumsum0(m)
        n = len(m)
        maxlag = max(spec.lags)
        origins = np.arange(maxlag, n - max(taus) - 1, stride)
        if train_mask is not None:
            origins = origins[train_mask[origins]]
        lnr = lag_lnrates(C, origins, spec.lags)
        cal = calendar_features(index, origins) if spec.calendar else None
        X = design_matrix(spec, lnr, cal)
        model = cls(spec=spec, taus=list(taus))
        for tau in taus:
            fwd = (C[origins + 1 + tau] - C[origins + 1]) / tau
            y = np.log(np.maximum(fwd, RATE_FLOOR))
            b, *_ = np.linalg.lstsq(X, y, rcond=None)
            resid = y - X @ b
            model.coefs[tau] = b.tolist()
            model.smear[tau] = float(np.mean(np.exp(resid)))
            model.r2[tau] = float(1 - resid.var() / y.var())
        return model

    # -------------------------------------------------------------- predict
    def _lnrate_at(self, X: np.ndarray, tau: int) -> np.ndarray:
        b = np.asarray(self.coefs[tau])
        return X @ b + np.log(self.smear[tau])

    def predict_rate(self, X: np.ndarray, tau_min) -> np.ndarray:
        """Mean per-minute variance over the next `tau_min` minutes (float tau allowed)."""
        taus = np.asarray(self.taus, dtype=float)
        tau_min = np.broadcast_to(np.asarray(tau_min, dtype=float), (X.shape[0],))
        t = np.clip(tau_min, taus[0], taus[-1])
        # log-linear interpolation between neighbouring fitted horizons
        L = np.column_stack([self._lnrate_at(X, int(k)) for k in self.taus])
        j = np.clip(np.searchsorted(taus, t, side="right") - 1, 0, len(taus) - 1)
        j2 = np.minimum(j + 1, len(taus) - 1)
        w = np.where(j2 > j, (t - taus[j]) / np.maximum(taus[j2] - taus[j], 1e-12), 0.0)
        rows = np.arange(X.shape[0])
        return np.exp((1 - w) * L[rows, j] + w * L[rows, j2])

    def features_at(self, m: np.ndarray, index, end: np.ndarray) -> np.ndarray:
        C = cumsum0(m)
        lnr = lag_lnrates(C, end, self.spec.lags)
        cal = calendar_features(index, end) if self.spec.calendar else None
        return design_matrix(self.spec, lnr, cal)

    # ------------------------------------------------------------------ io
    def to_dict(self) -> dict:
        return {
            "spec": {"lags": list(self.spec.lags), "calendar": self.spec.calendar},
            "taus": self.taus,
            "coefs": {str(k): v for k, v in self.coefs.items()},
            "smear": {str(k): v for k, v in self.smear.items()},
            "r2": {str(k): v for k, v in self.r2.items()},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "HARModel":
        spec = HARSpec(tuple(d["spec"]["lags"]), d["spec"]["calendar"])
        return cls(
            spec=spec,
            taus=[int(t) for t in d["taus"]],
            coefs={int(k): v for k, v in d["coefs"].items()},
            smear={int(k): v for k, v in d["smear"].items()},
            r2={int(k): v for k, v in d.get("r2", {}).items()},
        )

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=1)

    @classmethod
    def load(cls, path) -> "HARModel":
        with open(path) as f:
            return cls.from_dict(json.load(f))
