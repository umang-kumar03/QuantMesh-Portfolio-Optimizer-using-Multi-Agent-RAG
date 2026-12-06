"""Run reproducible allocation and walk-forward comparisons on aligned historical CSV."""
import argparse
from pathlib import Path

import pandas as pd

from quantmesh.data import read_csv
from quantmesh.experiments import evaluate
from quantmesh.optimization import STRATEGIES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    prices = read_csv(args.csv.read_bytes())
    if len(prices) < 756 or len(prices.columns) < 8:
        parser.error("Use at least 756 aligned observations and eight assets.")
    print(f"{len(prices)} daily samples, {prices.index[0].date()} to {prices.index[-1].date()}")
    metrics = []
    names = ["CAGR", "Volatility", "Sharpe", "Max drawdown", "Daily historical VaR 95%",
             "Daily historical CVaR 95%"]
    comparisons = [(strategy, "None") for strategy in STRATEGIES]
    comparisons += [("Minimum variance", frequency) for frequency in ("Monthly", "Quarterly")]
    for strategy, frequency in comparisons:
        run = evaluate(prices, strategy, cap=.35, frequency=frequency)
        label = f"{strategy} ({frequency})"
        metrics.append(run.metrics.loc[names, "Optimized"].rename(label))
        print(f"{label}: {run.returns.index[0].date()} to {run.returns.index[-1].date()}, "
              f"{len(run.trades)} allocations, aggregate turnover {run.trades.Turnover.sum():.4f}")
    metrics.append(run.metrics.loc[names, "Equal weight"].rename("Equal weight benchmark"))
    print(pd.DataFrame(metrics).round(5).to_string())


if __name__ == "__main__":
    main()
