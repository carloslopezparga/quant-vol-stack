"""The full valuation stack: HAR variance forecast -> TWAP-aware Student-t -> p_Up."""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .features import cumsum0, minute_variance, settlement_proxy
from .har import HARModel, HARSpec
from .pricing import TCalibration, fit_t, p_up_vec, twap_effective_variance

TWAP_S = 60.0


@dataclass
class VolStackModel:
    har: HARModel
    tcal: TCalibration
    twap_s: float = TWAP_S

    def var_eff(self, X: np.ndarray, tau_s) -> np.ndarray:
        """Variance of ln(settlement / S) given features X and seconds to close."""
        tau_s = np.broadcast_to(np.asarray(tau_s, dtype=float), (X.shape[0],))
        rate_min = self.har.predict_rate(X, np.maximum(tau_s / 60.0, 1.0))
        return twap_effective_variance(rate_min / 60.0, tau_s, self.twap_s)

    def prob_up(self, S, K, X, tau_s, mu=0.0, log_center=None, scale=1.0):
        """`scale` multiplies the fitted Student-t scale c. Live markets settle on
        Chainlink, which moves less than the exchange bars the model was fitted on:
        the edge study (reports/edge_study.md) finds the fitted scale ~25-30 % too wide."""
        v = self.var_eff(X, tau_s)
        nu, c = self.tcal.at(np.maximum(np.asarray(tau_s, dtype=float) / 60.0, 1.0))
        return p_up_vec(S, K, v, nu, c * scale, mu=mu, log_center=log_center)

    def to_dict(self):
        return {"har": self.har.to_dict(), "tcal": self.tcal.to_dict(), "twap_s": self.twap_s}

    @classmethod
    def from_dict(cls, d):
        return cls(HARModel.from_dict(d["har"]), TCalibration.from_dict(d["tcal"]), d.get("twap_s", TWAP_S))

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=1)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            return cls.from_dict(json.load(f))


def fit_model(df: pd.DataFrame, spec: HARSpec, train_end: int | None = None,
              taus=tuple(range(1, 15)), stride: int = 2, t_stride: int = 3,
              m: np.ndarray | None = None) -> VolStackModel:
    """Fit HAR + per-horizon Student-t calibration on minutes [0, train_end).

    No look-ahead: every forecast origin used for training has its whole
    forward window before `train_end`.
    """
    n = len(df)
    train_end = n if train_end is None else train_end
    m = minute_variance(df) if m is None else m
    maxtau = max(taus)
    mask = np.zeros(n, dtype=bool)
    mask[: max(train_end - maxtau - 2, 0)] = True
    har = HARModel.fit(m, df.index, spec, taus, train_mask=mask, stride=stride)

    # Student-t calibration on standardised returns to a TWAP-proxy settlement
    close, settle = df["close"].values, settlement_proxy(df)
    origins = np.arange(max(spec.lags), n - maxtau - 1, t_stride)
    origins = origins[mask[origins]]
    X = har.features_at(m, df.index, origins)
    tcal = TCalibration(taus=list(taus))
    for tau in taus:
        rate = har.predict_rate(X, np.full(len(origins), float(tau)))
        v = twap_effective_variance(rate / 60.0, tau * 60.0, TWAP_S)
        r = np.log(settle[origins + tau] / close[origins])
        nu, c = fit_t(r / np.sqrt(v))
        tcal.nu[tau], tcal.c[tau] = nu, c
    return VolStackModel(har=har, tcal=tcal)
