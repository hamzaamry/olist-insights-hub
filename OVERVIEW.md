# The whole project, explained simply

This file explains **what we did, why, what we found and how to run it**, in plain words.
Read it top to bottom once (about 20 minutes). Technical words are explained when they first appear,
and again in the [glossary](#10-glossary) at the end.

The pictures come from `docs/diagrams/`. To change one, open its `.excalidraw` file at
<https://excalidraw.com> (menu → Open) or in VS Code with the "Excalidraw" extension, edit, then export it again as PNG.

---

## Contents

1. [What is this project?](#1-what-is-this-project)
2. [What is Olist?](#2-what-is-olist)
3. [The big picture: how the pieces fit](#3-the-big-picture-how-the-pieces-fit)
4. [The recipe every axis follows](#4-the-recipe-every-axis-follows)
5. [How to judge a model (the most important idea)](#5-how-to-judge-a-model-the-most-important-idea)
6. [The six axes, one by one](#6-the-six-axes-one-by-one)
7. [The two traps we found and fixed](#7-the-two-traps-we-found-and-fixed)
8. [How to run everything](#8-how-to-run-everything)
9. [Questions the teacher may ask (and answers)](#9-questions-the-teacher-may-ask-and-answers)
10. [Glossary](#10-glossary)

---

## 1. What is this project?

A group machine learning (ML) project on real data from **Olist**, a Brazilian online marketplace.
The group has 6 people. Each person took one business question, called an **axis**, and answered it in
one **Jupyter notebook** (a file mixing code, results and text).

At the end, all the results go into **one database** and **one dashboard** (a website with charts),
so the whole group's work can be seen in one place.

| Axis | Owner | The question in one sentence | Notebook |
|---|---|---|---|
| 1 · Customers | Sarra Khelifi | What kinds of customers do we have, and who will buy again? | `notebooks/axe1_sarraK.ipynb` |
| 2 · Prospects | Hamza Amri | Will a customer who bought once come back and buy again? | `notebooks/axe2_hamza.ipynb` |
| 3 · Delivery | Sarra Mannai | Which orders will arrive late, and how many days will delivery take? | `notebooks/axe3_sarraM.ipynb` |
| 4 · Products | Safwen El Mastouri | How much will sell in the next weeks, and which products go together? | `notebooks/axe4_safwen.ipynb` |
| 5 · Seller risk | Marouen Elaoued | Which sellers ship late or get bad reviews? | `notebooks/axe5_marouen.ipynb` |
| 6 · Seller acquisition | Tasnim Bouteraa | Which shops will sign with Olist, and which new sellers never sell? | `notebooks/axe6_tasnim.ipynb` |

---

## 2. What is Olist?

Olist connects **small shops (sellers)** with **customers** all over Brazil. Olist recruits shops with
marketing, the shops list products, customers buy, the order is shipped, and the customer leaves a review.
Each axis looks at one step of that journey:

![Olist and the six axes](docs/diagrams/2_olist_and_the_six_axes.png)

**The data:** 9 CSV files (tables you can open in Excel) published by Olist, covering about
**100,000 orders from 2016 to 2018**: orders, customers, sellers, products, payments, reviews, plus a
"marketing funnel" of 8,000 shops Olist tried to recruit. They are in `datasource/` and we never modify them.

---

## 3. The big picture: how the pieces fit

![The big picture](docs/diagrams/1_big_picture.png)

Step by step:

1. **Raw data** (`datasource/`): the 9 Olist CSV files.
2. **Notebooks** (`notebooks/`): each person cleans the data, builds features and trains models for their axis.
3. **Export cell**: the **last cell** of every notebook. It gathers the important results (key numbers,
   small tables for charts) and saves them in two places at once:
   - a **SQL Server database** (a proper database program, running inside **Docker**, a tool that runs
     programs in a box without installing them on your computer);
   - **CSV files** in `dashboard_data/`, as a backup.
4. **Dashboard** (`app.py`, made with **Streamlit**, a Python library that turns a script into a website):
   it reads the database (or the CSVs if the database is off) and draws everything.
   Open it at <http://localhost:8501>.
5. **Power BI** (optional): the same results in Microsoft's dashboard tool; the steps are in `powerbi.md`.

**The naming rule.** Every result table is called `axeN_<kind>_<name>`, for example `axe3_bar_late_rate_by_distance`.
The `<kind>` tells the dashboard what to draw:

| Kind | Drawn as | Example |
|---|---|---|
| `kpis` | big number tiles | "Late deliveries: 6.8 %" |
| `bar_...` | bar chart | late rate by distance |
| `line_...` | line chart | orders per month |
| `scatter_...` | cloud of points | customers on the PCA map |
| `table_...` | table | cluster profiles |

So adding a new chart is easy: add a table with one of these names in the export cell, and the dashboard
shows it by itself. Nobody has to touch `app.py`.

---

## 4. The recipe every axis follows

![The recipe](docs/diagrams/3_the_recipe.png)

1. **Clean**: remove broken rows (e.g. an order delivered before it was bought), fix dates.
2. **One row per thing**: build a table with one row per customer (or order, or seller) and one column
   per piece of information about it. Those columns are the **features** (the inputs).
   The thing we want to predict is the **target** (e.g. "late: yes/no").
3. **Split**: keep 80 % of the rows to learn (**train set**) and lock 20 % away (**test set**).
   The test set plays the role of "new data the model has never seen".
4. **Train**: try several models on the train set. To choose between them fairly we use
   **cross-validation**: cut the train set into 5 parts, train on 4, test on the 5th, repeat 5 times, average.
5. **Test once**: score the chosen model on the locked test set. Only once, otherwise we are cheating.
6. **Compare with a baseline** (see next section).

There are two families of methods:

- **Supervised** (we know the right answer for the past): "was this order late?" → we train a model to
  predict it. Models used: logistic regression, linear regression, Random Forest, Gradient Boosting, XGBoost,
  and SARIMA for time series (sales over weeks).
- **Unsupervised** (no right answer): "which customers look alike?" →
  - **PCA** squeezes many columns into 2 or 3 "summary" columns, so we can draw the data on a flat map;
  - **K-Means** puts rows into k groups (**clusters**) of similar rows; **DBSCAN** does the same differently;
  - the **silhouette** (from 0 to 1) says how clearly the groups are separated. Above 0.5 is clear;
    our values (0.15 to 0.27) mean the groups overlap a lot: useful to describe, not hard boundaries.

---

## 5. How to judge a model (the most important idea)

**A score means nothing alone. Always compare it with a baseline.**

A **baseline** is what you get with no intelligence at all: a random guess, or a naive rule like
"always say on time" or "next week = average of the last 4 weeks".

Why? Only 6.8 % of orders are late. A "model" that always says "on time" is right 93.2 % of the time.
That is 93 % **accuracy**, and it is useless: it never catches a single late order.
That is why we do not use accuracy when one answer is rare. We use these instead:

| Score | What it means | Random guess gets | Perfect gets |
|---|---|---|---|
| **ROC-AUC** | if I take one positive and one negative, how often does the model rank the positive higher? | 0.5 | 1.0 |
| **PR-AUC** | how well the model finds the rare positives without too many false alarms | the share of positives (e.g. 0.068) | 1.0 |
| **Precision** | of the cases the model flags, how many are really positive? | | 100 % |
| **Recall** | of all real positives, how many did the model catch? | | 100 % |
| **Lift (top 10 %)** | in the 10 % the model finds riskiest, how many times more positives than average? | 1× | |
| **MAE** | average error, in the target's unit (e.g. days) | the naive rule's MAE | 0 |
| **WAPE** | average error in % of what was really sold | the naive forecast's WAPE | 0 % |

The Overview page of the dashboard has one chart for exactly this, "**Do the models beat a naive guess?**":
each model's score divided by its baseline (1× = no better than guessing).

| Model | Times better than its baseline | In plain words |
|---|---|---|
| Delivery · late orders | 2.22× | clearly useful |
| Seller acquisition · which leads sign | 1.88× | useful |
| Seller risk | 1.65× (ROC-AUC 0.82) | useful, strongest classifier |
| Customers · repurchase | 1.52× | weak but real |
| Delivery · number of days | 1.30× | useful |
| Seller acquisition · new sellers who never sell | 1.16× | almost no signal |
| Prospects · conversion | 1.06× | no signal |
| Products · weekly forecast | 1.01× | no better than the naive forecast |

Grey bars in the dashboard = less than 10 % better than the baseline = we say honestly it does not work.

---

## 6. The six axes, one by one

Each axis below has the same parts: **question → what we did → what we found → how much to trust it**.
"Dashboard" tells you which page to open.

### Axis 1 · Customers (Sarra Khelifi)

**Question.** What kinds of customers does Olist have, and which ones will buy again?

**What we did.**
1. One row per customer (93,357 customers with a delivered order), with: how long since the last order
   (recency), how much they spent, shipping costs, number of payment installments, etc.
2. PCA to draw customers on a map, then K-Means with 4 groups (built on the 4 continuous variables only).
3. A model (XGBoost) predicting "will this customer order again within the time window?".

**What we found.**
- Only **3 %** of customers ever come back. Olist is mostly a one-time shop.
- 4 groups: recent small buyers (39 %, ~84 R$), old small buyers (24 %, last order ~418 days ago),
  big spenders (15 %, ~373 R$), and customers paying in many installments (22 %).
- Repurchase model: PR-AUC **0.047** against a base rate of **0.031**, ROC-AUC 0.59. The 10 % of customers it
  ranks highest come back **1.8×** more than average. Weak, but better than chance.

**How much to trust it.** Groups overlap (silhouette 0.25). The "segment model" (predicting the group from
the same columns that made the group) is only an explanation tool, not a result.
**Dashboard:** page *1. Customers*.

### Axis 2 · Prospects (Hamza Amri)

**Question.** A "prospect" is a customer with only one order (or an unfinished one) before a **cutoff date**
(1 January 2018). Will they place a new, delivered order after that date?

**What we did.**
1. 42,813 prospects on the cutoff date; 609 of them converted afterwards (**1.4 %**).
2. Features computed **as they were on the cutoff date** (delivery time, delay, recency, state...).
3. Logistic regression and Gradient Boosting, chosen with cross-validation, tested once.

**What we found.** Both models score like a random guess: ROC-AUC about **0.5**, PR-AUC 0.015 vs 0.014 random.
The 10 % "best" prospects convert no more than the others.

**How much to trust it.** This is an **honest negative result**, and that is fine. The first version of the
notebook looked good only because it used information from *after* the cutoff (see [leakage](#7-the-two-traps-we-found-and-fixed)).
With only what was known on the day, nothing predicts who comes back. Conclusion for Olist: a customer's first
order does not tell you if they will return; you would need other data (browsing, emails, marketing).
**Dashboard:** page *2. Prospects*.

### Axis 3 · Delivery (Sarra Mannai)

**Question.** Which orders will arrive late, and how many days will delivery take?

**What we did.**
1. 95,956 delivered orders. Features: distance seller → customer, same state or not, promised delay,
   seller's deadline to ship, product weight and size, price, freight, etc.
2. Late or not: logistic regression, Random Forest, Gradient Boosting; Gradient Boosting kept with a decision
   threshold of 0.11 (above it, we flag the order as "risky").
3. Number of days: linear regression, Random Forest, Gradient Boosting.
4. K-Means (10 groups) to describe types of orders.

**What we found.**
- **6.8 %** of orders are late. Median delivery: **10.2 days**. Olist's promised date has about
  **11 days of safety margin** on average.
- Distance matters: **4.5 %** late under 116 km, **9.7 %** over 876 km.
- Late model: PR-AUC **0.150** vs 0.068 random (**2.2×**). The 10 % riskiest orders contain **26 %** of all
  late orders. At the chosen threshold it catches 34 % of late orders, and 16 % of flagged orders are really late.
- Days model: wrong by **4.9 days** on average, vs 6.3 days for the naive "average delivery time".
- Most useful features: promised delay, same state, seller deadline, distance.

**How much to trust it.** The split is random over 2017-2018, so on truly future orders it may be a bit lower.
The model uses the payment approval delay, so it predicts *after* payment approval, not at the click.
**Dashboard:** page *3. Delivery*.

### Axis 4 · Products (Safwen El Mastouri)

**Question.** How many items will the 10 biggest categories sell in the coming weeks? Which products are
similar, and which categories are bought together?

**What we did.**
1. 32,216 products in 74 categories, 86 weeks of sales history.
2. Weekly forecast per category with 6 methods: naive (average of the last 4 weeks), SARIMA, Ridge regression,
   Random Forest, XGBoost, and an average of models. The method per category is chosen on a validation period,
   then tested on the last 13 weeks.
3. Product clusters (PCA + K-Means, 7 groups), association rules ("people who buy X also buy Y"),
   and a test of 3 ways to recommend the next category.

**What we found.**
- Forecasting all 10 categories together works well: **16 %** error (WAPE). Per category, the chosen models
  average **31.1 %** error vs **31.4 %** for the naive forecast: **no real gain**. With under 2 years of
  data, there is not enough history to learn seasons.
- Recommending the next category: "**same category as before**" is right **44.7 %** of the time,
  "similar products" 41.6 %, "most popular" 31.3 %. The simplest rule wins.
- Buying from two categories in one basket is rare: only 4 useful rules, e.g. home comfort → bed & bath
  (lift 1.43, only 54 baskets).

**How much to trust it.** Honest: the clever methods do not beat the simple ones here, and the report says so.
**Dashboard:** page *4. Products* (the "Forecast against actual sales" chart lets you pick a category).

### Axis 5 · Seller risk (Marouen Elaoued)

**Question.** Which sellers are "at risk": average review below 3.5, or at least 25 % of reviews with 1-2 stars?

**What we did.**
1. 3,095 sellers, one row each: number of orders, delivery time, % late, delay, % cancelled, prices...
2. K-Means (4 groups) on behavior, **without** the review columns.
3. Random Forest and Gradient Boosting predict "at risk" for the 1,269 sellers with at least 10 reviewed items.
   Chosen with 5-fold cross-validation.

**What we found.**
- **11.7 %** of scored sellers are at risk. Average review overall: **4.09 / 5**.
- Random Forest: ROC-AUC **0.82** (± 0.02 across the 5 folds). The best classifier of the project.
- The risk score works as a ranking: "High" (116 sellers) → **52 %** really at risk; "Medium" (296) → 18 %;
  "Low" (857) → 4 %.
- What drives bad reviews: **slow delivery, % of late orders, average delay**. Bad reviews are mostly
  a delivery problem.

**How much to trust it.** Inputs and target cover the same period, so it **explains** which sellers have bad
reviews; it does not **forecast** future ones. Useful to know where to look.
**Dashboard:** page *5. Seller risk* (includes the top 50 sellers by risk score).

### Axis 6 · Seller acquisition (Tasnim Bouteraa)

**Question.** Of the shops Olist contacts (**leads**), which will sign? And which newly signed sellers will make
no sale in their first 90 days?

**What we did.**
1. 8,000 leads, 842 signed. Features: where the lead came from (search, social...), business type, segment, etc.
2. Logistic regression, Random Forest, XGBoost, each tuned with cross-validation.
3. For the 667 sellers signed long enough ago: "no sale within 90 days" model; seller profiles with K-Means.

**What we found.**
- **10.5 %** of leads sign, after a median of **14 days**.
- By origin: paid search 12.3 %, organic search 11.8 %, social 5.6 %, email only 3.0 %.
  ("Unknown" origin converts best, 16.7 %, but that is probably how the data was recorded, not a real channel.)
- Lead model: PR-AUC **0.21** vs 0.105 random (**2×**). The three models are tied (within one standard deviation).
- **56 %** of new sellers make **no sale** in their first 90 days. The model for this is close to chance
  (ROC-AUC 0.58): we cannot tell in advance who will not sell.

**How much to trust it.** The test set for the 90-day model is tiny (134 rows): trust the cross-validated score.
**Dashboard:** page *6. Seller acquisition*.

---

## 7. The two traps we found and fixed

When we took over the notebooks, some results looked too good. Two classic mistakes were the reason:

![The two traps](docs/diagrams/4_leakage_and_circularity.png)

**Trap 1, leakage = using the future.** The model gets information it would not have on the day of the
prediction. It looks brilliant in the notebook and fails in real life.
*Fixed in:* axis 2 (inputs recomputed as of the cutoff date), axis 1 (removed delivery columns unknown at the
first order), axis 3 (removed "purchase month", which let the model memorise bad months; PR-AUC went from 0.226 to
an honest 0.150).

**Trap 2, circularity = the answer is inside the input.** Example, axis 5: groups were built *with* the
review scores, then we "discovered" that some groups have bad reviews. Of course they do.
*Fixed in:* axis 5 (reviews removed from the clustering), axis 1 (the segment model is presented as an explanation only).

**Other fixes:** models are chosen with cross-validation instead of the test set (axis 5); thresholds are computed
on cross-validated predictions; no file is written into `datasource/` any more (results go to `results/axeN/`);
all six notebooks now run from top to bottom without errors.

**Why the scores went down and why that is good.** A lower honest score is worth more than a high fake one.
In the defense, say it: "we found leakage, we fixed it, here is the real number."

---

## 8. How to run everything

![How to run](docs/diagrams/5_how_to_run.png)

**Just want to see the dashboard?** Install Docker, then:

```bash
git clone https://github.com/hamzaamry/olist-insights-hub.git && cd olist-insights-hub
docker compose up -d        # wait ~3 minutes the first time, then open http://localhost:8501
```

That is all: the database and the dashboard start with all the team's results.

**Want to run or change a notebook?** The full commands are in [README.md](README.md#setup-numbered-steps). Short version, from the project folder:

```bash
# once per computer
python3 -m venv .venv-linux && .venv-linux/bin/pip install -r requirements.txt   # 1. packages
cp .env.example .env            # 2. then open .env and set OLIST_SQL_PASSWORD and OLIST_CSV_DIR
docker compose up -d            # 3. start the database (wait for "healthy": docker compose ps)

# every time you change your notebook
# 4-5. open your notebook, choose the "olist" kernel, Run All (the last cell exports)
.venv-linux/bin/streamlit run app.py     # 6. dashboard on http://localhost:8501
```

Good to know:
- **No database? No problem.** Without Docker or the driver, the export cell still writes the CSV files and the
  dashboard reads them.
- **Never share or commit `.env`**: it holds the database password.
- **Always Run All from the top.** Running cells out of order can mix old and new variables.
- The dashboard caches data for 10 minutes: click **Reload data** in the sidebar after a new export.
- `http://localhost:8501/?axis=3` opens axis 3 directly.

Where things are:

```
ML/
├── OVERVIEW.md          ← you are here
├── README.md            setup, deployment, troubleshooting (technical)
├── notebooks/           the 6 notebooks (one per person)
├── exports_cells/       the export cell of each notebook, as a .py file
├── datasource/          raw Olist CSV files (never modified)
├── results/axeN/        files produced by the notebooks
├── dashboard_data/axeN/ CSV copy of every result table (dashboard backup)
├── app.py               the dashboard
├── .streamlit/          dashboard colors and font
├── docker-compose.yml   starts SQL Server
├── create_database.sql  database checks and optional logins
├── powerbi.md           how to rebuild the dashboard in Power BI
└── docs/diagrams/       the pictures of this file (.excalidraw = editable, .png = image)
```

---

## 9. Questions the teacher may ask (and answers)

**Why not just use accuracy?**
Because the things we predict are rare (1.4 % to 12 %). Always saying "no" gives a high accuracy and catches nothing.
We use PR-AUC and ROC-AUC and compare with a random baseline.

**Why do some models not work (axis 2, axis 4 forecast, axis 6 new sellers)?**
Because the data does not contain the signal. We checked it properly (cross-validation, baseline) and we report it.
A model that is no better than a guess should not be sold as a success.

**What is cross-validation and why use it?**
Split the training data into 5 parts, train on 4 and test on the 5th, 5 times. The average is a more stable score
than one single split, and it lets us choose a model without touching the test set.

**What is the test set for, then?**
A final exam taken once. If we used it to choose models, the score would be too optimistic.

**Why are your clusters "weak"?**
Silhouettes of 0.15 to 0.27 mean the groups overlap. Customers and sellers form a continuum, not neat boxes.
The clusters are still useful to describe typical profiles.

**What is PCA for?**
To summarise many columns into 2 or 3, so we can draw the data on a map and see the main directions of variation.

**Where is the data stored, and why two copies?**
In SQL Server (one shared database, as required) and in CSV files as a backup, so the dashboard works even when the
database is off.

**How does the dashboard know what to draw?**
From the table names: `bar_` → bar chart, `line_` → line chart, etc. New tables appear automatically.

**What was the biggest problem you fixed?**
Leakage in axis 2 and circularity in axis 5 (section 7). They made results look much better than they were.

---

## 10. Glossary

| Word | Simple meaning |
|---|---|
| **Axis** | one business question = one person = one notebook = one dashboard page |
| **Notebook (Jupyter)** | a file with code cells, their results and text, run cell by cell |
| **CSV** | a simple table file (opens in Excel) |
| **Feature** | an input column (e.g. distance, price) |
| **Target** | what we want to predict (e.g. late yes/no) |
| **Train set / test set** | data used to learn / data kept aside to check at the end |
| **Cross-validation** | 5 train/test rounds inside the train set, averaged |
| **Baseline** | the score of a random guess or naive rule; a model must beat it |
| **Overfitting** | the model memorises the training data and fails on new data |
| **Leakage** | the model sees information from the future or from the answer |
| **Circularity** | the answer is hidden in the inputs |
| **Threshold** | the score above which we say "yes" (e.g. "risky") |
| **Accuracy** | % of correct answers; misleading when one answer is rare |
| **Precision / Recall** | of the flagged, how many are right / of the real ones, how many we caught |
| **ROC-AUC** | ranking quality, 0.5 = random, 1 = perfect |
| **PR-AUC** | quality on rare positives; random = share of positives |
| **Lift** | how many times more positives in the top group than on average |
| **MAE** | average error in the target's unit (days) |
| **WAPE** | average forecast error in % |
| **R²** | share of the variation explained (0 = nothing, 1 = everything) |
| **PCA** | squeezes many columns into a few summary axes |
| **K-Means / DBSCAN** | algorithms that group similar rows |
| **Cluster** | one of those groups |
| **Silhouette** | how well separated the clusters are (0 to 1) |
| **Logistic regression** | simple model that draws a straight boundary between yes and no |
| **Random Forest** | many decision trees voting together |
| **Gradient Boosting / XGBoost** | trees built one after another, each fixing the previous one's errors |
| **SARIMA** | classic model for time series (values over weeks) |
| **Association rule** | "people who buy X also buy Y", with its lift |
| **Export cell** | last cell of each notebook; saves the results for the dashboard |
| **SQL Server** | the database where all results are stored |
| **Docker** | runs SQL Server in a box, no manual install |
| **Streamlit** | Python library used to build the dashboard website |
| **`.env`** | private settings file (database password); never shared |
