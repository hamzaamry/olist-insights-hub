# Olist ML project: 6 axes, one database, one dashboard

> **New to the project? Read [OVERVIEW.md](OVERVIEW.md) first**: the whole project explained in simple words,
> with diagrams. This README is the technical reference (setup, deployment, troubleshooting).

Each axis is a notebook in `notebooks/`. The last cell of every notebook (the export cell, source in
`exports_cells/`) writes its results to SQL Server tables `axeN_<name>` and to CSV files. `app.py` (Streamlit)
and Power BI (`powerbi.md`) read them.

## Quick start: the dashboard in one command

You only need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS) or Docker Engine (Linux).

```bash
git clone https://github.com/hamzaamry/olist-insights-hub.git
cd olist-insights-hub
docker compose up -d
```

Wait about 3 minutes the first time (it downloads SQL Server and builds the dashboard), then open
**<http://localhost:8501>**. You get the same dashboard as the team: SQL Server with the 134 result tables
(loaded from `dashboard_data/`), every page and chart. No Python, no driver, no `.env` needed.

| Command | What it does |
|---|---|
| `docker compose ps` | status: `olist-sqlserver` healthy, `olist-dashboard` up |
| `docker compose logs seed` | shows `Loaded 134 result tables` |
| `docker compose down` | stop (data kept) |
| `docker compose up -d --build` | restart after pulling new code or new results |
| `docker compose down -v` | stop and delete the database |

Apple Silicon Macs: SQL Server runs emulated; in Docker Desktop turn on *Settings → General → Use Rosetta*.
Port 8501 or 1433 already taken: set `OLIST_APP_PORT=8502` or `OLIST_SQL_PORT=1434` in a `.env` file.

To change the analysis you still run the notebooks (setup below); their export cells write to the same
database, and the dashboard shows the new numbers after "Reload data".

| Axis | Notebook | Owner | Question |
|---|---|---|---|
| 1 | `axe1_sarraK` | Sarra Khelifi | Customer segments and repurchase |
| 2 | `axe2_hamza` | Hamza Amri | Which prospects convert |
| 3 | `axe3_sarraM` | Sarra Mannai | Late deliveries and delivery time |
| 4 | `axe4_safwen` | Safwen El Mastouri | Product demand forecast, clusters, recommendations |
| 5 | `axe5_marouen` | Marouen Elaoued | Seller risk score |
| 6 | `axe6_tasnim` | Tasnim Bouteraa | Lead conversion and new-seller risk |

## Project tree

```
ML/
├── notebooks/                 axe1_sarraK.ipynb ... axe6_tasnim.ipynb (run from this folder, they read ../datasource)
├── exports_cells/             export_axe1.py ... export_axe6.py = the last cell of each notebook
│                              (edit here, then re-paste into the notebook: they are not imported)
├── datasource/                raw Olist CSVs (not versioned, never written to)
├── results/axe1..axe6/        derived files from the notebooks (prepared data, figures)
├── dashboard_data/axe1..axe6/ CSV copy of every result table (versioned: it is what `docker compose up` loads)
├── app.py                     Streamlit dashboard: Overview + one page per axis
├── .streamlit/config.toml     dashboard theme (colors, font, dark sidebar)
├── powerbi.md                 Power BI design: queries, relationships, DAX measures, pages
├── OVERVIEW.md                plain-language explainer for the whole group
├── docs/diagrams/             Excalidraw diagrams (.excalidraw = editable source, .png = image used in OVERVIEW.md)
├── docker-compose.yml         SQL Server 2022 + database creation + results loading + dashboard (one command)
├── Dockerfile                 dashboard image (requirements-dashboard.txt = its exact package versions)
├── load_results.py            loads dashboard_data/ into SQL Server (run by `docker compose up`)
├── create_database.sql        database for Express / Azure SQL, export checks, optional logins
├── requirements.txt           direct Python dependencies (requirements.freeze.old.txt = old full freeze)
├── .env.example               settings template: copy to .env (never commit .env)
├── .gitignore
├── CLAUDE.md                  notes for Claude Code
└── README.md
```

## Data contract

Every export cell builds a dict `tables`; each entry becomes the SQL table `axeN_<name>` (replaced on re-run)
and the file `dashboard_data/axeN/<name>.csv`. The prefix decides how the dashboard draws it:

