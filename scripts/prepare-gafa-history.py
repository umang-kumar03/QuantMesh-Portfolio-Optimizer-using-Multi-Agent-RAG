"""Extract the documented GAFA validation CSV from the pinned Rdatasets snapshot."""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path

import pandas as pd

from quantmesh.data import read_csv

SOURCE_SHA256 = "67aaa90ce6ab3cb2832b2658f50af5a9ff700810fa79c688178aec7a0b49bdfb"
SYMBOLS = ["AAPL", "AMZN", "FB", "GOOG"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pinned gafa_stock.csv downloaded from Rdatasets")
    parser.add_argument("output", type=Path, help="Destination for the QuantMesh upload CSV")
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        parser.error("Source checksum differs from the pinned GAFA snapshot.")

    source = pd.read_csv(BytesIO(raw), usecols=["Date", "Symbol", "Adj_Close"],
                         dtype={"Adj_Close": str})
    selected = source.loc[source["Symbol"].isin(SYMBOLS)
                          & source["Date"].between("2018-01-01", "2018-12-31")]
    prices = selected.pivot(index="Date", columns="Symbol", values="Adj_Close")
    upload = prices.loc[:, SYMBOLS].sort_index().to_csv(lineterminator="\n").encode()
    read_csv(upload)
    with args.output.open("xb") as output:
        output.write(upload)


if __name__ == "__main__":
    main()
