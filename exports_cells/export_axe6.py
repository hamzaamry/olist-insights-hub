# =============================================================================
# EXPORT CELL - AXIS 6 (seller acquisition)  ->  SQL Server tables axe6_*  +  CSV fallback
# Paste this as the LAST cell of the axis 6 notebook and run it after "Run all".
# It only reads variables already in memory and never changes them.
#
# Connection settings come from environment variables (or a .env file):
#   OLIST_SQL_SERVER, OLIST_SQL_PORT (1433), OLIST_SQL_DATABASE, OLIST_SQL_USER,
#   OLIST_SQL_PASSWORD, OLIST_SQL_DRIVER, OLIST_SQL_TRUST_CERT (yes for Docker)
#   or OLIST_DB_URL = a full SQLAlchemy URL.
# If none is set, only the CSV files in dashboard_data/axe6/ are written.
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

AXE = "axe6"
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


EN_MODEL = {"Régression logistique": "Logistic regression (baseline)", "Random Forest": "Random Forest", "XGBoost": "XGBoost"}
EN_CHANNEL = {"reseaux_sociaux": "Social networks", "presse_medias": "Press / media (proxy)", "recherche": "Search",
              "email": "Email", "direct": "Direct traffic", "inconnu": "Unknown"}
EN_TIER = {"faible": "Low", "moyen": "Medium", "élevé": "High"}
_en = lambda m: EN_MODEL.get(str(m), str(m))
_ch = lambda c: EN_CHANNEL.get(str(c), str(c))
_sellers = lambda: G["dso2_all"] if "dso2_all" in G else dso2          # all signed sellers (dso2 is cut to eligible ones)
_elig = lambda: _sellers()[_sellers()["eligible_target"] == 1]
_pct = lambda s: round(float(s.mean()) * 100, 2)
_win = lambda: int(G.get("WINDOW", 90))

# ---------------------------------------------------------------- KPI cards
_k = []
kpi(_k, "Marketing leads", lambda: len(dso1), "leads")
kpi(_k, "Signed sellers", lambda: dso1["converted"].sum(), "sellers")
kpi(_k, "Lead conversion rate", lambda: dso1["converted"].mean() * 100, "%")
kpi(_k, "Median days from first contact to signature", lambda: _sellers()["days_to_close"].median(), "days")
kpi(_k, "Lead model PR-AUC (cross-validation)", lambda: res1.loc[CHOIX1, "cv_moyenne"], "score")
kpi(_k, "Lead model: logistic regression PR-AUC (cross-validation)", lambda: res1.loc["Régression logistique", "cv_moyenne"], "score")
kpi(_k, "PR-AUC of a random model (conversion rate)", lambda: y1.mean(), "score")
kpi(_k, "Lead model PR-AUC (test)", lambda: res1.loc[CHOIX1, "score_test"], "score")
kpi(_k, "Sellers with enough history to be judged", lambda: len(_elig()), "sellers")
kpi(_k, "Sellers with no sale after signature (at risk)", lambda: _elig()["is_risk"].mean() * 100, "%")
kpi(_k, "Seller-risk model ROC-AUC (cross-validation)", lambda: res2.loc[CHOIX2, "cv_moyenne"], "score")
kpi(_k, "Seller-risk model: cross-validation standard deviation", lambda: res2.loc[CHOIX2, "cv_ecart_type"], "score")
kpi(_k, "ROC-AUC of a random model", lambda: 0.5, "score")
kpi(_k, "Seller profiles (clusters)", lambda: comparaison.loc[METHODE_RETENUE, "n_clusters"], "clusters")
kpi(_k, "Cluster silhouette", lambda: comparaison.loc[METHODE_RETENUE, "silhouette"], "score")
add("kpis", lambda: pd.DataFrame(_k, columns=["kpi", "value", "unit"]))

# ---------------------------------------------------------------- funnel
def _by_month():
    return (dso1.groupby("contact_year_month")["converted"].agg(leads="size", signed="sum", rate="mean")
                .rename_axis("month_of_first_contact").reset_index())


add("line_leads_by_month", lambda: _by_month()[["month_of_first_contact", "leads", "signed"]])
add("line_conversion_rate_by_month", lambda: _by_month().assign(           # recent months had less time to sign
    conversion_rate_pct=lambda d: (d["rate"] * 100).round(2))[["month_of_first_contact", "conversion_rate_pct"]])
