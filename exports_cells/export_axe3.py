# =============================================================================
# EXPORT CELL - AXIS 3 (delivery)  ->  SQL Server tables axe3_*  +  CSV fallback
# Paste this as the LAST cell of the axis 3 notebook and run it after "Run all".
# It only reads variables already in memory and never changes them.
#
# Connection settings come from environment variables (or a .env file):
#   OLIST_SQL_SERVER, OLIST_SQL_PORT (1433), OLIST_SQL_DATABASE, OLIST_SQL_USER,
#   OLIST_SQL_PASSWORD, OLIST_SQL_DRIVER, OLIST_SQL_TRUST_CERT (yes for Docker)
#   or OLIST_DB_URL = a full SQLAlchemy URL.
# If none is set, only the CSV files in dashboard_data/axe3/ are written.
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

AXE = "axe3"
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


from sklearn.metrics import silhouette_score

EN_MODEL = {"Régression logistique (ACP)": "Logistic regression (PCA)", "Régression logistique": "Logistic regression",
            "Régression linéaire (ACP)": "Linear regression (PCA)", "Random Forest": "Random Forest",
            "Gradient Boosting": "Gradient Boosting", "Estimation Olist": "Olist estimate (promised date)",
            "Moyenne du train": "Train mean (naive baseline)"}
_en = lambda s: EN_MODEL.get(str(s), str(s).replace("FINAL :", "FINAL:").replace("seuil", "threshold"))
_base = lambda: float(yc_te.mean())                         # PR-AUC of a random model = late rate in the test set


def _undummy(prefix):
    cols = [c for c in df.columns if c.startswith(prefix)]
    lab = df[cols].idxmax(axis=1).str.replace(prefix, "", regex=False)
    return lab.where(df[cols].sum(axis=1) > 0, "other (reference level)")   # drop_first=True leaves one all-zero level


def _late_by(series, label, sort=True):
    t = (pd.DataFrame({label: series.astype(str).values, "late": df["is_late"].values, "days": df["delivery_days"].values})
           .groupby(label, sort=False).agg(late_rate_pct=("late", lambda s: round(s.mean() * 100, 2)),
                                           avg_delivery_days=("days", lambda s: round(s.mean(), 2)), orders=("late", "size")))
    return (t.sort_values("late_rate_pct", ascending=False) if sort else t).reset_index()


# ---------------------------------------------------------------- KPI cards
_fin = lambda: final_row if "final_row" in G else metrics_clf.loc[metrics_clf["PR-AUC"].idxmax()]
_k = []
kpi(_k, "Delivered orders analysed", lambda: len(df), "orders")
kpi(_k, "Late deliveries", lambda: df["is_late"].mean() * 100, "%")
kpi(_k, "Median delivery time", lambda: df["delivery_days"].median(), "days")
kpi(_k, "Average margin of the promised date", lambda: (df["estimated_days"] - df["delivery_days"]).mean(), "days")
kpi(_k, "Late-delivery model PR-AUC (test, random split)", lambda: _fin()["PR-AUC"], "score")
kpi(_k, "PR-AUC of a random model (late rate)", _base, "score")
kpi(_k, "Late-delivery model ROC-AUC (test)", lambda: _fin()["ROC-AUC"], "score")
kpi(_k, "Recall at the chosen threshold", lambda: _fin()["Rappel"] * 100, "%")
kpi(_k, "Precision at the chosen threshold", lambda: _fin()["Précision"] * 100, "%")
kpi(_k, "Late deliveries caught in the 10 % riskiest orders", lambda: lift.iloc[0]["% des retards captés (cumulé)"], "%")
kpi(_k, "Delivery-time model MAE (test)", lambda: metrics_reg.loc[best_reg, "MAE (jours)"], "days")
kpi(_k, "MAE of the train-mean baseline", lambda: metrics_reg.loc["Moyenne du train", "MAE (jours)"], "days")
kpi(_k, "Delivery-time model R2 (test)", lambda: metrics_reg.loc[best_reg, "R²"], "score")
kpi(_k, "K-Means clusters", lambda: K, "clusters")
kpi(_k, "K-Means silhouette (sample)", lambda: silhouette_score(P_s, lab_km[idx_s]), "score")
add("kpis", lambda: pd.DataFrame(_k, columns=["kpi", "value", "unit"]))

