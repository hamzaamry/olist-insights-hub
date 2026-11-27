# =============================================================================
# EXPORT CELL - AXIS 2 (prospects)  ->  SQL Server tables axe2_*  +  CSV fallback
# Paste this as the LAST cell of the axis 2 notebook and run it after "Run all".
# It only reads variables already in memory and never changes them.
#
# Connection settings come from environment variables (or a .env file):
#   OLIST_SQL_SERVER, OLIST_SQL_PORT (1433), OLIST_SQL_DATABASE, OLIST_SQL_USER,
#   OLIST_SQL_PASSWORD, OLIST_SQL_DRIVER, OLIST_SQL_TRUST_CERT (yes for Docker)
#   or OLIST_DB_URL = a full SQLAlchemy URL.
# If none is set, only the CSV files in dashboard_data/axe2/ are written.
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

AXE = "axe2"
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



# ---------------------------------------------------------------- KPI cards
_k = []
kpi(_k, "Customers in the data", lambda: len(clients), "customers")
kpi(_k, "Prospects (whole period)", lambda: clients["prospect"].sum(), "customers")
kpi(_k, "Prospects on the cutoff date", lambda: len(prospects), "prospects")
kpi(_k, "Converted after the cutoff", lambda: prospects["cible"].sum(), "prospects")
kpi(_k, "Conversion rate (baseline for any model)", lambda: prospects["cible"].mean() * 100, "%")
kpi(_k, "Last order delivered", lambda: prospects["livree"].mean() * 100, "%")
kpi(_k, "Prospect model PR-AUC (cross-validation)", lambda: res_model.loc[best_model, "pr_auc_cv"], "score")
kpi(_k, "Prospect model PR-AUC (test)", lambda: res_model.loc[best_model, "pr_auc"], "score")
kpi(_k, "PR-AUC of a random model (conversion rate)", lambda: y_te_m.mean(), "score")
kpi(_k, "Prospect model ROC-AUC (test)", lambda: res_model.loc[best_model, "roc_auc"], "score")
kpi(_k, "Conversions in the top 10 % of scores", lambda: lift_model["buyers"].iloc[0] / lift_model["buyers"].sum() * 100, "%")
kpi(_k, "PCA: variance on 2 axes", lambda: pca.explained_variance_ratio_[:2].sum() * 100, "%")
add("kpis", lambda: pd.DataFrame(_k, columns=["kpi", "value", "unit"]))

# ---------------------------------------------------------------- raw data
add("line_orders_per_month", lambda: pd.DataFrame(
    {"month": par_mois.index.astype(str), "orders": par_mois.values}))
add("bar_undelivered_orders_by_status", lambda: (
    statuts.drop("delivered", errors="ignore").sort_values(ascending=False)
           .rename_axis("order_status").reset_index(name="orders")))
add("bar_customers_by_number_of_orders", lambda: pd.DataFrame(
    {"number_of_orders": [str(i) for i in groupes.index], "customers": groupes.values}))

# ---------------------------------------------------------------- prospects and target
add("bar_target_distribution", lambda: (
    prospects["cible"].map({0: "Did not order (0)", 1: "Ordered (1)"}).value_counts()
             .rename_axis("target").reset_index(name="prospects")))
add("bar_prospects_by_state", lambda: par_etat.rename_axis("state").reset_index(name="prospects"))
add("bar_conversion_rate_by_state", lambda: pd.DataFrame({        # states with enough prospects (filter of the notebook)
    "state": taux.index.astype(str), "conversion_rate_pct": (taux["mean"] * 100).round(3).values,
    "prospects": taux["count"].values}))
add("line_conversion_by_month_of_last_order", lambda: (
    prospects.groupby("mois_achat")["cible"].agg(conversion_rate_pct=lambda s: round(s.mean() * 100, 3), prospects="size")
             .rename_axis("month_of_last_order").reset_index()))


def _compare_groups():
    cols = [c for c in ["delai_livraison", "retard", "recence", "delai_approbation", "livree"] if c in prospects.columns]
    t = prospects.groupby("cible")[cols].mean().round(3)
    t.insert(0, "prospects", prospects.groupby("cible").size())
    return t.rename(index={0: "Did not order (0)", 1: "Ordered (1)"}).rename_axis("target").reset_index()


add("table_converted_vs_not_converted", _compare_groups)
add("bar_correlation_with_target", lambda: (
    corr["cible"].drop("cible").round(4).pipe(lambda s: s.reindex(s.abs().sort_values(ascending=False).index))
        .rename_axis("variable").reset_index(name="correlation")))

# ---------------------------------------------------------------- PCA
add("bar_pca_variance", lambda: pd.DataFrame({
    "component": [f"PC{i + 1}" for i in range(len(pca.explained_variance_ratio_))],
    "variance_pct": (pca.explained_variance_ratio_ * 100).round(2),
    "cumulative_pct": (pca.explained_variance_ratio_.cumsum() * 100).round(2)}))
add("table_pca_loadings", lambda: pd.DataFrame(
    np.round(loadings, 3), columns=["PC1", "PC2"], index=list(variables)).rename_axis("variable").reset_index())


def _pca_scatter(n_max=12000):
    xy = pca.transform(X_scaled)[:, :2]
    idx = np.random.default_rng(42).choice(len(xy), size=min(n_max, len(xy)), replace=False)   # random sample
    lab = prospects["cible"].map({0: "Did not order", 1: "Ordered"}).values
    return pd.DataFrame({"x": np.round(xy[idx, 0], 3), "y": np.round(xy[idx, 1], 3), "group": lab[idx]})


add("scatter_pca_prospects", _pca_scatter)
# ---------------------------------------------------------------- model: will a prospect order after the cutoff?
def _model_table():
    t = res_model.round(4).reset_index()
    ref = pd.DataFrame({"model": ["Reference: random model"], "pr_auc_cv": [round(float(y_te_m.mean()), 4)], "pr_auc": [round(float(y_te_m.mean()), 4)],
                        "roc_auc_cv": [0.5], "roc_auc": [0.5]})
    return pd.concat([t, ref], ignore_index=True)


add("table_prospect_models", _model_table)
add("bar_prospect_model_pr_auc", lambda: _model_table()[["model", "pr_auc_cv", "pr_auc"]])
add("bar_prospect_score_deciles", lambda: lift_model.reset_index().assign(decile=lambda d: "D" + d["decile"].astype(str))
    [["decile", "conversion_rate_pct", "lift"]])           # D1 = the 10 % best-scored prospects (test set)
add("bar_prospect_feature_importance", lambda: imp_model.round(5).rename_axis("feature").reset_index(name="importance").iloc[::-1])
add("table_method_notes", lambda: pd.DataFrame({"note": [
    "A prospect is a customer with a single order or an unfinished order before the cutoff date; the target is a DELIVERED order after it.",
    "Delivery / approval variables and the order status are recomputed as of the cutoff date, so nothing after it leaks into the features.",
    "With about 1 % of positives the model is judged on PR-AUC against the conversion rate (the random baseline), never on accuracy.",
    f"Selected model: {best_model}, chosen on cross-validated PR-AUC; the test split was used once. Imputation and scaling are fitted on the training set only.",
    "Result: ROC-AUC is about 0.5 and the lift by decile is flat: with only information known on the cutoff date, these features do not predict who will order. This is an honest negative result, not a bug; better features (browsing, marketing contact) would be needed.",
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