add("bar_conversion_by_origin", lambda: (
    dso1.groupby("origin")["converted"].agg(conversion_rate_pct=_pct, leads="size", signed="sum")
        .sort_values("conversion_rate_pct", ascending=False).reset_index()))
add("bar_channel_sensitivity_index", lambda: pd.DataFrame({     # 100 = average conversion
    "channel_group": [_ch(c) for c in indice_canal.index],
    "observed_index": indice_canal["indice_observe"].values, "model_index": indice_canal["indice_modele"].values,
    "conversion_rate_pct": (indice_canal["taux_observe"] * 100).round(2).values, "leads": indice_canal["leads"].values}))


def _days_to_close():
    bins, labels = [-1, 7, 14, 30, 60, 120, 10000], ["0-7", "8-14", "15-30", "31-60", "61-120", "over 120"]
    return (pd.cut(_sellers()["days_to_close"], bins=bins, labels=labels).value_counts().reindex(labels)
              .rename_axis("days_to_signature").reset_index(name="sellers").astype({"days_to_signature": str}))


add("bar_days_to_signature", _days_to_close)

# ---------------------------------------------------------------- DSO 1: lead conversion model
def _model_table(res, ref_score, metric):
    t = pd.DataFrame({
        "model": [_en(i) for i in res.index], f"{metric}_cv": res["cv_moyenne"].values, "cv_std": res["cv_ecart_type"].values,
        f"{metric}_train": res["score_train"].values, f"{metric}_test": res["score_test"].values,
        "recall_test": res["rappel_test"].values, "precision_test": res["precision_test"].values,
        "f1_test": res["f1_test"].values}).round(4).sort_values(f"{metric}_cv", ascending=False)
    ref = pd.DataFrame({"model": ["Reference: random model"], f"{metric}_cv": [round(float(ref_score), 4)],
                        f"{metric}_test": [round(float(ref_score), 4)]})
    return pd.concat([t, ref], ignore_index=True)


add("table_lead_models", lambda: _model_table(res1, y1.mean(), "pr_auc"))
add("bar_lead_model_pr_auc", lambda: _model_table(res1, y1.mean(), "pr_auc")[["model", "pr_auc_cv", "pr_auc_test"]])
add("bar_lead_feature_importance", lambda: (
    imp1.sort_values(ascending=False).round(4).rename_axis("feature").reset_index(name="importance")))


def _lead_deciles():
    d = dso1[["proba_conversion", "converted"]].sort_values("proba_conversion", ascending=False).reset_index(drop=True)
    d["decile"] = pd.qcut(d.index, 10, labels=[f"D{i:02d}" for i in range(1, 11)])
    t = d.groupby("decile", observed=True)["converted"].agg(leads="size", rate="mean").reset_index()
    return pd.DataFrame({"score_decile": t["decile"].astype(str), "conversion_rate_pct": (t["rate"] * 100).round(2),
                         "lift": (t["rate"] / d["converted"].mean()).round(2), "leads": t["leads"]})


add("bar_lead_score_deciles", _lead_deciles)       # scores are out-of-fold: each lead is scored by a model that did not see it

# ---------------------------------------------------------------- DSO 2: signed sellers and risk
def _risk_by(col, top=None, mapper=None):
    e = _elig()
    t = e.groupby(col)["is_risk"].agg(at_risk_pct=_pct, sellers="size").sort_values("sellers", ascending=False)
    t = (t.head(top) if top else t).sort_values("at_risk_pct", ascending=False).reset_index()
    if mapper:
        t[col] = t[col].map(mapper)
    return t


add("bar_risk_by_business_segment", lambda: _risk_by("business_segment", top=12))
add("bar_risk_by_lead_type", lambda: _risk_by("lead_type"))
add("bar_risk_by_channel_group", lambda: _risk_by("canal_groupe", mapper=_ch).rename(columns={"canal_groupe": "channel_group"}))
add("table_seller_risk_models", lambda: _model_table(res2, 0.5, "roc_auc"))
add("bar_seller_risk_model_roc_auc", lambda: _model_table(res2, 0.5, "roc_auc")[["model", "roc_auc_cv", "roc_auc_test"]])
add("bar_seller_risk_feature_importance", lambda: (
    imp2.sort_values(ascending=False).round(4).rename_axis("feature").reset_index(name="importance")))