# ---------------------------------------------------------------- data preparation and exploration
EN_STEP = {"Commandes brutes": "Raw orders", "Statut = delivered": "Status = delivered",
           "Date de livraison présente": "Delivery date present", "Dates cohérentes": "Consistent dates",
           "Date d'approbation présente": "Approval date present"}
add("bar_cleaning_funnel", lambda: pd.DataFrame(
    [(EN_STEP.get(str(a), "After removing rows with missing values"), int(b)) for a, b in st], columns=["step", "orders"]))


def _late_by_month():
    m_ = raw[raw["order_status"] == "delivered"].dropna(subset=["order_delivered_customer_date"])
    late_ = m_["order_delivered_customer_date"].dt.normalize() > m_["order_estimated_delivery_date"].dt.normalize()
    t = (pd.DataFrame({"month": m_["order_purchase_timestamp"].dt.to_period("M").astype(str), "late": late_})
           .groupby("month")["late"].agg(late_rate_pct=lambda s: round(s.mean() * 100, 2), orders="size").reset_index())
    return t[t["orders"] >= 200]                             # same filter as the notebook's chart


add("line_late_rate_by_month", _late_by_month)
add("bar_late_rate_by_customer_region", lambda: _late_by(_undummy("cust_region_"), "customer_region"))
add("bar_late_rate_by_seller_region", lambda: _late_by(_undummy("sell_region_"), "seller_region"))
add("bar_late_rate_by_product_category", lambda: _late_by(_undummy("macro_category_"), "product_category"))
add("bar_late_rate_by_payment_type", lambda: _late_by(_undummy("main_payment_type_"), "payment_type"))


def _late_by_distance():
    cut = pd.qcut(df["distance_km"], 5, duplicates="drop")
    lab = cut.cat.rename_categories([f"{max(i.left, 0):.0f}-{i.right:.0f} km" for i in cut.cat.categories])
    return _late_by(lab, "distance", sort=False).sort_values("avg_delivery_days")


add("bar_late_rate_by_distance", _late_by_distance)

# ---------------------------------------------------------------- PCA
add("bar_pca_variance", lambda: pd.DataFrame(
    {"component": PCs, "variance_pct": np.round(var, 2), "cumulative_pct": np.round(cum, 2)}))
add("table_pca_variable_correlations", lambda: L.round(3).rename_axis("variable").reset_index())


def _pca_scatter(n_max=12000):
    idx = np.random.default_rng(42).choice(len(scores), size=min(n_max, len(scores)), replace=False)
    return pd.DataFrame({"x": np.round(scores[idx, 0], 3), "y": np.round(scores[idx, 1], 3),
                         "group": np.where(yc_tr.values[idx] == 1, "Late", "On time")})


add("scatter_pca_orders", _pca_scatter)

# ---------------------------------------------------------------- DS1: late-delivery classification
def _clf_table():
    t = table if ("table" in G and "PR-AUC" in getattr(table, "columns", [])) else metrics_clf
    t = t.rename(columns={"Accuracy": "accuracy", "Précision": "precision", "Rappel": "recall", "F1": "f1",
                          "ROC-AUC": "roc_auc", "PR-AUC": "pr_auc"}).astype(float).round(4)
    t.index = [_en(i) for i in t.index]
    ref = pd.DataFrame({"accuracy": [1 - _base()], "precision": [np.nan], "recall": [0.0], "f1": [0.0],
                        "roc_auc": [0.5], "pr_auc": [_base()]}, index=["Reference: always predict on time"]).round(4)
    return pd.concat([t, ref]).rename_axis("model").reset_index()


add("table_classification_models", _clf_table)
add("bar_classification_pr_auc", lambda: _clf_table()[["model", "pr_auc", "roc_auc"]])
add("table_cv_models_with_and_without_pca", lambda: (
    cmp.rename(columns={"Modèle": "model", "Données": "data", "PR-AUC": "pr_auc_cv", "écart-type": "std",
                        "ROC-AUC": "roc_auc_cv"}).round(4)
       .assign(model=lambda d: d["model"].map(_en),
               data=lambda d: d["data"].str.replace("Sans ACP", "Without PCA").str.replace("Avec ACP", "With PCA"))))
