"""Analyse NYC Public Schools state test results with pandas and SQL, and build the dashboard.

Reads the SQLite database built by extract.py (run that first). Headline measure throughout is
pct_level_3_4: the share of tested students scoring Level 3 or 4 (proficient).

Prints an exploratory pandas/SQL analysis (sections 1-9), then two scikit-learn regressions
(next-year forecast; school proficiency vs. student population, section 10-11), a paired t-test
and a one-way ANOVA (scipy.stats, section 12-13), then reuses all of it to render dashboard.html
(inline SVG, no JS dependency) and, if Chrome is installed, dashboard.pdf.

Things to keep in mind (from the NOTES sheet in each InfoHub file):
- ELA/Math changed standards in 2023, so trends start at 2023. There is no data for 2020-2021.
- Science is a new exam from 2024, grades 5 and 8 only.
- Each breakdown already has "All Grades" rows; use those rather than summing grades 3-8.
- District 75 and out-of-district placements are only in citywide/borough totals, and charter
  schools are excluded, so districts and schools don't add up to citywide.
- Groups with 5 or fewer students are suppressed ("s" in the files, NULL/NaN here).

Usage (from the ECS folder):
    .venv/bin/python analysis.py
"""
# %%
import sqlite3  # built-in SQLite driver, used to read the database extract.py created
import subprocess  # to shell out to headless Chrome for the PDF export
from datetime import date
from pathlib import Path  # object-oriented file paths

import numpy as np
import pandas as pd  # DataFrames for the pandas analyses, and to hold SQL query results
from scipy import stats
from sklearn.linear_model import LinearRegression

pd.set_option("display.max_columns", 30)  # show up to 30 columns when printing instead of hiding them with "..."
pd.set_option("display.width", 200)  # allow 200-character-wide printed tables before wrapping

DB_PATH = Path(__file__).parent / "data" / "nycps_results.db"  # database in the data/ folder next to this script
OUT_PATH = Path(__file__).parent / "dashboard.html"
PDF_PATH = Path(__file__).parent / "dashboard.pdf"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if not DB_PATH.exists():  # stop with a clear message if extract.py hasn't been run yet
    raise SystemExit(f"{DB_PATH} not found - run extract.py first")

con = sqlite3.connect(DB_PATH)  # open the database; `con` is reused by every SQL query below
results = pd.read_sql_query("SELECT * FROM results", con)  # load the whole table (~1.1M rows) for the pandas analyses

SUBJECTS = ["ela", "math", "science"]  # subjects to loop over
LEVELS = ["citywide", "borough", "district", "school"]  # reporting levels to loop over
BASELINE_YEAR = 2023  # first year comparable with the latest (ELA/Math standards changed in 2023)
SUBJECT_BASELINE = {"ela": 2023, "math": 2023, "science": 2024}  # first comparable year, per subject
LATEST_YEAR = int(results["year"].max())  # most recent year in the data (2026), found rather than hard-coded
FORECAST_YEAR = LATEST_YEAR + 1
MIN_TESTED = 50  # smaller schools swing too much year to year to compare fairly
SUBJECT_LABEL = {"ela": "ELA", "math": "Math", "science": "Science"}
# Fixed categorical order (dataviz palette slots 1-3: validated all-pairs in both light/dark modes)
SUBJECT_COLOR = {"ela": "#2a78d6", "math": "#eb6834", "science": "#1baf7a"}
BOROUGHS = ["BRONX", "BROOKLYN", "MANHATTAN", "QUEENS", "STATEN ISLAND"]
BOROUGH_LABEL = {"BRONX": "Bronx", "BROOKLYN": "Brooklyn", "MANHATTAN": "Manhattan", "QUEENS": "Queens", "STATEN ISLAND": "Staten Island"}
BOROUGH_BY_LETTER = {"M": "Manhattan", "X": "Bronx", "K": "Brooklyn", "Q": "Queens", "R": "Staten Island"}  # DBN's 3rd character


def sql(query, **params):
    """Run a SQL query against the results database and return a DataFrame."""
    # params fill the :name placeholders in the query, e.g. sql("... WHERE year = :latest", latest=2026)
    return pd.read_sql_query(query, con, params=params)


def select(level, breakdown="All", grade="All Grades", since=BASELINE_YEAR):
    """Rows for one reporting level / breakdown / grade, from `since` onward."""
    # Defaults give the overall result (all students, all grades) for comparable years
    return results[
        (results["level"] == level)  # e.g. only district rows
        & (results["breakdown"] == breakdown)  # e.g. only the "All" sheet, not SWD/Ethnicity/...
        & (results["grade"] == grade)  # e.g. only "All Grades" rows, so grades aren't double counted
        & (results["year"] >= since)  # only years from `since` onward (pass since=0 for every year)
    ]


def section(title):
    # Print a heading between results, framed by lines of "=" so sections are easy to find in the output
    print(f"\n{'=' * 100}\n{title}\n{'=' * 100}")


# %% [pandas] What's in each subject x level combination
section("1. Inventory of each subject x reporting level")
inventory_rows = []  # one dict per subject x level, turned into a table at the end
for subject in SUBJECTS:  # ela, math, science ...
    for level in LEVELS:  # ... x citywide, borough, district, school
        subset = results[(results["subject"] == subject) & (results["level"] == level)]  # rows for this combination
        inventory_rows.append({
            "subject": subject,
            "level": level,
            "rows": len(subset),  # number of rows
            "locations": subset["location"].nunique(),  # distinct boroughs / districts / schools
            "years": f"{subset['year'].min()}-{subset['year'].max()}",  # first and last year covered
            "grades": ", ".join(sorted(subset["grade"].unique())),  # grades reported
            "breakdowns": ", ".join(subset["breakdown"].unique()),  # sheets (student breakdowns) available
            "suppressed %": round(subset["pct_level_3_4"].isna().mean() * 100, 1),  # share of rows hidden as "s"
        })
print(pd.DataFrame(inventory_rows).to_string(index=False))  # print as a table without the 0..n row index

# %% [pandas] Citywide trend and grades
section("2. Citywide % proficient by year (2023+ comparable)")
citywide = select("citywide", since=0)  # every year; level='citywide' already means location=='Citywide'
# One row per year, one column per subject, values = % proficient
print(citywide[citywide["year"] >= BASELINE_YEAR].pivot_table(index="year", columns="subject", values="pct_level_3_4").round(1))

section(f"3. Citywide % proficient by grade ({LATEST_YEAR})")
# Citywide overall rows for the latest year, keeping every grade (not just "All Grades")
citywide_by_grade = results[
    (results["level"] == "citywide") & (results["breakdown"] == "All") & (results["year"] == LATEST_YEAR)
]
# One row per grade, one column per subject (Science only has grades 5 and 8, so the rest show NaN)
print(citywide_by_grade.pivot_table(index="grade", columns="subject", values="pct_level_3_4").round(1))

# %% [pandas] Boroughs
section("4. Borough % proficient, and change since each subject's first comparable year")
# One row per borough x subject, one column per year
borough_trend = select("borough").pivot_table(index=["location", "subject"], columns="year", values="pct_level_3_4")
# vs. first year with data (2024 for science)
# bfill(axis=1) pulls each row's first non-empty year into the first column, so iloc[:, 0] is the starting value
borough_trend["change"] = borough_trend[LATEST_YEAR] - borough_trend.bfill(axis=1).iloc[:, 0]
print(borough_trend.round(1))

# %% [pandas] Student group gaps citywide
section(f"5. Citywide % proficient by student group ({LATEST_YEAR})")
for breakdown in ["Econ Status", "ELL", "SWD", "Gender", "Ethnicity"]:  # one sheet at a time
    group_results = select("citywide", breakdown=breakdown, since=LATEST_YEAR)  # latest year only
    print(f"\n--- {breakdown} ---")
    # One row per student group (e.g. "Econ Disadv", "Not Econ Disadv"), one column per subject
    print(group_results.pivot_table(index="student_group", columns="subject", values="pct_level_3_4").round(1).to_string())

