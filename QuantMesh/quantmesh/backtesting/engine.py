"""Chronological walk-forward portfolio backtester.

* Decisions are made at the close of decision date t using only data up to t.
* Orders execute at the next session's adjusted open (t+1) — never at the signal's own close.
* Every `rebalance_every_days` trading days all strategies re-optimise with trailing estimates.
* Costs: (transaction_cost_bps + slippage_bps) on traded notional; fractional shares; no leverage.
* Expected returns: the frozen ML model only for decision dates on/after its training target cutoff and
  only if it is deployment-eligible; otherwise (and for all earlier dates) the statistical fallback
  estimated from the trailing window. The source used at each rebalance is logged.
* Risk inside the backtest: EWMA vols + Ledoit-Wolf correlation on the trailing window (GARCH is
  skipped here for speed; it is used in the live analysis).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantmesh.data.basis import price_field
from quantmesh.features.engineering import generate_features
from quantmesh.ml.inference import historical_mean_estimate, predict_panel, stock_category
from quantmesh.optimization.optimizer import (
    STRATEGIES,
    InfeasiblePortfolioError,
    check_feasibility,
    horizon_risk_free,
    optimize_strategy,
)
from quantmesh.risk.metrics import cov_to_corr, covariance_matrix, drawdown_series, ewma_volatility, historical_var_cvar

TRADING_DAYS = 252


def performance_metrics(values: pd.Series, rf_annual: float, opening_value: float | None = None) -> dict:
    v = values.dropna()
    if len(v) < 2:
        return {}
    first_session = v.index[0]
    if opening_value is not None:
        v = pd.concat([pd.Series([opening_value], index=[first_session - pd.Timedelta(days=1)]), v])
    r = v.pct_change().dropna()
    years = len(r) / TRADING_DAYS
    total = float(v.iloc[-1] / v.iloc[0] - 1)
    rf_d = (1 + rf_annual) ** (1 / TRADING_DAYS) - 1
    ex = r - rf_d
    downside = ex[ex < 0]
    dd = np.sqrt((downside ** 2).sum() / len(ex)) if len(ex) else np.nan
    var95, cvar95 = historical_var_cvar(r, 0.95)
    return {
        "Start": first_session.date(), "End": v.index[-1].date(), "Days": int(len(r)),
        "Total_Return": total,
        "CAGR": float((1 + total) ** (1 / years) - 1) if years > 0 else np.nan,
        "Annual_Volatility": float(r.std() * np.sqrt(TRADING_DAYS)),
        "Sharpe": float(ex.mean() / r.std() * np.sqrt(TRADING_DAYS)) if r.std() > 0 else np.nan,
        "Sortino": float(ex.mean() / dd * np.sqrt(TRADING_DAYS)) if dd and dd > 0 else np.nan,
        "Max_Drawdown": float(drawdown_series(v).min()),
        "VaR_95": var95, "CVaR_95": cvar95, "Final_Value": float(v.iloc[-1]),
    }


def _wide(panel: pd.DataFrame, col: str) -> pd.DataFrame:
    return panel.pivot(index="Date", columns="Stock", values=col).sort_index()


def run_backtest(panel: pd.DataFrame, market: pd.DataFrame, max_allocation_pct: float, risk_aversion: float,
                 cfg: dict, opt_cfg: dict, risk_cfg: dict, artifact: dict | None = None,
                 strategies: list[str] | None = None, horizon: int = 20, features: pd.DataFrame | None = None) -> dict:
    strategies = strategies or STRATEGIES
    stocks = sorted(panel["Stock"].unique())
    ok, msg = check_feasibility(len(stocks), max_allocation_pct)
    if not ok:
        raise InfeasiblePortfolioError(msg)
    capital = float(cfg["initial_capital"])
    cost_rate = (float(cfg["transaction_cost_bps"]) + float(cfg["slippage_bps"])) / 1e4
    k = int(cfg["rebalance_every_days"])
    lookback, min_lb = int(cfg["lookback_days"]), int(cfg["min_lookback_days"])
    rf_annual = float(opt_cfg["risk_free_rate_annual"])
    rf_h = horizon_risk_free(rf_annual, horizon)

    price = price_field(panel)
    adj = _wide(panel, price).dropna(how="any")
    adj_open = _wide(panel, "Open").reindex(adj.index)
    if price == "Adj_Close":
        adj_open = adj_open * (adj / _wide(panel, "Close").reindex(adj.index))
    else:
        artifact = None
    rets = adj.pct_change(fill_method=None)
    dates = adj.index
    if len(dates) < min_lb + k + 2:
        raise ValueError(f"Not enough aligned history for backtesting ({len(dates)} days; need > {min_lb + k + 2}).")

    # ML predictions (only usable after the model's training target cutoff and if eligible)
    pred_lookup = None
    model_cutoff = None
    if artifact is not None and artifact.get("model_key") not in ("zero_return", "historical_mean"):
        feats = features if features is not None else generate_features(panel, market)
        eligible_any = artifact["eligibility"]["seen"] or artifact["eligibility"]["unseen"]
        if eligible_any:
            p = predict_panel(feats, artifact)
            pred_lookup = feats.loc[p.index, ["Date", "Stock"]].assign(Pred=p.values).set_index(["Date", "Stock"])["Pred"]
            model_cutoff = pd.Timestamp(artifact["training_target_cutoff"])
    # A training-period pooled mean and test-based eligibility are unavailable at earlier decisions.
    if model_cutoff is not None and artifact.get("eligibility_known_from"):
        model_cutoff = max(model_cutoff, pd.Timestamp(artifact["eligibility_known_from"]))

    decision_idx = list(range(min_lb, len(dates) - 1, k))
    holdings = {s: np.zeros(len(stocks)) for s in strategies}
    cash = {s: capital for s in strategies}
    values = {s: np.full(len(dates), np.nan) for s in strategies}
    weights_log, rebal_log = [], []
    costs = {s: 0.0 for s in strategies}
    turnover = {s: [] for s in strategies}
    pending: dict[str, np.ndarray] = {}
    pending_logs: dict[str, dict] = {}
    pending_exec_i = None

    for i in range(len(dates)):
        d = dates[i]
        # 1) execute pending orders at today's open
        if pending_exec_i == i:
            op = adj_open.iloc[i].to_numpy()
            op = np.where(np.isfinite(op) & (op > 0), op, adj.iloc[i - 1].to_numpy())
            for s, w in pending.items():
                cur_val = holdings[s] * op
                V = cash[s] + cur_val.sum()
                cur_w = cur_val / V if V > 0 else np.zeros_like(cur_val)
                trade = np.abs(w * V - cur_val).sum()
                cost = cost_rate * trade
                V_net = V - cost
                holdings[s] = w * V_net / op
                cash[s] = V_net - (holdings[s] * op).sum()
                costs[s] += cost
                to = 0.5 * np.abs(w - cur_w).sum()
                turnover[s].append(to)
                pending_logs[s].update({"Execution_Date": d.date(), "Turnover": to, "Cost": cost})
                weights_log.extend({"Date": d, "Strategy": s, "Stock": st, "Weight": float(wi)}
                                   for st, wi in zip(stocks, w))
            pending, pending_logs, pending_exec_i = {}, {}, None
        # 2) mark to market at today's close
        px = adj.iloc[i].to_numpy()
        for s in strategies:
            values[s][i] = cash[s] + float((holdings[s] * px).sum())
        # 3) decide at today's close for execution tomorrow
        if i in decision_idx:
            window = rets.iloc[max(1, i - lookback + 1): i + 1].dropna(how="any")
            if len(window) < min_lb:
                continue
            cov_d, _ = covariance_matrix(window, risk_cfg.get("covariance_shrinkage", "ledoit_wolf"))
            corr = cov_to_corr(cov_d).to_numpy()
            vols = np.array([ewma_volatility(window[c], float(risk_cfg["ewma_lambda"]))["daily"] for c in stocks])
            vols = np.where(np.isfinite(vols), vols, window.std().to_numpy())
            sigma = pd.DataFrame(horizon * np.outer(vols, vols) * corr, index=stocks, columns=stocks)
            pooled = float(((1 + window.mean()) ** horizon - 1).mean())
            mu_vals, sources = [], []
            for st in stocks:
                hist = adj[st].iloc[: i + 1]
                val, src = historical_mean_estimate(hist, horizon, lookback, pooled, 0.5), "fallback"
                if pred_lookup is not None and d >= model_cutoff:
                    cat = stock_category(st)
                    elig = artifact["eligibility"]["seen"] if cat.startswith("seen") else artifact["eligibility"]["unseen"]
                    key = (d, st)
                    if elig and key in pred_lookup.index:
                        val, src = float(pred_lookup.loc[key]), "ml"
                mu_vals.append(val)
                sources.append(src)
            mu = pd.Series(mu_vals, index=stocks)
            mu_source = "ml" if all(x == "ml" for x in sources) else ("mixed" if "ml" in sources else "fallback")
            for s in strategies:
                res = optimize_strategy(s, mu, sigma, max_allocation_pct, risk_aversion, rf_h)
                entry = {"Decision_Date": d.date(), "Strategy": s, "Mu_Source": mu_source,
                         "Solver_OK": res.success, "Message": res.message,
                         "Execution_Date": None, "Turnover": 0.0, "Cost": 0.0}
                rebal_log.append(entry)
                if res.success:
                    pending[s] = res.weights.to_numpy()
                elif holdings[s].sum() == 0:
                    pending[s] = np.full(len(stocks), 1 / len(stocks))
                    entry["Message"] += " Initial equal-weight position used."
                if s in pending:
                    pending_logs[s] = entry
            pending_exec_i = i + 1

    first_exec = dates[decision_idx[0] + 1]
    vals = pd.DataFrame(values, index=dates).loc[first_exec:]
    mk = market.assign(Date=pd.to_datetime(market["Date"])).set_index("Date").sort_index()
    mk = mk.reindex(vals.index)
    if mk["Close"].notna().any():
        base = mk["Open"].iloc[0] if "Open" in mk and pd.notna(mk["Open"].iloc[0]) else mk["Close"].iloc[0]
        vals["Nifty 50"] = capital * mk["Close"] / base
    cutoff = pd.Timestamp(cfg["selection_cutoff"])
    metric_rows = []
    for col in vals.columns:
        for window, series in (("full", vals[col]), ("selection", vals[col][vals.index < cutoff]),
                               ("evaluation", vals[col][vals.index >= cutoff])):
            # Include first-day performance, entry fees and the return across the split.
            prior = vals.loc[vals.index < cutoff, col]
            opening = prior.iloc[-1] if window == "evaluation" and len(prior) else capital
            m = performance_metrics(series, rf_annual, opening)
            if not m:
                continue
            sessions = set(series.index.date)
            executions = [row for row in rebal_log if row["Strategy"] == col
                          and row.get("Execution_Date") in sessions]
            m.update({"Strategy": col, "Window": window,
                      "Transaction_Costs": sum(row["Cost"] for row in executions),
                      "Avg_Turnover_Per_Rebalance": np.mean([row["Turnover"] for row in executions])
                      if executions else np.nan, "Rebalances": len(executions)})
            metric_rows.append(m)
    metrics = pd.DataFrame(metric_rows)
    full = metrics[metrics["Window"] == "full"].set_index("Strategy")
    if "Nifty 50" in full.index:
        metrics["Excess_Return_vs_Nifty"] = metrics.apply(
            lambda r: r["Total_Return"] - metrics[(metrics["Strategy"] == "Nifty 50") & (metrics["Window"] == r["Window"])]["Total_Return"].squeeze()
            if ((metrics["Strategy"] == "Nifty 50") & (metrics["Window"] == r["Window"])).any() else np.nan, axis=1)
    return {
        "values": vals, "metrics": metrics, "weights": pd.DataFrame(weights_log),
        "rebalances": pd.DataFrame(rebal_log),
        "period": (vals.index[0].date(), vals.index[-1].date()),
        "assumptions": {
            "initial_capital": capital, "rebalance_every_days": k,
            "transaction_cost_bps": cfg["transaction_cost_bps"], "slippage_bps": cfg["slippage_bps"],
            "execution": "next session adjusted open" if price == "Adj_Close" else "next session raw open", "lookback_days": lookback,
            "risk_model": "EWMA volatility + Ledoit-Wolf correlation (20-day horizon)",
            "expected_returns": "frozen ML model after its training cutoff if eligible, else shrunk historical mean",
            "model_cutoff": str(model_cutoff.date()) if model_cutoff is not None else None,
            "selection_cutoff": str(cutoff.date()), "fractional_shares": True,
            "survivorship_bias": "Stocks are chosen today; companies that were delisted are not represented.",
        },
    }
