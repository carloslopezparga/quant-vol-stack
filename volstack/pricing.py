"""Student-t valuation of an Up/Down contract.

    p_Up = 1 - T_nu[ (ln(K/S) - mu_tau) / s_tau ]

S = current price, K = price to beat (window open), mu_tau = expected log return
to settlement, s_tau = scale. The HAR forecast v sets the scale: a Student-t
with nu dof has variance s^2 nu/(nu-2), so s = c * sqrt(v (nu-2)/nu), where c is
a calibration multiplier fitted out of sample (c=1 if the HAR were unbiased).

Settlement detail that the tweet skips: Polymarket's crypto Up/Down markets
resolve on the Chainlink 60-second TWAP at the close, not a last print. An
average over the final w seconds has less variance than the spot at close:
    tau >= w : Var = rate * (tau - w + w/3)
    tau <  w : part of the average is already fixed; Var = rate * tau^3 / (3 w^2)
and the expected settlement is a blend of the known partial average and S.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import optimize, special, stats


def twap_effective_variance(rate_per_s, tau_s, w_s: float = 60.0):
    tau = np.asarray(tau_s, dtype=float)
    r = np.asarray(rate_per_s, dtype=float)
    if w_s <= 0:
        return r * tau
    return np.where(tau >= w_s, r * (tau - w_s + w_s / 3.0), r * tau**3 / (3.0 * w_s**2))


def twap_expected_log(S, tau_s, w_s: float = 60.0, partial_avg=None):
    """Log of the expected settlement level given the TWAP window already elapsed."""
    S = np.asarray(S, dtype=float)
    if partial_avg is None or w_s <= 0:
        return np.log(S)
    tau = np.asarray(tau_s, dtype=float)
    frac_known = np.clip((w_s - tau) / w_s, 0.0, 1.0)
    return np.log(frac_known * np.asarray(partial_avg, dtype=float) + (1 - frac_known) * S)


def p_up(S, K, var_eff, nu, c: float = 1.0, mu=0.0, log_center=None):
    """Probability that settlement >= K under a scaled Student-t (nu=inf -> Gaussian)."""
    S = np.asarray(S, dtype=float)
    center = np.log(S) if log_center is None else log_center
    var_eff = np.maximum(np.asarray(var_eff, dtype=float), 1e-18)
    x = np.log(np.asarray(K, dtype=float)) - center - mu
    if np.isinf(nu):
        return stats.norm.sf(x / (c * np.sqrt(var_eff)))
    s = c * np.sqrt(var_eff * (nu - 2.0) / nu)
    return stats.t.sf(x / s, nu)


def fit_t(z: np.ndarray, nu_bounds=(2.1, 60.0)) -> tuple[float, float]:
    """MLE of (nu, c) for z = r / sqrt(v_hat) ~ c * unit-variance Student-t(nu)."""
    z = np.asarray(z, dtype=float)
    z = z[np.isfinite(z)]

    def nll(theta):
        nu = nu_bounds[0] + (nu_bounds[1] - nu_bounds[0]) * special.expit(theta[0])
        c = np.exp(theta[1])
        s = c * np.sqrt((nu - 2.0) / nu)
        return -np.sum(stats.t.logpdf(z / s, nu) - np.log(s))

    res = optimize.minimize(nll, x0=np.array([-1.0, 0.0]), method="Nelder-Mead",
                            options={"xatol": 1e-4, "fatol": 1e-3, "maxiter": 400})
    nu = nu_bounds[0] + (nu_bounds[1] - nu_bounds[0]) * special.expit(res.x[0])
    return float(nu), float(np.exp(res.x[1]))


@dataclass
class TCalibration:
    """Per-horizon (nu, c), interpolated for fractional tau (minutes)."""
    taus: list = field(default_factory=list)
    nu: dict = field(default_factory=dict)
    c: dict = field(default_factory=dict)

    def at(self, tau_min):
        taus = np.asarray(self.taus, dtype=float)
        t = np.clip(np.asarray(tau_min, dtype=float), taus[0], taus[-1])
        nus = np.interp(t, taus, [self.nu[k] for k in self.taus])
        cs = np.interp(t, taus, [self.c[k] for k in self.taus])
        return nus, cs

    def to_dict(self):
        return {"taus": self.taus, "nu": {str(k): v for k, v in self.nu.items()},
                "c": {str(k): v for k, v in self.c.items()}}

    @classmethod
    def from_dict(cls, d):
        return cls(taus=[int(t) for t in d["taus"]],
                   nu={int(k): v for k, v in d["nu"].items()},
                   c={int(k): v for k, v in d["c"].items()})


def p_up_vec(S, K, var_eff, nu, c, mu=0.0, log_center=None):
    """Vectorised p_up when nu and c vary per row."""
    S = np.asarray(S, dtype=float)
    center = np.log(S) if log_center is None else log_center
    x = np.log(np.asarray(K, dtype=float)) - center - mu
    nu = np.asarray(nu, dtype=float)
    s = np.asarray(c) * np.sqrt(np.maximum(var_eff, 1e-18) * (nu - 2.0) / nu)
    return stats.t.sf(x / s, nu)