# %% [SQL] District ranking and change since baseline
section(f"6. [SQL] District ranking in {LATEST_YEAR} and change since baseline (top 5 / bottom 5)")
districts = sql("""
    -- Overall result for each district, subject and year
    WITH district_results AS (
        SELECT subject, CAST(location AS INTEGER) AS district, year, pct_level_3_4  -- district as a number so it sorts 1, 2, ... 32
        FROM results
        WHERE level = 'district' AND breakdown = 'All' AND grade = 'All Grades'
    ),
    first_year AS (  -- 2023 for ELA/Math, 2024 for Science
        SELECT subject, MIN(year) AS year FROM district_results WHERE year >= :baseline GROUP BY subject
    )
    SELECT cur.subject,
           cur.district,
           first_year.year                                  AS base_year,
           ROUND(base.pct_level_3_4, 1)                     AS pct_base,    -- % proficient in the first comparable year
           ROUND(cur.pct_level_3_4, 1)                      AS pct_latest,  -- % proficient in the latest year
           ROUND(cur.pct_level_3_4 - base.pct_level_3_4, 1) AS change,      -- percentage-point change
           -- Rank within each subject: 1 = highest % proficient; ties share a rank
           RANK() OVER (PARTITION BY cur.subject ORDER BY cur.pct_level_3_4 DESC) AS rank_latest
    FROM district_results cur                               -- cur = latest-year row
    JOIN first_year ON first_year.subject = cur.subject     -- attach each subject's base year
    JOIN district_results base                              -- base = same district in the base year
      ON base.subject = cur.subject AND base.district = cur.district AND base.year = first_year.year
    WHERE cur.year = :latest
    ORDER BY cur.subject, rank_latest
""", baseline=BASELINE_YEAR, latest=LATEST_YEAR)
for subject, subject_districts in districts.groupby("subject"):  # one block of output per subject
    print(f"\n--- {subject.upper()} ---")
    # Rows are sorted by rank, so head(5) is the top 5 and tail(5) the bottom 5
    print(pd.concat([subject_districts.head(5), subject_districts.tail(5)]).to_string(index=False))

# %% [SQL] Schools that may need attention
section(f"7. [SQL] Schools that may need attention in {LATEST_YEAR} ({MIN_TESTED}+ students tested)")
attention = sql("""
    -- Overall result for each school, subject and year
    WITH school_results AS (
        SELECT subject, location AS dbn, school_name, year, number_tested, pct_level_3_4, pct_level_1
        FROM results
        WHERE level = 'school' AND breakdown = 'All' AND grade = 'All Grades'
    ),
    -- Latest-year row for each school, with last year's result and its decile among all schools
    latest AS (
        SELECT cur.*,
               prev.pct_level_3_4                     AS pct_prev,  -- NULL if the school has no prior-year result
               cur.pct_level_3_4 - prev.pct_level_3_4 AS change,
               -- Split schools into 10 equal groups by % proficient; 1 = lowest 10%
               NTILE(10) OVER (PARTITION BY cur.subject ORDER BY cur.pct_level_3_4) AS decile
        FROM school_results cur
        LEFT JOIN school_results prev  -- LEFT JOIN keeps schools that have no prior-year row
          ON prev.subject = cur.subject AND prev.dbn = cur.dbn AND prev.year = cur.year - 1
        -- Latest year only, big enough to compare fairly, and not suppressed
        WHERE cur.year = :latest AND cur.number_tested >= :min_tested AND cur.pct_level_3_4 IS NOT NULL
    )
    SELECT subject, dbn, school_name, number_tested,
           ROUND(pct_prev, 1)         AS pct_prev,
           ROUND(pct_level_3_4, 1)    AS pct_level_3_4,
           ROUND(change, 1)           AS change,
           ROUND(pct_level_1, 1)      AS pct_level_1,   -- share well below proficient
           decile = 1                 AS bottom_10pct,  -- 1/0 flag
           COALESCE(change <= -10, 0) AS dropped_10pts  -- 0 when the school has no prior-year result
    FROM latest
    WHERE decile = 1 OR change <= -10  -- keep schools meeting either flag
    ORDER BY subject, pct_level_3_4    -- lowest % proficient first
""", latest=LATEST_YEAR, min_tested=MIN_TESTED)

# DBN is district (2 digits) + borough letter + school number, e.g. 09X004 -> Bronx
attention["borough"] = attention["dbn"].str[2].map(BOROUGH_BY_LETTER)  # 3rd character of the DBN -> borough name
attention["both"] = attention["bottom_10pct"] & attention["dropped_10pts"]  # 1 if the school meets both flags
flag_counts = attention.groupby("subject")[["bottom_10pct", "dropped_10pts", "both"]].sum()  # schools per flag
flag_counts.insert(0, "flagged", attention.groupby("subject").size())  # add total flagged as the first column
print(flag_counts.to_string())
print("\nFlagged schools by borough:")
# Count flagged schools per borough (rows) and subject (columns); 0 where there are none
print(attention.pivot_table(index="borough", columns="subject", values="dbn", aggfunc="count", fill_value=0).to_string())
for subject, flagged_schools in attention.groupby("subject"):  # one block of output per subject
    print(f"\n--- {subject.upper()}: lowest 10 flagged schools ---")
    # Rows are already sorted lowest first by the SQL ORDER BY
    print(flagged_schools.head(10).drop(columns=["subject"]).to_string(index=False))

# %% [SQL] Gap between economically disadvantaged and other students within each school
section(f"8. [SQL] Within-school gap: Not Econ Disadv minus Econ Disadv % proficient ({LATEST_YEAR})")
econ_gap = sql("""
    -- One row per school and subject, with the two groups side by side ("pivot" using CASE)
    SELECT subject,
           location         AS dbn,
           MAX(school_name) AS school_name,  -- same for every row of a school; MAX just picks it
           -- Each CASE keeps the value only on that group's row (NULL otherwise); MAX takes it
           MAX(CASE WHEN student_group = 'Econ Disadv'     THEN pct_level_3_4 END) AS pct_econ_disadv,
           MAX(CASE WHEN student_group = 'Not Econ Disadv' THEN pct_level_3_4 END) AS pct_not_econ_disadv
    FROM results
    WHERE level = 'school' AND breakdown = 'Econ Status' AND grade = 'All Grades'
      AND year = :latest AND number_tested >= 20  -- each group needs 20+ tested students
    GROUP BY subject, location
    HAVING pct_econ_disadv IS NOT NULL AND pct_not_econ_disadv IS NOT NULL  -- keep schools with both groups
""", latest=LATEST_YEAR)
econ_gap["gap"] = econ_gap["pct_not_econ_disadv"] - econ_gap["pct_econ_disadv"]  # positive = disadvantaged students behind
print(econ_gap.groupby("subject")["gap"].describe(percentiles=[0.5]).round(1).to_string())  # count, mean, median, min, max
for subject, subject_gaps in econ_gap.groupby("subject"):  # one block of output per subject
    print(f"\n--- {subject.upper()}: largest gaps (both groups 20+ tested) ---")
    print(subject_gaps.nlargest(5, "gap").drop(columns=["subject"]).round(1).to_string(index=False))  # 5 biggest gaps

# %% [pandas] Top schools and biggest improvers since baseline
section(f"9. Top schools and biggest improvers since baseline ({MIN_TESTED}+ tested in both years)")
school_change = {}  # subject -> {df, first_year}, reused by section 12's paired t-test below
for subject in SUBJECTS:
    schools = select("school", since=0)  # overall school rows, every year
    schools = schools[schools["subject"] == subject]  # just this subject
    first_year = max(BASELINE_YEAR, schools["year"].min())  # 2023, or 2024 for Science
    # One row per school; columns are (measure, year) pairs, e.g. ("pct_level_3_4", 2026)
    by_year = schools.pivot_table(index=["location", "school_name"], columns="year", values=["pct_level_3_4", "number_tested"])
    # Keep schools with enough tested students in both the first and latest year
    by_year = by_year[(by_year["number_tested"][first_year] >= MIN_TESTED) & (by_year["number_tested"][LATEST_YEAR] >= MIN_TESTED)]
    # % proficient in the two years; .copy() because this is a slice of by_year and a column is added next
    proficiency = by_year["pct_level_3_4"][[first_year, LATEST_YEAR]].copy()
    proficiency["change"] = proficiency[LATEST_YEAR] - proficiency[first_year]  # percentage-point change
    proficiency = proficiency.round(1)  # one decimal for printing
    school_change[subject] = {"df": proficiency, "first_year": first_year}

    print(f"\n--- {subject.upper()}: top 10 in {LATEST_YEAR} ({len(proficiency)} schools) ---")
    print(proficiency.sort_values(LATEST_YEAR, ascending=False).head(10).to_string())  # highest % proficient
    print(f"--- {subject.upper()}: biggest improvers since {first_year} ---")
    print(proficiency.sort_values("change", ascending=False).head(10).to_string())  # largest increases

