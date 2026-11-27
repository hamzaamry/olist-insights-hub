# =============================================================================
# EXPORT CELL - AXIS 1 (customers)  ->  SQL Server tables axe1_*  +  CSV fallback
# Paste this as the LAST cell of the axis 1 notebook and run it after "Run all".
# It only reads variables already in memory and never changes them.
#
# Connection settings come from environment variables (or a .env file):
#   OLIST_SQL_SERVER, OLIST_SQL_PORT (1433), OLIST_SQL_DATABASE, OLIST_SQL_USER,
#   OLIST_SQL_PASSWORD, OLIST_SQL_DRIVER, OLIST_SQL_TRUST_CERT (yes for Docker)
#   or OLIST_DB_URL = a full SQLAlchemy URL.
# If none is set, only the CSV files in dashboard_data/axe1/ are written.
# =============================================================================
import os, re
from pathlib import Path
import numpy as np
import pandas as pd

try:                                    # load .env BEFORE reading OLIST_CSV_DIR below
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

AXE = "axe1"
CSV_DIR = Path(os.getenv("OLIST_CSV_DIR", "dashboard_data")) / AXE
G = globals()
tables, skipped = {}, []


def add(name, build):
    """Build one result table; if a variable is missing, skip it instead of stopping."""
    try:
        t = build()
        t = t.copy()
        t.columns = [re.sub(r"[^0-9a-zA-Z]+", "_", str(c).replace("%", "pct")).strip("_").lower() for c in t.columns]
        tables[name] = t.replace([np.inf, -np.inf], np.nan)
    except Exception as e:
        skipped.append(f"{name}: {type(e).__name__}: {e}")


def kpi(rows, label, value, unit=""):
    try:
        rows.append({"kpi": label, "value": round(float(value()), 4), "unit": unit})
    except Exception as e:
        skipped.append(f"kpis / {label}: {type(e).__name__}: {e}")


_clu_vars = G.get("cluster_features", G.get("features"))      # updated notebook: 4 continuous variables
_k_list = list(G["ks"]) if "ks" in G else []
_lab = lambda c: f"Cluster {c}"

# ---------------------------------------------------------------- KPI cards
def _decile_lift():
    return te.head(int(0.10 * len(te))).y.mean() / te.y.mean()

from sklearn.metrics import average_precision_score, roc_auc_score, silhouette_score, precision_score, recall_score, f1_score

_k = []
kpi(_k, "Customers (delivered orders)", lambda: len(clients), "customers")
kpi(_k, "Repeat customers", lambda: cp["recurrent"].mean() * 100, "%")
kpi(_k, "Average total spend", lambda: clients["montant_total"].mean(), "R$")
kpi(_k, "Median recency", lambda: clients["recence"].median(), "days")
kpi(_k, "PCA: variance on 2 axes", lambda: pca.explained_variance_ratio_[:2].sum() * 100, "%")
kpi(_k, "K-Means clusters", lambda: K, "clusters")
kpi(_k, "K-Means silhouette (sample)",
    lambda: silhouette_score(cp_scaled[_clu_vars].values[idx_sample], kmeans.labels_[idx_sample]), "score")
kpi(_k, "Repurchase within window: base rate", lambda: y_te.mean() * 100, "%")
kpi(_k, "Repurchase model PR-AUC (test)", lambda: average_precision_score(y_te, p_te), "score")
kpi(_k, "Repurchase model ROC-AUC (test)", lambda: roc_auc_score(y_te, p_te), "score")
kpi(_k, "Repurchase lift in top 10 %", _decile_lift, "x")
add("kpis", lambda: pd.DataFrame(_k, columns=["kpi", "value", "unit"]))

# ---------------------------------------------------------------- descriptive
add("line_orders_per_month", lambda: (
    df.assign(month=df["order_purchase_timestamp"].dt.to_period("M").astype(str))
      .groupby("month").agg(orders=("order_id", "nunique"), revenue=("montant", "sum")).round(2).reset_index()))
add("bar_customers_by_state", lambda: (
    clients.groupby("etat").agg(customers=("customer_unique_id", "size"), avg_spend=("montant_total", "mean"))
           .round(2).sort_values("customers", ascending=False).reset_index().rename(columns={"etat": "state"})))
add("bar_payment_type", lambda: (
    clients["type_paiement"].value_counts().rename_axis("payment_type").reset_index(name="customers")))

