"""Deterministic business-logic steps shared by the LangGraph agents, Streamlit and FastAPI.

Each step takes plain inputs and returns plain dict outputs (DataFrames inside). No LLM performs
any numerical calculation here.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from quantmesh.backtesting.engine import run_backtest
from quantmesh.config import get_settings
from quantmesh.data.basis import price_field
from quantmesh.data.collector import collect_symbol
from quantmesh.data.quality import clean_stock_data
from quantmesh.database import db
from quantmesh.database.sql_pipeline import integrate_frames
from quantmesh.features.engineering import FEATURE_COLUMNS, MIN_HISTORY_FOR_FEATURES, generate_features
from quantmesh.ml.inference import estimate_expected_returns
from quantmesh.ml.registry import load_artifact
from quantmesh.optimization.allocation import whole_share_allocation
from quantmesh.optimization.optimizer import STRATEGIES, check_feasibility, horizon_risk_free, optimize_all
from quantmesh.optimization.recommend import recommend_strategy
from quantmesh.optimization.risk_profile import risk_profile
from quantmesh.risk.metrics import cov_to_corr, horizon_covariance, returns_matrix, stock_risk_table
from quantmesh.utils.symbols import InvalidTickerError, normalize_symbol


@dataclass
class AnalysisRequest:
    investment_amount: float = 1_000_000
    stocks: list[str] = field(default_factory=lambda: ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ITC.NS"])
    period_years: int = 5
    risk_tolerance: int = 50
    max_allocation: float = 30
    enable_rag: bool = False
    enable_backtest: bool = True
    session_id: str = "default"
    rag_questions: list[str] = field(default_factory=list)
    as_of: str | None = None        # optional fixed end date (exclusive) for reproducible runs


class RequestValidationError(ValueError):
    pass


def validate_request(req: AnalysisRequest) -> tuple[AnalysisRequest, list[str]]:
    s = get_settings()
    errors, warnings = [], []
    if not isinstance(req.investment_amount, (int, float)) or not np.isfinite(req.investment_amount) or req.investment_amount < 1000:
        errors.append("Investment amount must be at least ₹1,000.")
    if req.investment_amount > 1e10:
        errors.append("Investment amount is unrealistically large (limit ₹1,000 crore).")
    if req.period_years not in (1, 2, 3, 5):
        errors.append("Historical period must be 1, 2, 3 or 5 years.")
    if not (0 <= int(req.risk_tolerance) <= 100):
        errors.append("Risk tolerance must be between 0 and 100.")
    if not (10 <= float(req.max_allocation) <= 100):
        errors.append("Maximum allocation must be between 10% and 100%.")
    norm = []
    for t in req.stocks:
        try:
            n = normalize_symbol(t)
            if n not in norm:
                norm.append(n)
        except InvalidTickerError as exc:
            errors.append(str(exc))
    if len(norm) < 2:
        errors.append("Select at least two stocks.")
    if len(norm) > int(s.raw["app"]["max_stocks"]):
        errors.append(f"Select at most {s.raw['app']['max_stocks']} stocks.")
    if norm and not errors:
        ok, msg = check_feasibility(len(norm), float(req.max_allocation))
        if not ok:
            errors.append(msg)
    if errors:
        raise RequestValidationError(" ".join(errors))
    req.stocks = norm
    return req, warnings


def date_window(req: AnalysisRequest) -> tuple[str, str]:
    s = get_settings()
    end = pd.Timestamp(req.as_of) if req.as_of else pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    start = end - pd.DateOffset(years=req.period_years) - pd.Timedelta(days=int(s.raw["data"]["warmup_calendar_days"]))
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


# ------------------------------------------------------------------------------------------------
# Data Intelligence
# ------------------------------------------------------------------------------------------------
def data_step(req: AnalysisRequest, min_stocks: int = 2, inputs=None) -> dict:
    s = get_settings()
    db.initialize_database()
    start, end = date_window(req)
    warnings, downloads, valid = [], [], []
    if inputs is not None:
        if s.is_demo or any(not x.endswith(".NS") for x in req.stocks):
            raise ValueError("Use live mode and NSE symbols only.")
        min_stocks=len(req.stocks)
    if inputs and inputs.get("files"):
        from quantmesh.data.uploads import UNADJUSTED, aligned_upload

        valid = req.stocks
        raw, market, excluded_dates = aligned_upload(inputs["files"], valid)
        if excluded_dates:
            warnings.append(f"Excluded {excluded_dates} dates outside the shared upload calendar.")
        start = str(raw.Date.min().date())
        end = str((raw.Date.max() + pd.Timedelta(days=1)).date())
        if market.empty:
            report = collect_symbol(s.benchmark, start, end, is_index=True)
            if report.status in ("failed", "empty"):
                raise ValueError("Nifty 50 download failed. Include ^NSEI rows.")
            market = db.load_index_prices(s.benchmark, start, end)
            market = market[market.Date.isin(raw.Date)]
            if market.empty or not market.Source.eq("yahoo").all():
                raise ValueError("No matching Yahoo Nifty 50 history. Include ^NSEI rows.")
            excluded = raw.Date.nunique() - market.Date.nunique()
            if excluded:
                warnings.append(f"Excluded {excluded} trading dates without a matching Nifty 50 observation.")
                raw = raw[raw.Date.isin(market.Date)]
                start = str(raw.Date.min().date())
                end = str((raw.Date.max() + pd.Timedelta(days=1)).date())
        if price_field(raw) == "Close":
            warnings.append(UNADJUSTED)
        if (pd.Timestamp.today() - raw.Date.max()).days > 10:
            warnings.append(f"Outdated prices through {raw.Date.max().date()}. Historical analysis only.")
        req.as_of = end
    else:
        for t in req.stocks:
            res = collect_symbol(t, start, end)
            downloads.append(res.__dict__)
            if res.status in ("failed", "empty"):
                warnings.append(f"{t}: data unavailable — {res.message}")
            else:
                valid.append(t)
        bench = collect_symbol(s.benchmark, start, end, is_index=True)
        downloads.append(bench.__dict__)
        if bench.status in ("failed", "empty"):
            hint = ("" if s.is_demo else " Check the internet connection / Yahoo Finance availability, or use the clearly "
                    "labelled offline demo mode for a demonstration.")
            raise RuntimeError(f"Benchmark {s.benchmark} unavailable: {bench.message}." + (hint if inputs is None else " Include ^NSEI with uploaded prices."))
        if len(valid) < min_stocks:
            raise RuntimeError(f"Fewer than {min_stocks} selected stock(s) have market data. " + " ".join(warnings))

        raw = db.load_stock_prices(valid, start, end)
        market = db.load_index_prices(s.benchmark, start, end)
        if not s.is_demo and any(frame.empty or not frame["Source"].eq("yahoo").all() for frame in (raw, market)):
            raise RuntimeError("Live analysis requires Yahoo data for both equities and the benchmark.")
        for download in downloads:
            if download["message"] and "earlier than requested" in download["message"]:
                warnings.append(download["message"])
    if inputs is not None and raw.groupby("Stock").Date.max().nunique()!=1:
        raise ValueError("Latest trading dates differ across stocks.")
    integrated, match = integrate_frames(raw.drop(columns=["Source"]), market)
    cleaned, quality = clean_stock_data(integrated, float(s.raw["data"]["extreme_return_threshold"]))
    min_rows = int(s.raw["data"]["min_history_rows"])
    counts = cleaned.groupby("Stock").size()
    insufficient = [st for st in valid if counts.get(st, 0) < max(min_rows, MIN_HISTORY_FOR_FEATURES)]
    for st in insufficient:
        warnings.append(f"{st}: only {int(counts.get(st, 0))} usable rows (< {min_rows}); excluded from analysis.")
    usable = [st for st in valid if st not in insufficient]
    if len(usable) < min_stocks:
        raise RuntimeError(f"Fewer than {min_stocks} stock(s) have sufficient history. " + " ".join(warnings))
    ok, msg = check_feasibility(len(usable), float(req.max_allocation))
    if not ok:
        raise RuntimeError(f"After excluding stocks without data: {msg}")
    cleaned = cleaned[cleaned["Stock"].isin(usable)].reset_index(drop=True)
    features = generate_features(cleaned, market)
    sources = raw["Source"].unique().tolist()
    readiness = (features.groupby("Stock")
                 .agg(Rows=("Date", "size"), First_Date=("Date", "min"), Last_Date=("Date", "max"),
                      Complete_Feature_Rows=("Return_1D", lambda x: int(features.loc[x.index, FEATURE_COLUMNS].notna().all(axis=1).sum())))
                 .reset_index())
    return {
        "start": start, "end": end, "stocks": usable, "excluded": [t for t in req.stocks if t not in usable],
        "raw": raw, "market": market, "cleaned": cleaned, "features": features, "quality": quality,
        "benchmark_match": match, "downloads": pd.DataFrame(downloads), "warnings": warnings,
        "readiness": readiness, "data_sources": sources,
        "latest_date": str(cleaned["Date"].max().date()),
        "steps_completed": ["Ticker validation", "Download / cache lookup", "SQLite upsert (Stock_Prices)",
                            "Nifty 50 LEFT JOIN integration", "Type conversion and sorting",
                            "Duplicate and invalid-record removal", "Extreme-return flagging",
                            "20-feature generation (generate_features)", "History sufficiency check"],
    }


# ------------------------------------------------------------------------------------------------
# Quantitative Analysis
# ------------------------------------------------------------------------------------------------
def quant_step(data: dict) -> dict:
    s = get_settings()
    price = price_field(data["cleaned"])
    artifact = load_artifact(str(s.model_artifact_path)) if price == "Adj_Close" else None
    if artifact and any(pd.Timestamp(artifact[k])>pd.Timestamp(data["latest_date"])
                        for k in ("training_target_cutoff","eligibility_known_from") if artifact.get(k)):
        artifact=None
    preds = estimate_expected_returns(data["features"], artifact, use_artifact=False)
    prices = data["cleaned"].pivot(index="Date", columns="Stock", values=price).sort_index()
    mk = data["market"].set_index("Date")["Close"]
    risk_table, garch = stock_risk_table(prices, mk, s.risk, s.horizon)
    sigma, cov_info = horizon_covariance(prices, risk_table, s.risk, s.horizon)
    hist_r = returns_matrix(prices).tail(int(s.risk["lookback_days"]))
    corr = cov_to_corr(sigma)
    ml_used = preds["Method"].str.startswith("ML").all()
    return {"artifact_info": None if artifact is None else
            {k: artifact[k] for k in ("model_name", "model_version", "status", "eligibility", "data_mode",
                                      "training_date_range")},
            "predictions": preds, "risk_table": risk_table, "garch": garch, "sigma_20d": sigma,
            "correlation": corr, "cov_info": cov_info, "hist_returns": hist_r, "prices": prices,
            "ml_reliable": bool(ml_used),
            "warnings": [f"{r.Stock}: {r.Warning}" for r in preds.itertuples() if r.Warning]}


# ------------------------------------------------------------------------------------------------
# Portfolio Strategy
# ------------------------------------------------------------------------------------------------
def portfolio_step(req: AnalysisRequest, data: dict, quant: dict, evidence=None) -> dict:
    s = get_settings()
    profile = risk_profile(int(req.risk_tolerance))
    rf_h = horizon_risk_free(float(s.optimization["risk_free_rate_annual"]), s.horizon)
    mu = quant["predictions"].set_index("Stock")["Expected_Return_20D"]
    sigma = quant["sigma_20d"].loc[mu.index, mu.index]
    results = optimize_all(mu, sigma, float(req.max_allocation), profile.risk_aversion, rf_h, quant["hist_returns"])

    backtest, bt_warning = None, None
    if req.enable_backtest:
        try:
            panel = data["cleaned"]
            bt_cfg = dict(s.backtesting)
            bt_cfg["initial_capital"] = float(req.investment_amount)
            backtest = run_backtest(panel, data["market"], float(req.max_allocation), profile.risk_aversion,
                                    bt_cfg, s.optimization, s.risk, load_artifact(str(s.model_artifact_path)),
                                    horizon=s.horizon, features=data["features"])
        except Exception as exc:
            bt_warning = f"Backtest could not run: {exc}"

    rows = []
    for strat in STRATEGIES:
        r = results[strat]
        row = {"Strategy": strat, "Feasible": bool(r["success"]), "Message": r["message"]}
        if r["success"]:
            st = r["stats"]
            row.update({k: st.get(k) for k in ("Expected_Return_20D", "Volatility_20D", "Sharpe_20D",
                                               "Expected_Return_Annualized", "Volatility_Annualized",
                                               "Sharpe_Annualized", "VaR_95_1D", "CVaR_95_1D",
                                               "VaR_95_20D", "CVaR_95_20D", "HHI", "Effective_N", "Max_Weight")})
        if backtest is not None:
            m = backtest["metrics"]
            sel = m[(m["Strategy"] == strat) & (m["Window"] == "selection")]
            row["Backtest_Sharpe_Selection"] = float(sel["Sharpe"].iloc[0]) if len(sel) else np.nan
        rows.append(row)
    comparison = pd.DataFrame(rows)
    rec = recommend_strategy(comparison, int(req.risk_tolerance), quant["ml_reliable"])
    chosen = rec["strategy"]
    if chosen is None:
        raise RuntimeError("No feasible portfolio strategy.")

    ref_prices = (data["cleaned"].sort_values("Date").groupby("Stock").tail(1).set_index("Stock")["Close"])
    ref_dates = (data["cleaned"].sort_values("Date").groupby("Stock").tail(1).set_index("Stock")["Date"])
    allocations, cash_left = {}, {}
    for strat in STRATEGIES:
        if results[strat]["success"]:
            tbl, cash = whole_share_allocation(results[strat]["weights"], ref_prices, float(req.investment_amount),
                                               float(req.max_allocation))
            tbl["Price_Date"] = tbl["Stock"].map(ref_dates).dt.date
            allocations[strat], cash_left[strat] = tbl, cash
    result = {"profile": profile.__dict__, "risk_free_20d": rf_h, "strategies": results, "comparison": rec["scores"],
            "recommended": chosen, "explanation": rec["explanation"], "score_weights": rec.get("weights_used"),
            "allocations": allocations, "remaining_cash": cash_left, "backtest": backtest,
            "warnings": [bt_warning] if bt_warning else []}

    if evidence and "scores" in evidence:
        from quantmesh.optimization.fundamental import adjust
        adjust(result,evidence,req,mu,sigma,ref_prices,ref_dates,quant["hist_returns"])
    return result
