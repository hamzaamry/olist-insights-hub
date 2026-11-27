# =============================================================================
# EXPORT CELL - AXIS 5 (seller risk)  ->  SQL Server tables axe5_*  +  CSV fallback
# Paste this as the LAST cell of the axis 5 notebook and run it after "Run all".
# It only reads variables already in memory and never changes them.
#
# Connection settings come from environment variables (or a .env file):
#   OLIST_SQL_SERVER, OLIST_SQL_PORT (1433), OLIST_SQL_DATABASE, OLIST_SQL_USER,
#   OLIST_SQL_PASSWORD, OLIST_SQL_DRIVER, OLIST_SQL_TRUST_CERT (yes for Docker)
#   or OLIST_DB_URL = a full SQLAlchemy URL.
# If none is set, only the CSV files in dashboard_data/axe5/ are written.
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

AXE = "axe5"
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


from sklearn.metrics import adjusted_rand_score

EN_LEVEL = {"Faible": "Low", "Moyen": "Medium", "Élevé": "High"}
EN_MODEL = {"RandomForest": "Random Forest", "GradientBoosting": "Gradient Boosting"}
_cl = lambda c: f"Cluster {c}"
_min_rev = lambda: int(G.get("MIN_REVIEWS", 10))

# ---------------------------------------------------------------- KPI cards
_k = []
kpi(_k, "Sellers", lambda: len(feat), "sellers")
kpi(_k, "Median orders per seller", lambda: feat["nb_orders"].median(), "orders")
kpi(_k, "Average review score", lambda: reviews["review_score"].mean(), "/ 5")
kpi(_k, "Seller clusters (K-Means)", lambda: K, "clusters")
kpi(_k, "K-Means silhouette", lambda: sils[list(ks).index(K)], "score")
kpi(_k, "K-Means / CAH agreement (ARI)", lambda: adjusted_rand_score(feat["cluster_kmeans"], feat["cluster_cah"]), "score")
kpi(_k, "Sellers scored (enough reviewed items)", lambda: len(df), "sellers")
kpi(_k, "Sellers at risk among those scored", lambda: df["at_risk"].mean() * 100, "%")
kpi(_k, "Risk model ROC-AUC (5-fold cross-validation)", lambda: cv_results[best_name]["AUC moyen"], "score")
kpi(_k, "Cross-validation standard deviation", lambda: cv_results[best_name]["écart-type"], "score")
kpi(_k, "ROC-AUC of a random model", lambda: 0.5, "score")
kpi(_k, "Sellers with a high risk score", lambda: (df["risk_level"].astype(str) == "Élevé").sum(), "sellers")
add("kpis", lambda: pd.DataFrame(_k, columns=["kpi", "value", "unit"]))

# ---------------------------------------------------------------- data and cleaning
add("table_cleaning_log", lambda: pd.DataFrame(cleaning_log).rename(columns={"règle": "rule", "touché": "rows_affected"}))
add("bar_sellers_by_state", lambda: (
    feat["seller_state"].value_counts().head(10).rename_axis("state").reset_index(name="sellers")))
add("bar_review_score_distribution", lambda: (
    reviews["review_score"].value_counts().sort_index().rename_axis("review_score").reset_index(name="reviews")
           .assign(review_score=lambda d: d["review_score"].astype(int).map(lambda n: f"{n} star" + ("" if n == 1 else "s")))))

# ---------------------------------------------------------------- DS1: seller clusters
add("line_kmeans_silhouette_by_k", lambda: pd.DataFrame({"k": list(ks), "silhouette": np.round(sils, 4)}))
add("line_kmeans_inertia_by_k", lambda: pd.DataFrame({"k": list(ks), "inertia": np.round(inertias, 1)}))
add("bar_cluster_sizes", lambda: pd.DataFrame({
    "cluster": [_cl(c) for c in profile.index], "sellers": profile["nb_vendeurs"].astype(int).values,
    "share_of_sellers_pct": (profile["nb_vendeurs"] / profile["nb_vendeurs"].sum() * 100).round(1).values}))
add("table_cluster_profiles", lambda: (
    profile.rename(columns={"nb_vendeurs": "sellers"}).rename_axis("cluster").reset_index()
           .assign(cluster=lambda d: d["cluster"].map(_cl))))
add("bar_cluster_review_and_lateness", lambda: pd.DataFrame({
    "cluster": [_cl(c) for c in profile.index], "avg_review": profile["avg_review"].values,
    "late_orders_pct": (profile["pct_late"] * 100).round(1).values,
    "bad_reviews_pct": (profile["pct_bad_reviews"] * 100).round(1).values}))
