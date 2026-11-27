# Power BI version of the dashboard

The Streamlit app (`app.py`) is the main dashboard. This file describes the same report in Power BI Desktop,
built on the same 134 result tables. A `.pbix` file cannot be generated from here: follow the steps below
(about 1 to 2 hours the first time).

**Status:** written against the real table and KPI names, and the weighted measures were checked against the
notebook results (lead conversion 10.525 %, late deliveries 6.76 %, sellers at risk 11.67 %). The Power Query and
DAX code itself has **not** been run in Power BI (Power BI Desktop is Windows only). Report any error in a step.

## 1. Connect

Power BI Desktop runs on Windows. Two sources, same tables:

| Source | Get Data | Notes |
|---|---|---|
| **SQL Server** (preferred) | *SQL Server* → Server `localhost,1433` (or `<IP of the PC running Docker>,1433`), Database `olist_dashboard`, mode **Import** | Credentials: *Database* tab, user `sa` or `olist_reader`. Self-signed certificate error with local Docker: in *File → Options → Data source settings → Edit permissions*, untick *Encrypt connections*. Azure SQL: keep encryption on. |
| **CSV files** | *Folder* → the `dashboard_data` folder | Use when the database is not reachable. The queries below have a CSV variant. |

Import mode is right here: all tables together are about 2 MB.

## 2. Data model

The result tables are **independent**: each one feeds one visual and they share no key with each other.
So the model is a small star around one dimension `Axes`, plus the per-axis tables loaded as they are.

```
                 ┌──────────────┐
                 │ Axes (6 rows)│  axis, title, question, owner
                 └──────┬───────┘
          1:* on axis   │
   ┌──────────┬─────────┼──────────────┬──────────────────┐
   ▼          ▼         ▼              ▼                  ▼
 KPIs      Notes   Importance   ModelVsBaseline     (per-axis tables, no relationship:
 (6 kpis   (6 method (9 importance  (calculated,       axe3_bar_late_rate_by_..., axe4_line_..., ...)
 tables)    notes)    tables)       8 rows)
```

Relationships: `Axes[axis]` 1 → * `KPIs[axis]`, `Notes[axis]`, `Importance[axis]`, `ModelVsBaseline[axis]`,
single direction. Nothing else: do **not** let Power BI auto-detect relationships between the per-axis tables
(*Options → Data Load → untick "Autodetect new relationships"*), because column names like `cluster` or
`model` mean different things in different axes.

### 2.1 `Axes` (Enter data)

| axis | title | question | owner |
|---|---|---|---|
| 1 | Customers | Know our customers and keep them | Sarra Khelifi |
| 2 | Prospects | Turn prospects into customers | Hamza Amri |
| 3 | Delivery | Deliver fast and reliably | Sarra Mannai |
| 4 | Products | Offer the right products at the right time | Safwen El Mastouri |
| 5 | Seller risk | Support and secure our partner sellers | Marouen Elaoued |
| 6 | Seller acquisition | Recruit the best sellers | Tasnim Bouteraa |

`axis` as Whole number.

### 2.2 Shared source query `Src` (Blank query → Advanced editor, then right-click → untick *Enable load*)

```powerquery
let
    Source = Sql.Database("localhost,1433", "olist_dashboard"),
    Results = Table.SelectRows(Source, each [Schema] = "dbo" and Text.StartsWith([Item], "axe")),
    WithAxis = Table.AddColumn(Results, "axis", each Number.FromText(Text.Middle([Item], 3, 1)), Int64.Type)
in
    WithAxis
```

CSV variant (same output columns `Item`, `Data`, `axis`):

```powerquery
let
    Source = Folder.Files("C:\path\to\dashboard_data"),
    Csv = Table.SelectRows(Source, each [Extension] = ".csv"),
    WithAxis = Table.AddColumn(Csv, "axis", each Number.FromText(Text.End(Text.TrimEnd([Folder Path], "\"), 1)), Int64.Type),
    WithItem = Table.AddColumn(WithAxis, "Item", each "axe" & Text.From([axis]) & "_" & Text.BeforeDelimiter([Name], ".csv")),
    WithData = Table.AddColumn(WithItem, "Data", each Table.PromoteHeaders(Csv.Document([Content], [Delimiter = ",", Encoding = 65001]), [PromoteAllScalars = true]))
in
    Table.SelectColumns(WithData, {"Item", "Data", "axis"})
```

