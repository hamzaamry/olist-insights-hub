"""
Olist ML project - dashboard (Overview + one page per axis).

Run:  streamlit run app.py

Data source, in this order:
  1. SQL Server, if the connection settings are found (environment variables, .env file,
     or Streamlit secrets) and at least one axeN_* table exists;
  2. otherwise the CSV files written by the export cells in dashboard_data/axeN/.

A table is drawn according to the prefix of its name:
  kpis            -> number cards            (columns: kpi, value, unit)
  bar_<name>      -> bar chart               (first column = category, others numeric)
  line_<name>     -> line chart              (first column = x, others numeric)
  scatter_<name>  -> scatter plot            (columns: x, y, optional group)
  table_<name>    -> table
Two extra views exist: a model comparison with its reference line, and forecast vs actual.
New tables appear automatically: nothing to change here when an export cell adds one.
"""
import os
import re
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

try:                                    # optional: read a local .env file
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

st.set_page_config(page_title="Olist Insights Hub", page_icon="📦", layout="wide")

AXES = {
    1: ("Customers", "Know our customers and keep them", "Sarra Khelifi"),
    2: ("Prospects", "Turn prospects into customers", "Hamza Amri"),
    3: ("Delivery", "Deliver fast and reliably", "Sarra Mannai"),
    4: ("Products", "Offer the right products at the right time", "Safwen El Mastouri"),
    5: ("Seller risk", "Support and secure our partner sellers", "Marouen Elaoued"),
    6: ("Seller acquisition", "Recruit the best sellers", "Tasnim Bouteraa"),
}
TABLE_RE = re.compile(r"^axe([1-6])_((kpis)|(bar|line|scatter|table)_[a-z0-9_]+)$")
# categorical order validated for color-blind separation (adjacent pairs); never cycled past 8
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
AXIS_COLOR = {a: PALETTE[i] for i, a in enumerate(AXES)}   # one identity color per axis, used everywhere
REFERENCE_COLOR = "#a3a9b3"
PLOT_CONFIG = {"displayModeBar": False}
INK, INK_2, GRID = "#1b2430", "#5b6675", "#eceff4"

import plotly.io as pio

pio.templates["olist"] = go.layout.Template(layout=dict(
    font=dict(family="Inter, system-ui, sans-serif", size=13, color=INK),
    colorway=PALETTE, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    xaxis=dict(showgrid=False, linecolor="#cfd5de", ticks="", zeroline=False, title_font=dict(color=INK_2, size=12)),
    yaxis=dict(gridcolor=GRID, linecolor="rgba(0,0,0,0)", zeroline=False, title_font=dict(color=INK_2, size=12)),
    hoverlabel=dict(bgcolor="white", bordercolor="#d5dbe3", font=dict(color=INK, family="Inter, sans-serif")),
    barcornerradius=4, bargap=0.35,
))
pio.templates.default = "plotly_white+olist"

CSS = """
<style>
.block-container {padding-top: 2.2rem; max-width: 1400px;}
h1, h2, h3 {letter-spacing: -0.02em;}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {
  background: #fff; box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 1px 3px rgba(16,24,40,.06);}
.hero {border-radius: 18px; padding: 28px 32px; color: #fff; margin-bottom: 8px;
  background: linear-gradient(120deg, #0f1b2d 0%, #16365f 55%, var(--accent, #257de0) 140%);}
.hero .eyebrow {text-transform: uppercase; letter-spacing: .12em; font-size: 12px; opacity: .7; font-weight: 600;}
.hero h1 {color: #fff; margin: 4px 0 6px; font-size: 2.1rem; font-weight: 800; padding: 0;}
.hero p {margin: 0; opacity: .82; font-size: 15px;}
.hero-stats {display: flex; flex-wrap: wrap; gap: 28px; margin-top: 22px;}
.hero-stats div b {display: block; font-size: 1.7rem; font-weight: 800; letter-spacing: -0.02em;}
.hero-stats div span {font-size: 12.5px; opacity: .75;}
.section {display: flex; align-items: center; gap: 10px; margin: 26px 0 10px; font-size: 1.15rem; font-weight: 700; color: #1b2430;}
.section:before {content: ""; width: 4px; height: 20px; border-radius: 2px; background: var(--accent, #257de0);}
.kpi-grid {display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 12px;}
.kpi {background: #fff; border: 1px solid #e3e7ee; border-radius: 12px; padding: 14px 16px;
  border-top: 3px solid var(--accent, #257de0);}
.kpi .label {font-size: 12.5px; color: #5b6675; line-height: 1.3; min-height: 2.6em;}
.kpi .value {font-size: 1.55rem; font-weight: 700; color: #1b2430; letter-spacing: -0.02em; margin-top: 4px;}
.axis-card {background: #fff; border: 1px solid #e3e7ee; border-radius: 14px; padding: 18px 20px 14px;
  border-left: 5px solid var(--accent); min-height: 262px;}
.axis-head {display: flex; gap: 12px; align-items: center;}
.axis-badge {width: 34px; height: 34px; border-radius: 10px; background: var(--accent); color: #fff;
  display: grid; place-items: center; font-weight: 800;}
.axis-title {font-weight: 700; font-size: 1.1rem; color: #1b2430;}
.axis-q {font-size: 12.5px; color: #5b6675;}
.mini-grid {display: grid; grid-template-columns: 1fr 1fr; gap: 10px 18px; margin-top: 14px;}
.mini-grid .v {font-weight: 700; font-size: 1.15rem; color: #1b2430; white-space: nowrap;}
.mini-grid .l {font-size: 12px; color: #5b6675; line-height: 1.25;}
[data-testid="stSidebar"] [role="radiogroup"] {gap: 4px;}
[data-testid="stSidebar"] [role="radiogroup"] label {padding: 5px 0;}
.info {display: inline-grid; place-items: center; width: 17px; height: 17px; border-radius: 50%; margin-left: 7px;
  border: 1.5px solid #8a94a3; color: #5b6675; font: 700 11px/1 Inter, sans-serif; font-style: normal;
  cursor: help; position: relative; vertical-align: 2px;}
.info:hover, .info:focus {border-color: var(--accent, #257de0); color: var(--accent, #257de0); outline: none;}
.info:hover::after, .info:focus::after {content: attr(data-tip); position: absolute; left: -12px; top: 26px; z-index: 9999;
  width: min(340px, 80vw); padding: 10px 12px; border-radius: 10px; background: #1b2430; color: #f2f5f9;
  font: 400 12.5px/1.5 Inter, sans-serif; letter-spacing: 0; text-align: left; white-space: normal;
  box-shadow: 0 8px 24px rgba(16,24,40,.22);}
.chart-title {font-weight: 600; font-size: .98rem; color: #1b2430; margin-bottom: -6px;}
</style>
"""


