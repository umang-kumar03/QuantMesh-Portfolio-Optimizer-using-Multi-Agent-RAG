from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend import charts
from frontend.formatting import pct
from frontend.state import demo_banner, metrics_file, result
from quantmesh.config import get_settings
from quantmesh.ml.registry import model_status


def render() -> None:
    demo_banner()
    st.title("Model Performance")
    s = get_settings()
    ms = model_status()
    sp = s.raw["splits"]
    st.markdown(f"**Target:** forward 20-trading-day return · **Training:** {s.raw['data']['start_date']} → {sp['train_end']} · "
                f"**Validation:** {sp['train_end']} → {sp['validation_end']} · **Seen & unseen test:** "
                f"{sp['validation_end']} → {sp['test_end']} · **Unseen holdouts:** "
                f"{', '.join(x.replace('.NS', '') for x in sp['unseen_stocks'])}")
    if not ms["trained"]:
        st.warning(ms["message"])
    else:
        st.success(f"Trained artifact: **{ms['model_name']}** · version {ms['model_version']} · trained "
                   f"{ms['trained_at'][:19]} on **{ms['data_mode']}** data · status `{ms['status']}`")
        el = ms["eligibility"]
        st.markdown(f"**Seen-stock eligibility:** {'✅' if el['seen'] else '❌'} {el.get('seen_reason') or ''}  \n"
                    f"**Unseen-stock eligibility:** {'✅' if el['unseen'] else '❌'} {el.get('unseen_reason') or ''}")

    comp = metrics_file("Model_Comparison.csv")
    if comp is not None:
        st.subheader("Model comparison: 5 models + 2 statistical baselines")
        stage = st.radio("Stage", ["tuned", "initial"], horizontal=True)
        view = comp[(comp["Stage"] == stage) | comp["Key"].isin(["zero_return", "historical_mean"])].drop_duplicates("Model")
        cols = ["Model", "Train_RMSE", "Val_RMSE", "Val_MAE", "Val_R2", "Val_Directional_Accuracy", "Val_Rank_IC",
                "Generalization_Gap_RMSE", "Train_Time_s"]
        st.dataframe(view[cols], width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        c1.plotly_chart(charts.grouped_bar(view, "Model", ["Train_RMSE", "Val_RMSE"], "RMSE: training vs validation"),
                        width="stretch")
        c2.plotly_chart(charts.bar(view["Model"], view["Train_Time_s"], "Training time", "seconds"), width="stretch")
        st.caption("Low or negative R² is normal for 20-day return forecasting and is reported as computed.")
        if ms["trained"]:
            st.info(f"**Selection reason:** {ms.get('selection_reason', '')}")
    else:
        st.info("Evaluation files appear here after `python scripts/train_models.py`. Nothing is shown until then.")

    audit = metrics_file("Candidate_Audit.csv")
    if audit is not None:
        st.subheader("Frozen candidates on held-out data")
        st.caption("The five training-only models were scored after selection. Test scores do not change the selection.")
        st.dataframe(audit, width="stretch", hide_index=True)
        st.bar_chart(audit.pivot(index="Model", columns="Dataset", values="RMSE"), stack=False)

    tun = metrics_file("Hyperparameter_Tuning.csv")
    if tun is not None:
        with st.expander("Hyperparameter tuning (purged expanding-window CV, negative RMSE objective)"):
            st.dataframe(tun, width="stretch", hide_index=True)

    imp = metrics_file("Feature_Importance.csv")
    if imp is not None:
        st.subheader("Feature importance")
        model_col = st.selectbox("Model", [c for c in imp.columns if c != "Feature"])
        v = imp[["Feature", model_col]].sort_values(model_col, ascending=False)
        st.plotly_chart(charts.bar(v["Feature"], v[model_col], f"{model_col} — normalised importance"),
                        width="stretch")

    test = metrics_file("Final_Test_Results.csv")
    preds = metrics_file("All_Test_Predictions.csv")
    if test is not None:
        st.subheader("Frozen final-model test results (seen vs unseen)")
        st.dataframe(test, width="stretch", hide_index=True)
        if preds is not None and len(preds):
            c1, c2 = st.columns(2)
            c1.plotly_chart(charts.actual_vs_pred(preds[preds["Dataset"] == "test_seen"], "Actual vs predicted — seen"),
                            width="stretch")
            if (preds["Dataset"] == "test_unseen").any():
                c2.plotly_chart(charts.actual_vs_pred(preds[preds["Dataset"] == "test_unseen"], "Actual vs predicted — unseen"),
                                width="stretch")
            res = preds.assign(Residual=preds["Actual"] - preds["Prediction"])
            st.plotly_chart(charts.histogram({d: g["Residual"] for d, g in res.groupby("Dataset")}, "Residual distribution",
                                             "Actual − predicted"), width="stretch")
    comp_w = metrics_file("Company_Wise_Performance.csv")
    if comp_w is not None:
        with st.expander("Company-wise and sector-wise test performance"):
            st.dataframe(comp_w, width="stretch", hide_index=True)
            st.dataframe(comp_w.groupby(["Dataset", "Sector"])[["MAE", "RMSE", "Directional_Accuracy"]].mean().reset_index(),
                         width="stretch", hide_index=True)

    st.subheader("Current portfolio forecasts")
    r = result()
    if r is None:
        st.info("Run an analysis to see forecasts for your stocks.")
        return
    pr = r["quant"]["predictions"]
    st.dataframe(pd.DataFrame({"Stock": pr["Stock"], "Expected 20-day return": pr["Expected_Return_20D"].map(pct),
                               "Model used": pr["Method"], "Seen / unseen": pr["Seen_Status"],
                               "Reliability warning": pr["Warning"]}), width="stretch", hide_index=True)
    st.caption("Retraining is not exposed in the app. Use the reproducible scripts locally.")