def _tiers():
    s = scores2.assign(tier=scores2["niveau_risque"].astype(str).map(lambda x: EN_TIER.get(x, x)),
                       judged=scores2["statut"].astype(str).str.startswith("éligible"))
    obs = s[s["judged"]].groupby("tier")["is_risk"].agg(observed_at_risk_pct=_pct, sellers_judged="size")
    rec = s[~s["judged"]].groupby("tier").size().rename("recent_sellers_to_watch")
    t = obs.join(rec, how="outer").fillna({"recent_sellers_to_watch": 0})
    return t.reindex([x for x in ["Low", "Medium", "High"] if x in t.index]).rename_axis("risk_tier").reset_index()


add("bar_seller_risk_tiers", _tiers)               # out-of-sample check: observed risk should rise from Low to High

# ---------------------------------------------------------------- seller profiles (factor analysis + clustering)
add("bar_pca_variance", lambda: pd.DataFrame({
    "component": [f"CP{i + 1}" for i in range(min(10, len(var)))],
    "variance_pct": (np.asarray(var)[:10] * 100).round(2), "cumulative_pct": (np.asarray(cum)[:10] * 100).round(2)}))
add("line_kmeans_silhouette_by_k", lambda: pd.DataFrame(
    {"k": list(res_km.index), "silhouette": res_km["silhouette"].values}))
add("line_kmeans_inertia_by_k", lambda: pd.DataFrame(
    {"k": list(res_km.index), "inertia": res_km["inertie"].round(1).values}))
add("table_kmeans_vs_dbscan", lambda: pd.DataFrame({
    "method": [str(i) for i in comparaison.index], "parameters": comparaison["parametres"].values,
    "clusters": comparaison["n_clusters"].values, "noise_pct": comparaison["bruit_%"].values,
    "smallest_cluster": comparaison["plus_petit_cluster"].values, "silhouette": comparaison["silhouette"].values,
    "valid": comparaison["valide"].astype(str).values}))
add("bar_seller_profiles_risk", lambda: pd.DataFrame({
    "profile": [f"{c} - {n}" for c, n in zip(profils.index, profils["nom"])],
    "at_risk_pct": profils["taux_risque_%"].values, "sellers": profils["vendeurs"].values}))
add("table_seller_profiles", lambda: profils.rename(columns={
    "vendeurs": "sellers", "taux_risque_%": "at_risk_pct", "canal": "channel", "disc_dominant": "dominant_disc_profile",
    "delai_signature_median_j": "median_days_to_signature", "nom": "profile_name"}).rename_axis("cluster").reset_index())
add("scatter_seller_profiles", lambda: pd.DataFrame({          # first two factor axes, one point per signed seller
    "x": np.round(X_clu[:, 0], 3), "y": np.round(X_clu[:, 1], 3),
    "group": [f"Cluster {c}" if c != -1 else "Noise" for c in labels_final]}).head(15000))

# ---------------------------------------------------------------- cleaning log and notes
add("table_cleaning_log", lambda: pd.DataFrame(journal).rename(columns={
    "probleme": "problem", "lignes_concernees": "rows_affected"}))
def _note_models():
    gap = res1.loc[CHOIX1, "cv_moyenne"] - res1.loc["Régression logistique", "cv_moyenne"]
    std = res1.loc[CHOIX1, "cv_ecart_type"]
    verdict = ("the gap is within one cross-validation standard deviation, so there is no clear winner"
               if abs(gap) <= std else "the gap exceeds one cross-validation standard deviation")
    return f"Lead model: {_en(CHOIX1)} vs logistic regression, PR-AUC gap {gap:+.3f} (std {std:.3f}): {verdict}."


def _note_unknown():
    rate = dso1.groupby("origin")["converted"].mean()
    if "unknown" in rate.index and rate["unknown"] > dso1["converted"].mean():
        return ("Leads with an 'unknown' origin convert above average; this is probably a data-capture effect, "
                "not a real acquisition channel.")
    return "Leads with a missing origin are grouped as 'unknown'; it is not a real acquisition channel."


add("table_method_notes", lambda: pd.DataFrame({"note": [
    _note_models(),
    _note_unknown(),
    "Leads contacted in the last months had less time to sign, so their conversion rate is understated.",
    f"A signed seller is 'at risk' when no valid sale is recorded in the {_win()} days after signature; sellers signed too recently are not judged.",
    "Seller-risk model: read the cross-validated ROC-AUC (close to 0.5 means close to chance); the test set is too small to rely on.",
    "Seller profiles use the first factor axes only, which hold a small share of the variance; read the risk per profile with the number of sellers.",
    "The plan listed a revenue-potential regression for this axis; the notebook models seller risk instead.",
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