With CSV, set the column types after each expand (Power BI reads text): `value`, percentages and counts as Decimal number.

### 2.3 `KPIs`: the 6 `axeN_kpis` tables in one

```powerquery
let
    Kpis = Table.SelectRows(Src, each Text.EndsWith([Item], "_kpis")),
    Expanded = Table.ExpandTableColumn(Table.SelectColumns(Kpis, {"axis", "Data"}), "Data", {"kpi", "value", "unit"}),
    Typed = Table.TransformColumnTypes(Expanded, {{"kpi", type text}, {"value", type number}, {"unit", type text}}),
    WithOrder = Table.AddIndexColumn(Typed, "order", 1, 1, Int64.Type),
    // some kpi names repeat across axes (e.g. "ROC-AUC of a random model"): Sort by column needs one order per name
    FirstPos = Table.Group(WithOrder, {"kpi"}, {{"kpi_order", each List.Min([order]), Int64.Type}}),
    Joined = Table.Join(WithOrder, "kpi", FirstPos, "kpi")
in
    Joined
```

Units used: `%` (0 to 100), `score`, `days`, `R$`, `x`, and counts (`customers`, `orders`, `sellers`...).
To keep the notebook order: select `kpi` → *Sort by column* → `kpi_order` (a repeated name takes the position
of its first occurrence).

### 2.4 `Notes`: the 6 `axeN_table_method_notes`

```powerquery
let
    T = Table.SelectRows(Src, each Text.EndsWith([Item], "_table_method_notes")),
    Expanded = Table.ExpandTableColumn(Table.SelectColumns(T, {"axis", "Data"}), "Data", {"note"})
in
    Expanded
```

### 2.5 `Importance`: the 9 feature-importance tables in one

Their second column has different names (`importance`, `gain`, `pr_auc_drop`); the query renames it to `importance`
and keeps the original name in `measure`.

```powerquery
let
    T = Table.SelectRows(Src, each Text.Contains([Item], "importance")),
    Normalized = Table.AddColumn(T, "Rows", each
        let cols = Table.ColumnNames([Data]),
            two = Table.SelectColumns([Data], {cols{0}, cols{1}}),
            renamed = Table.RenameColumns(two, {{cols{0}, "feature"}, {cols{1}, "importance"}})
        in Table.AddColumn(renamed, "measure", (r) => cols{1})),
    WithModel = Table.AddColumn(Normalized, "model", each Text.AfterDelimiter([Item], "_bar_")),
    Expanded = Table.ExpandTableColumn(Table.SelectColumns(WithModel, {"axis", "model", "Rows"}), "Rows", {"feature", "importance", "measure"}),
    Typed = Table.TransformColumnTypes(Expanded, {{"importance", type number}})
in
    Typed
```

`model` values: `repurchase_importance`, `segment_model_importance`, `prospect_feature_importance`,
`importance_delivery_time_random_forest`, `importance_late_permutation`, `importance_late_random_forest`,
`risk_feature_importance`, `lead_feature_importance`, `seller_risk_feature_importance`.

### 2.6 Per-axis tables

For each table a page needs (section 4): a query `= Src{[Item = "axe3_bar_late_rate_by_distance"]}[Data]`,
named like the table. Two kinds need one more step in Power Query:

- **Wide line tables** (one column per series): `axe4_line_weekly_sales_by_category`,
  `axe4_line_forecast_next_8_weeks`, `axe4_line_forecast_vs_actual_total_top10`, `axe3_line_cumulative_gain`.
  Select the first column → *Unpivot other columns* → rename to `series`, `value`. Then one line chart with
  `series` in Legend.
- **Month / week columns**: `month` and `week` are text (`2017-01`, `2017-01-02`). Change type to Date
  (for `YYYY-MM`, add `-01` first) so the axis sorts in time order.
