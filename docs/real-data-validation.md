# Validate QuantMesh with historical prices

This walkthrough uses the 2018 portion of `tsibbledata::gafa_stock`, a historical
Yahoo Finance snapshot distributed by tsibbledata. The supplied Aethereal S&P 500
catalog was inaccessible from the Cloud environment. The snapshot is a separate,
documented source with an explicit `Adj_Close` field.

- [Pinned input CSV](https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/f58caff6458204b33c44ef35976e555b316af5c4/csv/tsibbledata/gafa_stock.csv)
- [Upstream dataset description](https://tsibbledata.tidyverts.org/reference/gafa_stock.html)
- [Package license declaration](https://github.com/tidyverts/tsibbledata/blob/master/DESCRIPTION)
- [Yahoo terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html)

The R package declares GPL-3. Its dataset description attributes the historical
quotes to Yahoo Finance and gives no separate market-data redistribution grant.
The repository provides the preparation script and pins the published input.
It leaves the generated quotes out of Git and CI. Review the provider terms
before redistributing the file or using it commercially.

## Prepare the upload

From the checkout, with the project development environment active:

```sh
curl -fL 'https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/f58caff6458204b33c44ef35976e555b316af5c4/csv/tsibbledata/gafa_stock.csv' -o /tmp/gafa_stock.csv
python scripts/prepare-gafa-history.py /tmp/gafa_stock.csv /tmp/gafa-adjusted-2018.csv
QUANTMESH_REAL_DATA_CSV=/tmp/gafa-adjusted-2018.csv python -m pytest -q tests/test_real_history.py
```

The script verifies the source checksum, uses the published adjusted-close
values, pivots by symbol and sorts trading dates. Duplicate symbol/date
observations or missing prices fail validation. The output has 251 complete
USD trading observations from **2018-01-02 through 2018-12-31**, in 13,962
bytes. The header is `Date,AAPL,AMZN,FB,GOOG`. The dates are ISO
`YYYY-MM-DD`, in ascending order with one row per session. `FB` is the ticker
in the snapshot. The first two lines are:

```csv
Date,AAPL,AMZN,FB,GOOG
2018-01-02,168.98732,1189.01001,181.419998,1065
```

The generated CSV SHA-256 is
`ec8884d9323ad09692af3761e14f2748087d8ba3b7e2803b812a527f59d3eacc`.

## Run the dashboard

Start the [private local app](../README.md#quick-start-private-local-demo).
Choose **Upload CSV** and load the prepared file. Keep the defaults of 70%
training, 60% maximum asset weight, 3% annual risk-free rate, 10 bps initial
cost and $100,000 initial capital. Run both optimization objectives. The
training period ends on **2018-09-12** and the 75-return holdout begins
**2018-09-13**.

| Optimized holdout | Total return | CAGR | Volatility | Sharpe | Max drawdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Minimum variance | -23.31% | -59.00% | 37.86% | -2.243 | -30.80% |
| Maximum Sharpe | -26.15% | -63.88% | 44.05% | -2.159 | -33.85% |

Minimum-variance weights were approximately 47.67% AAPL, 26.51% AMZN,
4.51% FB and 21.31% GOOG. Maximum Sharpe allocated 40% to AAPL and 60%
to AMZN. Both sums were 100%. Altering the holdout prices left the fitted
weights unchanged. The acceptance test independently checks the reported
metrics and the correlation and drawdown plot values, verifies methodology
citations and CSV/JSON export payloads, and saves and reopens the journal.
The default offline test suite skips the two historical cases unless the
prepared upload path is provided. It always exercises malformed CSV input.

The full local run passed 242 tests with Python 3.12, disposable PostgreSQL 17,
and the historical fixture enabled. A Chromium run exercised the actual file
uploader, both objectives, risk plots, methodology, all three downloads and
journal persistence after reload in private SQLite mode.

This is a four-stock, single-year workflow check. The illustrative stock
selection and short holdout limit generalization. The source snapshot
may differ from later revisions. Annualizing a 75-return holdout can amplify
its losses. CSV ingestion retains the app's unverified-upload provenance.
The validation uses deterministic research agents and needs no LLM key.