add("table_hyperparameter_tuning", lambda: (
    tune.round(4).rename(columns={"PR-AUC avant réglage": "pr_auc_before", "PR-AUC après réglage": "pr_auc_after"})
        .rename_axis("model").reset_index()))


def _lift():
    t = lift.reset_index()
    return pd.DataFrame({"decile": [f"D{int(i):02d}" for i in t["decile"]],
                         "late_rate_pct": (t["taux"] * 100).round(2), "lift": t["lift"].round(2),
                         "late_caught_cumulative_pct": t["% des retards captés (cumulé)"].round(2),
                         "orders": t["commandes"].astype(int)})


add("bar_lift_by_risk_decile", _lift)
add("line_cumulative_gain", lambda: pd.DataFrame({
    "pct_of_orders_checked": np.arange(0, 101, 10),
    "model": np.r_[0, lift["% des retards captés (cumulé)"].values].round(2),
    "random": np.arange(0, 101, 10).astype(float)}))
add("bar_importance_late_permutation", lambda: (
    imp.sort_values(ascending=False).head(15).round(5).rename_axis("feature").reset_index(name="pr_auc_drop")))
add("bar_importance_late_random_forest", lambda: (
    imp_c.sort_values(ascending=False).round(4).rename_axis("feature").reset_index(name="importance")))

# ---------------------------------------------------------------- DS2: delivery-time regression
def _reg_table():
    t = metrics_reg.rename(columns={"MAE (jours)": "mae_days", "RMSE (jours)": "rmse_days", "R²": "r2"}).round(3)
    t.index = [_en(i) for i in t.index]
    return t.sort_values("mae_days").rename_axis("model").reset_index()


add("table_regression_models", _reg_table)
add("bar_regression_mae", lambda: _reg_table()[["model", "mae_days", "rmse_days"]])
add("bar_importance_delivery_time_random_forest", lambda: (
    imp_r.sort_values(ascending=False).round(4).rename_axis("feature").reset_index(name="importance")))


def _actual_vs_predicted(n_max=6000):
    col = f"y_hat | {best_reg}"
    idx = np.random.default_rng(0).choice(len(res_reg), size=min(n_max, len(res_reg)), replace=False)
    return pd.DataFrame({"x": res_reg["y"].values[idx].round(2), "y": res_reg[col].values[idx].round(2),
                         "group": _en(best_reg)})


add("scatter_delivery_actual_vs_predicted", _actual_vs_predicted)      # x = actual days, y = predicted days

# ---------------------------------------------------------------- clustering
add("line_kmeans_silhouette_by_k", lambda: pd.DataFrame({"k": list(ks), "silhouette": np.round(sil, 4)}))
add("line_kmeans_inertia_by_k", lambda: pd.DataFrame({"k": list(ks), "inertia": np.round(inertia, 1)}))
add("bar_cluster_late_rate", lambda: pd.DataFrame({
    "cluster": [f"Cluster {c}" for c in tgt.index], "late_rate_pct": (tgt["taux_retard"] * 100).round(2).values,
    "avg_delivery_days": tgt["delai_moyen"].round(2).values, "orders": tgt["taille"].values}))
add("table_cluster_profiles", lambda: (
    prof.round(3).rename_axis("cluster").reset_index().assign(cluster=lambda d: d["cluster"].map(lambda c: f"Cluster {c}"))))
add("table_kmeans_vs_dbscan", lambda: pd.DataFrame({
    "method": [str(i) for i in comp.index], "clusters": comp["Clusters"].values,
    "noise_pct": comp["% bruit"].round(2).values, "silhouette": comp["Silhouette"].round(3).values,
    "late_rate_gap_points": comp.iloc[:, 3].round(2).values}))

add("table_method_notes", lambda: pd.DataFrame({"note": [
    "Scores come from a random stratified split: every period is seen in training, so performance on future orders is probably lower.",
    "Judge the late-delivery model on PR-AUC against the late rate, not on accuracy (always predicting 'on time' already gives a high accuracy).",
    "Olist's promised date is deliberately padded, so its MAE is not a fair baseline; compare the regression with the train mean.",
    "The model uses the payment approval delay, so the prediction is made after approval, not at the moment of purchase.",
    "Cluster structure is weak (low silhouette); the DBSCAN silhouette excludes noise points and is not comparable with K-Means.",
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