- **Deciles** (`D01`...`D10`) and **clusters** (`Cluster 0`...) sort correctly as text.

### 2.7 `ModelVsBaseline` (Modeling → New table)

Every predictive model next to what a random or naive model scores. This is the most important view: several
models are close to their baseline (axis 2 is at chance), and the report must show it.

```dax
ModelVsBaseline =
DATATABLE (
    "axis", INTEGER, "model", STRING, "metric", STRING,
    "model_kpi", STRING, "baseline_kpi", STRING, "baseline_scale", DOUBLE, "higher_is_better", BOOLEAN,
    {
        { 1, "Repurchase", "PR-AUC", "Repurchase model PR-AUC (test)", "Repurchase within window: base rate", 0.01, TRUE },
        { 2, "Prospect conversion", "PR-AUC", "Prospect model PR-AUC (test)", "PR-AUC of a random model (conversion rate)", 1, TRUE },
        { 3, "Late delivery", "PR-AUC", "Late-delivery model PR-AUC (test, random split)", "PR-AUC of a random model (late rate)", 1, TRUE },
        { 3, "Delivery time", "MAE (days)", "Delivery-time model MAE (test)", "MAE of the train-mean baseline", 1, FALSE },
        { 4, "Weekly demand forecast", "WAPE (%)", "Average test WAPE, model chosen in validation", "Naive forecast average WAPE (reference)", 1, FALSE },
        { 5, "Seller risk", "ROC-AUC", "Risk model ROC-AUC (5-fold cross-validation)", "ROC-AUC of a random model", 1, TRUE },
        { 6, "Lead conversion", "PR-AUC", "Lead model PR-AUC (test)", "PR-AUC of a random model (conversion rate)", 1, TRUE },
        { 6, "New-seller risk", "ROC-AUC", "Seller-risk model ROC-AUC (cross-validation)", "ROC-AUC of a random model", 1, TRUE }
    }
)
```

Two calculated columns on it:

```dax
Model value = LOOKUPVALUE ( KPIs[value], KPIs[axis], ModelVsBaseline[axis], KPIs[kpi], ModelVsBaseline[model_kpi] )

Baseline value =
    LOOKUPVALUE ( KPIs[value], KPIs[axis], ModelVsBaseline[axis], KPIs[kpi], ModelVsBaseline[baseline_kpi] )
        * ModelVsBaseline[baseline_scale]
```

If a KPI is renamed in an export cell, its `Model value` turns blank: update the name here.

## 3. DAX measures

Create a table `_Measures` (*Enter data*, one empty column, then hide the column) and put the measures in it.

### KPI cards

```dax
KPI Display =
VAR v = SELECTEDVALUE ( KPIs[value] )
VAR u = SELECTEDVALUE ( KPIs[unit] )
RETURN
    SWITCH ( TRUE (),
        ISBLANK ( v ), BLANK (),
        u = "%", FORMAT ( v / 100, "0.0%" ),
        u = "score", FORMAT ( v, "0.000" ),
        u = "R$", "R$ " & FORMAT ( v, "#,0.00" ),
        u = "x", FORMAT ( v, "0.00" ) & "x",
        FORMAT ( v, "#,0.##" ) & " " & u
    )

KPI Value = SUM ( KPIs[value] )      -- raw number, for single cards filtered on one kpi
```

For a headline card, use `KPI Value` with a visual-level filter on `kpi`, e.g.:

```dax
Late deliveries % = DIVIDE ( CALCULATE ( SUM ( KPIs[value] ), KPIs[axis] = 3, KPIs[kpi] = "Late deliveries" ), 100 )   -- format: Percentage
Lead conversion % = DIVIDE ( CALCULATE ( SUM ( KPIs[value] ), KPIs[axis] = 6, KPIs[kpi] = "Lead conversion rate" ), 100 )
Sellers scored    = CALCULATE ( SUM ( KPIs[value] ), KPIs[axis] = 5, KPIs[kpi] = "Sellers scored (enough reviewed items)" )
```

### Model against baseline