# %% [sklearn] Forecast: citywide trajectory, one year ahead
section(f"10. [sklearn] Forecast citywide % proficient, {FORECAST_YEAR}")
trend_years = list(range(LATEST_YEAR - 3, LATEST_YEAR + 1))
trend = {s: {y: citywide[(citywide.subject == s) & (citywide.year == y)]["pct_level_3_4"].pipe(lambda x: x.iloc[0] if len(x) else None) for y in trend_years} for s in SUBJECTS}
forecast = {}
for subject in SUBJECTS:
    yrs = [y for y in trend_years if trend[subject].get(y) is not None]
    X = np.array(yrs, dtype=float).reshape(-1, 1)  # sklearn wants a 2D design matrix, one row per sample
    yv = np.array([trend[subject][y] for y in yrs])
    model = LinearRegression().fit(X, yv)
    r2 = model.score(X, yv)
    forecast[subject] = {"n": len(yrs), "r2": r2, "value": float(model.predict([[FORECAST_YEAR]])[0])}
print(pd.DataFrame({s: {"n": forecast[s]["n"], "r2": round(forecast[s]["r2"], 2), f"{FORECAST_YEAR} forecast": round(forecast[s]["value"], 1)} for s in SUBJECTS}).T)

# %% [sklearn] Regression: does a school's student population predict its proficiency?
section(f"11. [sklearn] % proficient vs. student population share, {LATEST_YEAR} ({MIN_TESTED}+ tested)")
# y = pct proficient (breakdown='All'); x = each group's share of that school's tested population.
reg_rows = sql("""
    WITH base AS (
        SELECT subject, location AS dbn, school_name, number_tested AS n_all, pct_level_3_4 AS y
        FROM results WHERE level='school' AND breakdown='All' AND grade='All Grades' AND year=:y AND number_tested>=:m
    ),
    econ AS (SELECT subject, location AS dbn, number_tested AS n_econ FROM results
              WHERE level='school' AND breakdown='Econ Status' AND grade='All Grades' AND year=:y AND student_group='Econ Disadv'),
    swd  AS (SELECT subject, location AS dbn, number_tested AS n_swd FROM results
              WHERE level='school' AND breakdown='SWD' AND grade='All Grades' AND year=:y AND student_group='SWD'),
    ell  AS (SELECT subject, location AS dbn, number_tested AS n_ell FROM results
              WHERE level='school' AND breakdown='ELL' AND grade='All Grades' AND year=:y AND student_group='Current ELL')
    SELECT base.subject, base.dbn, base.school_name, base.n_all, base.y, econ.n_econ, swd.n_swd, ell.n_ell
    FROM base
    LEFT JOIN econ ON econ.subject=base.subject AND econ.dbn=base.dbn
    LEFT JOIN swd  ON swd.subject=base.subject  AND swd.dbn=base.dbn
    LEFT JOIN ell  ON ell.subject=base.subject  AND ell.dbn=base.dbn
""", y=LATEST_YEAR, m=MIN_TESTED)
reg_rows["x_econ"] = (reg_rows["n_econ"] / reg_rows["n_all"]).clip(upper=1)
reg_rows["x_swd"] = (reg_rows["n_swd"] / reg_rows["n_all"]).clip(upper=1)
reg_rows["x_ell"] = (reg_rows["n_ell"] / reg_rows["n_all"]).clip(upper=1)

PREDICTORS = [("x_econ", "Econ. disadvantaged"), ("x_swd", "Students w/ disabilities"), ("x_ell", "Current ELLs")]
regression = {}
reg_all_rows = []
for subject in SUBJECTS:
    g = reg_rows[reg_rows.subject == subject].dropna(subset=["y", "x_econ", "x_swd", "x_ell"]).copy()
    X = g[[col for col, _ in PREDICTORS]].values
    yv = g["y"].values
    model = LinearRegression().fit(X, yv)
    fitted = model.predict(X)
    g["resid"] = yv - fitted
    g["expected"] = fitted
    g["subject"] = subject
    reg_all_rows.append(g[["subject", "school_name", "y", "expected", "resid"]])
    regression[subject] = {"n": len(g), "r2": model.score(X, yv), "coef": list(zip([lbl for _, lbl in PREDICTORS], model.coef_))}
for subject in SUBJECTS:
    r = regression[subject]
    print(f"\n--- {subject.upper()} (n={r['n']}) R2={r['r2']:.3f} ---")
    for name, beta in r["coef"]:
        print(f"  {name:26s} {beta:+.2f}pp per +100pp share ({beta/10:+.2f}pp per +10pp)")
reg_combined = pd.concat(reg_all_rows, ignore_index=True)
top_over = reg_combined.nlargest(5, "resid")
top_under = reg_combined.nsmallest(5, "resid")
print("\nTop overperformers (actual - population-expected):")
print(top_over.to_string(index=False))
print("\nTop underperformers:")
print(top_under.to_string(index=False))

# %% [scipy] Paired t-test: did each subject's citywide change show up across schools?
section(f"12. [scipy] Paired t-test — school-level % proficient, baseline vs. {LATEST_YEAR}")
ttest_results = {}
for subject in SUBJECTS:
    df, first_year = school_change[subject]["df"], school_change[subject]["first_year"]
    # A handful of schools meet the number_tested threshold but are still missing pct_level_3_4
    # (suppressed for another reason); drop those pairs rather than let a NaN propagate to nan/nan.
    paired = df[[first_year, LATEST_YEAR, "change"]].dropna()
    t_stat, p_value = stats.ttest_rel(paired[LATEST_YEAR], paired[first_year])  # H0: mean(after - before) == 0
    ttest_results[subject] = {"n": len(paired), "first_year": first_year, "mean_change": paired["change"].mean(), "t": t_stat, "p": p_value}
    print(f"{SUBJECT_LABEL[subject]:8s} n={len(paired):4d}  {first_year}->{LATEST_YEAR}  mean change={paired['change'].mean():+.2f}pp  t={t_stat:7.2f}  p={p_value:.2e}")

# %% [scipy] One-way ANOVA: does mean proficiency really differ by borough?
section(f"13. [scipy] One-way ANOVA — % proficient by borough, {LATEST_YEAR}")
school_all = results[
    (results.level == "school") & (results.breakdown == "All") & (results.grade == "All Grades")
    & (results.year == LATEST_YEAR) & (results.number_tested >= MIN_TESTED)
].copy()
school_all["borough"] = school_all["location"].str[2].map(BOROUGH_BY_LETTER)
anova_results = {}
for subject in SUBJECTS:
    subj_schools = school_all[school_all.subject == subject]
    groups = [subj_schools[subj_schools.borough == BOROUGH_LABEL[b]]["pct_level_3_4"].dropna() for b in BOROUGHS]
    f_stat, p_value = stats.f_oneway(*groups)  # H0: all 5 borough means are equal
    anova_results[subject] = {"n": len(subj_schools), "k": len(groups), "f": f_stat, "p": p_value}
    print(f"{SUBJECT_LABEL[subject]:8s} n={len(subj_schools):4d} across {len(groups)} boroughs  F={f_stat:7.1f}  p={p_value:.2e}")

within_school_gap_median = econ_gap.groupby("subject")["gap"].median().to_dict()

# ============================================================ dashboard data ============================================================

