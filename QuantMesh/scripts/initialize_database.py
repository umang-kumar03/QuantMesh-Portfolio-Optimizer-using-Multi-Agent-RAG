"""Create the QuantMesh SQLite database (tables, views, indexes, Stock_Master seed)."""
import argparse

from _bootstrap import apply_mode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--synthetic-demo", action="store_true", help="Initialise the separate synthetic demo database")
args = parser.parse_args()
apply_mode(args.synthetic_demo)

from quantmesh.database.db import initialize_database, query_df  # noqa: E402

path = initialize_database()
tables = query_df("SELECT type, name FROM sqlite_master WHERE type IN ('table','view') ORDER BY type, name")
print(f"Database ready: {path}")
print(tables.to_string(index=False))
