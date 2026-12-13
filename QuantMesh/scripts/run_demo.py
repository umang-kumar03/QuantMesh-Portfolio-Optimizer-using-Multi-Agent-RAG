"""Run the end-to-end demonstration scenario from the project brief (risk tolerance 27 / 50 / 85) and
the edge cases, printing actual results. Writes the PDF report of the 50% run to artifacts/reports/."""
import argparse

from _bootstrap import apply_mode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--synthetic-demo", action="store_true")
args = parser.parse_args()
apply_mode(args.synthetic_demo)

from quantmesh.config import get_settings  # noqa: E402
from quantmesh.reports.exports import build_pdf_report  # noqa: E402
from quantmesh.services.analysis import run_analysis  # noqa: E402
from quantmesh.services.steps import AnalysisRequest  # noqa: E402

STOCKS = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ITC.NS"]
s = get_settings()
print(f"Data mode: {s.data_mode}\n")
for tol in (27, 50, 85):
    r = run_analysis(AnalysisRequest(investment_amount=1_000_000, stocks=STOCKS, period_years=5, risk_tolerance=tol,
                                     max_allocation=30, enable_backtest=True, enable_rag=False))
    if r["status"] != "completed":
        print(f"[{tol}%] FAILED: {r['error']}")
        continue
    p = r["portfolio"]
    print(f"[{tol}%] profile={p['profile']['name']} lambda={p['profile']['risk_aversion']:.3f} recommended={p['recommended']}")
    mv = p["strategies"]["Mean-Variance"]["weights"].round(3).to_dict()
    print(f"       Mean-Variance weights: {mv}")
    alloc = p["allocations"][p["recommended"]][["Stock", "Target_Weight", "Target_Amount", "Shares"]]
    print(alloc.to_string(index=False, float_format=lambda x: f"{x:,.3f}"))
    print(f"       remaining cash: {p['remaining_cash'][p['recommended']]:,.2f}\n")
    if tol == 50:
        out = s.path("reports_dir") / f"QuantMesh_Report_{r['analysis_id']}.pdf"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(build_pdf_report(r))
        print(f"       PDF report: {out}\n")

cases = {
    "Unseen company (WIPRO) + custom (TITAN)": AnalysisRequest(stocks=["WIPRO.NS", "TITAN.NS", "TCS.NS", "ITC.NS"], max_allocation=40),
    "Infeasible max allocation (5 x 15%)": AnalysisRequest(stocks=STOCKS, max_allocation=15),
}
for name, req in cases.items():
    r = run_analysis(req)
    print(f"{name}: {r['status']}" + (f" — {r['error']}" if r["error"] else ""))
    if r["status"] == "completed":
        print(r["quant"]["predictions"][["Stock", "Seen_Status", "Method"]].to_string(index=False))