add("scatter_pca_seller_clusters", lambda: pd.DataFrame({
    "x": np.round(coords[:, 0], 3), "y": np.round(coords[:, 1], 3),
    "group": [_cl(c) for c in feat["cluster_kmeans"]]}).head(15000))

# ---------------------------------------------------------------- DS2: risk model
def _model_table():
    t = pd.DataFrame({
        "model": [EN_MODEL.get(n, n) for n in cv_results],
        "roc_auc_cv": [cv_results[n]["AUC moyen"] for n in cv_results],
        "cv_std": [cv_results[n]["écart-type"] for n in cv_results],
        "roc_auc_single_test_split": [results.get(n, np.nan) for n in cv_results]}).round(4)
    ref = pd.DataFrame({"model": ["Reference: random model"], "roc_auc_cv": [0.5], "cv_std": [np.nan],
                        "roc_auc_single_test_split": [0.5]})
    return pd.concat([t.sort_values("roc_auc_cv", ascending=False), ref], ignore_index=True)


add("table_risk_models", _model_table)
add("bar_risk_model_roc_auc", lambda: _model_table()[["model", "roc_auc_cv", "roc_auc_single_test_split"]])
add("bar_risk_feature_importance", lambda: (
    imp.sort_values(ascending=False).round(4).rename_axis("feature").reset_index(name="importance")))
add("line_precision_recall_by_threshold", lambda: pd.DataFrame(rows).rename(
    columns={"seuil": "threshold", "précision": "precision"})[["threshold", "precision", "recall"]].round(3))
add("table_threshold_tradeoff", lambda: pd.DataFrame(rows).rename(
    columns={"seuil": "threshold", "précision": "precision", "vendeurs signalés": "sellers_flagged"}).round(3))


def _levels():
    lv = df["risk_level"].astype(str).map(lambda s: EN_LEVEL.get(s, s))
    t = (pd.DataFrame({"risk_level": lv.values, "at_risk": df["at_risk"].values, "score": df["risk_score"].values})
           .groupby("risk_level").agg(sellers=("at_risk", "size"),
                                      observed_at_risk_pct=("at_risk", lambda s: round(s.mean() * 100, 1)),
                                      avg_risk_score=("score", lambda s: round(s.mean(), 1))))
    return t.reindex([l for l in ["Low", "Medium", "High"] if l in t.index]).reset_index()


add("bar_risk_levels", _levels)        # observed_at_risk_pct checks that the levels are ordered as expected
add("bar_risk_by_cluster", lambda: pd.DataFrame({      # only sellers that were scored: read the rate with the count
    "cluster": [_cl(c) for c in risk_by_cluster.index],
    "at_risk_pct": (risk_by_cluster["taux_a_risque"] * 100).round(1).values,
    "avg_risk_score": risk_by_cluster["score_moyen"].round(1).values,
    "sellers_scored": risk_by_cluster["nb_vendeurs"].astype(int).values}))
add("bar_risk_by_state", lambda: (
    df.groupby("state_grp").agg(at_risk_pct=("at_risk", lambda s: round(s.mean() * 100, 1)),
                                avg_risk_score=("risk_score", lambda s: round(s.mean(), 1)), sellers_scored=("at_risk", "size"))
      .sort_values("at_risk_pct", ascending=False).rename_axis("state").reset_index()))
add("scatter_late_orders_vs_review", lambda: pd.DataFrame({      # x = % of late orders, y = average review, one point per scored seller
    "x": (df["pct_late"] * 100).round(2).values, "y": df["avg_review"].round(3).values,
    "group": df["risk_level"].astype(str).map(lambda s: EN_LEVEL.get(s, s)).values}).dropna().head(15000))
add("table_top_50_risk_scores", lambda: (
    scores.head(50).assign(risk_level=lambda d: d["risk_level"].astype(str).map(lambda s: EN_LEVEL.get(s, s)),
                           pct_late=lambda d: (d["pct_late"] * 100).round(1), avg_review=lambda d: d["avg_review"].round(2))
          .rename(columns={"pct_late": "late_orders_pct", "at_risk": "at_risk_observed"})))
add("table_method_notes", lambda: pd.DataFrame({"note": [
    "A seller is 'at risk' when the average review is below 3.5 or at least 25 % of reviews are 1-2 stars; the definition is a business choice.",
    "Features and target cover the same period: the model explains which sellers have bad reviews, it does not forecast future risk.",
    f"Only sellers with at least {_min_rev()} reviewed items are scored; the count is of item rows, not of distinct reviews.",
    "Clusters were built with the review variables, so the risk rate per cluster is partly circular; read it with the number of sellers.",
    "The ROC-AUC shown is the cross-validated one; the single test split is given for information only.",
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