# --- KPI: citywide latest vs. baseline ---
kpi = {}
for subject in SUBJECTS:
    rows = citywide[citywide["subject"] == subject].set_index("year")["pct_level_3_4"]
    kpi[subject] = {"latest": rows[LATEST_YEAR], "base": rows[SUBJECT_BASELINE[subject]], "base_year": SUBJECT_BASELINE[subject]}

# --- Grade breakdown, latest year (reuses citywide_by_grade from section 3) ---
GRADES = ["3", "4", "5", "6", "7", "8"]
grade_data = {s: {g: None for g in GRADES} for s in SUBJECTS}
for _, r in citywide_by_grade[citywide_by_grade["grade"] != "All Grades"].iterrows():
    grade_data[r["subject"]][r["grade"]] = r["pct_level_3_4"]

# --- Borough table: latest + change since baseline (reuses borough_trend from section 4) ---
borough_table = {}
for (location, subject), row in borough_trend.iterrows():
    borough_table.setdefault(location, {})[subject] = {"latest": row[LATEST_YEAR], "change": row["change"]}

# --- District heatmap: latest year, all districts x subject (reuses `districts` from section 6) ---
district_ids = sorted(districts["district"].unique())
district_matrix = {d: {s: None for s in SUBJECTS} for d in district_ids}
for _, r in districts.iterrows():
    district_matrix[r["district"]][r["subject"]] = r["pct_latest"]
all_vals = [v for d in district_matrix.values() for v in d.values() if v is not None]
D_MIN, D_MAX = min(all_vals), max(all_vals)

# --- Equity gaps citywide, latest year ---
GAP_GROUPS = [
    ("Econ Status", "Econ Disadv", "Not Econ Disadv", "Econ. disadvantaged"),
    ("SWD", "SWD", "Not SWD", "Students w/ disabilities"),
    ("ELL", "Current ELL", "Never ELL", "Current ELLs"),
]
gap_rows = sql("""
    SELECT breakdown, student_group, subject, pct_level_3_4 FROM results
    WHERE level='citywide' AND grade='All Grades' AND year=:y
      AND breakdown IN ('Econ Status','SWD','ELL')
""", y=LATEST_YEAR)
gaps = {}  # subject -> [{label, low, high}]
for breakdown, low_grp, high_grp, label in GAP_GROUPS:
    sub = gap_rows[gap_rows.breakdown == breakdown]
    for subject in SUBJECTS:
        low = sub[(sub.subject == subject) & (sub.student_group == low_grp)]["pct_level_3_4"]
        high = sub[(sub.subject == subject) & (sub.student_group == high_grp)]["pct_level_3_4"]
        if len(low) and len(high):
            gaps.setdefault(subject, []).append({"label": label, "low": low.iloc[0], "high": high.iloc[0]})

# --- Schools needing attention (reuses `attention` from section 7) ---
flagged_by_borough = attention.pivot_table(index="borough", columns="subject", values="dbn", aggfunc="count", fill_value=0)
flagged_by_borough = flagged_by_borough.reindex([BOROUGH_LABEL[b] for b in BOROUGHS]).fillna(0)
n_flagged_unique = attention["dbn"].nunique()
n_flagged_total_schools = sql("""
    SELECT COUNT(DISTINCT location) n FROM results
    WHERE level='school' AND breakdown='All' AND grade='All Grades' AND year=:y AND number_tested>=:m
""", y=LATEST_YEAR, m=MIN_TESTED)["n"].iloc[0]
n_both_flags = int(attention["both"].sum())
lowest_ela = attention[attention.subject == "ela"].nsmallest(6, "pct_level_3_4")

con.close()

# ============================================================ svg helpers ============================================================

# ---- dataviz palette (references/palette.md) ----
INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE_LINE = "#c3c2b7"
SURFACE = "#fcfcfb"
GOOD_TEXT = "#006300"
CRITICAL_TEXT = "#d03b3b"
SEQ_BLUE = ["#cde2fb", "#9ec5f4", "#5598e7", "#2a78d6", "#184f95", "#0d366b"]  # steps 100,200,350,450,600,700
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fmt1(v):
    return "" if v is None or pd.isna(v) else f"{v:.1f}"


