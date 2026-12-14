"""Run a standalone walk-forward backtest for a set of stocks and print/save the metrics."""
import argparse

from _bootstrap import apply_mode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--stocks", nargs="+", default=["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ITC.NS"])
parser.add_argument("--risk-tolerance", type=int, default=50)
parser.add_argument("--max-allocation", type=float, default=30)
parser.add_argument("--years", type=int, default=5, choices=[1, 2, 3, 5])
parser.add_argument("--synthetic-demo", action="store_true")
args = parser.parse_args()
apply_mode(args.synthetic_demo)

from quantmesh.backtesting.engine import run_backtest  # noqa: E402
from quantmesh.config import get_settings  # noqa: E402
from quantmesh.ml.registry import load_artifact  # noqa: E402
from quantmesh.optimization.risk_profile import risk_profile  # noqa: E402
from quantmesh.services.steps import AnalysisRequest, data_step, validate_request  # noqa: E402

s = get_settings()
req, _ = validate_request(AnalysisRequest(stocks=args.stocks, period_years=args.years,
                                          risk_tolerance=args.risk_tolerance, max_allocation=args.max_allocation))
d = data_step(req)
bt = run_backtest(d["cleaned"], d["market"], req.max_allocation, risk_profile(req.risk_tolerance).risk_aversion,
                  s.backtesting, s.optimization, s.risk, load_artifact(str(s.model_artifact_path)),
                  features=d["features"])
print("Period:", bt["period"])
cols = ["Strategy", "Window", "Total_Return", "CAGR", "Annual_Volatility", "Sharpe", "Sortino", "Max_Drawdown",
        "Transaction_Costs", "Final_Value"]
print(bt["metrics"][cols].to_string(index=False, float_format=lambda x: f"{x:,.4f}"))
out = s.metrics_dir / "Backtest_Metrics.csv"
out.parent.mkdir(parents=True, exist_ok=True)
bt["metrics"].to_csv(out, index=False)
bt["values"].to_csv(s.metrics_dir / "Backtest_Equity_Curves.csv")
print("Saved", out)