# ============================================================================ data access
def setting(name, default=None):
    """Streamlit secrets first (Streamlit Cloud), then environment variables / .env."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)


@st.cache_resource(show_spinner=False)
def get_engine():
    """SQLAlchemy engine, or None when no database is configured."""
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL

    if setting("OLIST_DB_URL"):
        return create_engine(setting("OLIST_DB_URL"))
    if not (setting("OLIST_SQL_SERVER") and setting("OLIST_SQL_PASSWORD")):
        return None
    if setting("OLIST_SQL_DRIVER") == "pymssql":     # pip-only driver, no ODBC install (Docker image, no admin rights)
        url = URL.create("mssql+pymssql", username=setting("OLIST_SQL_USER", "sa"), password=setting("OLIST_SQL_PASSWORD"),
                         host=setting("OLIST_SQL_SERVER"), port=int(setting("OLIST_SQL_PORT", "1433")),
                         database=setting("OLIST_SQL_DATABASE", "olist_dashboard"))
        return create_engine(url, connect_args={"login_timeout": 5}, pool_pre_ping=True)
    url = URL.create(
        "mssql+pyodbc",
        username=setting("OLIST_SQL_USER", "sa"), password=setting("OLIST_SQL_PASSWORD"),
        host=setting("OLIST_SQL_SERVER"), port=int(setting("OLIST_SQL_PORT", "1433")),
        database=setting("OLIST_SQL_DATABASE", "olist_dashboard"),
        query={"driver": setting("OLIST_SQL_DRIVER", "ODBC Driver 18 for SQL Server"),
               "Encrypt": "yes", "TrustServerCertificate": setting("OLIST_SQL_TRUST_CERT", "yes")})
    return create_engine(url, connect_args={"timeout": 5}, pool_pre_ping=True)


def csv_dir():
    return Path(setting("OLIST_CSV_DIR", "dashboard_data"))


@st.cache_data(ttl=600, show_spinner=False)
def list_sql_tables():
    """{axis: [logical table names]} found in the database, plus an error message if the connection failed."""
    try:
        engine = get_engine()           # ImportError here = ODBC driver / pyodbc missing: fall back to CSV, do not crash
    except Exception as e:
        return {}, f"{type(e).__name__}: {str(e)[:200]}"
    if engine is None:
        return {}, None
    try:
        if engine.dialect.name == "mssql":
            names = pd.read_sql("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME LIKE 'axe[1-6][_]%'",
                                engine)["TABLE_NAME"].tolist()
        else:
            from sqlalchemy import inspect
            names = inspect(engine).get_table_names()
    except Exception as e:
        return {}, f"{type(e).__name__}: {str(e)[:200]}"
    found = {}
    for n in sorted(names):
        m = TABLE_RE.match(n.lower())
        if m:
            found.setdefault(int(m.group(1)), []).append(m.group(2))
    return found, None


@st.cache_data(ttl=600, show_spinner=False)
def list_csv_tables(folder):
    found = {}
    for axis in AXES:
        names = sorted(p.stem for p in (Path(folder) / f"axe{axis}").glob("*.csv") if TABLE_RE.match(f"axe{axis}_{p.stem}"))
        if names:
            found[axis] = names
    return found


@st.cache_data(ttl=600, show_spinner=False)
def load_table(source, axis, name, folder):
    """One result table as a DataFrame. `source` is 'sql' or 'csv' and is part of the cache key."""
    full = f"axe{int(axis)}_{name}"
    if not TABLE_RE.match(full):
        raise ValueError(f"Unexpected table name: {full}")
    if source == "sql":
        engine = get_engine()
        return pd.read_sql(f"SELECT * FROM {engine.dialect.identifier_preparer.quote(full)}", engine)
    return pd.read_csv(Path(folder) / f"axe{axis}" / f"{name}.csv")


def catalog():
    """Decide the source once per run: SQL if it has tables, else CSV."""
    sql_tables, sql_error = list_sql_tables()
    if sql_tables:
        return "sql", sql_tables, None
    return "csv", list_csv_tables(str(csv_dir())), sql_error


# ============================================================================ formatting helpers
ACRONYMS = {"pca": "PCA", "kmeans": "K-Means", "dbscan": "DBSCAN", "cv": "CV", "wape": "WAPE", "mae": "MAE",
            "rmse": "RMSE", "roc": "ROC", "auc": "AUC", "pr": "PR", "cah": "CAH", "ari": "ARI", "eps": "eps", "k": "k",
            "pct": "%", "r2": "R²", "pc1": "PC1", "pc2": "PC2", "pc3": "PC3", "disc": "DISC", "rf": "RF"}


def pretty(name, drop_prefix=True):
    """bar_late_rate_by_month -> 'Late rate by month'."""
    if drop_prefix:
        name = re.sub(r"^(bar|line|scatter|table)_", "", name)
    words = [ACRONYMS.get(w, w) for w in name.split("_") if w]
    text = " ".join(words).replace("PR AUC", "PR-AUC").replace("ROC AUC", "ROC-AUC")
    return text[:1].upper() + text[1:]


def format_kpi(value, unit, short=False):
    if pd.isna(value):
        return "n/a"
    unit = str(unit or "").strip()
    if unit == "%":
        return f"{value:,.1f} %"
    if unit == "score":
        return f"{value:.3f}"
    if unit == "x":
        return f"x {value:.2f}"
    if unit == "R$":
        return f"R$ {value:,.2f}"
    if unit == "points":
        return f"{value:+.2f} pts"
    if unit in ("days", "/ 5"):
        return f"{value:,.1f} {unit}" if unit == "days" else f"{value:.2f} / 5"
    return f"{value:,.0f}" + (f" {unit}" if unit and not short else "")      # short: the label already names it


def numeric_columns(df, skip=()):
    return [c for c in df.columns if c not in skip and pd.api.types.is_numeric_dtype(df[c])]


ACCENT = PALETTE[0]          # color of the axis being drawn; set by the page (ponytail: module global, one page per run)


def style(fig, height=380):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=36, b=8),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""))
    return fig


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def info_icon(tip):
    """Small (i) that shows `tip` on hover or keyboard focus."""
    return f'<span class="info" tabindex="0" data-tip="{escape(tip, quote=True)}" aria-label="{escape(tip, quote=True)}">i</span>' if tip else ""


def section(text, tip=None):
    html(f'<div class="section" style="--accent:{ACCENT}">{escape(text)}{info_icon(tip)}</div>')


def chart_title(text, tip=None):
    html(f'<div class="chart-title" style="--accent:{ACCENT}">{escape(text)}{info_icon(tip)}</div>')


# How to read each chart, matched on the table name (first match wins, most specific first).
CHART_HELP = [
    (r"cumulative_gain", "Orders sorted from riskiest to safest. Read: if we check the riskiest X % of orders, what % of all late orders do we catch? The further the model curve is above the grey random line, the better."),
    (r"lift|decile", "Rows are sorted by the model's score and cut into 10 equal groups; the first group is the 10 % the model finds most likely. Good model: high bars on the first groups, then falling. Flat bars = the model ranks no better than chance. Lift 2 = twice the average rate."),
    (r"importance_.*permutation", "How much the PR-AUC drops when one input is shuffled (made useless). Bigger drop = the model relies more on that input. It shows what the model uses, not a cause."),
    (r"importance|gain$", "Which inputs the model relies on most. Longer bar = more influence on the prediction. It shows association, not cause: a feature can matter because it is linked to the real cause."),
    (r"pca_variance", "How much of the information (variance) each PCA axis keeps. The first axes keep the most; the cumulative value shows how much the first N axes keep together."),
    (r"pca_loadings|pca_variable_correlations", "How strongly each original column is linked to each PCA axis, from -1 to 1. Big values (positive or negative) tell you what an axis 'means', which helps to name it."),
    (r"scatter_pca|scatter_seller_profiles", "Each point is one row (customer, order, product or seller) placed on the two main PCA axes; colors are the clusters. Colors that overlap = groups that are not clearly separated."),
    (r"inertia|choice_of_k", "Elbow method: inertia measures how spread out the points are inside their groups. It always falls when k grows; look for the bend (the 'elbow') after which adding groups helps little."),
    (r"silhouette", "Silhouette for each number of groups k: how clearly the groups separate, from 0 (overlapping) to 1 (perfectly separated). Higher is better; below about 0.3 the groups overlap a lot."),
    (r"dbscan", "DBSCAN is another grouping method: it finds dense areas and labels isolated points as noise. Compared here with K-Means; eps is the distance that defines a neighborhood."),
    (r"kmeans_vs_dbscan", "Side-by-side comparison of the two grouping methods: number of groups, share of noise points and silhouette."),
    (r"cluster_profiles|seller_profiles$", "Average of each column for each group (cluster). Read it row by row to describe what makes each group different from the others."),
    (r"cluster", "Values per cluster (group found by K-Means). Compare the groups with each other, and keep their size in mind: a small group gives a less reliable rate."),
    (r"actual_vs_predicted", "Each point is an order: real delivery time (x) against predicted delivery time (y). Points close to the dashed diagonal are good predictions; points far from it are big errors."),
    (r"late_orders_vs_review", "Each point is a seller: share of late orders (x) against average review (y). Points going down to the right show that late delivery comes with bad reviews."),
    (r"precision_recall_by_threshold|threshold_tradeoff", "The threshold is the score above which we flag a seller. A lower threshold flags more sellers: we catch more of the real at-risk ones (recall up) but with more false alarms (precision down)."),
    (r"risk_levels|risk_tiers", "Sellers grouped by their model risk score. If the observed at-risk rate goes up from Low to High, the score ranks sellers well."),
    (r"top_50_risk", "The 50 sellers with the highest risk scores, with what they actually did. A list of who to look at first, not a verdict."),
    (r"forecast_error_by_model|forecast_wape|forecast_model_selection", "WAPE = average forecast error in % of real sales (lower is better). A model is only useful if it beats the naive forecast (average of the last 4 weeks)."),
    (r"forecast_vs_actual|forecast_next|forecast_curves", "Black line: real weekly sales. Other lines: forecasts. A forecast is good when it follows the black line on the test weeks."),
    (r"weekly_sales|orders_per_month|leads_by_month", "Volume over time: shows growth, seasons and peaks (for example Black Friday in November 2017)."),
    (r"late_rate_by_month", "Share of orders delivered after the promised date, month by month. Peaks show periods when the delivery network was overloaded."),
    (r"late_rate_by", "Share of orders delivered after the promised date, for each group. Compare each bar with the overall average (about 6.8 %)."),
    (r"converted_vs_not", "Average of each column for prospects who converted and for those who did not. Small differences between the two rows mean these columns barely separate the two groups."),
    (r"by_month_of_last_order", "Conversion rate by the month of the prospect's last order before the cutoff: do recent buyers come back more often than old ones?"),
    (r"conversion_by_month|conversion_rate_by_month", "Share that converted, by month. Recent months look lower partly because those leads or customers had less time to convert."),
    (r"conversion|by_origin", "Share of leads (or prospects) that converted, for each group. Keep the group size in mind: a rate on few rows is less reliable."),
    (r"channel_sensitivity", "Index above 1: the channel converts better than average; below 1: worse. 'Observed' comes from the data, 'model' from the prediction model."),
    (r"correlation_with_target", "Correlation of each column with the target, from -1 to 1. Values close to 0 mean the column alone tells almost nothing about who converts."),
    (r"risk_by|profiles_risk", "Share of sellers at risk in each group. Compare with the overall rate, and check the number of sellers in each group."),
    (r"hit_rate", "How often each strategy correctly guesses the category of a customer's next purchase. A smart strategy must beat the simple ones (popularity, same category) to be worth it."),
    (r"association_rules", "'Customers who buy X also buy Y'. Support = share of baskets with both; confidence = how often Y comes with X; lift above 1 = together more often than by chance."),
    (r"cleaning_funnel|cleaning_log", "How many rows remain after each cleaning step, or what was removed and why. Shows that cleaning did not throw away too much data."),
    (r"target_distribution|by_number_of_orders|review_score_distribution|undelivered", "How the rows are spread across the categories. Shows how rare or common each case is, which explains why accuracy would be misleading."),
    (r"by_state|payment_type|top_categories|days_to_signature", "Counts or averages per group, to see where the volume is."),
    (r"models|metrics|hyperparameter|_pr_auc|_roc_auc|_mae", "Scores of each model on the same data. Always compare them with the reference row (random guess or naive rule): a model is only useful if it clearly beats it."),
]


def chart_help(name):
    return next((t for pattern, t in CHART_HELP if re.search(pattern, name)), None)


# ============================================================================ renderers (one per prefix)
def render_kpis(df, limit=None):
    rows = df.head(limit) if limit else df
    cards = "".join(f'<div class="kpi"><div class="label">{escape(str(r["kpi"]))}</div>'
                    f'<div class="value">{escape(format_kpi(r["value"], r.get("unit", "")))}</div></div>'
                    for _, r in rows.iterrows())
    html(f'<div class="kpi-grid" style="--accent:{ACCENT}">{cards}</div>')


def render_bar(df, key):
    cat = df.columns[0]
    nums = numeric_columns(df, skip=(cat,))
    if not nums:
        return st.dataframe(df, width="stretch", hide_index=True)
    measure = nums[0]
    if len(nums) > 1:
        measure = st.selectbox("Measure", nums, format_func=lambda c: pretty(c, False), key=f"m_{key}",
                               label_visibility="collapsed")
    d = df.assign(**{cat: df[cat].astype(str)})
    horizontal = len(d) > 8 or d[cat].str.len().max() > 14
    fig = px.bar(d, x=measure if horizontal else cat, y=cat if horizontal else measure,
                 orientation="h" if horizontal else "v", hover_data=nums,
                 labels={c: pretty(c, False) for c in d.columns})
    fig.update_traces(marker_color=ACCENT)
    axis = dict(categoryorder="array", categoryarray=d[cat].tolist())
    if horizontal:
        fig.update_yaxes(autorange="reversed", title_text="", **axis)
    else:
        fig.update_xaxes(title_text="", **axis)
    st.plotly_chart(style(fig, height=max(340, 26 * len(d) + 120) if horizontal else 380), width="stretch", key=f"c_{key}", config=PLOT_CONFIG)


def render_line(df, key):
    x = df.columns[0]
    nums = numeric_columns(df, skip=(x,))
    if not nums:
        return st.dataframe(df, width="stretch", hide_index=True)
    # columns on very different scales (a rate next to a count) would flatten each other:
    # show those comparable to the first one, and let the reader add the others
    colors = {c: PALETTE[i % len(PALETTE)] for i, c in enumerate(nums)}   # color follows the series, not its rank
    top = df[nums].abs().max()
    comparable = [c for c in nums if top[nums[0]] == 0 or 1 / 8 <= (top[c] or 0) / top[nums[0]] <= 8]
    if len(nums) > 8:            # more series than distinct colors: show the 5 largest, the reader adds up to 8
        parts = [c for c in nums if not c.lower().startswith("total")] or nums   # a total would flatten its parts
        biggest = df[parts].sum().sort_values(ascending=False).index[:5].tolist()
        nums = st.multiselect("Series", nums, default=biggest, max_selections=8, format_func=lambda c: pretty(c, False),
                              key=f"l_{key}", label_visibility="collapsed") or biggest
    elif len(comparable) < len(nums):
        nums = st.multiselect("Curves", nums, default=comparable, format_func=lambda c: pretty(c, False),
                              key=f"l_{key}", label_visibility="collapsed") or comparable
    d = df.copy()
    if d[x].astype(str).str.match(r"^\d{4}-\d{2}-\d{2}$").all():
        d[x] = pd.to_datetime(d[x])
    fig = px.line(d, x=x, y=nums, markers=len(d) <= 40, color_discrete_map={} if len(nums) == 1 else colors, color_discrete_sequence=[ACCENT],
                  labels={x: pretty(x, False), "value": "", "variable": ""})
    fig.for_each_trace(lambda t: t.update(name=pretty(t.name, False)))
    fig.update_traces(line=dict(width=2.25), marker=dict(size=8))
    fig.for_each_trace(lambda t: t.update(line=dict(color=REFERENCE_COLOR, dash="dash"), marker_color=REFERENCE_COLOR)
                       if re.search(r"random|naive|baseline|reference", t.name, re.I) else None)
    fig.update_layout(showlegend=len(nums) > 1)        # one series: the card title names it
    if not pd.api.types.is_datetime64_any_dtype(d[x]) and not pd.api.types.is_numeric_dtype(d[x]):
        fig.update_xaxes(type="category")
    st.plotly_chart(style(fig), width="stretch", key=f"c_{key}", config=PLOT_CONFIG)


SCATTER_AXES = {      # axis titles for the scatter tables whose x / y are not a PCA plane
    "scatter_delivery_actual_vs_predicted": ("Actual delivery time (days)", "Predicted delivery time (days)"),
    "scatter_late_orders_vs_review": ("Late orders (%)", "Average review score"),
}


def render_scatter(df, key, name):
    if not {"x", "y"} <= set(df.columns):
        return st.dataframe(df, width="stretch", hide_index=True)
    xl, yl = SCATTER_AXES.get(name, ("First axis", "Second axis"))
    color = "group" if "group" in df.columns and df["group"].nunique() > 1 else None
    d = df.sort_values("group") if color else df
    fig = px.scatter(d, x="x", y="y", color=color, opacity=0.55, render_mode="webgl", labels={"x": xl, "y": yl},
                     color_discrete_sequence=PALETTE)
    fig.update_traces(marker=dict(size=5))
    if name == "scatter_delivery_actual_vs_predicted":
        top = float(min(d["x"].quantile(0.99), d["y"].max() * 1.5))
        fig.add_trace(go.Scatter(x=[0, top], y=[0, top], mode="lines", name="Perfect prediction",
                                 line=dict(color=REFERENCE_COLOR, dash="dash")))
        fig.update_xaxes(range=[0, top])
    st.plotly_chart(style(fig, height=460), width="stretch", key=f"c_{key}", config=PLOT_CONFIG)
    st.caption(f"{len(d):,} points (sample).")


def render_table(df, key):
    st.dataframe(df, width="stretch", hide_index=True, key=f"t_{key}")


# ============================================================================ extra view 1: models against their reference
MODEL_METRICS = [    # (column, label, higher is better)
    ("pr_auc_cv", "PR-AUC (cross-validation)", True), ("roc_auc_cv", "ROC-AUC (cross-validation)", True),
    ("pr_auc", "PR-AUC (test)", True), ("roc_auc", "ROC-AUC (test)", True),
    ("mae_days", "MAE (days)", False), ("wape_pct", "WAPE (%)", False),
]
REFERENCE_ROW = re.compile(r"reference|baseline|naive|olist", re.I)


def model_metric(df):
    if "model" not in df.columns or df["model"].duplicated().any():
        return None
    return next((m for m in MODEL_METRICS if m[0] in df.columns and df[m[0]].notna().any()), None)


def render_model_comparison(df, key):
    col, label, higher = model_metric(df)
    d = df.dropna(subset=[col]).copy()
    d["kind"] = ["Reference" if REFERENCE_ROW.search(str(m)) else "Model" for m in d["model"]]
    err = next((c for c in ("cv_std", "std") if c in d.columns), None)
    fig = px.bar(d, x=col, y="model", orientation="h", color="kind", error_x=err if err and d[err].notna().any() else None,
                 color_discrete_map={"Model": ACCENT, "Reference": REFERENCE_COLOR},
                 labels={col: label, "model": ""}, hover_data=numeric_columns(d))
    fig.update_yaxes(autorange="reversed", categoryorder="array", categoryarray=d["model"].tolist())
    refs = d[d["kind"] == "Reference"]
    if len(refs):
        main = refs[refs["model"].str.contains("Reference|Naive|Train mean", case=False)]
        ref_value = float((main if len(main) else refs)[col].iloc[0])
        fig.add_vline(x=ref_value, line_dash="dash", line_color=REFERENCE_COLOR)
    st.plotly_chart(style(fig, height=max(300, 42 * len(d) + 110)), width="stretch", key=f"c_{key}", config=PLOT_CONFIG)
    st.caption(f"{'Higher' if higher else 'Lower'} is better. Grey bars and the dashed line are the reference a model "
               "has to beat." + (" Error bars show one cross-validation standard deviation." if err else ""))


# ============================================================================ extra view 2: forecast against actual sales
def render_forecast(df, key):
    series = sorted(df["series"].unique(), key=lambda s: (not str(s).upper().startswith("TOTAL"), str(s)))
    curves = [c for c in df["curve"].unique() if c != "Actual"]
    left, right = st.columns([1, 3])
    chosen = left.selectbox("Series", series, key=f"s_{key}")
    shown = right.multiselect("Forecasts", curves, default=curves[:3], key=f"f_{key}")
    d = df[(df["series"] == chosen) & (df["curve"].isin(["Actual", *shown]))].copy()
    d["week"] = pd.to_datetime(d["week"])
    fig = go.Figure()
    act = d[d["curve"] == "Actual"].sort_values("week")
    fig.add_trace(go.Scatter(x=act["week"], y=act["value"], name="Actual", mode="lines", line=dict(color="#222", width=3)))
    for i, c in enumerate(shown):
        p = d[d["curve"] == c].sort_values("week")
        fig.add_trace(go.Scatter(x=p["week"], y=p["value"], name=c, mode="lines",
                                 line=dict(color=PALETTE[i % len(PALETTE)], dash="dash")))
    forecasts = d[d["curve"] != "Actual"]
    if len(forecasts):
        fig.add_vline(x=forecasts["week"].min(), line_dash="dot", line_color=REFERENCE_COLOR)
    fig.update_yaxes(title_text="Items sold per week", rangemode="tozero")
    st.plotly_chart(style(fig, height=420), width="stretch", key=f"c_{key}", config=PLOT_CONFIG)
    st.caption("Solid line: actual sales. Dashed lines: forecasts over the test weeks (right of the dotted line).")


# ============================================================================ pages
DUPLICATED_BY_EXTRA_VIEWS = re.compile(r"^bar_.*(pr_auc|roc_auc|regression_mae)$")
AXIS_ICON = {1: "group", 2: "person_search", 3: "local_shipping", 4: "inventory_2", 5: "shield", 6: "handshake"}


def page_label(axis):
    return f":material/{AXIS_ICON[axis]}: {axis}. {AXES[axis][0]}"


def hero(eyebrow, title, subtitle, stats=(), accent=None):
    stats_html = "".join(f"<div><b>{escape(v)}</b><span>{escape(l)}</span></div>" for v, l in stats)
    html(f'<div class="hero" style="--accent:{accent or PALETTE[0]}"><div class="eyebrow">{escape(eyebrow)}</div>'
         f'<h1>{escape(title)}</h1><p>{escape(subtitle)}</p>'
         + (f'<div class="hero-stats">{stats_html}</div>' if stats else "") + "</div>")


def card_grid(names, data, renderer, key, per_row=2, with_name=False):
    """Each chart in its own white card, `per_row` cards per row."""
    for start in range(0, len(names), per_row):
        cols = st.columns(per_row)
        for col, n in zip(cols, names[start:start + per_row]):
            with col.container(border=True):
                chart_title(pretty(n), chart_help(n))
                renderer(data[n], key(n), *([n] if with_name else []))


def axis_page(axis, source, tables, folder):
    global ACCENT
    ACCENT = AXIS_COLOR[axis]
    title, question, owner = AXES[axis]
    names = tables.get(axis, [])
    hero(f"Axis {axis} · {owner}", title, question, accent=ACCENT)
    if not names:
        st.info(f"No results yet for this axis. Run the export cell at the end of the axis {axis} notebook, "
                f"then press 'Reload data' in the sidebar.")
        return

    data, failed = {}, []
    for n in names:
        try:
            data[n] = load_table(source, axis, n, folder)
        except Exception as e:
            failed.append(f"{n}: {type(e).__name__}")
    if failed:
        st.warning("Some tables could not be read: " + "; ".join(failed))

    if "kpis" in data and {"kpi", "value"} <= set(data["kpis"].columns):
        section("Key figures", "The main numbers of this axis, written by the notebook. A % next to a model score is only meaningful next to its baseline (also shown here).")
        render_kpis(data["kpis"])

    if "table_method_notes" in data and len(data["table_method_notes"]):
        with st.expander("How to read this page", icon=":material/info:"):
            st.markdown("\n".join(f"- {t}" for t in data["table_method_notes"].iloc[:, 0].astype(str)))

    key = lambda n: f"a{axis}_{n}"
    model_tables = [n for n in data if n != "kpis" and model_metric(data[n]) is not None
                    and not DUPLICATED_BY_EXTRA_VIEWS.match(n)]
    if model_tables:
        section("Models against their reference", "Each bar is one model. Grey bars and the dashed line are the reference (random guess or naive rule). A model is useful only if its bar clearly beats the reference.")
        card_grid(model_tables, data, render_model_comparison, key, per_row=2 if len(model_tables) > 1 else 1)

    forecast_table = "table_forecast_curves_by_series"
    has_forecast = forecast_table in data and {"series", "week", "curve", "value"} <= set(data[forecast_table].columns)
    if has_forecast:
        section("Forecast against actual sales", "Pick a category on the left and the forecasts to compare. The black line is what really sold; dashed lines are forecasts for the test weeks, right of the dotted line.")
        with st.container(border=True):
            render_forecast(data[forecast_table], key(forecast_table))

    def generic(prefix):
        skip = set(model_tables) | ({forecast_table, "line_forecast_vs_actual_total_top10"} if has_forecast else set())
        return [n for n in data if n.startswith(prefix) and n not in skip and not DUPLICATED_BY_EXTRA_VIEWS.match(n)]

    for prefix, heading, renderer in [("line_", "Trends", render_line), ("bar_", "Comparisons", render_bar)]:
        group = generic(prefix)
        if group:
            section(heading)
            card_grid(group, data, renderer, key)

    scatters = generic("scatter_")
    if scatters:
        section("Individual points", "Clouds of points: one point per customer, order, product or seller. Large tables are sampled so the page stays fast.")
        card_grid(scatters, data, render_scatter, key, per_row=2 if len(scatters) > 1 else 1, with_name=True)

    detail = [n for n in data if n.startswith("table_") and n not in ("table_method_notes", forecast_table)]
    if detail:
        section("Detailed tables", "The exact numbers behind the charts. Click a title to open the table; you can sort columns and download it.")
        for n in detail:
            with st.expander(pretty(n), icon=":material/table_chart:"):
                if chart_help(n):
                    st.caption(chart_help(n))
                render_table(data[n], key(n))


# Each predictive model next to what a random / naive model scores (KPI names written by the export cells).
MODEL_VS_BASELINE = [  # (axis, model, metric, model kpi, baseline kpi, baseline scale, higher is better)
    (1, "Repurchase", "PR-AUC", "Repurchase model PR-AUC (test)", "Repurchase within window: base rate", 0.01, True),
    (2, "Prospect conversion", "PR-AUC", "Prospect model PR-AUC (test)", "PR-AUC of a random model (conversion rate)", 1, True),
    (3, "Late delivery", "PR-AUC", "Late-delivery model PR-AUC (test, random split)", "PR-AUC of a random model (late rate)", 1, True),
    (3, "Delivery time", "MAE", "Delivery-time model MAE (test)", "MAE of the train-mean baseline", 1, False),
    (4, "Weekly demand", "WAPE", "Average test WAPE, model chosen in validation", "Naive forecast average WAPE (reference)", 1, False),
    (5, "Seller risk", "ROC-AUC", "Risk model ROC-AUC (5-fold cross-validation)", "ROC-AUC of a random model", 1, True),
    (6, "Lead conversion", "PR-AUC", "Lead model PR-AUC (test)", "PR-AUC of a random model (conversion rate)", 1, True),
    (6, "New-seller risk", "ROC-AUC", "Seller-risk model ROC-AUC (cross-validation)", "ROC-AUC of a random model", 1, True),
]


def render_model_gains(kpis):
    rows = []
    for axis, model, metric, mk, bk, scale, higher in MODEL_VS_BASELINE:
        k = kpis.get(axis, {})
        if mk in k and bk in k and k[mk] and k[bk]:
            m, b = k[mk], k[bk] * scale
            rows.append(dict(label=f"{AXES[axis][0]} · {model}", gain=m / b if higher else b / m, axis=axis,
                             detail=f"{metric}: model {m:.3g} vs baseline {b:.3g}"))
    if not rows:
        return
    d = pd.DataFrame(rows).sort_values("gain")
    colors = [AXIS_COLOR[a] if g >= 1.1 else REFERENCE_COLOR for a, g in zip(d["axis"], d["gain"])]
    fig = go.Figure(go.Bar(x=d["gain"], y=d["label"], orientation="h", marker_color=colors,
                           text=[f"{g:.2f}×" for g in d["gain"]], textposition="outside", cliponaxis=False,
                           customdata=d["detail"], hovertemplate="%{y}<br>%{customdata}<br>%{x:.2f}× the baseline<extra></extra>"))
    fig.add_vline(x=1, line_dash="dash", line_color=INK_2,
                  annotation_text="baseline (random / naive)", annotation_position="top", annotation_font_color=INK_2)
    fig.update_xaxes(title_text="Score relative to the baseline (1× = no better than random or naive)",
                     range=[0, d["gain"].max() * 1.15], showgrid=True, gridcolor=GRID)
    st.plotly_chart(style(fig, height=60 + 44 * len(d)), width="stretch", key="model_gains", config=PLOT_CONFIG)
    st.caption("Grey bars: less than 10 % better than the baseline, i.e. no useful signal. "
               "PR-AUC ratios run larger than ROC-AUC ones: compare models of the same metric.")


def go_to(label):
    st.session_state.page = label


def overview_page(source, tables, folder):
    kpis = {}
    for axis in AXES:
        if "kpis" in tables.get(axis, []):
            try:
                k = load_table(source, axis, "kpis", folder)
                kpis[axis] = dict(zip(k["kpi"], k["value"]))
                kpis[axis]["_df"] = k
            except Exception:
                pass
    pick = lambda a, name: kpis.get(a, {}).get(name)
    stats = [(f"{v:,.0f}", label) for v, label in [
        (pick(1, "Customers (delivered orders)"), "customers"), (pick(3, "Delivered orders analysed"), "delivered orders"),
        (pick(4, "Products sold"), "products"), (pick(5, "Sellers"), "sellers"), (pick(6, "Marketing leads"), "marketing leads")]
        if v is not None]
    hero("Olist · Brazilian e-commerce", "Olist Insights Hub",
         "Six business questions, one notebook each. Every number here was written by a notebook's export cell.", stats)

    if not tables:
        st.info("No results found yet. Run the export cells of the notebooks, or check the connection settings "
                "(see the README). The app looks for SQL Server tables named axeN_* and, failing that, for CSV files "
                f"in '{csv_dir()}/axeN/'.")
        return

    section("Do the models beat a naive guess?", "Each model's score divided by the score of a random guess or naive rule. 1x = no better than guessing. Grey = less than 10 % better, i.e. no useful signal.")
    with st.container(border=True):
        render_model_gains(kpis)

    section("The six axes")
    for row in range(0, len(AXES), 3):
        cols = st.columns(3)
        for col, axis in zip(cols, list(AXES)[row:row + 3]):
            title, question, owner = AXES[axis]
            k = kpis.get(axis, {}).get("_df", pd.DataFrame())
            minis = "".join(f'<div><div class="v">{escape(format_kpi(r["value"], r.get("unit", ""), short=True))}</div>'
                            f'<div class="l">{escape(str(r["kpi"]))}</div></div>' for _, r in k.head(4).iterrows())
            with col:
                html(f'<div class="axis-card" style="--accent:{AXIS_COLOR[axis]}"><div class="axis-head">'
                     f'<div class="axis-badge">{axis}</div><div><div class="axis-title">{escape(title)}</div>'
                     f'<div class="axis-q">{escape(question)} · {escape(owner)}</div></div></div>'
                     f'<div class="mini-grid">{minis or "No results exported yet."}</div></div>')
                st.button(f"Open {title}", key=f"open_{axis}", icon=":material/arrow_forward:", type="tertiary",
                          on_click=go_to, args=(page_label(axis),))

    with st.expander("How to read the model scores", icon=":material/help:"):
        st.markdown(
            "- A score only means something next to its reference: the share of positives for PR-AUC, 0.5 for ROC-AUC, "
            "a naive forecast for an error.\n"
            "- When one class is rare, accuracy is misleading: predicting the majority class every time already scores high.\n"
            "- Each axis page starts with the caveats that apply to its results.")


# ============================================================================ main
def main():
    html(CSS)
    source, tables, sql_error = catalog()
    folder = str(csv_dir())

    with st.sidebar:
        st.markdown("### :material/insights: Olist ML")
        pages = [":material/dashboard: Overview"] + [page_label(a) for a in AXES]
        wanted = st.query_params.get("axis")             # ?axis=3 opens that page (shareable link)
        if "page" not in st.session_state and wanted in [str(a) for a in AXES]:
            st.session_state.page = page_label(int(wanted))
        page = st.radio("Page", pages, key="page", label_visibility="collapsed")
        st.divider()
        n = sum(map(len, tables.values()))
        if source == "sql":
            st.caption(f":material/database: SQL Server · {n} tables" if get_engine().dialect.name == "mssql"
                       else f":material/database: Database · {n} tables")
        else:
            st.caption(f":material/description: CSV files · {n} tables")
            if sql_error:
                st.warning(f"Database not reachable, using CSV files instead. {sql_error}")
            elif get_engine() is not None:
                st.warning("Database reachable but it has no axeN_* table yet.")
        if st.button("Reload data", icon=":material/refresh:", width="stretch"):
            st.cache_data.clear()
            st.rerun()

    if page == pages[0]:
        overview_page(source, tables, folder)
    else:
        axis_page(int(page.split(": ", 1)[1].split(".")[0]), source, tables, folder)


main()
