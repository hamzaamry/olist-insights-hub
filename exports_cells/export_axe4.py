# =============================================================================
# EXPORT CELL - AXIS 4 (products)  ->  SQL Server tables axe4_*  +  CSV fallback
# Paste this as the LAST cell of the axis 4 notebook and run it after "Run all".
# It only reads variables already in memory and never changes them.
#
# Connection settings come from environment variables (or a .env file):
#   OLIST_SQL_SERVER, OLIST_SQL_PORT (1433), OLIST_SQL_DATABASE, OLIST_SQL_USER,
#   OLIST_SQL_PASSWORD, OLIST_SQL_DRIVER, OLIST_SQL_TRUST_CERT (yes for Docker)
#   or OLIST_DB_URL = a full SQLAlchemy URL.
# If none is set, only the CSV files in dashboard_data/axe4/ are written.
# =============================================================================
import os, re, unicodedata
from pathlib import Path
import numpy as np
import pandas as pd

try:                                    # load .env BEFORE reading OLIST_CSV_DIR below
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

AXE = "axe4"
CSV_DIR = Path(os.getenv("OLIST_CSV_DIR", "dashboard_data")) / AXE
G = globals()
tables, skipped = {}, []


def add(name, build):
    """Build one result table; if a variable is missing, skip it instead of stopping."""
    try:
        t = build()
        t = t.copy()
        t.columns = [re.sub(r"[^0-9a-zA-Z]+", "_", unicodedata.normalize("NFKD", str(c).replace("%", "pct"))
                            .encode("ascii", "ignore").decode()).strip("_").lower() for c in t.columns]
        tables[name] = t.replace([np.inf, -np.inf], np.nan)
    except Exception as e:
        skipped.append(f"{name}: {type(e).__name__}: {e}")


def kpi(rows, label, value, unit=""):
    try:
        rows.append({"kpi": label, "value": round(float(value()), 4), "unit": unit})
    except Exception as e:
        skipped.append(f"kpis / {label}: {type(e).__name__}: {e}")


EN_MODEL = {"Naif": "Naive (mean of last 4 weeks)", "Naïf": "Naive (mean of last 4 weeks)", "SARIMA": "SARIMA",
            "Prophet": "Prophet", "Regression Ridge": "Ridge regression", "Régression": "Ridge regression",
            "Foret aleatoire": "Random Forest", "XGBoost": "XGBoost", "Ensemble": "Ensemble (mean of models)"}
EN_STRATEGY = {"Popularité": "Popularity (reference)", "Même catégorie": "Same category (trivial rule)",
               "Produits similaires": "Similar products (PCA + cluster)", "Règles d'association": "Association rules"}
_en = lambda m: EN_MODEL.get(str(m), str(m))
_naive = lambda: next(m for m in summary.index if str(m).lower().startswith("na"))     # "Naif" or "Naïf"
_wk = lambda idx: pd.DatetimeIndex(idx).strftime("%Y-%m-%d")
_models = lambda: [c for c in wape_table.columns if c != "meilleur"]

# ---------------------------------------------------------------- KPI cards
_k = []
kpi(_k, "Products sold", lambda: len(feat), "products")
kpi(_k, "Product categories", lambda: feat["category_label"].nunique(), "categories")
kpi(_k, "Weeks of sales history", lambda: len(weekly), "weeks")
kpi(_k, "Best average WAPE over the series (test)", lambda: summary["WAPE_%"].min(), "%")
kpi(_k, "Naive forecast average WAPE (reference)", lambda: summary.loc[_naive(), "WAPE_%"], "%")
kpi(_k, "Gain of the best model over naive", lambda: summary["gain_vs_naif_pts"].max(), "points")
kpi(_k, "Average test WAPE, model chosen in validation", lambda: selection["WAPE_test_%"].mean(), "%")
kpi(_k, "Total of top 10: test WAPE, model chosen in validation", lambda: selection.loc["TOTAL_TOP10", "WAPE_test_%"], "%")
kpi(_k, "PCA axes kept", lambda: N_COMPONENTS, "axes")
kpi(_k, "PCA variance kept", lambda: np.cumsum(var_ratio)[N_COMPONENTS - 1] * 100, "%")
kpi(_k, "Product clusters (K-Means)", lambda: K, "clusters")
kpi(_k, "K-Means silhouette (sample)", lambda: silhouettes[list(K_RANGE).index(K)], "score")
kpi(_k, "Association rules with lift > 1", lambda: (rules["lift"] > 1).sum(), "rules")
kpi(_k, "Next-category hit rate: popularity (reference)", lambda: hit_rates["Popularité"], "%")
kpi(_k, "Next-category hit rate: same category", lambda: hit_rates["Même catégorie"], "%")
kpi(_k, "Next-category hit rate: similar products", lambda: hit_rates["Produits similaires"], "%")
add("kpis", lambda: pd.DataFrame(_k, columns=["kpi", "value", "unit"]))

