"""End-to-end model development: initial training, baselines, purged-CV tuning, external-validation
selection, refit on train+validation, frozen evaluation on seen/unseen tests, eligibility and saving.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from quantmesh.config import get_settings
from quantmesh.data.pipeline import processed_dir, splits_dir
from quantmesh.database import db
from quantmesh.features.engineering import FEATURE_COLUMNS
from quantmesh.ml.metrics import regression_metrics
from quantmesh.ml.models import BASELINE_NAMES, DISPLAY_NAMES, MODEL_NAMES, build_model, feature_importance
from quantmesh.ml.registry import save_artifact
from quantmesh.ml.splits import SplitConfig, assert_no_leakage, make_splits, split_summary
from quantmesh.ml.tuning import randomized_search
from quantmesh.utils.logging import get_logger

log = get_logger(__name__)


def split_config() -> SplitConfig:
    s = get_settings()
    sp = s.raw["splits"]
    return SplitConfig(sp["train_end"], sp["validation_end"], sp["test_end"], list(sp["unseen_stocks"]),
                       s.raw["prediction"]["target_column"])


def load_ml_ready() -> pd.DataFrame:
    path = processed_dir() / "QuantMesh_ML_Ready_Dataset.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing. Run scripts/prepare_dataset.py first.")
    if not get_settings().is_demo:
        import json

        from quantmesh.data.provenance import digest, verify_snapshot
        inputs = json.loads((path.parent / "live_inputs.json").read_text())
        if inputs != {"snapshot": verify_snapshot(), "dataset": digest(path)}:
            raise ValueError("Live dataset changed. Repeat preparation before training.")
    return pd.read_csv(path, parse_dates=["Date", "Target_Date"])


def build_and_save_splits(df: pd.DataFrame | None = None) -> tuple[dict, list[str], pd.DataFrame]:
    cfg = split_config()
    df = load_ml_ready() if df is None else df
    splits = make_splits(df, cfg)
    checks = assert_no_leakage(splits, cfg)
    out = splits_dir()
    out.mkdir(parents=True, exist_ok=True)
    for k, v in splits.items():
        v.to_csv(out / f"{k}.csv", index=False)
    summary = split_summary(splits)
    summary.to_csv(out / "split_summary.csv", index=False)
    return splits, checks, summary


def _fit_eval(name: str, params: dict, train: pd.DataFrame, evals: dict[str, pd.DataFrame], target: str,
              rs: int) -> tuple[object, dict]:
    model = build_model(name, params, rs)
    t0 = time.perf_counter()
    model.fit(train[FEATURE_COLUMNS].to_numpy(), train[target].to_numpy())
    train_time = time.perf_counter() - t0
    res = {"train_time_s": train_time}
    for split_name, d in evals.items():
        t1 = time.perf_counter()
        pred = model.predict(d[FEATURE_COLUMNS].to_numpy())
        res[f"{split_name}_inference_time_s"] = time.perf_counter() - t1
        res[split_name] = regression_metrics(d[target].to_numpy(), pred, d)
    return model, res


def _eligible(model_m: dict, baselines: dict[str, dict], tol: float, min_ic: float) -> tuple[bool, str]:
    best_base = min(b["RMSE"] for b in baselines.values())
    ok_rmse = model_m["RMSE"] <= best_base * (1 + tol)
    ic = model_m.get("Rank_IC", float("nan"))
    ok_ic = (not np.isfinite(ic)) or ic >= min_ic
    reason = (f"RMSE {model_m['RMSE']:.5f} vs best baseline {best_base:.5f}"
              f" ({'ok' if ok_rmse else 'worse'}); Rank IC {ic:.4f} ({'ok' if ok_ic else 'below threshold'})")
    return bool(ok_rmse and ok_ic), reason


def train_all(quick: bool = False) -> dict:
    """Run the complete model development workflow. ``quick`` reduces tuning iterations (tests/demo)."""
    s = get_settings()
    mcfg = s.models
    rs = int(mcfg["random_state"])
    target = s.raw["prediction"]["target_column"]
    cfg = split_config()
    metrics_dir = s.metrics_dir
    metrics_dir.mkdir(parents=True, exist_ok=True)
    db.initialize_database()
    exp_id = datetime.now(timezone.utc).strftime("exp_%Y%m%dT%H%M%SZ")

    from quantmesh.data.provenance import verify_snapshot
    snapshot = None if s.is_demo else verify_snapshot()
    splits, checks, summary = build_and_save_splits()
    train, val = splits["train"], splits["validation"]
    if len(train) < 500 or len(val) < 100:
        raise ValueError(f"Insufficient data for training: train={len(train)}, validation={len(val)}")
    log.info("Splits:\n%s", summary.to_string(index=False))

    # 1) Initial models + baselines (train -> validation)
    comparison, initial_results = [], {}
    for name in MODEL_NAMES + BASELINE_NAMES:
        params = mcfg["initial_params"].get(name, {})
        _, res = _fit_eval(name, params, train, {"train": train, "validation": val}, target, rs)
        initial_results[name] = res
        comparison.append({"Model": DISPLAY_NAMES[name], "Key": name, "Stage": "initial", "Params": json.dumps(params),
                           **{f"Train_{k}": v for k, v in res["train"].items() if k in ("RMSE", "MAE", "R2")},
                           **{f"Val_{k}": v for k, v in res["validation"].items()},
                           "Train_Time_s": res["train_time_s"]})
        log.info("initial %-18s val RMSE=%.5f", name, res["validation"]["RMSE"])

    # 2) Purged expanding-window CV tuning on the training period only
    tuning_rows, tuned_params = [], {"linear_regression": {}}
    n_iter = 2 if quick else int(mcfg["tuning"]["n_iter"])
    for name in ["ridge", "random_forest", "xgboost", "lightgbm"]:
        out = randomized_search(name, mcfg["tuning"]["search_spaces"][name], mcfg["initial_params"][name], train,
                                FEATURE_COLUMNS, target, n_iter=n_iter, n_folds=int(mcfg["tuning"]["n_folds"]),
                                random_state=rs)
        tuned_params[name] = out["best_params"]
        for t in out["trials"]:
            tuning_rows.append({"Model": DISPLAY_NAMES[name], "Params": json.dumps(t["params"]),
                                "CV_RMSE": t["cv_rmse"], "Fold_RMSE": json.dumps([round(x, 6) for x in t["fold_rmse"]]),
                                "Seconds": t["seconds"], "Is_Best": t["params"] == out["best_params"],
                                "Is_Initial": t["params"] == out["initial_params"]})
        log.info("tuned %-18s best CV RMSE=%.5f (initial %.5f) in %.1fs", name, out["best_cv_rmse"],
                 out["initial_cv_rmse"], out["seconds"])
    pd.DataFrame(tuning_rows).to_csv(metrics_dir / "Hyperparameter_Tuning.csv", index=False)

    # 3) Tuned models on external validation
    tuned_results, importances = {}, {}
    for name in MODEL_NAMES:
        model, res = _fit_eval(name, tuned_params[name], train, {"train": train, "validation": val}, target, rs)
        tuned_results[name] = res
        candidates = s.models_dir / "candidates"
        candidates.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": model, "model_name": name, "feature_columns": FEATURE_COLUMNS,
                     "data_mode": s.data_mode, "snapshot_sha256": snapshot, "params": tuned_params[name],
                     "stage": "validation", "training_target_cutoff": cfg.train_end},
                    candidates / f"{name}.pkl", compress=3)
        importances[name] = feature_importance(model, name, FEATURE_COLUMNS)
        comparison.append({"Model": DISPLAY_NAMES[name], "Key": name, "Stage": "tuned",
                           "Params": json.dumps(tuned_params[name]),
                           **{f"Train_{k}": v for k, v in res["train"].items() if k in ("RMSE", "MAE", "R2")},
                           **{f"Val_{k}": v for k, v in res["validation"].items()},
                           "Train_Time_s": res["train_time_s"]})
    for name in BASELINE_NAMES:
        tuned_results[name] = initial_results[name]
    comp = pd.DataFrame(comparison)
    comp["Generalization_Gap_RMSE"] = comp["Val_RMSE"] - comp["Train_RMSE"]
    comp.to_csv(metrics_dir / "Model_Comparison.csv", index=False)
    imp_df = pd.DataFrame({DISPLAY_NAMES[k]: v for k, v in importances.items() if v}).rename_axis("Feature")
    imp_df.to_csv(metrics_dir / "Feature_Importance.csv")
    for row in comparison:
        db.execute("""INSERT INTO Model_Experiments (Experiment_Id, Model, Stage, Params, Train_RMSE, Validation_RMSE,
                      Validation_MAE, Validation_R2, Validation_Directional_Accuracy, Validation_Rank_IC,
                      Train_Time_Seconds) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                   (exp_id, row["Model"], row["Stage"], row["Params"], row.get("Train_RMSE"), row["Val_RMSE"],
                    row["Val_MAE"], row["Val_R2"], row["Val_Directional_Accuracy"], row.get("Val_Rank_IC"),
                    row["Train_Time_s"]))

    # 4) Selection by lowest external-validation RMSE (baselines are legitimate candidates)
    cand = {n: tuned_results[n]["validation"]["RMSE"] for n in MODEL_NAMES + BASELINE_NAMES}
    selected = min(cand, key=cand.get)
    base_val = {b: tuned_results[b]["validation"] for b in BASELINE_NAMES}
    sel_val = tuned_results[selected]["validation"]
    reason = (f"{DISPLAY_NAMES[selected]} has the lowest validation RMSE ({cand[selected]:.5f}). "
              f"Best baseline validation RMSE: {min(b['RMSE'] for b in base_val.values()):.5f}. "
              f"Directional accuracy {sel_val['Directional_Accuracy']:.3f}, Rank IC {sel_val.get('Rank_IC', float('nan')):.4f}.")
    if selected in BASELINE_NAMES:
        reason = (f"{DISPLAY_NAMES[selected]} had the lowest validation RMSE ({cand[selected]:.5f}). "
                  "Constant forecasts cannot rank stocks. Live estimates use the historical fallback.")
    log.info("Selected: %s", reason)

    # 5) Refit on all eligible train+validation rows, then freeze
    refit_df = pd.concat([train, val], ignore_index=True)
    refit_df = refit_df[refit_df["Target_Date"] < pd.Timestamp(cfg.validation_end)]
    final_model = build_model(selected, tuned_params.get(selected, {}), rs)
    t0 = time.perf_counter()
    final_model.fit(refit_df[FEATURE_COLUMNS].to_numpy(), refit_df[target].to_numpy())
    refit_time = time.perf_counter() - t0
    baselines_refit = {b: build_model(b).fit(refit_df[FEATURE_COLUMNS].to_numpy(), refit_df[target].to_numpy())
                       for b in BASELINE_NAMES}

    # 6) Frozen evaluation on seen and unseen test sets
    test_rows, company_rows, pred_frames, test_metrics, elig = [], [], [], {}, {}
    tol = float(mcfg["eligibility"]["rmse_tolerance"])
    min_ic = float(mcfg["eligibility"]["min_rank_ic"])
    for split_name, label in (("test_seen", "seen"), ("test_unseen", "unseen")):
        d = splits[split_name]
        if d.empty:
            elig[label], test_metrics[label] = False, None
            continue
        X, y = d[FEATURE_COLUMNS].to_numpy(), d[target].to_numpy()
        t1 = time.perf_counter()
        pred = final_model.predict(X)
        inf_time = time.perf_counter() - t1
        m = regression_metrics(y, pred, d)
        m["Inference_Time_s"] = inf_time
        base_m = {b: regression_metrics(y, mdl.predict(X), d) for b, mdl in baselines_refit.items()}
        if selected in BASELINE_NAMES:
            ok, why = False, "Selected model is a statistical baseline; deployment uses the statistical fallback."
        else:
            ok, why = _eligible(m, base_m, tol, min_ic)
        elig[label], elig[f"{label}_reason"] = ok, why
        test_metrics[label] = {"model": m, "baselines": base_m}
        for nm, mm in [(DISPLAY_NAMES[selected] + " (final)", m)] + [(DISPLAY_NAMES[b], bm) for b, bm in base_m.items()]:
            test_rows.append({"Dataset": split_name, "Model": nm, **mm})
        pf = d[["Date", "Stock", "Sector", "Target_Date"]].copy()
        pf["Actual"], pf["Prediction"], pf["Dataset"] = y, pred, split_name
        pred_frames.append(pf)
        for stock, g in pf.groupby("Stock"):
            cm = regression_metrics(g["Actual"], g["Prediction"])
            company_rows.append({"Stock": stock, "Sector": g["Sector"].iloc[0], "Dataset": split_name,
                                 "MAE": cm["MAE"], "RMSE": cm["RMSE"],
                                 "Directional_Accuracy": cm["Directional_Accuracy"], "N_Obs": cm["N_Obs"]})

    version = datetime.now(timezone.utc).strftime("v%Y%m%d%H%M%S")
    final_test = pd.DataFrame(test_rows)
    company = pd.DataFrame(company_rows)
    preds = pd.concat(pred_frames, ignore_index=True) if pred_frames else pd.DataFrame()
    eligibility_df = pd.DataFrame([
        {"Test_Set": "seen", "Eligible": elig.get("seen", False), "Reason": elig.get("seen_reason", "no data")},
        {"Test_Set": "unseen", "Eligible": elig.get("unseen", False), "Reason": elig.get("unseen_reason", "no data")}])
    final_test.to_csv(metrics_dir / "Final_Test_Results.csv", index=False)
    company.to_csv(metrics_dir / "Company_Wise_Performance.csv", index=False)
    preds.to_csv(metrics_dir / "All_Test_Predictions.csv", index=False)
    eligibility_df.to_csv(metrics_dir / "Model_Eligibility.csv", index=False)
    summary.to_csv(metrics_dir / "Split_Summary.csv", index=False)

    for r in test_rows:
        db.execute("""INSERT INTO Model_Test_Results (Model_Version, Model, Dataset, MAE, RMSE, R2,
                      Directional_Accuracy, Rank_IC, Rank_IC_Days, N_Obs) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                   (version, r["Model"], r["Dataset"], r["MAE"], r["RMSE"], r["R2"], r["Directional_Accuracy"],
                    r.get("Rank_IC"), r.get("Rank_IC_Days"), r["N_Obs"]))
    if not company.empty:
        db.append_df(company.assign(Model_Version=version), "Company_Wise_Performance")

    status = ("eligible" if elig.get("seen") else "not_eligible_use_fallback")
    artifact = {
        "model": final_model,
        "model_key": selected,
        "model_name": DISPLAY_NAMES[selected],
        "model_version": version,
        "data_mode": s.data_mode,
        "snapshot_sha256": snapshot,
        "feature_columns": list(FEATURE_COLUMNS),
        "target_column": target,
        "prediction_horizon": s.horizon,
        "training_stocks": sorted(refit_df["Stock"].unique().tolist()),
        "unseen_stocks": cfg.unseen_stocks,
        "training_date_range": [str(refit_df["Date"].min().date()), str(refit_df["Date"].max().date())],
        "training_target_cutoff": cfg.validation_end,
        "eligibility_known_from": cfg.test_end,
        "training_timestamp": datetime.now(timezone.utc).isoformat(),
        "params": tuned_params.get(selected, {}),
        "selection_reason": reason,
        "validation_metrics": sel_val,
        "test_metrics": test_metrics,
        "eligibility": {"seen": bool(elig.get("seen")), "unseen": bool(elig.get("unseen")),
                        "seen_reason": elig.get("seen_reason"), "unseen_reason": elig.get("unseen_reason")},
        "status": status,
        "pooled_training_mean": float(refit_df[target].mean()),
        "refit_time_s": refit_time,
        "preprocessing": "generate_features(stock_data, market_data); rows with any NaN feature excluded; "
                         "linear models standardise inside their sklearn Pipeline.",
        "leakage_checks": checks,
    }
    path = save_artifact(artifact)
    log.info("Saved model artifact to %s (status=%s)", path, status)
    return {"artifact_path": str(path), "selected": selected, "reason": reason, "eligibility": elig,
            "comparison": comp, "final_test": final_test, "split_summary": summary, "checks": checks}