def lerp_color(c1, c2, t):
    c1 = c1.lstrip("#")
    c2 = c2.lstrip("#")
    r1, g1, b1 = int(c1[0:2], 16), int(c1[2:4], 16), int(c1[4:6], 16)
    r2, g2, b2 = int(c2[0:2], 16), int(c2[2:4], 16), int(c2[4:6], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def seq_color(t):
    """t in [0,1] -> a step along the sequential blue ramp."""
    t = max(0.0, min(1.0, t))
    n = len(SEQ_BLUE) - 1
    idx = t * n
    lo = int(idx)
    hi = min(lo + 1, n)
    return lerp_color(SEQ_BLUE[lo], SEQ_BLUE[hi], idx - lo)


def line_chart(width, height, years, series, y_max=100, y_step=25, pad_l=34, pad_r=46, pad_t=14, pad_b=24):
    """series: list of (key, label, color, {year: value})"""
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    x = lambda i: pad_l + (i / (len(years) - 1)) * plot_w
    y = lambda v: pad_t + plot_h - (v / y_max) * plot_h
    parts = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="max-width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg" font-family="{FONT}">']
    # gridlines + y labels
    for gy in range(0, y_max + 1, y_step):
        yy = y(gy)
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r + 6}" y2="{yy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{yy + 3:.1f}" text-anchor="end" font-size="10" fill="{INK_MUTED}">{gy}</text>')
    # x labels
    for i, yr in enumerate(years):
        parts.append(f'<text x="{x(i):.1f}" y="{height - 6}" text-anchor="middle" font-size="10" fill="{INK_MUTED}">{yr}</text>')
    # lines
    for key, label, color, values in series:
        pts = [(i, v) for i, yr in enumerate(years) if (v := values.get(yr)) is not None]
        if not pts:
            continue
        path = " ".join(f"{'M' if k == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for k, (i, v) in enumerate(pts))
        parts.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')
        for i, v in pts:
            parts.append(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="6" fill="{SURFACE}"/>')
            parts.append(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="4" fill="{color}"><title>{label} {years[i]}: {v:.1f}%</title></circle>')
        last_i, last_v = pts[-1]
        parts.append(f'<text x="{x(last_i) + 9:.1f}" y="{y(last_v) + 3:.1f}" font-size="11" font-weight="600" fill="{INK}">{last_v:.1f}%</text>')
    parts.append("</svg>")
    return "".join(parts)


def forecast_line_chart(width, height, years_hist, forecast_year, series, y_max=100, y_step=25, pad_l=34, pad_r=54, pad_t=14, pad_b=24):
    """series: list of (label, color, {year: value}, forecast_value, r2, n). Solid = actual; dashed = projected."""
    all_years = years_hist + [forecast_year]
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    x = lambda yr: pad_l + (all_years.index(yr) / (len(all_years) - 1)) * plot_w
    y = lambda v: pad_t + plot_h - (v / y_max) * plot_h
    parts = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="max-width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg" font-family="{FONT}">']
    for gy in range(0, y_max + 1, y_step):
        yy = y(gy)
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r + 6}" y2="{yy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{yy + 3:.1f}" text-anchor="end" font-size="10" fill="{INK_MUTED}">{gy}</text>')
    for yr in all_years:
        label = f"{yr}e" if yr == forecast_year else str(yr)
        parts.append(f'<text x="{x(yr):.1f}" y="{height - 6}" text-anchor="middle" font-size="10" fill="{INK_MUTED if yr != forecast_year else INK_SECONDARY}">{label}</text>')
    end_labels = []  # (true_y, text, color) — positioned after the loop so we can de-collide them
    for label, color, hist, fval, r2, n in series:
        pts = [(yr, v) for yr in years_hist if (v := hist.get(yr)) is not None]
        if not pts:
            continue
        path = " ".join(f"{'M' if i == 0 else 'L'}{x(yr):.1f},{y(v):.1f}" for i, (yr, v) in enumerate(pts))
        parts.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')
        for yr, v in pts:
            parts.append(f'<circle cx="{x(yr):.1f}" cy="{y(v):.1f}" r="6" fill="{SURFACE}"/>')
            parts.append(f'<circle cx="{x(yr):.1f}" cy="{y(v):.1f}" r="4" fill="{color}"><title>{label} {yr}: {v:.1f}%</title></circle>')
        last_yr, last_v = pts[-1]
        parts.append(f'<line x1="{x(last_yr):.1f}" y1="{y(last_v):.1f}" x2="{x(forecast_year):.1f}" y2="{y(fval):.1f}" '
                      f'stroke="{color}" stroke-width="2" stroke-dasharray="4 3" stroke-linecap="round"/>')
        parts.append(f'<circle cx="{x(forecast_year):.1f}" cy="{y(fval):.1f}" r="6" fill="{SURFACE}"/>')
        parts.append(f'<circle cx="{x(forecast_year):.1f}" cy="{y(fval):.1f}" r="4.5" fill="{SURFACE}" stroke="{color}" stroke-width="2">'
                      f'<title>{label} {forecast_year} projection: {fval:.1f}% (linear trend, R²={r2:.2f}, n={n})</title></circle>')
        end_labels.append([y(fval), f"~{fval:.1f}%", color])

    # De-collide end labels: push apart any pair closer than min_gap, then draw with a leader
    # line wherever a label had to move off its true value's height (see marks-and-anatomy.md
    # "when end-labels collide, don't stack them").
    end_labels.sort(key=lambda t: t[0])
    min_gap = 13
    adjusted = [y0 for y0, _, _ in end_labels]
    for i in range(1, len(adjusted)):
        if adjusted[i] - adjusted[i - 1] < min_gap:
            adjusted[i] = adjusted[i - 1] + min_gap
    label_x = x(forecast_year) + 9
    for (true_y, text, color), drawn_y in zip(end_labels, adjusted):
        if abs(drawn_y - true_y) > 0.5:
            parts.append(f'<line x1="{x(forecast_year) + 6:.1f}" y1="{true_y:.1f}" x2="{label_x - 2:.1f}" y2="{drawn_y:.1f}" stroke="{INK_MUTED}" stroke-width="1"/>')
        parts.append(f'<text x="{label_x:.1f}" y="{drawn_y + 3.5:.1f}" font-size="11" font-weight="600" fill="{INK_SECONDARY}">{text}</text>')
    parts.append("</svg>")
    return "".join(parts)


def grouped_bar_chart(width, height, categories, series, y_max=100, y_step=25, pad_l=30, pad_r=8, pad_t=10, pad_b=34, unit="%"):
    """series: list of (label, color, {category: value})"""
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    group_w = plot_w / len(categories)
    n_series = len(series)
    bar_w = min(22, group_w / (n_series + 1))
    gap = 2
    parts = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="max-width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg" font-family="{FONT}">']
    for gy in range(0, y_max + 1, y_step):
        yy = pad_t + plot_h - (gy / y_max) * plot_h
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" stroke="{GRID}" stroke-width="1"/>')
    parts.append(f'<line x1="{pad_l}" y1="{pad_t + plot_h:.1f}" x2="{width - pad_r}" y2="{pad_t + plot_h:.1f}" stroke="{BASELINE_LINE}" stroke-width="1"/>')
    for ci, cat in enumerate(categories):
        group_x = pad_l + ci * group_w
        block_w = bar_w * n_series + gap * (n_series - 1)
        start_x = group_x + (group_w - block_w) / 2
        for si, (label, color, values) in enumerate(series):
            v = values.get(cat)
            bx = start_x + si * (bar_w + gap)
            if v is None:
                continue
            bh = (v / y_max) * plot_h
            by = pad_t + plot_h - bh
            r = min(4, bar_w / 2, bh)
            path = (f"M{bx},{pad_t + plot_h:.1f} L{bx},{by + r:.1f} Q{bx},{by:.1f} {bx + r:.1f},{by:.1f} "
                    f"L{bx + bar_w - r:.1f},{by:.1f} Q{bx + bar_w:.1f},{by:.1f} {bx + bar_w:.1f},{by + r:.1f} "
                    f"L{bx + bar_w:.1f},{pad_t + plot_h:.1f} Z")
            parts.append(f'<path d="{path}" fill="{color}"><title>{label} — {cat}: {v:.1f}{unit}</title></path>')
        parts.append(f'<text x="{group_x + group_w / 2:.1f}" y="{height - 8}" text-anchor="middle" font-size="10" fill="{INK_MUTED}">{esc(cat)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def dumbbell_panel(width, height, rows, color, pad_l=140, pad_r=50, pad_t=6, pad_b=6):
    plot_w = width - pad_l - pad_r
    row_h = (height - pad_t - pad_b) / len(rows)
    x = lambda v: pad_l + (v / 100) * plot_w
    parts = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="max-width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg" font-family="{FONT}">']
    for i in range(0, 101, 25):
        xx = x(i)
        parts.append(f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{height - pad_b}" stroke="{GRID}" stroke-width="1"/>')
    for i, row in enumerate(rows):
        cy = pad_t + row_h * (i + 0.5)
        lx, hx = x(row["low"]), x(row["high"])
        parts.append(f'<text x="{pad_l - 10}" y="{cy + 3:.1f}" text-anchor="end" font-size="10.5" fill="{INK_SECONDARY}">{esc(row["label"])}</text>')
        parts.append(f'<line x1="{lx:.1f}" y1="{cy:.1f}" x2="{hx:.1f}" y2="{cy:.1f}" stroke="{BASELINE_LINE}" stroke-width="2"/>')
        parts.append(f'<circle cx="{lx:.1f}" cy="{cy:.1f}" r="6" fill="{SURFACE}"/>')
        parts.append(f'<circle cx="{lx:.1f}" cy="{cy:.1f}" r="4.5" fill="{INK_MUTED}"><title>{row["label"]}: {row["low"]:.1f}%</title></circle>')
        parts.append(f'<circle cx="{hx:.1f}" cy="{cy:.1f}" r="6" fill="{SURFACE}"/>')
        parts.append(f'<circle cx="{hx:.1f}" cy="{cy:.1f}" r="4.5" fill="{color}"><title>{row["label"]} (peers): {row["high"]:.1f}%</title></circle>')
        parts.append(f'<text x="{hx + 8:.1f}" y="{cy + 3:.1f}" font-size="10.5" font-weight="600" fill="{INK}">−{row["high"] - row["low"]:.0f}pp</text>')
    parts.append("</svg>")
    return "".join(parts)


def heatmap(width, cell_h, district_ids_, matrix):
    cols = SUBJECTS
    label_w = 34
    cell_w = 62
    header_h = 20
    height = header_h + cell_h * len(district_ids_)
    parts = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="max-width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg" font-family="{FONT}">']
    for ci, s in enumerate(cols):
        cx = label_w + ci * cell_w + cell_w / 2
        parts.append(f'<text x="{cx:.1f}" y="14" text-anchor="middle" font-size="10.5" font-weight="600" fill="{INK_SECONDARY}">{SUBJECT_LABEL[s]}</text>')
    for ri, d in enumerate(district_ids_):
        ry = header_h + ri * cell_h
        parts.append(f'<text x="{label_w - 8}" y="{ry + cell_h / 2 + 3:.1f}" text-anchor="end" font-size="9.5" fill="{INK_MUTED}">D{d}</text>')
        for ci, s in enumerate(cols):
            v = matrix[d][s]
            cx = label_w + ci * cell_w
            if v is None:
                continue
            t = (v - D_MIN) / (D_MAX - D_MIN)
            fill = seq_color(t)
            text_color = "#ffffff" if t > 0.55 else INK
            parts.append(f'<rect x="{cx + 1}" y="{ry + 1}" width="{cell_w - 2}" height="{cell_h - 2}" rx="3" fill="{fill}">'
                          f'<title>District {d} {SUBJECT_LABEL[s]}: {v:.1f}%</title></rect>')
            parts.append(f'<text x="{cx + cell_w / 2:.1f}" y="{ry + cell_h / 2 + 3.5:.1f}" text-anchor="middle" font-size="9.5" fill="{text_color}">{v:.0f}</text>')
    parts.append("</svg>")
    return "".join(parts), height


# ============================================================ assemble html ============================================================

def delta_html(v, digits=1, suffix="pp"):
    if v is None or pd.isna(v):
        return f'<span style="color:{INK_MUTED}">—</span>'
    color = GOOD_TEXT if v > 0 else (CRITICAL_TEXT if v < 0 else INK_MUTED)
    arrow = "▲" if v > 0 else ("▼" if v < 0 else "•")
    return f'<span style="color:{color};font-weight:600">{arrow} {abs(v):.{digits}f}{suffix}</span>'


kpi_cards = ""
for subject in SUBJECTS:
    k = kpi[subject]
    kpi_cards += f'''
    <div class="stat-tile">
      <div class="stat-label">{SUBJECT_LABEL[subject]} — % proficient (Level 3+4), {LATEST_YEAR}</div>
      <div class="stat-value" style="color:{SUBJECT_COLOR[subject]}">{k["latest"]:.1f}%</div>
      <div class="stat-delta">{delta_html(k["latest"] - k["base"])} vs. {k["base_year"]}</div>
    </div>'''
kpi_cards += f'''
    <div class="stat-tile">
      <div class="stat-label">Schools flagged for attention, {LATEST_YEAR}</div>
      <div class="stat-value">{n_flagged_unique:,}</div>
      <div class="stat-delta"><span style="color:{INK_MUTED}">of {n_flagged_total_schools:,} schools (50+ tested) — bottom decile or ≥10pt drop in ≥1 subject</span></div>
    </div>'''

trend_svg = line_chart(520, 220, trend_years, [(s, SUBJECT_LABEL[s], SUBJECT_COLOR[s], trend[s]) for s in SUBJECTS])
trend_legend = "".join(
    f'<span class="legend-item"><span class="swatch" style="background:{SUBJECT_COLOR[s]}"></span>{SUBJECT_LABEL[s]}</span>' for s in SUBJECTS
)

grade_series = [(SUBJECT_LABEL[s], SUBJECT_COLOR[s], grade_data[s]) for s in SUBJECTS]
grade_svg = grouped_bar_chart(520, 220, GRADES, grade_series)

forecast_series = [(SUBJECT_LABEL[s], SUBJECT_COLOR[s], trend[s], forecast[s]["value"], forecast[s]["r2"], forecast[s]["n"]) for s in SUBJECTS]
forecast_svg = forecast_line_chart(760, 230, trend_years, FORECAST_YEAR, forecast_series)
forecast_notes = "".join(
    f'<span class="legend-item"><span class="swatch" style="background:{SUBJECT_COLOR[s]}"></span>'
    f'{SUBJECT_LABEL[s]}: R²={forecast[s]["r2"]:.2f} (n={forecast[s]["n"]})</span>'
    for s in SUBJECTS
)

reg_table_body = ""
for subject in SUBJECTS:
    r = regression[subject]
    coef_cells = "".join(f'<td class="num">{beta / 10:+.1f}pp</td>' for _, beta in r["coef"])
    reg_table_body += (f'<tr><td style="color:{SUBJECT_COLOR[subject]};font-weight:600">{SUBJECT_LABEL[subject]}</td>'
                        f'<td class="num">{r["r2"]:.2f}</td><td class="num">{r["n"]:,}</td>{coef_cells}</tr>')

odds_rows = ""
for _, r in pd.concat([top_over.assign(_grp="over"), top_under.assign(_grp="under")]).iterrows():
    sign_color = GOOD_TEXT if r["resid"] > 0 else CRITICAL_TEXT
    odds_rows += (f'<tr><td>{esc(r["school_name"].title())}</td>'
                  f'<td style="color:{SUBJECT_COLOR[r["subject"]]};font-weight:600">{SUBJECT_LABEL[r["subject"]]}</td>'
                  f'<td class="num">{r["y"]:.1f}%</td><td class="num">{r["expected"]:.1f}%</td>'
                  f'<td class="num" style="color:{sign_color};font-weight:600">{r["resid"]:+.1f}pp</td></tr>')

def fmt_p(p):
    return "&lt;0.001" if p < 0.001 else f"{p:.3f}"


ttest_body = ""
for subject in SUBJECTS:
    r = ttest_results[subject]
    change_color = GOOD_TEXT if r["mean_change"] > 0 else CRITICAL_TEXT
    ttest_body += (f'<tr><td style="color:{SUBJECT_COLOR[subject]};font-weight:600">{SUBJECT_LABEL[subject]}</td>'
                   f'<td class="num">{r["n"]:,}</td><td class="num">{r["first_year"]}→{LATEST_YEAR}</td>'
                   f'<td class="num" style="color:{change_color};font-weight:600">{r["mean_change"]:+.1f}pp</td>'
                   f'<td class="num">{r["t"]:.1f}</td><td class="num">{fmt_p(r["p"])}</td></tr>')

anova_body = ""
for subject in SUBJECTS:
    r = anova_results[subject]
    anova_body += (f'<tr><td style="color:{SUBJECT_COLOR[subject]};font-weight:600">{SUBJECT_LABEL[subject]}</td>'
                   f'<td class="num">{r["n"]:,}</td><td class="num">{r["k"]}</td>'
                   f'<td class="num">{r["f"]:.1f}</td><td class="num">{fmt_p(r["p"])}</td></tr>')

borough_body = ""
for b in BOROUGHS:
    row = borough_table.get(b, {})
    cells = ""
    for s in SUBJECTS:
        cell = row.get(s)
        if cell:
            cells += f'<td class="num"><span style="color:{SUBJECT_COLOR[s]};font-weight:600">{cell["latest"]:.1f}%</span><br>{delta_html(cell["change"])}</td>'
        else:
            cells += '<td class="num">—</td>'
    borough_body += f'<tr><td>{BOROUGH_LABEL[b]}</td>{cells}</tr>'

heatmap_svg, heatmap_h = heatmap(210, 15.5, district_ids, district_matrix)

gap_panels = ""
for subject in SUBJECTS:
    rows = gaps.get(subject, [])
    svg = dumbbell_panel(372, 108, rows, SUBJECT_COLOR[subject])
    gap_panels += f'''
    <div class="gap-panel">
      <div class="panel-mini-title" style="color:{SUBJECT_COLOR[subject]}">{SUBJECT_LABEL[subject]}</div>
      {svg}
    </div>'''

flag_series = [(SUBJECT_LABEL[s], SUBJECT_COLOR[s], {BOROUGH_LABEL[b]: flagged_by_borough.loc[BOROUGH_LABEL[b], s] if s in flagged_by_borough.columns else 0 for b in BOROUGHS}) for s in SUBJECTS]
flag_svg = grouped_bar_chart(520, 200, [BOROUGH_LABEL[b] for b in BOROUGHS], flag_series, y_max=150, y_step=50, unit=" schools")

lowest_ela_rows = ""
for _, r in lowest_ela.iterrows():
    lowest_ela_rows += f'''<tr>
      <td>{esc(r["school_name"].title())}</td><td>{esc(r["borough"])}</td><td class="num">{r["number_tested"]:.0f}</td>
      <td class="num">{fmt1(r["pct_level_3_4"])}%</td><td class="num">{delta_html(r["change"])}</td><td class="num">{fmt1(r["pct_level_1"])}%</td>
    </tr>'''

today = f"{date.today():%B} {date.today().day}, {date.today().year}"  # portable "September 26, 2026" (%-d is Mac/Linux-only)

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NYC Public Schools — Assessment Performance Dashboard</title>
<style>
  :root {{
    color-scheme: light;
    --surface-1: {SURFACE}; --page: #f9f9f7; --border: rgba(11,11,11,0.10);
    --ink: {INK}; --ink-2: {INK_SECONDARY}; --ink-muted: {INK_MUTED};
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; padding:28px; background:var(--page); color:var(--ink);
          font-family: {FONT}; }}
  .wrap {{ max-width: 1180px; margin: 0 auto; }}
  header {{ margin-bottom: 20px; }}
  h1 {{ font-size: 24px; margin: 0 0 4px; letter-spacing:-0.01em; }}
  .subtitle {{ color: var(--ink-2); font-size: 13px; }}
  .kpi-row {{ display:grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 18px; }}
  .stat-tile {{ background: var(--surface-1); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }}
  .stat-label {{ font-size:11.5px; color:var(--ink-2); margin-bottom:6px; }}
  .stat-value {{ font-size:28px; font-weight:600; line-height:1.1; }}
  .stat-delta {{ font-size:11.5px; margin-top:6px; }}
  .grid2 {{ display:grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom:14px; align-items:start; }}
  .panel {{ background: var(--surface-1); border:1px solid var(--border); border-radius:10px; padding:16px 18px; break-inside: avoid; page-break-inside: avoid; }}
  .panel h2 {{ font-size: 14px; margin: 0 0 2px; }}
  .panel .desc {{ font-size:11.5px; color: var(--ink-2); margin-bottom: 10px; }}
  .legend {{ display:flex; gap:14px; margin-top:6px; font-size:11px; color:var(--ink-2); }}
  .legend-item {{ display:flex; align-items:center; gap:5px; }}
  .swatch {{ width:9px; height:9px; border-radius:2px; display:inline-block; }}
  table {{ width:100%; border-collapse: collapse; font-size:12px; }}
  th {{ text-align:left; font-size:10.5px; text-transform:uppercase; letter-spacing:.02em; color:var(--ink-muted);
        border-bottom:1px solid var(--border); padding:6px 8px; font-weight:600; }}
  td {{ padding:6px 8px; border-bottom:1px solid var(--border); font-variant-numeric: tabular-nums; }}
  td.num {{ text-align:right; }}
  tbody tr:last-child td {{ border-bottom:none; }}
  .gap-grid {{ display:grid; grid-template-columns: repeat(3, 1fr); gap:10px; }}
  .gap-panel {{ background: #fff; }}
  .panel-mini-title {{ font-size:11.5px; font-weight:600; margin-bottom:2px; }}
  .full {{ grid-column: 1 / -1; }}
  section.narrative {{ background: var(--surface-1); border:1px solid var(--border); border-radius:10px;
        padding:14px 22px; margin-bottom:14px; break-inside: avoid; page-break-inside: avoid; }}
  section.narrative h2 {{ font-size:15px; margin:0 0 6px; }}
  section.narrative ol, section.narrative ul {{ margin:0; padding-left:20px; font-size:11.5px; line-height:1.4; color:var(--ink-2); }}
  section.narrative li {{ margin-bottom:5px; }}
  section.narrative li b {{ color: var(--ink); }}
  .narrative-cols {{ display:grid; grid-template-columns: 1fr 1fr; gap:20px; align-items:start; }}
  footer {{ font-size:10.5px; color:var(--ink-muted); text-align:center; margin-top:6px; padding-bottom:8px; }}
  @page {{ size: Letter landscape; margin: 10mm; }}
  @media print {{
    body {{ padding: 0; background: #fff; }}
    .stat-tile, .panel, section.narrative {{ border-color:#ddd; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>NYC Public Schools — Assessment Performance Dashboard</h1>
    <div class="subtitle">ELA, Math &amp; Science · Grades 3–8 · School Year {LATEST_YEAR} results ·
      Source: <span style="font-family:monospace">infohub.nyced.org/reports/academics/test-results</span> ·
      Prepared {today}</div>
  </header>

  <div class="kpi-row">{kpi_cards}</div>

  <div class="grid2">
    <div class="panel">
      <h2>Citywide % proficient by year</h2>
      <div class="desc">Level 3+4 (proficient), all grades. 2022 and earlier excluded — ELA/Math standards changed in 2023; Science is a new exam starting 2024.</div>
      {trend_svg}
      <div class="legend">{trend_legend}</div>
    </div>
    <div class="panel">
      <h2>{LATEST_YEAR} % proficient by grade</h2>
      <div class="desc">All grades, citywide. Science is only administered in grades 5 and 8.</div>
      {grade_svg}
      <div class="legend">{trend_legend}</div>
    </div>
  </div>

  <div class="panel full" style="margin-bottom:14px;">
    <h2>Forecast: citywide trajectory, {FORECAST_YEAR}</h2>
    <div class="desc">Dashed segment = scikit-learn LinearRegression, one predictor (year), fit on {LATEST_YEAR - 3}–{LATEST_YEAR} (or {LATEST_YEAR - 2}–{LATEST_YEAR} for Science) and projected one year ahead. Fit quality (R²) varies sharply by subject — read the projection alongside it, not instead of it.</div>
    {forecast_svg}
    <div class="legend">{forecast_notes}</div>
    <div class="desc" style="margin-top:10px;">
      Math's trend is close to linear (R²=0.90) but its year-over-year gain nearly flattened in {LATEST_YEAR} (+0.1pp vs. +3.5pp the year before), so {forecast['math']['value']:.1f}% is closer to an upper bound than a confident midpoint.
      Science's R²=0.87 rests on only 3 data points (1 degree of freedom) — high fit with that few points is easy to get and fragile; treat {forecast['science']['value']:.1f}% as a placeholder, not a forecast, until a 4th year of data exists.
      ELA's trend is essentially flat noise (R²=0.01) — the {forecast['ela']['value']:.1f}% projection is barely more informed than the 4-year average, because the 2025 spike and {LATEST_YEAR} reversal cancel each other out in a straight-line fit.
    </div>
  </div>

  <div class="grid2">
    <div class="panel">
      <h2>Borough performance</h2>
      <div class="desc">{LATEST_YEAR} % proficient, and change since each subject's first comparable year (2023 ELA/Math, 2024 Science).</div>
      <table>
        <thead><tr><th>Borough</th><th class="num">ELA</th><th class="num">Math</th><th class="num">Science</th></tr></thead>
        <tbody>{borough_body}</tbody>
      </table>
    </div>
    <div class="panel">
      <h2>District performance, {LATEST_YEAR}</h2>
      <div class="desc">% proficient by district (1–32); District 75 and charter schools are not reported at this level.</div>
      {heatmap_svg}
    </div>
  </div>

  <div class="panel full" style="margin-bottom:14px;">
    <h2>Achievement gaps, {LATEST_YEAR}</h2>
    <div class="desc">Gray dot = named group; colored dot = comparison peers. Gap in percentage points. Within-school median gap (economically disadvantaged vs. not, same school) is narrower — {within_school_gap_median.get('ela',0):.0f}pp ELA / {within_school_gap_median.get('math',0):.0f}pp Math / {within_school_gap_median.get('science',0):.0f}pp Science — meaning most of the citywide gap reflects which schools students attend, not only within-school instruction.</div>
    <div class="gap-grid">{gap_panels}</div>
  </div>

  <div class="grid2">
    <div class="panel">
      <h2>What predicts a school's proficiency?</h2>
      <div class="desc">scikit-learn LinearRegression of % proficient on each group's share of the school's tested population (schools with 50+ tested, {LATEST_YEAR}). Coefficients = pp change in proficiency per +10pp share of that group, holding the other two constant.</div>
      <table>
        <thead><tr><th>Subject</th><th class="num">R²</th><th class="num">n</th>
          <th class="num">Econ. disadv.</th><th class="num">SWD</th><th class="num">ELL</th></tr></thead>
        <tbody>{reg_table_body}</tbody>
      </table>
      <div class="desc" style="margin-top:10px;">These are fitted point estimates, not a significance test — but with 600–1,070 schools per subject and consistent direction/magnitude across all three subjects, the effects are unlikely to be sampling noise. R² of 0.5–0.7 means a school's population explains most, but not all, of the variation in its raw proficiency rate — the rest is the "beating the odds" gap at right.</div>
    </div>
    <div class="panel">
      <h2>Beating the odds — and missing the mark</h2>
      <div class="desc">Actual vs. population-expected % proficient (from the regression at left). Largest positive and negative gaps citywide, {LATEST_YEAR}.</div>
      <table>
        <thead><tr><th>School</th><th>Subject</th><th class="num">Actual</th><th class="num">Expected</th><th class="num">Gap</th></tr></thead>
        <tbody>{odds_rows}</tbody>
      </table>
    </div>
  </div>

  <div class="grid2">
    <div class="panel">
      <h2>Paired t-test: did the change show up across schools?</h2>
      <div class="desc">scipy.stats.ttest_rel on each school's own % proficient, baseline year vs. {LATEST_YEAR} (same {MIN_TESTED}+-tested schools as the improvers list above). Tests whether the mean change across schools differs from zero.</div>
      <table>
        <thead><tr><th>Subject</th><th class="num">n schools</th><th class="num">Years</th><th class="num">Mean change</th><th class="num">t</th><th class="num">p</th></tr></thead>
        <tbody>{ttest_body}</tbody>
      </table>
    </div>
    <div class="panel">
      <h2>One-way ANOVA: does borough explain proficiency?</h2>
      <div class="desc">scipy.stats.f_oneway across the 5 boroughs' school-level % proficient, {LATEST_YEAR} ({MIN_TESTED}+ tested). Tests whether the 5 borough means (shown earlier) are equal.</div>
      <table>
        <thead><tr><th>Subject</th><th class="num">n schools</th><th class="num">Boroughs</th><th class="num">F</th><th class="num">p</th></tr></thead>
        <tbody>{anova_body}</tbody>
      </table>
      <div class="desc" style="margin-top:10px;">Both tests reject their null at p&lt;0.001 in every subject — with hundreds to over a thousand schools, even modest differences clear statistical significance easily. Treat these as confirming the effects are real, not as a measure of how large or decision-relevant they are; the effect sizes above (mean change, R², gap in points) carry that part.</div>
    </div>
  </div>

  <div class="grid2">
    <div class="panel">
      <h2>Schools flagged for attention, by borough</h2>
      <div class="desc">Bottom performance decile citywide, or a ≥10-point one-year drop (50+ students tested, {LATEST_YEAR}).</div>
      {flag_svg}
      <div class="legend">{trend_legend}</div>
    </div>
    <div class="panel">
      <h2>Lowest-performing ELA schools, {LATEST_YEAR}</h2>
      <div class="desc">% Level 1 = share of tested students well below proficient.</div>
      <table>
        <thead><tr><th>School</th><th>Borough</th><th class="num">Tested</th><th class="num">% Prof.</th><th class="num">YoY</th><th class="num">% Lvl 1</th></tr></thead>
        <tbody>{lowest_ela_rows}</tbody>
      </table>
    </div>
  </div>

  <section class="narrative">
    <h2>Key findings</h2>
    <ol>
      <li><b>ELA proficiency reversed sharply in {LATEST_YEAR} after a 2025 spike, while Math and Science kept climbing.</b>
        Citywide ELA went 51.7% (2023) → 49.1% → 56.3% → 50.3% ({LATEST_YEAR}) — a 6.0-point single-year drop that erased the 2025 gain and landed below the 2023 baseline. Math and Science moved steadily upward over the same window (Math +7.1pp to 57.0%; Science +11.8pp to 44.8% since its 2024 launch). This is the largest year-over-year swing in the comparable data and should be verified (see limitations) before it's read as a real change in student learning.</li>
      <li><b>Achievement gaps by student group dwarf any year-to-year citywide movement.</b>
        Students with disabilities score 30–37 points below their peers in every subject; economically disadvantaged students trail by 25–29 points; current English Language Learners trail by 30–51 points, most severely in ELA. Roughly 60% of the citywide economic-disadvantage gap in ELA persists even <i>within the same school</i> (median {within_school_gap_median.get('ela',0):.0f}pp of the ~29pp citywide gap), so which school a student attends explains more of the outcome than year-over-year policy or curriculum changes.</li>
      <li><b>Struggling schools concentrate geographically and by subject.</b>
        {n_flagged_unique:,} of {n_flagged_total_schools:,} schools ({n_flagged_unique/n_flagged_total_schools*100:.0f}%) were flagged in {LATEST_YEAR} — bottom-decile citywide or a ≥10-point one-year drop in at least one subject — including {n_both_flags} schools meeting both criteria at once. Brooklyn and the Bronx together hold nearly two-thirds of flagged ELA schools; Queens carries a disproportionate share of Science flags (37 of 117) relative to its school count.</li>
    </ol>
  </section>

  <div class="narrative-cols">
    <section class="narrative">
      <h2>Data-quality notes, assumptions &amp; limitations</h2>
      <ul>
        <li>ELA/Math cut scores changed in 2023 and the state Science exam launched in 2024 (grades 5 &amp; 8 only) — no year before those is comparable, so this dashboard starts at 2023/2024.</li>
        <li>Between 2024 and 2025, NYSED phased in computer-based testing (grades 5 &amp; 8 in 2024, adding 4 &amp; 6 in 2025), with results from both administration modes blended in the public file. This mode transition overlaps exactly with the 2026 ELA swing and is a plausible contributor alongside any genuine change in performance.</li>
        <li>Groups of 5 or fewer tested students are suppressed for FERPA; suppression affects 13–32% of rows depending on subject and reporting level (heaviest at the school level), so small schools and small subgroups are undercounted here.</li>
        <li>District 75 programs and out-of-district placements appear only in citywide/borough files, and charter schools are excluded entirely — district and school totals will not sum to the citywide figures.</li>
        <li>Starting in 2025, out-of-district-placement students are attributed to their enrolled school rather than tracked separately, which can shift a school's year-over-year numbers independent of instructional change.</li>
        <li>The "flagged schools" list requires 50+ tested students to avoid small-cohort volatility; smaller schools are not evaluated in that list even though some may also need attention.</li>
        <li>Report reflects NYSED data as published on InfoHub as of August 3, {LATEST_YEAR}; figures may differ slightly from final NYSED releases.</li>
        <li>The {FORECAST_YEAR} forecast is a plain linear trend on 3–4 points, not a real time-series model — it can't see the testing-mode transition or any other cause, and ELA's near-zero R² makes it little better than guessing.</li>
        <li>The school regression is correlational, not causal — it shows population composition predicts most of the raw-proficiency variation, but omits school size, curriculum, and staffing.</li>
      </ul>
    </section>
    <section class="narrative">
      <h2>Recommended next steps</h2>
      <ul>
        <li>Verify the {LATEST_YEAR} ELA decline against NYSED's own release/scaling notes before communicating it externally — confirm whether it reflects a genuine proficiency drop or an artifact of the computer-based testing rollout or scoring changes.</li>
        <li>Prioritize outreach to the {n_both_flags} schools flagged on <i>both</i> criteria (bottom decile <i>and</i> a ≥10-point drop) as the most urgent cases, cross-checked against existing superintendent/network support caseloads.</li>
        <li>Pair this file with student-growth or value-added data (not published in these InfoHub files) to separate a school's own instructional effect from the population it enrolls, since the raw subgroup gaps shown here mix both.</li>
        <li>Extend the trend view for flagged schools across more years to distinguish chronically low performers from schools with a new, potentially situational, decline.</li>
        <li>Incorporate the separately published charter-school results for a complete picture of all NYC public-school students, since they are excluded from every file used here.</li>
        <li>Study "beating the odds" schools (e.g. P.S./M.S. 004 Crotona Park West, top residual in all three subjects) as case studies for what's driving results above their predicted level.</li>
        <li>Once a 4th year of Science data exists, revisit its forecast with a real time-series method — treat all three {FORECAST_YEAR} projections here as directional, not planning-grade.</li>
      </ul>
    </section>
  </div>

  <footer>Built with pandas, SQLite, scikit-learn &amp; scipy from public InfoHub Excel files (extract.py, analysis.py). Not an official NYC Public Schools or NYSED publication.</footer>
</div>
</body>
</html>"""

OUT_PATH.write_text(html, encoding="utf-8")
print(f"\nwrote {OUT_PATH} ({len(html):,} bytes)")

if Path(CHROME).exists():
    try:
        subprocess.run(
            [CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer",
             f"--print-to-pdf={PDF_PATH}", f"file://{OUT_PATH}"],
            check=True, capture_output=True, timeout=60,
        )
        print(f"wrote {PDF_PATH}")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        print(f"PDF export failed ({e}); open {OUT_PATH.name} and print to PDF manually.")
else:
    print(f"Chrome not found at {CHROME} - skipped PDF export; open {OUT_PATH.name} and print to PDF manually.")