# ---------------------------------------------------------------- sales history
add("line_weekly_sales_total", lambda: pd.DataFrame({"week": _wk(weekly.index), "items_sold": weekly["TOTAL_TOP10"].values}))
add("line_weekly_sales_by_category", lambda: (
    weekly.drop(columns="TOTAL_TOP10").set_axis(_wk(weekly.index)).rename_axis("week").reset_index()))
add("bar_top_categories", lambda: (
    sales.groupby("category_label").agg(items_sold=("order_id", "size"), revenue=("price", "sum")).round(2)
         .sort_values("items_sold", ascending=False).head(15).rename_axis("category").reset_index()))

# ---------------------------------------------------------------- DS1: forecasting
add("bar_forecast_error_by_model", lambda: (
    summary.rename(columns={"WAPE_%": "wape_pct", "MAE": "mae", "erreur_volume_13s_%": "quarter_volume_error_pct",
                            "gain_vs_naif_pts": "gain_vs_naive_points"})
           [["wape_pct", "gain_vs_naive_points", "quarter_volume_error_pct", "mae"]].round(2)
           .rename_axis("model").reset_index().assign(model=lambda d: d["model"].map(_en))))
add("table_forecast_wape_by_series", lambda: (
    wape_table.rename(columns={"meilleur": "best_on_test_a_posteriori"})
              .assign(best_on_test_a_posteriori=lambda d: d["best_on_test_a_posteriori"].map(_en))
              .rename(columns=_en).rename_axis("series").reset_index()))
add("table_forecast_model_selection", lambda: pd.DataFrame({      # needs the validation cell of the updated notebook
    "series": selection.index.astype(str),
    "model_chosen_in_validation": selection["modele_choisi_validation"].map(_en).values,
    "wape_validation_pct": selection["WAPE_validation_%"].values,
    "wape_test_pct": selection["WAPE_test_%"].values,
    "best_on_test_a_posteriori": selection["meilleur_sur_test_a_posteriori"].map(_en).values,
    "wape_test_min_pct": selection["WAPE_test_min_%"].values}))


def _forecast_long(history_weeks=26):
    """Long table used by the forecast-vs-actual chart: one row per series, week and curve."""
    out = []
    for serie in weekly.columns:
        act = weekly[serie].iloc[-(HORIZON + history_weeks):]
        out.append(pd.DataFrame({"series": serie, "week": _wk(act.index), "curve": "Actual", "value": act.values.astype(float)}))
        for name in _models():
            p = predictions[(serie, name)]
            out.append(pd.DataFrame({"series": serie, "week": _wk(p.index), "curve": _en(name), "value": np.round(p.values, 1)}))
    return pd.concat(out, ignore_index=True)


def _forecast_total(history_weeks=26):
    act = weekly["TOTAL_TOP10"].iloc[-(HORIZON + history_weeks):]
    t = pd.DataFrame({"actual": act.values.astype(float)}, index=act.index)
    for name in _models():
        t[_en(name)] = predictions[("TOTAL_TOP10", name)].round(1)       # NaN before the test period
    return t.set_axis(_wk(t.index)).rename_axis("week").reset_index()


add("table_forecast_curves_by_series", _forecast_long)
add("line_forecast_vs_actual_total_top10", _forecast_total)
add("line_forecast_next_8_weeks", lambda: future.set_axis(_wk(future.index)).rename_axis("week").reset_index())

# ---------------------------------------------------------------- PCA on products
add("bar_pca_variance", lambda: eig_table.rename(columns={
    "composante": "component", "variance_expliquee_%": "variance_pct", "variance_cumulee_%": "cumulative_pct"})
    [["component", "variance_pct", "cumulative_pct"]])
add("table_pca_variable_correlations", lambda: (
    coord_var.iloc[:, :N_COMPONENTS].round(3).rename_axis("variable").reset_index()))

# ---------------------------------------------------------------- DS2: product clusters
add("line_kmeans_silhouette_by_k", lambda: pd.DataFrame({"k": list(K_RANGE), "silhouette": np.round(silhouettes, 4)}))
add("line_kmeans_inertia_by_k", lambda: pd.DataFrame({"k": list(K_RANGE), "inertia": np.round(inertias, 1)}))
add("bar_cluster_sizes", lambda: pd.DataFrame({
    "cluster": [f"Cluster {c}" for c in profile.index], "products": profile["nb_produits"].values,
    "share_of_products_pct": (profile["nb_produits"] / profile["nb_produits"].sum() * 100).round(1).values}))