# ---------------------------------------------------------------- PCA
add("bar_pca_variance", lambda: eig[["component", "variance_%", "cumul_%"]]
    .rename(columns={"variance_%": "variance_pct", "cumul_%": "cumulative_pct"}))
add("table_pca_loadings", lambda: loadings.iloc[:, :3].round(3).rename_axis("variable").reset_index())

# ---------------------------------------------------------------- clustering
add("line_kmeans_choice_of_k", lambda: pd.DataFrame(
    {"k": _k_list, "silhouette": sil, "davies_bouldin": dbi}).round(4))
add("line_kmeans_inertia", lambda: pd.DataFrame({"k": _k_list, "inertia": inertia}).round(1))
add("bar_cluster_sizes", lambda: (
    prof[["n_clients", "% of clients"]].rename(columns={"n_clients": "customers", "% of clients": "pct_of_customers"})
        .rename_axis("cluster").reset_index().assign(cluster=lambda d: d["cluster"].map(_lab))))
add("bar_cluster_avg_spend", lambda: (
    prof[["montant_total", "frais_port"]].rename(columns={"montant_total": "avg_spend", "frais_port": "avg_freight"})
        .rename_axis("cluster").reset_index().assign(cluster=lambda d: d["cluster"].map(_lab))))
add("table_cluster_profiles", lambda: (
    prof.rename_axis("cluster").reset_index().assign(cluster=lambda d: d["cluster"].map(_lab))))
add("scatter_pca_clusters", lambda: pd.DataFrame({          # sample already drawn in the notebook (max 10,000 points)
    "x": np.round(coords[idx_sample, 0], 3), "y": np.round(coords[idx_sample, 1], 3),
    "group": [_lab(c) for c in kmeans.labels_[idx_sample]]}).head(15000))
add("table_dbscan_eps_grid", lambda: pd.DataFrame(rows)[["eps", "clusters", "noise_%", "silhouette"]])

# ---------------------------------------------------------------- models
add("bar_segment_model_importance", lambda: (
    pd.Series(xgb_seg.feature_importances_, index=list(xgb_seg.feature_names_in_)).round(4)
      .sort_values(ascending=False).rename_axis("feature").reset_index(name="importance")))
add("bar_repurchase_importance", lambda: (
    pd.Series(xgb_rep.get_booster().get_score(importance_type="gain")).round(3)
      .sort_values(ascending=False).head(15).rename_axis("feature").reset_index(name="gain")))


def _repurchase_metrics():
    return pd.DataFrame([
        ("Customers in test set", len(y_te)), ("Base rate (PR-AUC of a random model)", y_te.mean()),
        ("PR-AUC", average_precision_score(y_te, p_te)), ("ROC-AUC", roc_auc_score(y_te, p_te)),
        ("Decision threshold (chosen on validation)", best_thr),
        ("Precision at threshold", precision_score(y_te, pred_te, zero_division=0)),
        ("Recall at threshold", recall_score(y_te, pred_te)), ("F1 at threshold", f1_score(y_te, pred_te)),
        ("Lift in top 10 %", _decile_lift()), ("Window (days)", G.get("WINDOW", np.nan)),
    ], columns=["metric", "value"]).assign(value=lambda d: d["value"].astype(float).round(4))


def _lift_by_decile():
    d = te.reset_index(drop=True).copy()                     # te is sorted by decreasing score in the notebook
    d = d.sort_values("p", ascending=False).reset_index(drop=True)
    d["decile"] = pd.qcut(d.index, 10, labels=[f"D{i:02d}" for i in range(1, 11)])
    out = d.groupby("decile", observed=True)["y"].agg(customers="size", repeat_rate="mean").reset_index()
    out["lift"] = (out["repeat_rate"] / d["y"].mean()).round(2)
    out["repeat_rate_pct"] = (out.pop("repeat_rate") * 100).round(2)
    return out[["decile", "repeat_rate_pct", "lift", "customers"]].astype({"decile": str})


add("table_repurchase_metrics", _repurchase_metrics)
add("bar_repurchase_lift_by_decile", _lift_by_decile)
add("table_method_notes", lambda: pd.DataFrame({"note": [
    "Clusters are built on the continuous variables only; the repeat and multi-item rates describe them afterwards.",
    "The segment model predicts the K-Means label from the same variables: its accuracy is not a performance result.",
    "The repurchase model is evaluated on a random stratified split; compare PR-AUC with the base rate, not with accuracy.",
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