```dax
Model = SUM ( ModelVsBaseline[Model value] )
Baseline = SUM ( ModelVsBaseline[Baseline value] )

Gain vs baseline (x) =
    IF ( SELECTEDVALUE ( ModelVsBaseline[higher_is_better] ),
         DIVIDE ( [Model], [Baseline] ),
         DIVIDE ( [Baseline], [Model] ) )            -- > 1 = better than baseline, about 1 = no signal

Verdict =
VAR g = [Gain vs baseline (x)]
RETURN SWITCH ( TRUE (), ISBLANK ( g ), BLANK (), g < 1.1, "No useful signal", g < 1.5, "Weak", g < 3, "Useful", "Strong" )
```

Current values: axis 3 late delivery 2.22, axis 6 lead conversion 1.88, axis 5 seller risk 1.65, axis 1
repurchase 1.52, axis 3 delivery time 1.30, axis 6 new-seller risk 1.16, axis 2 prospects 1.06 (no signal),
axis 4 forecast 1.01 (no better than naive). PR-AUC ratios are larger than ROC-AUC ratios by nature: compare
models of the same metric only.

### Weighted rates (recomputed from the bar tables, so they follow slicers)

```dax
Late rate (weighted) =
    DIVIDE ( SUMX ( axe3_bar_late_rate_by_distance, axe3_bar_late_rate_by_distance[late_rate_pct] * axe3_bar_late_rate_by_distance[orders] ),
             SUM ( axe3_bar_late_rate_by_distance[orders] ) ) / 100                     -- 6.76 % on all rows

Lead conversion (weighted) =
    DIVIDE ( SUM ( axe6_bar_conversion_by_origin[signed] ), SUM ( axe6_bar_conversion_by_origin[leads] ) )   -- 10.53 %

Sellers at risk (weighted) =
    DIVIDE ( SUMX ( axe5_bar_risk_levels, axe5_bar_risk_levels[sellers] * axe5_bar_risk_levels[observed_at_risk_pct] ),
             SUM ( axe5_bar_risk_levels[sellers] ) ) / 100                              -- 11.67 %

New-seller no-sale rate (weighted) =
    DIVIDE ( SUMX ( axe6_bar_risk_by_channel_group, axe6_bar_risk_by_channel_group[at_risk_pct] * axe6_bar_risk_by_channel_group[sellers] ),
             SUM ( axe6_bar_risk_by_channel_group[sellers] ) ) / 100

Rate gap vs average (points) =      -- conditional formatting of the bars: above / below the overall rate
    ( SELECTEDVALUE ( axe3_bar_late_rate_by_distance[late_rate_pct] ) / 100 )
        - CALCULATE ( [Late rate (weighted)], REMOVEFILTERS ( axe3_bar_late_rate_by_distance ) )
```

Format the `/ 100` measures as Percentage. Do not average `*_pct` columns directly: groups have very different
sizes, so a plain average is wrong.

### Forecast (axis 4)

```dax
Forecast gain vs naive (points) =
    CALCULATE ( SUM ( KPIs[value] ), KPIs[axis] = 4, KPIs[kpi] = "Naive forecast average WAPE (reference)" )
  - CALCULATE ( SUM ( KPIs[value] ), KPIs[axis] = 4, KPIs[kpi] = "Average test WAPE, model chosen in validation" )
```

## 4. Pages

Page size 16:9. Top band on every page: title (`Axes[title]` card), question, owner, and the axis's KPI table.
Colors: one color per series as in `app.py` (`#1f6f8b` main, `#e07a2f` second), grey `#9aa0a6` for baselines.

