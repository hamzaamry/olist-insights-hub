"""Load the published result tables (dashboard_data/axeN/<name>.csv) into SQL Server as axeN_<name>.

Used by `docker compose up` (service `seed`) so a fresh machine gets the same database as the team
without running the notebooks. Safe to re-run: every table is replaced.
Never fails the stack: if the database is unreachable the dashboard still works from the CSV files.
"""
import os
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.types import UnicodeText

CSV_DIR = Path(os.getenv("OLIST_CSV_DIR", "dashboard_data"))
url = URL.create("mssql+pymssql", username=os.getenv("OLIST_SQL_USER", "sa"), password=os.environ["OLIST_SQL_PASSWORD"],
                 host=os.getenv("OLIST_SQL_SERVER", "sqlserver"), port=int(os.getenv("OLIST_SQL_PORT", "1433")),
                 database=os.getenv("OLIST_SQL_DATABASE", "olist_dashboard"))
engine = create_engine(url)

for attempt in range(10):        # db-init has created the database, but give the server a moment if it is still busy
    try:
        with engine.connect() as con:
            con.execute(text("SELECT 1"))
        break
    except Exception as e:
        print(f"waiting for SQL Server ({type(e).__name__})...", flush=True)
        time.sleep(3)
else:
    print("SQL Server not reachable: the dashboard will use the CSV files instead.")
    sys.exit(0)

files = sorted(CSV_DIR.glob("axe[1-6]/*.csv"))
if not files:
    print(f"No CSV files in {CSV_DIR.resolve()}/axeN/: nothing to load.")
    sys.exit(0)
with engine.begin() as con:
    for f in files:
        t = pd.read_csv(f)
        text_cols = {c: UnicodeText() for c in t.columns if not pd.api.types.is_numeric_dtype(t[c])}
        t.to_sql(f"{f.parent.name}_{f.stem}", con, if_exists="replace", index=False, chunksize=1000, dtype=text_cols)
print(f"Loaded {len(files)} result tables into {url.render_as_string(hide_password=True)}")
