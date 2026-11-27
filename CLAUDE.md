# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Olist (Brazilian e-commerce) ML course project. Six analysis "axes", one per team member, each a Jupyter notebook in `notebooks/` (`axe1_sarraK` customers, `axe2_hamza` prospects, `axe3_sarraM` delivery, `axe4_safwen` products, `axe5_marouen` seller risk, `axe6_tasnim` seller acquisition). Raw Olist CSVs are in `datasource/`. Results are published to a Streamlit dashboard (`app.py`) and Power BI (`powerbi.md`: design only, a .pbix can't be generated here). Git repo: github.com/hamzaamry/olist-insights-hub (public; `results/`, `datasource/` and `.env` are not versioned; `dashboard_data/` is, because Docker loads it). No tests, no linter.

## Commands

- Dependencies: `python3 -m venv .venv-linux && .venv-linux/bin/pip install -r requirements.txt` (direct deps only; the old full freeze is `requirements.freeze.old.txt`). `.venv/` is a Windows venv, ignore it. Kernel for notebooks: `.venv-linux/bin/python -m ipykernel install --user --name olist`.
- Run a notebook headless (from `notebooks/`): `../.venv-linux/bin/jupyter nbconvert --to notebook --execute --ExecutePreprocessor.kernel_name=olist --output-dir <tmp> axeN_x.ipynb` (3 to 20 min each).
- Never `pkill -f` a pattern that also matches your own shell command line.
- Dashboard: `docker compose up -d` runs SQL Server + `seed` (loads `dashboard_data/` with `load_results.py`) + the dashboard container (`Dockerfile`, pinned `requirements-dashboard.txt`, pymssql via `OLIST_SQL_DRIVER=pymssql`) on :8501; rebuild with `--build` after editing `app.py`. Outside Docker: `streamlit run app.py` (stop the container first, same port).
- Local SQL Server: `docker compose up -d` (also auto-creates the DB via the `db-init` service); `docker compose down -v` wipes data. `create_database.sql` is only for Express/Azure SQL or optional logins.
- Config: copy `.env.example` to `.env` (read by docker-compose, export cells and `app.py`; contains the SQL password, never commit/share it). Keys: `OLIST_SQL_SERVER/PORT/DATABASE/USER/PASSWORD/DRIVER/TRUST_CERT`, `OLIST_DB_URL` (full SQLAlchemy URL override), `OLIST_CSV_DIR`.

## Architecture: notebook → export cell → tables → generic dashboard

1. Each notebook's **last cell** is the matching `exports_cells/export_axeN.py` pasted in. It builds a dict `tables` of DataFrames from variables already in notebook memory, then writes (a) CSVs always and (b) SQL Server tables `axeN_<name>` (`if_exists="replace"`) if `.env` is configured. Edit the `.py` file and re-paste it into the notebook; they are not imported.
2. `app.py` is **schema-driven**: it discovers tables rather than hardcoding charts. Table names must match `TABLE_RE` (`axe[1-6]_kpis` or `axeN_(bar|line|scatter|table)_<name>`), and the prefix decides the renderer (`kpis`: columns kpi/value/unit; `bar`/`line`: first column = category/x, rest numeric; `scatter`: x, y, optional group; `table`). Adding a new table in an export cell needs no app change. Special views (model comparison with a reference/baseline row, forecast vs actual) are inferred from column/row names (`MODEL_METRICS`, `REFERENCE_ROW`).
3. Data source order in `app.py`: SQL Server if reachable and any `axeN_*` table exists, else CSV fallback. Results are cached 10 min (`st.cache_data`); the sidebar "Reload data" button clears it. Axis titles/owners live in the `AXES` dict. Look: theme in `.streamlit/config.toml` (restart the server after editing it), Plotly template `olist` + `CSS` block + `AXIS_COLOR` (one color per axis) in `app.py`; `?axis=N` opens an axis page.

CSVs live at `<OLIST_CSV_DIR>/axeN/<name>.csv` (absolute path in `.env`, because notebooks run from `notebooks/`). Derived notebook files go to `results/axeN/`, never into `datasource/`. If pyodbc/the ODBC driver is missing, export cells and the app fall back to CSV instead of failing. Without the system ODBC driver (no sudo, Streamlit Cloud), `OLIST_DB_URL=mssql+pymssql://...` works for both (tested).

After editing `exports_cells/export_axeN.py`, the pasted copy in the notebook's last cell must be refreshed (it is a verbatim copy, found by the header `EXPORT CELL - AXIS N`).

`OVERVIEW.md` is the plain-language explainer (numbers in it are copied from the exported KPIs: update them if results change); its images are `docs/diagrams/*.png`, exported from the `.excalidraw` files next to them.

`.history/` is an editor local-history folder (old copies of app/.env/sql); ignore it.
