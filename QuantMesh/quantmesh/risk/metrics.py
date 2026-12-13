"""Financial risk analysis: historical volatility, EWMA, GARCH(1,1), correlation, covariance (with
Ledoit-Wolf shrinkage and PSD checks), beta, historical VaR/CVaR and maximum drawdown.

Sign convention: VaR and CVaR are reported as POSITIVE loss fractions. VaR_95 = 0.021 means
"on 5% of days the loss was at least 2.1%". CVaR_95 is the average loss on those worst 5% of days.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf

TRADING_DAYS = 252


def returns_matrix(prices: pd.DataFrame) -> pd.DataFrame:
    """prices: wide frame (Date index x Stock columns) of adjusted closes -> aligned daily returns."""
    return prices.sort_index().pct_change(fill_method=None).dropna(how="any")


def historical_volatility(r: pd.Series) -> dict:
    d = float(r.std(ddof=1))
    return {"daily": d, "annual": d * np.sqrt(TRADING_DAYS)}


def ewma_volatility(r: pd.Series, lam: float = 0.94) -> dict:
    """RiskMetrics EWMA: sigma2_t = lam * sigma2_{t-1} + (1 - lam) * r_{t-1}^2, seeded with the sample variance
    of the first 20 observations. Returns the one-step-ahead forecast."""
    x = r.dropna().to_numpy()
    if len(x) < 21:
        return {"daily": float("nan"), "annual": float("nan")}
    var = float(np.var(x[:20], ddof=1))
    for v in x[20:]:
        var = lam * var + (1 - lam) * v * v
    d = float(np.sqrt(var))
    return {"daily": d, "annual": d * np.sqrt(TRADING_DAYS)}


def garch_volatility(r: pd.Series, horizon: int = 20, min_obs: int = 250) -> dict:
    """GARCH(1,1) with constant mean via ``arch``. Validates convergence and stationarity;
    returns ok=False with a reason when it cannot be trusted (callers then fall back)."""
    x = r.dropna()
    if len(x) < min_obs:
        return {"ok": False, "reason": f"only {len(x)} observations (< {min_obs})"}
    try:
        from arch import arch_model
    except ImportError:
        return {"ok": False, "reason": "arch library not installed"}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = arch_model(x.to_numpy() * 100, mean="Constant", vol="GARCH", p=1, q=1, dist="normal",
                             rescale=False).fit(disp="off", show_warning=False)
        if res.convergence_flag != 0:
            return {"ok": False, "reason": f"optimizer did not converge (flag {res.convergence_flag})"}
        alpha, beta = float(res.params["alpha[1]"]), float(res.params["beta[1]"])
        if alpha + beta >= 0.999:
            return {"ok": False, "reason": f"non-stationary fit (alpha+beta={alpha + beta:.4f})"}
        f = res.forecast(horizon=horizon, reindex=False).variance.to_numpy()[-1] / 1e4
        daily_avg = float(np.sqrt(np.mean(f)))
        return {"ok": True, "daily": daily_avg, "annual": daily_avg * np.sqrt(TRADING_DAYS),
                "horizon_vol": float(np.sqrt(np.sum(f))), "alpha": alpha, "beta": beta,
                "omega": float(res.params["omega"]), "persistence": alpha + beta}
    except Exception as exc:  # numerical failures -> fallback
        return {"ok": False, "reason": f"fit failed: {exc}"}


def beta_to_market(r: pd.Series, m: pd.Series) -> float:
    df = pd.concat([r, m], axis=1, join="inner").dropna()
    if len(df) < 30 or df.iloc[:, 1].var() == 0:
        return float("nan")
    return float(df.cov().iloc[0, 1] / df.iloc[:, 1].var())


def historical_var_cvar(r: pd.Series | np.ndarray, level: float = 0.95) -> tuple[float, float]:
    x = np.asarray(pd.Series(r).dropna(), dtype=float)
    if len(x) == 0:
        return float("nan"), float("nan")
    q = np.quantile(x, 1 - level)
    tail = x[x <= q]
    return float(-q), float(-tail.mean()) if len(tail) else float(-q)


def max_drawdown(prices_or_values: pd.Series) -> float:
    v = pd.Series(prices_or_values).dropna()
    if v.empty:
        return float("nan")
    dd = v / v.cummax() - 1
    return float(dd.min())


def drawdown_series(values: pd.Series) -> pd.Series:
    return values / values.cummax() - 1


def is_psd(m: np.ndarray, tol: float = -1e-12) -> bool:
    return bool(np.linalg.eigvalsh((m + m.T) / 2).min() >= tol)


def nearest_psd(m: np.ndarray, eps: float = 1e-10) -> np.ndarray:
    sym = (m + m.T) / 2
    w, v = np.linalg.eigh(sym)
    return (v * np.maximum(w, eps)) @ v.T


def covariance_matrix(r: pd.DataFrame, shrinkage: str = "ledoit_wolf") -> tuple[pd.DataFrame, dict]:
    """Daily covariance. Ledoit-Wolf shrinkage by default; repaired to the nearest PSD matrix if needed."""
    info = {"method": "sample", "shrinkage": 0.0}
    if shrinkage == "ledoit_wolf" and len(r) > r.shape[1]:
        lw = LedoitWolf().fit(r.to_numpy())
        cov = lw.covariance_
        info = {"method": "ledoit_wolf", "shrinkage": float(lw.shrinkage_)}
    else:
        cov = np.cov(r.to_numpy(), rowvar=False, ddof=1)
    cov = np.atleast_2d(cov)
    info["psd_before_repair"] = is_psd(cov)
    if not info["psd_before_repair"]:
        cov = nearest_psd(cov)
    eig = np.linalg.eigvalsh(cov)
    info["min_eigenvalue"] = float(eig.min())
    info["condition_number"] = float(eig.max() / max(eig.min(), 1e-18))
    return pd.DataFrame(cov, index=r.columns, columns=r.columns), info


def cov_to_corr(cov: pd.DataFrame) -> pd.DataFrame:
    d = np.sqrt(np.diag(cov.to_numpy()))
    c = cov.to_numpy() / np.outer(d, d)
    np.fill_diagonal(c, 1.0)
    return pd.DataFrame(c, index=cov.index, columns=cov.columns)


def stock_risk_table(prices: pd.DataFrame, market_close: pd.Series, cfg: dict, horizon: int = 20) -> tuple[pd.DataFrame, dict]:
    """Per-stock risk metrics. prices: wide adjusted closes; market_close: Nifty Close indexed by Date."""
    r_all = prices.sort_index().pct_change(fill_method=None)
    m = market_close.sort_index().pct_change(fill_method=None)
    lookback = int(cfg["lookback_days"])
    garch_cfg = cfg.get("garch", {})
    rows, garch_details = [], {}
    for st in prices.columns:
        r = r_all[st].dropna()
        rl = r.tail(lookback)
        hv = historical_volatility(rl)
        ew = ewma_volatility(r, float(cfg["ewma_lambda"]))
        g = (garch_volatility(r, horizon, int(garch_cfg.get("min_observations", 250)))
             if garch_cfg.get("enabled", True) else {"ok": False, "reason": "disabled in configuration"})
        garch_details[st] = g
        if g.get("ok"):
            method, fdaily = "GARCH(1,1)", g["daily"]
        elif np.isfinite(ew["daily"]):
            method, fdaily = f"EWMA (GARCH unavailable: {g.get('reason')})", ew["daily"]
        else:
            method, fdaily = "Historical (EWMA/GARCH unavailable)", hv["daily"]
        v95, c95 = historical_var_cvar(rl, 0.95)
        v99, c99 = historical_var_cvar(rl, 0.99)
        rows.append({"Stock": st, "Hist_Vol_Daily": hv["daily"], "Hist_Vol_Annual": hv["annual"],
                     "EWMA_Vol_Annual": ew["annual"], "GARCH_Vol_Annual": g.get("annual", np.nan),
                     "Forecast_Vol_Daily": fdaily, "Forecast_Vol_Annual": fdaily * np.sqrt(TRADING_DAYS),
                     "Vol_Method": method, "Beta": beta_to_market(rl, m),
                     "VaR_95": v95, "VaR_99": v99, "CVaR_95": c95, "CVaR_99": c99,
                     "Max_Drawdown": max_drawdown(prices[st].dropna()),
                     "Observations": int(len(r))})
    return pd.DataFrame(rows), garch_details


def horizon_covariance(prices: pd.DataFrame, risk_table: pd.DataFrame, cfg: dict, horizon: int = 20) -> tuple[pd.DataFrame, dict]:
    """Covariance at the forecast horizon: Sigma_h = h * D R D, with R the shrunk correlation and D the
    per-stock forecast daily volatilities (GARCH -> EWMA -> historical). Same units as 20-day expected returns."""
    r = returns_matrix(prices).tail(int(cfg["lookback_days"]))
    cov_d, info = covariance_matrix(r, cfg.get("covariance_shrinkage", "ledoit_wolf"))
    corr = cov_to_corr(cov_d)
    vol = risk_table.set_index("Stock").loc[corr.index, "Forecast_Vol_Daily"].to_numpy()
    sigma = horizon * np.outer(vol, vol) * corr.to_numpy()
    sigma = nearest_psd(sigma) if not is_psd(sigma) else sigma
    info.update({"horizon_days": horizon, "observations": int(len(r)),
                 "construction": "Sigma_20 = 20 * D R D (R: shrunk correlation, D: forecast daily vols)"})
    return pd.DataFrame(sigma, index=corr.index, columns=corr.columns), info
