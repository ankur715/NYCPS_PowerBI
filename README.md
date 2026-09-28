# NYC Public Schools — Assessment Performance Dashboard

A dashboard of NYC Public Schools' **2026 New York State ELA, Math and Science results (grades 3–8)**
that helps school and network leadership understand assessment performance and spot where attention is
needed — built as a Data Analyst technical assessment.

**Source:** [NYC Public Schools — Test Results (InfoHub)](https://infohub.nyced.org/reports/academics/test-results)

This repository holds the **scripts** (ETL, SQL Server objects, analysis, Power BI generator) and this
description. Data files and rendered outputs (Excel downloads, SQLite database, Power BI project,
`dashboard.html`) are produced by the scripts and are not committed. The exported dashboard
[`data/powerbi/dashboard_powerbi.pdf`](data/powerbi/dashboard_powerbi.pdf) and its page-by-page guide
[`data/powerbi/README.md`](data/powerbi/README.md) are included for reading.

**Contents**
1. [Assessment deliverables](#1-assessment-deliverables)
2. [Key findings](#2-key-findings)
3. [Data quality, assumptions and limitations](#3-data-quality-assumptions-and-limitations)
4. [Recommended next steps](#4-recommended-next-steps)
5. [Pipeline](#5-pipeline)
6. [SQL Server schema](#6-sql-server-schema)
7. [Analysis](#7-analysis)
8. [Dashboard — how it was built](#8-dashboard--how-it-was-built)
9. [Dashboard — figure-by-figure guide](#9-dashboard--figure-by-figure-guide)
10. [How to run](#10-how-to-run)
11. [Repository layout](#11-repository-layout)

---

## 1. Assessment deliverables

| Requirement | Where |
| --- | --- |
| Dashboard built with a method of choice | Power BI (6 pages), built from `data/powerbi/build_pbip.py`; an HTML version is produced by `analysis.py` |
| Copy of the dashboard as a PDF | [`data/powerbi/dashboard_powerbi.pdf`](data/powerbi/dashboard_powerbi.pdf), exported from Power BI (File ▸ Export ▸ Export to PDF); every box is described in [`data/powerbi/README.md`](data/powerbi/README.md) |
| Up to three key findings | [§2](#2-key-findings); also page 6 of the dashboard |
| Data-quality issues, assumptions, limitations | [§3](#3-data-quality-assumptions-and-limitations); also page 6 |
| Recommended next steps | [§4](#4-recommended-next-steps); also page 6 |

Definitions used throughout: **% proficient** = students scoring Level 3 or 4 ÷ students tested (over
non-suppressed results). **pp** = percentage points. **First comparable year** = 2023 for ELA and Math
(new standards and cut scores), 2024 for Science (new exam).

---

## 2. Key findings

1. **ELA reversed in 2026 while Math and Science kept climbing.** Citywide ELA went 51.7% (2023) →
   49.1% → 56.3% → **50.3%** (2026): a 6-point one-year drop that erased the 2025 gain and landed below
   the 2023 baseline. Math rose 7.1 pp to **57.0%** and Science 11.7 pp to **44.8%** since 2024. Across
   the same schools, the average change was −2.4 pp in ELA, +6.8 pp in Math and +11.1 pp in Science
   (paired t-tests, p < 0.001). The ELA swing is the largest in the comparable data and should be
   verified (see §3) before it is read as a change in learning.
2. **Student-group gaps dwarf year-to-year movement.** Students with disabilities trail their peers by
   29–37 pp, economically disadvantaged students by 25–29 pp, and current English Language Learners by
   30–51 pp (widest in ELA: 6.3% proficient). Within the same school the economic gap is narrower
   (median 18 pp in ELA vs. ~29 pp citywide), so which school a student attends explains much of it; a
   school's share of disadvantaged, SWD and ELL students explains 53–70% of the variation in school
   proficiency (R², linear regression).
3. **Struggling schools concentrate by place and subject.** **525 of 1,091 schools** (50+ students
   tested) are flagged in at least one subject — bottom 10% citywide or down 10+ points from 2025;
   **69 schools** meet both criteria (78 school-subject flags). Brooklyn and the Bronx hold nearly
   two-thirds of flagged ELA schools; Queens carries a disproportionate share of Science flags (37 of 117).
   The Bronx is lowest in every subject but improved most in Math (+10.0 pp) and Science (+13.4 pp).

---

## 3. Data quality, assumptions and limitations

Checks run on all 1,112,629 rows (`extract.py` output):

| Check | Result |
| --- | --- |
| Unique key (level, location, subject, breakdown, student group, grade, year) | unique, no NULLs — used as the SQL Server primary key |
| % values within 0–100 | all |
| Level 1–4 percentages sum to 100 (±0.5) | all |
| Level counts sum to number tested; Level 3+4 = Level 3 + Level 4 | all |
| % proficient matches counts ÷ tested (±0.1 pt) | all |
| One school name per DBN | yes |

**Issues and limitations**

* **Suppression.** Results are hidden (`s`) for 315,845 rows (28%): 29.8% of school rows, 6.0% of
  district, 3.7% of borough and 14.2% of citywide rows. Most (219,985) have 5 or fewer students tested.
  The remaining **95,860 are complementary suppression** — larger groups hidden so a small group cannot be
  derived by subtraction (e.g. citywide ELA 2025 *Female*, 149,821 tested, is suppressed because the
  *Neither Female nor Male* group is tiny). Some gender and gender-by-ethnicity comparisons are therefore
  impossible in some years, and suppressed rows are excluded from every % calculation.
* **Comparability breaks.** ELA and Math cut scores changed in 2023; the Science exam started in 2024
  (grades 5 and 8 only). 2018, 2019 and 2022 are in the files but not comparable, and there is no 2020 or
  2021 testing. All trends start at 2023 (Science 2024).
* **Testing-mode change.** New York phased in computer-based testing in 2024–2025 and the public files
  blend both modes; this overlaps the 2026 ELA swing.
* **Coverage.** District 75 (special education) and some programs are reported only in the citywide and
  borough files, and charter schools are excluded entirely: school and district totals are 98.5% of the
  citywide number tested, so they do not sum to citywide figures.
* **Attribution change.** From 2025, out-of-district placements are counted at the enrolled school, which
  can move a school's numbers without any instructional change.
* **Small schools.** The attention list only evaluates results with 50+ students tested. In 2026, 1,091
  of 1,129 schools reach that size in at least one subject, but 380 schools have fewer than 50 tested in
  at least one subject and are not evaluated there, even though some may need support.
* **Source format quirks handled in ETL.** Each level names its location column differently (Borough /
  District / DBN, none for citywide); `Grade` mixes numbers with "All Grades"; numeric columns are text
  because of `s`; borough names are upper case. See §5.
* **Model limits.** The school regression is correlational, not causal, and omits school size,
  curriculum and staffing. The 2027 projection in the HTML dashboard is a linear trend on 3–4 points
  (ELA R² = 0.01) — directional only.
* **Snapshot.** Figures reflect the InfoHub files as downloaded (September 2026) and may differ slightly
  from later NYSED releases.

---

## 4. Recommended next steps

1. Verify the 2026 ELA decline against NYSED's scaling and testing-mode notes before reporting it
   externally — confirm whether it is a real proficiency drop or an artifact of computer-based testing
   or scoring changes.
2. Start outreach with the **69 schools meeting both flags** (bottom 10% and a 10+ point drop),
   cross-checked against existing superintendent and network support.
3. Add student-growth or value-added data (not in these files) to separate a school's own effect from
   the population it serves.
4. Track flagged schools over more years to separate chronic low performance from a one-year dip.
5. Add the separately published charter-school results for a complete citywide picture.
6. Study schools that beat their demographic odds (e.g. P.S./M.S. 004 Crotona Park West, the largest
   positive residual in all three subjects) as case studies.
7. Revisit the Science trend with a real time-series method once a fourth year of data exists.

---

## 5. Pipeline

```
InfoHub (12 public Excel files)
   │  extract.py — download, stack sheets, clean, type
   ├──────────────► data/nycps_results.db (SQLite)  ──► analysis.py ──► dashboard.html
   │
   └─ bcp ──► NYCPS.dbo.results_stage ──► EXEC dbo.usp_merge_results ──► NYCPS.dbo.results
                                                                            │
                                                              dbo.v_results_powerbi (view)
                                                                            │
                                     Power BI (Import) + DAX measures + School Attention table
                                                                            │
                                     6 report pages (build_pbip.py) ──► dashboard_powerbi.pdf
```

| Layer | Tools |
| --- | --- |
| Extract / transform | Python 3, pandas, urllib |
| Analysis store | SQLite |
| Target | SQL Server 2019 — database `NYCPS` (default instance `localhost\ANKUR715`) |
| Bulk load | `bcp` (ODBC Driver 17), `pyodbc` |
| Analysis | pandas, SQL, scikit-learn, SciPy |
| Dashboard | Power BI Desktop (Power BI Project format: TMDL model, PBIR report), Power Query (M), DAX |

### Source

12 Excel workbooks from InfoHub — 4 reporting levels × 3 subjects:

| Level | File | Location column |
| --- | --- | --- |
| Citywide | `citywide-{ela,math,science}-results-public.xlsx` | none |
| Borough | `borough-…` | `Borough` |
| District | `district-…` | `District` (1–32) |
| School | `school-…` | `DBN` + `School Name` |

Each workbook has a `NOTES` sheet plus one sheet per breakdown — `All`, `SWD`, `ELL`, `Econ Status`,
`Ethnicity`, `Gender` (and `Gender by Ethnicity` citywide). Every data sheet has Grade, Year, Category,
Number Tested, Mean Scale Score, and `#` / `%` at Levels 1, 2, 3, 4 and 3+4. Years 2018, 2019, 2022–2026.

### Extract

`download()` fetches each file into `data/` (InfoHub requires a browser-like User-Agent); files already on
disk are reused unless `--refresh` is passed.

### Transform — `load_results()`, per file

1. Read every sheet; skip `NOTES`.
2. Add `breakdown` from the sheet name (`"ELA - Econ Status"` → `Econ Status`) — after stacking it is the
   only way to tell a gender row from an income, disability, ELL or ethnicity row.
3. Stack the sheets.
4. Merge the level-specific location column into one `location` column (`"Citywide"` for citywide files).
5. Add `level` and `subject` from the file name.
6. Rename headers to snake_case (`% Level 3+4` → `pct_level_3_4`) and fix the column order.
7. Store `grade` as text (it mixes 3–8 with `"All Grades"`).
8. Convert counts, percents and scores to numbers; suppressed `s` becomes NULL.

The 12 files stack to **1,112,629 rows × 20 columns**; nothing is aggregated or filtered out.

### Load

1. **SQLite** — replaces table `results` in `data/nycps_results.db` (input to `analysis.py`).
2. **SQL Server** — `save_to_mssql()`:
   1. write the rows to a temporary tab-separated file (counts as integers, missing values as empty fields);
   2. `TRUNCATE TABLE dbo.results_stage`;
   3. `bcp dbo.results_stage in … -T -c -t \t -r 0x0a -k -b 100000 -C 65001` (bulk-copy API, Windows login,
      empty field = NULL, 100k-row batches, UTF-8);
   4. `EXEC dbo.usp_merge_results` — insert new rows, update only rows whose values changed, empty staging,
      return inserted / updated / total;
   5. delete the temporary file.

InfoHub republishes every year in every file, so each run re-sends ~1.1M rows. Bulk-loading into staging
is cheap, and the MERGE writes only what changed: a re-run on unchanged data reported **0 inserted,
0 updated, 1,112,629 total**, and `updated_at` records real revisions.

---

## 6. SQL Server schema

Scripts in `sql/`, run once in order (all are safe to re-run):

| Script | Creates |
| --- | --- |
| `01_create_database.sql` | database `NYCPS`, SIMPLE recovery (data is reloadable; keeps bulk-load logging small) |
| `02_create_tables.sql` | `dbo.results`, `dbo.results_stage`, clustered index `cx_results_stage` |
| `03_merge_procedure.sql` | `dbo.usp_merge_results` |
| `04_powerbi_view.sql` | `dbo.v_results_powerbi` |

**`dbo.results`** — primary key (clustered) `(level, location, subject, breakdown, student_group, grade, year)`.

| Column | Type | Description |
| --- | --- | --- |
| `level` | varchar(10) | citywide, borough, district, school |
| `location` | varchar(20) | `Citywide`, borough name, district number or school DBN |
| `school_name` | varchar(100) NULL | school level only |
| `subject` | varchar(10) | ela, math, science |
| `breakdown` | varchar(30) | All, SWD, ELL, Econ Status, Ethnicity, Gender, Gender by Ethnicity |
| `student_group` | varchar(60) | e.g. All Students, Econ Disadv, Current ELL, Female |
| `grade` | varchar(10) | `3`–`8` or `All Grades` |
| `year` | smallint | spring of the school year |
| `number_tested` | int NULL | students tested |
| `mean_scale_score` | float NULL | average scale score |
| `num_level_1` … `num_level_4`, `num_level_3_4` | int NULL | students at each level (3+4 = proficient) |
| `pct_level_1` … `pct_level_4`, `pct_level_3_4` | float NULL | share of tested students, 0–100 |
| `loaded_at` / `updated_at` | datetime2 | first load / last change (UTC) |

**`dbo.results_stage`** — the same 20 data columns, no constraints, clustered on the same key so the MERGE
joins both tables in key order.

**`dbo.usp_merge_results`** — `MERGE … WITH (HOLDLOCK)` on the key inside one transaction
(`XACT_ABORT ON`): update when any value differs (`EXISTS (SELECT s.… EXCEPT SELECT t.…)`, NULL-safe),
insert when new, then truncate staging and return counts.

**`dbo.v_results_powerbi`** — what Power BI reads: the data columns plus display subject names (ELA, Math,
Science), `district` (district level: the location; school level: first two DBN characters) and `borough`
(borough level: the name; school level: DBN letter M/X/K/Q/R; district level: 1–6 Manhattan, 7–12 Bronx,
13–23 and 32 Brooklyn, 24–30 Queens, 31 Staten Island).

---

## 7. Analysis

`analysis.py` reads the SQLite table and writes `dashboard.html`. Comparable years only; 50+ students
tested wherever schools are compared.

| # | Method | Question | Result (2026) |
| --- | --- | --- | --- |
| 1 | pandas | Rows and years per subject × level | coverage table |
| 2–3 | pandas | Citywide % proficient by year and grade | ELA 50.3%, Math 57.0%, Science 44.8% |
| 4 | pandas | Borough % proficient and change | Bronx lowest; ELA down in 4 of 5 boroughs |
| 5 | pandas | Citywide % proficient by student group | gaps of 25–51 pp |
| 6 | SQL | District ranking and change | D2 and D26 highest; D9, D12, D32 lowest |
| 7 | SQL (`NTILE`, self-join) | Schools needing attention | 525 schools, 708 school-subject flags |
| 8 | SQL (conditional aggregation) | Within-school economic gap | median 18 pp ELA, 15 pp Math, 15 pp Science |
| 9 | pandas | Top schools and biggest improvers | lists |
| 10 | scikit-learn linear regression | One-year-ahead citywide trend | directional only (ELA R² = 0.01, Math 0.90, Science 0.87 on 3 points) |
| 11 | scikit-learn linear regression | School % proficient vs. share of Econ Disadv, SWD, ELL students | R² 0.70 ELA, 0.55 Math, 0.53 Science; SWD share has the largest effect (−7 to −8 pp per +10 pp share) |
| 12 | SciPy paired t-test | Did schools change since baseline? | ELA −2.4 pp (t = −8.4), Math +6.8 pp (t = 19.5), Science +11.1 pp (t = 25.0); all p < 0.001 |
| 13 | SciPy one-way ANOVA | Do boroughs differ? | F = 23.1 ELA, 29.1 Math, 18.4 Science; all p < 0.001 |

### Methods explained

All four methods below work on the same school-level data: each school's overall result (All Students,
All Grades), limited to schools with **50+ students tested** in that subject — smaller schools swing too
much year to year to compare fairly.

**1. Flag rule (schools needing attention).** Each school is checked separately for each subject in
2026 and flagged if either condition holds:

* **Bottom 10%** — rank all schools from lowest to highest % proficient, split them into 10 equal groups
  (SQL `NTILE(10)`), and flag the lowest group.
* **10+ point drop** — % proficient fell 10 or more points from 2025 (schools without a 2025 result can't
  trigger this).

Result: 708 school-subject flags covering **525 schools** — 281 bottom-10% flags, 505 drop flags, and 78
flags meeting both (69 schools).

**2. Paired t-test — did schools really change?** Compares each school with itself, first comparable
year vs. 2026 (`scipy.stats.ttest_rel`), for schools with 50+ tested in both years, and tests whether
the average change differs from zero.

| Subject | Years | Schools | Average change | t | p |
| --- | --- | --- | --- | --- | --- |
| ELA | 2023→2026 | 1,064 | −2.4 pp | −8.4 | < 0.001 |
| Math | 2023→2026 | 1,018 | +6.8 pp | 19.5 | < 0.001 |
| Science | 2024→2026 | 574 | +11.1 pp | 25.0 | < 0.001 |

All three changes are real across schools, not driven by a few outliers — including the ELA decline.

**3. One-way ANOVA — do boroughs differ?** Groups the 2026 school percentages by borough (from the DBN
letter) and tests whether the five borough averages are equal (`scipy.stats.f_oneway`). F = 23.1 (ELA),
29.1 (Math), 18.4 (Science), all p < 0.001, so the boroughs genuinely differ. With 1,000+ schools even
modest differences are significant: the test confirms the differences exist, while the borough table
shows how large they are.

**4. Regression — how much does student population explain?** A linear regression per subject
(`scikit-learn`), 2026. Outcome: school % proficient. Predictors: the school's share of tested students
who are economically disadvantaged, students with disabilities, and current English Language Learners.

* Population explains most of the variation between schools: R² = 0.70 ELA (1,072 schools), 0.55 Math
  (1,058), 0.53 Science (607).
* Each +10 points share of students with disabilities goes with **−7 to −8 points** of proficiency (the
  largest effect); economically disadvantaged about −4; current ELLs −3 to −6.
* Comparing each school's actual result with its prediction finds schools **beating or missing the odds**
  — e.g. P.S./M.S. 004 Crotona Park West scored 98% in ELA against ~44% predicted.
* Correlation, not cause: the model omits school size, curriculum and staffing.

**Why all four:** the flag rule gives an actionable list; the t-test and ANOVA confirm the patterns
aren't noise; the regression separates "this school serves harder-to-reach students" from "this school
does better or worse than its students would predict", which is a fairer basis for judging schools.

---

## 8. Dashboard — how it was built

**Model (Power BI, Import mode).**
* `results` — Power Query `Sql.Database("localhost\ANKUR715", "NYCPS")` → `dbo.v_results_powerbi`; the
  query folds to SQL Server and refreshes in ~2 minutes. `data/powerbi/results.pq` is an alternative that
  builds the same table directly from the Excel files (~25 minutes).
* `School Attention` — DAX calculated table reproducing the attention rule: one row per school × subject
  with prior-year %, change, rank within subject, `bottom_decile` (rank ≤ ⌈n/10⌉), `dropped_10`, `both`,
  `flagged`.

**DAX measures** (DAX is Power BI's formula language; measures recalculate for whatever is filtered):

| Measure | Definition |
| --- | --- |
| `% Proficient` | Σ Level 3+4 ÷ Σ tested over non-suppressed rows (student-weighted) |
| `% Proficient (Latest)` / `(Baseline)` | overall result in 2026 / in the first comparable year |
| `Change vs Baseline (pp)` | (latest − baseline) × 100 |
| `% Proficient (Comparable Years)` | blank before each subject's first comparable year |
| `% Proficient by Grade (Latest)`, `by Group (Latest)` | 2026 by grade / by student group |
| `ELA / Math / Science % Proficient`, `… Change Label` | KPI cards |
| `Econ Disadv / SWD / Current ELL Gap (pp)` | peers' % − group's % (Not Econ Disadv, Not SWD, Never ELL) |
| `Flagged Schools`, `Schools Evaluated`, `Flags`, `Bottom 10% Flags`, `10pt Drop Flags`, `Both Flags` | counts from `School Attention` |

**Report.** The Power BI file is saved as a Power BI Project, whose model (TMDL) and report pages (PBIR
JSON) are text. `data/powerbi/build_pbip.py` writes all six pages — visual types, fields, filters,
sorting, conditional formatting and text — and, with `--model`, the data source, measures and
`School Attention` table. Power BI Desktop reads project files only when a project opens, so the workflow
is: close Desktop → run the script → reopen → Refresh (after model changes) → Export to PDF.

**Validation.** Every headline figure was matched against `analysis.py` (citywide, borough and district
rates; flag counts 525 / 281 / 505 / 78) and against a SQL query on `dbo.v_results_powerbi`, and every
PDF page was reviewed.

---

## 9. Dashboard — figure-by-figure guide

A summary per page; the detailed box-by-box guide with every value is in
[`data/powerbi/README.md`](data/powerbi/README.md).

All 2026 figures are for grades 3–8 combined unless a grade is shown.

### Page 1 — Overview
* **Header** — title, definition of % proficient, comparability note, source.
* **ELA / Math / Science % proficient, 2026 (KPI cards)** — citywide: ELA 50.3%, Math 57.0%, Science
  44.8%. The strip under each card is the change since the first comparable year: ELA ▼1.4 pp vs 2023,
  Math ▲7.1 pp vs 2023, Science ▲11.7 pp vs 2024.
* **Schools flagged for attention (KPI card)** — 525 schools flagged in at least one subject, of 1,091
  schools with 50+ tested.
* **Citywide % proficient by year (line chart)** — one line per subject, 2023–2026 (Science from 2024).
  ELA rose to 56.3% in 2025 and fell to 50.3%; Math climbed to 57.0% (flat 2025→2026); Science rose from
  33.0% to 44.8%.
* **2026 % proficient by grade (clustered columns)** — grades 3–8 by subject; Science only in grades 5
  and 8. Math is highest in grades 3–4 and 7 and lowest in grade 8 (47.6%); ELA rises from 44.2% in
  grade 3 to 55.2% in grade 8.

### Page 2 — Boroughs & Districts
* **Borough % proficient, 2026 and change (matrix)** — per borough and subject: 2026 % and change since
  the first comparable year. The Bronx is lowest everywhere (ELA 39.2%, Math 43.9%, Science 35.2%) but
  gained most in Math (+10.0) and Science (+13.4) and is the only borough whose ELA rose (+2.2).
* **Change since first comparable year (clustered columns)** — the same changes as bars: ELA down in
  four boroughs, Math and Science up everywhere.
* **District % proficient, 2026 (heatmap)** — 32 districts × subject, red (low) → green (high).
  Districts 2, 3, 20, 25 and 26 are strongest; 5, 7, 9, 12 and 32 weakest. District 75 and charters are
  not reported at this level.

### Page 3 — Student Groups
* **Economic, disability and ELL status (heat table)** — Current ELL, Ever ELL, Never ELL, Econ Disadv,
  Not Econ Disadv, SWD, Not SWD by subject. Lowest cells: current ELLs in ELA (6.3%) and students with
  disabilities (21.7–28.3%). Former ELLs (Ever ELL) outperform never-ELL students.
* **Ethnicity (heat table)** — Asian, Multi-Racial and White students at roughly 60–80%; Black and
  Hispanic students at 33–44%.
* **Gap vs. peers (clustered columns)** — percentage-point gaps by subject (ELA / Math / Science):
  economically disadvantaged 29.2 / 26.7 / 24.7; students with disabilities 36.8 / 37.0 / 29.4; current
  ELLs 50.8 / 32.4 / 30.1.

### Page 4 — Schools Needing Attention
* **Slicers** — Subject, Borough, District (filter every visual on the page).
* **Cards** — 525 schools flagged; 281 bottom-10% flags; 505 ≥10-point-drop flags; 78 flags meeting both
  (69 schools). Flags are per school × subject.
* **Flags by borough and subject (stacked bars)** — Brooklyn (136) and Queens (107) have the most ELA
  flags, mostly one-year drops; the Bronx has the most Math flags (58).
* **Flagged schools (table)** — all 708 flagged school-subject rows, lowest 2026 % first: DBN, school,
  subject, tested, % in 2025 and 2026, change, and which rule applies.

### Page 5 — School Explorer
* **Slicers** — School, District, Borough, to profile one school, district or borough (with nothing
  selected, all schools combined).
* **% proficient by year (line)**, **2026 by grade (columns)**, **2026 by student group (heat table)** —
  the selection's trend, grade profile and group profile.

### Page 6 — Findings & Notes
The three key findings (§2), data-quality notes (§3) and next steps (§4).

---

## 10. How to run

Requirements: Python 3 with `pandas`, `openpyxl`, `pyodbc`, `scikit-learn`, `scipy`; SQL Server with
ODBC Driver 17 and `bcp`; Power BI Desktop.

1. Create the SQL Server objects: run `sql/01` → `sql/04` (SSMS or `sqlcmd -S <server> -E -i <file>`).
2. Extract and load:
   ```bash
   python extract.py
   ```
   `--refresh` re-downloads the Excel files; `--mssql-only` re-runs only the SQL Server upsert from
   SQLite. Set `NYCPS_MSSQL_SERVER` / `NYCPS_MSSQL_DATABASE` to use another server.
3. Analysis and HTML dashboard:
   ```bash
   python analysis.py
   ```
4. Power BI: save a Power BI Desktop file as a Power BI Project at `data/powerbi/analysis.pbip`, close
   Desktop, then run
   ```bash
   python data/powerbi/build_pbip.py --model
   ```
   reopen `analysis.pbip`, Refresh (Windows credentials), and export to PDF.

---

## 11. Repository layout

| Path | Purpose |
| --- | --- |
| `extract.py` | download, transform, load SQLite and SQL Server |
| `analysis.py` | analysis (pandas, SQL, scikit-learn, SciPy) and `dashboard.html` |
| `sql/01_create_database.sql` … `04_powerbi_view.sql` | SQL Server database, tables, merge procedure, view |
| `data/powerbi/build_pbip.py` | generates the Power BI model (TMDL) and report pages (PBIR) |
| `data/powerbi/results.pq` | alternative Power Query that builds the table from the Excel files |
| `data/powerbi/README.md` | page-by-page, box-by-box guide to the dashboard |
| `data/powerbi/dashboard_powerbi.pdf` | the dashboard exported to PDF (6 pages) |
