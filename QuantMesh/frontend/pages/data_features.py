from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.components import cards
from frontend.state import demo_banner, need_result
from quantmesh.data.quality import quality_report_frame
from quantmesh.features.engineering import FEATURE_COLUMNS, FEATURE_DESCRIPTIONS


def render() -> None:
    demo_banner()
    st.title("Data & Features")
    st.caption("Transparency view of what the backend did automatically — no manual preprocessing required.")
    r = need_result("data and features")
    if r is None:
        return
    d = r["data"]
    q = d["quality"]
    cards([("Raw records", f"{q['raw_records']:,}"), ("Cleaned records", f"{q['cleaned_records']:,}"),
           ("Engineered features", str(len(FEATURE_COLUMNS))), ("Latest data date", d["latest_date"])])
    st.write("")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Data source:** {', '.join(d['data_sources'])}  \n**Selected stocks:** {', '.join(d['stocks'])}  \n"
                    f"**Excluded:** {', '.join(d['excluded']) or 'none'}  \n**Window:** {d['start']} → {d['end']} (exclusive, "
                    "includes warm-up for rolling features)")
        m = d["benchmark_match"]
        st.markdown(f"**SQL integration:** stored in `Stock_Prices`, LEFT JOIN with Nifty 50 → "
                    f"{m['matched_rows']:,} matched / {m['unmatched_rows']:,} unmatched rows")
        st.markdown(f"**Missing values:** {sum(q['missing_values'].values()) if q['missing_values'] else 0} · "
                    f"**Duplicates removed:** {q['duplicate_records']} · **Invalid removed:** {q['invalid_records']} · "
                    f"**Extreme returns flagged (kept):** {q['flagged_extreme_returns']}")
    with c2:
        st.markdown("**Backend steps completed**")
        for i, step in enumerate(d["steps_completed"], 1):
            st.markdown(f"{i}. {step} ✓")
    st.subheader("Download status")
    st.dataframe(d["downloads"], width="stretch", hide_index=True)
    st.subheader("Data quality report")
    st.dataframe(quality_report_frame(q), width="stretch", hide_index=True)
    st.subheader("Feature readiness per stock")
    st.dataframe(d["readiness"], width="stretch", hide_index=True)

    t1, t2, t3, t4 = st.tabs(["Raw data", "Cleaned data", "Engineered features", "Feature descriptions"])
    with t1:
        st.dataframe(d["raw"].tail(200), width="stretch", hide_index=True)
        st.download_button("Download raw CSV", d["raw"].to_csv(index=False), "raw_data.csv", "text/csv")
    with t2:
        st.dataframe(d["cleaned"].tail(200), width="stretch", hide_index=True)
        st.download_button("Download cleaned CSV", d["cleaned"].to_csv(index=False), "cleaned_data.csv", "text/csv")
    with t3:
        f = d["features"][["Date", "Stock"] + FEATURE_COLUMNS]
        st.dataframe(f.dropna().tail(200), width="stretch", hide_index=True)
        st.download_button("Download features CSV", f.to_csv(index=False), "features.csv", "text/csv")
    with t4:
        st.dataframe(pd.DataFrame({"Feature": list(FEATURE_DESCRIPTIONS), "Definition": list(FEATURE_DESCRIPTIONS.values())}),
                     width="stretch", hide_index=True)
    for w in d["warnings"]:
        st.warning(w)