add("table_cluster_profiles", lambda: (
    profile.rename(columns={"nb_produits": "products"}).rename_axis("cluster").reset_index()
           .assign(cluster=lambda d: d["cluster"].map(lambda c: f"Cluster {c}"))))
add("scatter_pca_product_clusters", lambda: pd.DataFrame({       # the notebook's sample (5,000 products)
    "x": np.round(X_pca[sample_idx, 0], 3), "y": np.round(X_pca[sample_idx, 1], 3),
    "group": [f"Cluster {c}" for c in kmeans.labels_[sample_idx]]}).head(15000))
add("table_dbscan_result", lambda: pd.DataFrame([{
    "eps": round(float(EPS), 4), "min_points": int(MIN_PTS), "clusters": int(n_clusters_db),
    "noise_pct": round(float(pct_noise), 2),
    "kmeans_vs_cah_agreement_ari": round(float(G["ari"]), 3) if "ari" in G else np.nan}]))

# ---------------------------------------------------------------- DS2: complementary categories and recommendations
add("table_association_rules", lambda: (
    rules.sort_values("lift", ascending=False).head(30)
         .rename(columns={"nb_paniers": "baskets", "support_%": "support_pct", "confiance_%": "confidence_pct"})))
add("bar_recommendation_hit_rate", lambda: (
    hit_rates.sort_values(ascending=False).rename_axis("strategy").reset_index(name="hit_rate_pct")
             .assign(strategy=lambda d: d["strategy"].map(lambda s: EN_STRATEGY.get(s, s)))))
add("table_summary_from_notebook", lambda: synthese.rename(columns={"objectif": "objective", "indicateur": "indicator", "valeur": "value"}))
add("table_method_notes", lambda: pd.DataFrame({"note": [
    "A forecasting model is only useful if it beats the naive forecast; read every WAPE next to the naive one.",
    "The model per series is chosen on a validation period; 'best on test a posteriori' is shown for information and is optimistic.",
    "Forecasts are evaluated on a single 13-week test period with less than two years of history: no yearly seasonality can be learned.",
    "The 'similar products' recommendation must beat both popularity and the trivial 'same category' rule to add value.",
    "Product clusters are weakly separated (low silhouette): they narrow the search for similar products rather than define clear segments.",
]}))

# ---------------------------------------------------------------- write: CSV always, SQL Server if configured
CSV_DIR.mkdir(parents=True, exist_ok=True)
for name, t in tables.items():
    t.to_csv(CSV_DIR / f"{name}.csv", index=False)
print(f"CSV : {len(tables)} files written to {CSV_DIR.resolve()}")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _engine():
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL
    if os.getenv("OLIST_DB_URL"):
        return create_engine(os.environ["OLIST_DB_URL"])
    if not (os.getenv("OLIST_SQL_SERVER") and os.getenv("OLIST_SQL_PASSWORD")):
        return None
    url = URL.create(
        "mssql+pyodbc",
        username=os.getenv("OLIST_SQL_USER", "sa"), password=os.environ["OLIST_SQL_PASSWORD"],
        host=os.environ["OLIST_SQL_SERVER"], port=int(os.getenv("OLIST_SQL_PORT", "1433")),
        database=os.getenv("OLIST_SQL_DATABASE", "olist_dashboard"),
        query={"driver": os.getenv("OLIST_SQL_DRIVER", "ODBC Driver 18 for SQL Server"),
               "Encrypt": "yes", "TrustServerCertificate": os.getenv("OLIST_SQL_TRUST_CERT", "yes")})
    return create_engine(url, fast_executemany=True)


try:
    engine = _engine()
    if engine is None:
        print("SQL : not configured (OLIST_SQL_SERVER / OLIST_SQL_PASSWORD not set) -> CSV only")
    else:
        from sqlalchemy.types import UnicodeText          # NVARCHAR on SQL Server: keeps accents in labels
        with engine.begin() as con:
            for name, t in tables.items():
                text_cols = {c: UnicodeText() for c in t.columns if not pd.api.types.is_numeric_dtype(t[c])}
                t.to_sql(f"{AXE}_{name}", con, if_exists="replace", index=False, chunksize=1000, dtype=text_cols)
        print(f"SQL : {len(tables)} tables written ({AXE}_*) to {engine.url.render_as_string(hide_password=True)}")
except Exception as e:
    print(f"SQL : FAILED ({type(e).__name__}: {str(e)[:300]})\n      The CSV files above are complete and can be used instead.")

print("\n".join(f"  {AXE}_{n:34s} {t.shape[0]:>6} rows x {t.shape[1]} cols" for n, t in tables.items()))
if skipped:
    print("SKIPPED (variable missing or error):\n  " + "\n  ".join(skipped))