| Page | Visuals (table → visual) |
|---|---|
| **Overview** | Slicer `Axes[title]` (tiles). Matrix: rows `Axes[title]`, `KPIs[kpi]`, value `KPI Display`. Clustered bar: `ModelVsBaseline[model]` × `Model` and `Baseline` (baseline grey) with tooltip `Verdict`. Table: `ModelVsBaseline` model, metric, Model, Baseline, Gain, Verdict. |
| **1. Customers** | Cards: customers, repeat customers %, average spend. Column: `axe1_bar_cluster_sizes`. Table: `axe1_table_cluster_profiles`. Scatter: `axe1_scatter_pca_clusters` (x, y, legend `group`). Column: `axe1_bar_repurchase_lift_by_decile` (`lift`, constant line at 1). Bar: `Importance` filtered on `repurchase_importance`. Line: `axe1_line_orders_per_month`. Filled map: `axe1_bar_customers_by_state` (location = state, add "Brazil" via a column `state & ", Brazil"`). |
| **2. Prospects** | Cards incl. conversion rate and PR-AUC against random. Column: `axe2_bar_prospect_score_deciles` (flat lift = the honest result). Bar: `axe2_bar_prospect_model_pr_auc` + constant line = random PR-AUC 0.0142. Bar: `axe2_bar_correlation_with_target`. Bar: `axe2_bar_conversion_rate_by_state`. Line: `axe2_line_conversion_by_month_of_last_order`. Text box: `Notes` for axis 2. |
| **3. Delivery** | Cards: late %, median delivery days, PR-AUC, % of late caught in top 10 %. Bars: late rate by distance / seller region / customer region / product category (each with `Rate gap vs average` as color). Line: `axe3_line_late_rate_by_month`. Line: `axe3_line_cumulative_gain` (unpivoted: model vs random). Column: `axe3_bar_lift_by_risk_decile`. Table: `axe3_table_classification_models`, `axe3_table_regression_models`. Scatter: `axe3_scatter_delivery_actual_vs_predicted`. Bar: `Importance` on `importance_late_permutation`. |
| **4. Products** | Cards: products, categories, WAPE vs naive, `Forecast gain vs naive`. Line: `axe4_line_forecast_vs_actual_total_top10` (unpivoted, `actual` thick black). Line: `axe4_line_forecast_next_8_weeks` (unpivoted). Slicer `series` + line on `axe4_table_forecast_curves_by_series` (week, value, legend `curve`). Table: `axe4_table_forecast_model_selection`. Column: `axe4_bar_recommendation_hit_rate`. Table: `axe4_table_association_rules`. Scatter: `axe4_scatter_pca_product_clusters`. Table: `axe4_table_cluster_profiles`. |
| **5. Seller risk** | Cards: sellers, scored, at-risk %, ROC-AUC (CV). Column: `axe5_bar_risk_levels` (sellers + line `observed_at_risk_pct`, combo chart). Table: `axe5_table_threshold_tradeoff`. Bar: `Importance` on `risk_feature_importance`. Bars: `axe5_bar_risk_by_state`, `axe5_bar_risk_by_cluster`. Table: `axe5_table_top_50_risk_scores` (conditional color on `risk_score`). Scatter: `axe5_scatter_late_orders_vs_review`. Table: `axe5_table_cluster_profiles`. |
| **6. Seller acquisition** | Cards: leads, signed, conversion %, median days to signature. Bar: `axe6_bar_conversion_by_origin`. Bar: `axe6_bar_channel_sensitivity_index`. Line: `axe6_line_leads_by_month`. Column: `axe6_bar_lead_score_deciles`. Tables: `axe6_table_lead_models`, `axe6_table_seller_risk_models`. Bars: no-sale rate by channel / lead type / segment. Table: `axe6_table_seller_profiles`. Scatter: `axe6_scatter_seller_profiles`. |
| **Method notes** | Slicer `Axes[title]` + table `Notes[note]`, and the `ModelVsBaseline` table. |

Scatter plots: Power BI shows 3,500 points by default. In *Format → General → Data volume*, raise it to 10,000
(`axe2_scatter_pca_prospects` and `axe3_scatter_pca_orders` have 12,000 rows; a sample is fine for a cloud of points).

## 5. Refresh and publish

- After the notebooks are re-run: *Home → Refresh*. New `axeN_` tables only appear in Power BI when a query is
  added for them (unlike the Streamlit app, which finds them by itself). `KPIs`, `Notes` and `Importance` pick up
  new rows automatically.
- Publishing to the Power BI Service: Azure SQL refreshes directly. A Docker database on a PC needs the
  on-premises data gateway installed on that PC.
- Save the `.pbix` next to this file (`olist_dashboard.pbix`). It contains data, not passwords.