| Name | Columns | Drawn as |
|---|---|---|
| `kpis` | `kpi, value, unit` | number cards |
| `bar_<name>` | first = category, others numeric | bar chart |
| `line_<name>` | first = x, others numeric | line chart |
| `scatter_<name>` | `x, y`, optional `group` (≤ ~15k rows) | scatter plot |
| `table_<name>` | any | table |

Only results are exported (KPIs, profiles, importances, samples), never the raw data.
Adding a chart = adding a table with one of these prefixes; `app.py` finds it by itself.

## Setup (numbered steps)

1. **Python 3.11+ and the packages**
   - Linux/macOS: `python3 -m venv .venv-linux && .venv-linux/bin/pip install -r requirements.txt`
   - Windows: `python -m venv .venv` then `.venv\Scripts\pip install -r requirements.txt`
   - Jupyter kernel: `.venv-linux/bin/python -m ipykernel install --user --name olist`
2. **Raw data**: put the 9 Olist CSVs (Kaggle "Brazilian E-Commerce Public Dataset by Olist" + "Marketing Funnel by
   Olist") in `datasource/`.
3. **Settings**: `cp .env.example .env`, then
   - set `OLIST_SQL_PASSWORD` (8+ chars, upper + lower + digits, none of `$ " ' #` or space);
   - set `OLIST_CSV_DIR` to the **absolute** path of `dashboard_data/`.
4. **Database driver**: choose one.
   - **A. Microsoft ODBC driver** (needs admin rights). Ubuntu/Debian:
     ```bash
     curl -sSL -O https://packages.microsoft.com/config/ubuntu/$(. /etc/os-release; echo $VERSION_ID)/packages-microsoft-prod.deb
     sudo dpkg -i packages-microsoft-prod.deb && rm packages-microsoft-prod.deb
     sudo apt-get update && sudo ACCEPT_EULA=Y apt-get install -y msodbcsql18 unixodbc
     odbcinst -q -d     # must list [ODBC Driver 18 for SQL Server]
     ```
     Windows/macOS: install "ODBC Driver 18 for SQL Server" from
     <https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server>.
   - **B. No admin rights**: nothing to install (`pymssql` comes with `requirements.txt`). In `.env`, set
     `OLIST_DB_URL=mssql+pymssql://sa:<password>@localhost:1433/olist_dashboard` (URL-encode special characters).
   - Without any driver, everything still works through the CSV files.
5. **SQL Server**: `docker compose up -d`, then wait until `docker compose ps` shows `healthy` (the first start
   downloads a ~1.5 GB image). The `db-init` service creates the database `olist_dashboard`.
   `docker compose down` stops it and keeps the data; `docker compose down -v` deletes the data.
   - Without Docker: SQL Server Express (Windows) or Azure SQL, then run `create_database.sql` (part 1).
6. **Run each notebook top to bottom** (Run All, kernel `olist`). The last cell prints one line per table and
   `SQL : N tables written`. Headless:
   `cd notebooks && OMP_NUM_THREADS=4 ../.venv-linux/bin/jupyter nbconvert --to notebook --execute --ExecutePreprocessor.kernel_name=olist --output-dir /tmp/run axe3_sarraM.ipynb`
   (3 to 20 min each; run them one or two at a time, not all six at once).
7. **Check the database**: run part 2 of `create_database.sql` (one row per table, 6 axes expected), e.g.
   `docker cp create_database.sql olist-sqlserver:/tmp/ && docker exec -it olist-sqlserver /opt/mssql-tools18/bin/sqlcmd -C -S localhost -U sa -i /tmp/create_database.sql`
8. **Dashboard**: `docker compose up -d` already runs it at <http://localhost:8501>; to run it outside Docker instead: `streamlit run app.py`. The sidebar shows the source in use
   ("SQL Server database (134 tables)" or the CSV fallback) and a "Reload data" button (data is cached 10 min).
9. **Power BI** (optional, Windows): follow `powerbi.md`.

## What each team member does

- Owns one notebook and its export cell. After changing the analysis: Run All, check that the export cell lists
  your tables with no `SKIPPED` line, then open the dashboard page of your axis.
- When the export cell needs a variable you renamed: edit `exports_cells/export_axeN.py` first, then paste it
  over the notebook's last cell (header `EXPORT CELL - AXIS N`).
- Never commit `.env` or `datasource/`. Do commit `dashboard_data/` after re-running your notebook: it is what everyone else's `docker compose up` shows. Never write into `datasource/`; use `results/axeN/`.
- Run notebooks in one kernel, in order. Do not reuse a variable name from an earlier section for something else.
- One person (the integrator) runs the SQL Server and the dashboard; the others can send their
  `dashboard_data/axeN/` folder if they cannot reach that server.

## Deployment

| Where the code runs | What changes |
|---|---|
| **Your machine + Docker** (default) | Nothing: steps above. |
| **Google Colab** | Colab runs on a Google server and **cannot reach `localhost`** on your PC. Either run the notebook locally, or let the export cell write CSVs in Colab (no `OLIST_SQL_*` set) and copy `dashboard_data/axeN/` to the integrator's machine, who loads them with the local export (or just uses the CSV fallback). A cloud database (Azure SQL) also works from Colab: set the variables with `os.environ[...]` in a cell, never in the notebook text you share. |
| **Teammates on the same network** | They set `OLIST_SQL_SERVER=<integrator's IP>`; the integrator opens TCP 1433 in the firewall (Windows: "Inbound rule", Ubuntu: `sudo ufw allow 1433/tcp`). Prefer the `olist_writer` login (part 3 of `create_database.sql`) to sharing `sa`. |
| **Streamlit Community Cloud** | It cannot reach your PC either. Two options: **(a) CSV only**, the simplest: un-ignore `dashboard_data/` (results only, ~2 MB) and set `OLIST_CSV_DIR = "dashboard_data"` in the app's secrets. **(b) Azure SQL**: create a database in Azure (free tier), allow Azure services in its firewall, run the notebooks with `.env` pointing to it, then in *App settings → Secrets* paste `OLIST_DB_URL = "mssql+pymssql://olist_reader:<password>@<server>.database.windows.net:1433/olist_dashboard"`. The Microsoft ODBC driver cannot be installed there, which is why the URL uses `pymssql`. |
| **Power BI Service** (publishing a report) | Azure SQL refreshes directly; a local Docker database needs the on-premises data gateway on the integrator's PC. |

`app.py` reads Streamlit secrets first, then environment variables and `.env`, so the same code runs everywhere.

## Troubleshooting

| Error | Cause / fix |
|---|---|
| `libodbc.so.2: cannot open shared object file` | `unixodbc` missing: step 4A, or use option 4B |
| `Can't open lib 'ODBC Driver 18 for SQL Server'` | driver missing, or `OLIST_SQL_DRIVER` differs from the installed name (`odbcinst -q -d`; older machines have `ODBC Driver 17 for SQL Server`) |
| `SSL Provider: certificate verify failed` | local Docker/Express uses a self-signed certificate: `OLIST_SQL_TRUST_CERT=yes`. Azure SQL: `no` |
| `Login failed for user 'sa'` | password in `.env` differs from the one the Docker volume was created with: `docker compose down -v`, then `up -d` |
| `Login timeout expired` / `TCP Provider: Error code 0x2749` | server not started or not healthy yet (`docker compose ps`), wrong port, or firewall blocking 1433 from another machine |
| `port is already allocated` on `docker compose up` | another SQL Server uses 1433: set `OLIST_SQL_PORT=1434` in `.env` |
| Container exits right after start | password too weak for SQL Server's policy: `docker compose logs sqlserver` |
| Colab: `Connection refused` to `localhost` | expected: Colab cannot see your PC (see Deployment) |
| `pymssql ... Adaptive Server connection failed` | wrong host/port/password in `OLIST_DB_URL`, or `@`/`:` in the password not URL-encoded |
| Export cell prints `SQL : FAILED` | the CSVs were still written; read the message, fix the connection, re-run only the last cell |
| Export cell prints `SKIPPED` | a variable it needs is missing: run the notebook from the top (Run All) |
| Dashboard: "Database not reachable, using CSV files" | server down or wrong settings; the CSV fallback is shown meanwhile |
| Dashboard is empty | no `axeN_*` tables and no CSVs in `OLIST_CSV_DIR`: run the export cells, check that the path is absolute |
| Dashboard shows old numbers | cache: click "Reload data" in the sidebar |
| Notebooks run for 40+ minutes | several notebooks running at once fight over CPU threads: run them one or two at a time, with `OMP_NUM_THREADS=4` |
| `.env` or a password was committed | change the password (`ALTER LOGIN sa WITH PASSWORD = '...'`, update `.env`), then remove the file from history; deleting it in a new commit is not enough |
