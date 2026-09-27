# NYC Public Schools Assessment Dashboard — Project Documentation

End-to-end description of the data pipeline (source → ETL → SQL Server → analysis → Power BI) and of
every figure in the final dashboard (`dashboard_powerbi.pdf`).

---

## 1. Architecture at a glance

```
InfoHub (12 public Excel files)
   │  extract.py  — download, stack sheets, clean, type
   ├──────────────► data/nycps_results.db (SQLite, table results)  ──► analysis.py ──► dashboard.html
   │
   └─ bcp ──► NYCPS.dbo.results_stage ──► EXEC dbo.usp_merge_results ──► NYCPS.dbo.results
                                                                            │
                                                              dbo.v_results_powerbi (view)
                                                                            │
                                         Power BI model (Import) + DAX measures + School Attention table
                                                                            │
                                         6 report pages (analysis.pbip) ──► dashboard_powerbi.pdf
```

| Layer | Tool |
| --- | --- |
| Extract / transform | Python 3 (`.venv`), pandas, urllib |
| Staging for analysis | SQLite (`data/nycps_results.db`) |
| Target warehouse | SQL Server 2019 (15.0), instance `desktop-6meu5t5\ankur715`, database `NYCPS` |
| Bulk load | `bcp` (ODBC Driver 17), `pyodbc` for control statements |
| Analysis | pandas, SQL (SQLite), scikit-learn, SciPy |
| Dashboard | Power BI Desktop (Power BI Project / PBIR format), Power Query (M), DAX |
| Report authoring | `data/powerbi/build_pbip.py` generates the model (TMDL) and report pages (PBIR JSON) |

---

## 2. Source

**NYC Public Schools — Test Results** (InfoHub): <https://infohub.nyced.org/reports/academics/test-results>

New York State ELA, Math (grades 3–8) and Science (grades 5 and 8) results, published by NYC Public
Schools as 12 Excel workbooks — 4 reporting levels × 3 subjects:

| Level | File pattern | Location column |
| --- | --- | --- |
| Citywide | `citywide-{subject}-results-public.xlsx` | none |
| Borough | `borough-{subject}-results-public.xlsx` | `Borough` |
| District | `district-{subject}-results-public.xlsx` | `District` (1–32) |
| School | `school-{subject}-results-public.xlsx` | `DBN` + `School Name` |

Each workbook has a `NOTES` sheet plus one sheet per breakdown — `All`, `SWD`, `ELL`,
`Econ Status`, `Ethnicity`, `Gender` (and `Gender by Ethnicity` in citywide files). Every data sheet has
the same columns: Grade, Year, Category, Number Tested, Mean Scale Score, and `#`/`%` at Levels 1, 2, 3,
4 and 3+4. Years: 2018, 2019, 2022–2026 (no 2020/2021 testing). Results for 5 or fewer students are
suppressed as `s`.

---

## 3. ETL — `extract.py`

**Extract.** `download()` fetches each of the 12 files into `data/` (a browser-like User-Agent is
required by InfoHub). Files already on disk are reused unless `--refresh` is passed.

**Transform** — `load_results()` per file:

1. Read every sheet; skip `NOTES`.
2. Add `breakdown` from the sheet name (`"ELA - Econ Status"` → `Econ Status`) — after stacking, it is
   the only way to know whether a row is a gender, income, disability, ELL or ethnicity group.
3. Stack the sheets.
4. Merge the level-specific location column (Borough / District / DBN) into one `location` column;
   citywide rows get `"Citywide"`.
5. Add `level` and `subject` from the file name.
6. Rename Excel headers to snake_case (`% Level 3+4` → `pct_level_3_4`) and fix the column order.
7. Store `grade` as text (it mixes 3–8 with `"All Grades"`).
8. Convert counts, percents and scores to numbers; suppressed `s` becomes NULL.

`main()` stacks the 12 files: **1,112,629 rows × 20 columns**. Nothing is aggregated or filtered.

**Load.**

1. SQLite: replaces `data/nycps_results.db` table `results` (+ two lookup indexes) — the input to
   `analysis.py`.
2. SQL Server — `save_to_mssql()`:
   1. writes the rows to a temporary tab-separated file (`data/results_stage.tsv`; counts written as
      integers, missing values as empty fields);
   2. `TRUNCATE TABLE dbo.results_stage`;
   3. `bcp dbo.results_stage in … -T -c -t \t -r 0x0a -k -b 100000 -C 65001` — the bulk-copy API
      (Windows login, text mode, empty field = NULL, 100k-row batches, UTF-8);
   4. `EXEC dbo.usp_merge_results` — inserts new rows, updates only rows whose values changed, empties
      staging, and returns inserted / updated / total counts;
   5. deletes the temporary file.

Run: `python extract.py` (full), `python extract.py --refresh` (re-download),
`python extract.py --mssql-only` (re-run only the SQL Server upsert from SQLite).
Override the target with `NYCPS_MSSQL_SERVER` / `NYCPS_MSSQL_DATABASE`.

Why stage + MERGE: InfoHub republishes every year in every file, so each run re-sends ~1.1M rows.
Bulk-loading into an index-light staging table is cheap, and the MERGE touches only rows that are
new or changed (`EXISTS (SELECT s.… EXCEPT SELECT t.…)` compares values NULL-safely), so an unchanged
re-run writes nothing to `dbo.results` and the `updated_at` column records real revisions.

---

## 4. Target — SQL Server schema (`sql/`)

Run once, in order, on `desktop-6meu5t5\ankur715`:

| Script | Creates |
| --- | --- |
| `01_create_database.sql` | Database `NYCPS` (SIMPLE recovery — data is reloadable, keeps bulk-load logging small) |
| `02_create_tables.sql` | `dbo.results`, `dbo.results_stage`, clustered index `cx_results_stage` |
| `03_merge_procedure.sql` | `dbo.usp_merge_results` |
| `04_powerbi_view.sql` | `dbo.v_results_powerbi` |

### `dbo.results` (target)

| Column | Type | Notes |
| --- | --- | --- |
| `level` | varchar(10) | citywide / borough / district / school — **PK** |
| `location` | varchar(20) | `Citywide`, borough name, district number, or school DBN — **PK** |
| `school_name` | varchar(100) NULL | school level only |
| `subject` | varchar(10) | ela / math / science — **PK** |
| `breakdown` | varchar(30) | All, SWD, ELL, Econ Status, Ethnicity, Gender, Gender by Ethnicity — **PK** |
| `student_group` | varchar(60) | e.g. All Students, Econ Disadv, Current ELL, Female — **PK** |
| `grade` | varchar(10) | `3`–`8` or `All Grades` — **PK** |
| `year` | smallint | spring of the school year — **PK** |
| `number_tested` | int NULL | |
| `mean_scale_score` | float NULL | |
| `num_level_1` … `num_level_4`, `num_level_3_4` | int NULL | students at each level; 3+4 = proficient |
| `pct_level_1` … `pct_level_4`, `pct_level_3_4` | float NULL | share of tested students (0–100) |
| `loaded_at` | datetime2 | default `SYSUTCDATETIME()` |
| `updated_at` | datetime2 NULL | set when a later load changed the row |

Primary key (clustered): `(level, location, subject, breakdown, student_group, grade, year)` — verified
unique and non-null across all 1,112,629 rows before it was created.

### `dbo.results_stage`

Same 20 data columns, no constraints; clustered on the same key so the MERGE can join both tables in
key order (as an unindexed heap, the first MERGE attempt ran for many minutes).

### `dbo.usp_merge_results`

`MERGE dbo.results WITH (HOLDLOCK) USING dbo.results_stage` on the 7 key columns, inside one
transaction with `XACT_ABORT ON`; `WHEN MATCHED AND <values differ>` → update + `updated_at`;
`WHEN NOT MATCHED BY TARGET` → insert; then `TRUNCATE` staging and return the counts.

### `dbo.v_results_powerbi`

What Power BI imports: the 20 data columns plus

* `subject` as display names (ELA, Math, Science) and `year` as int;
* `district` — the location at district level, the first two DBN characters at school level;
* `borough` — the borough name at borough level, the DBN letter at school level (M, X, K, Q, R), and the
  district number at district level (1–6 Manhattan, 7–12 Bronx, 13–23 and 32 Brooklyn, 24–30 Queens,
  31 Staten Island).

### Build log

| Step | Statement | Result |
| --- | --- | --- |
| 1 | `01_create_database.sql` | Commands completed successfully |
| 2 | `02_create_tables.sql` | Commands completed successfully |
| 3 | `03_merge_procedure.sql` | Commands completed successfully |
| 4 | `04_powerbi_view.sql` | Commands completed successfully |
| 5 | first load: 1,112,629 rows staged, `CREATE CLUSTERED INDEX cx_results_stage`, `EXEC dbo.usp_merge_results` | inserted 1,112,629 · updated 0 · total 1,112,629 |
| 6 | `python extract.py --mssql-only` (bcp + MERGE, unchanged data) | inserted 0 · updated 0 · total 1,112,629 — the upsert is idempotent |
| 7 | verification query on `dbo.v_results_powerbi` | citywide 2026: ELA 50.3%, Math 57.0%, Science 44.8% (same as the dashboard); `last_updated` NULL (no changes) |

Screenshots (`docs/screenshots/`): `01_create_database.png`, `02_create_tables.png`,
`03_merge_procedure.png`, `04_powerbi_view.png`, `05_first_merge_result.png`, `07_verification_query.png`.

---

## 5. Analysis — `analysis.py`

Reads the SQLite table. Comparable years only: ELA/Math from 2023 (new standards and cut scores),
Science from 2024 (new exam). "% proficient" = Level 3 + Level 4.

| Section | Method | What it answers |
| --- | --- | --- |
| 1 | pandas | Inventory of rows/years per subject × level |
| 2–3 | pandas | Citywide % proficient by year and by grade |
| 4 | pandas | Borough % proficient and change since first comparable year |
| 5 | pandas | Citywide % proficient by student group |
| 6 | SQL | District ranking and change since baseline |
| 7 | SQL (window `NTILE`, self-join) | Schools needing attention: 50+ tested, bottom 10% for the subject or down ≥10 pts vs. prior year |
| 8 | SQL (conditional aggregation) | Within-school gap, Econ Disadv vs. Not Econ Disadv |
| 9 | pandas | Top schools and biggest improvers since baseline |
| 10 | scikit-learn `LinearRegression` | One-year-ahead citywide trend (directional only; 3–4 points) |
| 11 | scikit-learn | School % proficient vs. share of Econ Disadv / SWD / ELL students; "beating the odds" residuals |
| 12 | SciPy paired t-test | Did school-level proficiency change between baseline and 2026? |
| 13 | SciPy one-way ANOVA | Do boroughs differ? |

The HTML dashboard (`dashboard.html`) presents these results; the Power BI dashboard rebuilds the
headline ones directly from SQL Server with DAX, and matches them (e.g. ELA 50.3%, Math 57.0%,
Science 44.8%, 525 flagged schools).

---

## 6. Dashboard — how it was made

**Data model (Power BI Import mode).**

* `results` — Power Query: `Sql.Database("localhost\ANKUR715", "NYCPS")` → `dbo.v_results_powerbi`
  (the query folds to SQL Server). Alternative Excel-only query kept in `data/powerbi/results.pq`.
* `School Attention` — DAX calculated table reproducing `analysis.py` section 7: one row per school ×
  subject for 2026 (overall results, 50+ tested, not suppressed) with prior-year %, change, rank within
  subject, `bottom_decile` (rank ≤ ⌈n/10⌉, i.e. `NTILE(10) = 1`), `dropped_10` (change ≤ −10), `both`,
  `flagged`.

**DAX measures** (DAX = Data Analysis Expressions, Power BI's formula language; measures recalculate
for whatever filters are active):

| Measure | Definition |
| --- | --- |
| `% Proficient` | Σ `num_level_3_4` ÷ Σ `number_tested` over non-suppressed rows (student-weighted) |
| `Latest Year` | max year in the data (2026) |
| `% Proficient (Latest)` / `(Baseline)` | overall rows (All Students, All Grades) in 2026 / in 2023 (Science 2024) |
| `Change vs Baseline (pp)` | (latest − baseline) × 100 |
| `% Proficient (Comparable Years)` | blank before each subject's first comparable year |
| `% Proficient by Grade (Latest)`, `by Group (Latest)` | 2026, per grade / per student group |
| `ELA/Math/Science % Proficient`, `… Change Label` | KPI cards (citywide) |
| `Econ Disadv / SWD / Current ELL Gap (pp)` | peers' % − group's % (Not Econ Disadv, Not SWD, Never ELL) |
| `Flagged Schools`, `Schools Evaluated`, `Flags`, `Bottom 10% Flags`, `10pt Drop Flags`, `Both Flags` | counts from `School Attention` |

**Report.** Saved as a Power BI Project (`analysis.pbip`), whose model (TMDL) and report pages (PBIR
JSON) are text files. `build_pbip.py` writes all six pages — visual types, fields, filters, sorting,
conditional formatting, text — so the layout is reproducible and version-controlled. Power BI Desktop
reads project files only when it opens a project, so the workflow is: close Desktop → run the script →
reopen → Refresh (after model changes) → File ▸ Export ▸ Export to PDF.

**Validation.** Dashboard figures were compared with `analysis.py` output (citywide rates, borough and
district rates, flag counts 525 / 281 / 505 / 78) and every PDF page was reviewed.

---

## 7. Figure-by-figure guide to `dashboard_powerbi.pdf`

Common definitions: *% proficient* = students scoring Level 3 or 4 ÷ students tested (non-suppressed
results only). *pp* = percentage points. *First comparable year* = 2023 for ELA and Math, 2024 for
Science. All 2026 figures are for grades 3–8 combined unless a grade is shown.

### Page 1 — Overview

* **Header** — title, definition of % proficient, comparability note, source.
* **ELA / Math / Science % proficient, 2026 (KPI cards)** — citywide share of tested students at Levels
  3–4: ELA **50.3%**, Math **57.0%**, Science **44.8%**. The strip under each card is the change since
  the first comparable year: ELA **▼1.4 pp** vs 2023, Math **▲7.1 pp** vs 2023, Science **▲11.7 pp** vs
  2024.
* **Schools flagged for attention, 2026** — **525** distinct schools flagged in at least one subject,
  **of 1,091** schools with 50+ students tested (definition on page 4).
* **Citywide % proficient by year (line chart)** — one line per subject, 2023–2026 (Science from 2024).
  ELA rose to 56.3% in 2025 and fell back to 50.3% in 2026; Math climbed each year to 57.0% (flat
  2025→2026); Science rose from 33.0% to 44.8%.
* **2026 % proficient by grade (clustered columns)** — citywide 2026 by grade 3–8 and subject; Science
  appears only for grades 5 and 8 (the only tested grades). Math is highest in grades 3–4 and 7 and
  lowest in grade 8 (47.6%); ELA rises from 44.2% in grade 3 to 55.2% in grade 8.

### Page 2 — Boroughs & Districts

* **Borough % proficient, 2026 and change (matrix)** — rows = boroughs; for each subject, 2026 %
  proficient and the change (pp) since the first comparable year. The Bronx is lowest in every subject
  (ELA 39.2%, Math 43.9%, Science 35.2%) but gained the most in Math (+10.0) and Science (+13.4) and is the
  only borough whose ELA rose (+2.2); ELA fell in the other four boroughs (−1.1 to −3.8).
* **Change in % proficient since first comparable year (clustered columns)** — the same changes as bars
  by borough and subject, making the ELA declines vs. Math/Science gains visible at a glance.
* **District % proficient, 2026 (heatmap)** — the 32 community school districts × subject, colored red
  (lowest) → yellow → green (highest). Districts 2, 3, 26, 25 and 20 are strongest; Districts 5, 7, 9, 12
  and 32 are weakest (e.g. D9 ELA 33.5%, D23 Science 26.1%). District 75 and charter schools are not
  reported at district level.

### Page 3 — Student Groups

* **% proficient by economic status, disability and ELL status (heat table)** — citywide 2026 for
  Current ELL, Ever ELL, Never ELL, Econ Disadv, Not Econ Disadv, SWD, Not SWD, by subject. Current ELLs
  in ELA (6.3%) and students with disabilities (21.7–28.3%) are the lowest cells. *Ever ELL* (former ELLs)
  outperform never-ELL students, a known pattern once students exit ELL status.
* **% proficient by ethnicity (heat table)** — Asian, Black, Hispanic, Multi-Racial, Native American,
  White, by subject. Asian, Multi-Racial and White students are at roughly 60–80%; Black and Hispanic students at
  33–44%.
* **Gap vs. peers (clustered columns)** — percentage-point gap between each group and its peers, by
  subject: economically disadvantaged 29.2 / 26.7 / 24.7 (ELA / Math / Science); students with
  disabilities 36.8 / 37.0 / 29.4; current ELLs 50.8 / 32.4 / 30.1 (vs. never-ELL students).

### Page 4 — Schools Needing Attention

* **Slicers: Subject, Borough, District** — filter every visual on the page (all selected in the PDF).
* **Cards** — **525** schools flagged; **281** bottom-10% flags; **505** flags for a ≥10-point drop
  since 2025; **78** school-subject flags meeting both criteria (69 distinct schools). Flags are counted
  per school × subject, so a school can contribute up to three.
* **Flags by borough and subject (stacked bars)** — number of school-subject flags per borough, split by
  subject. Brooklyn (136 ELA) and Queens (107 ELA) have the most ELA flags, driven mostly by one-year ELA
  drops; the Bronx has the most Math flags (58).
* **Flagged schools (table)** — every flagged school-subject row, lowest 2026 % proficient first: DBN,
  school, subject, students tested, % proficient in 2025 and 2026, change (pp), and which criterion
  applies (Bottom 10%, 10+ pt drop). The PDF shows the first ~20 of 708 rows; the live report scrolls.

### Page 5 — School Explorer

* **Slicers: School, District, Borough** — pick one school (or a district/borough) to profile it. In
  the PDF nothing is selected, so the charts show all schools combined (which differs slightly from
  citywide because District 75 and some programs are reported only citywide).
* **% proficient by year (line chart)** — the selection's trend by subject over comparable years.
* **2026 % proficient by grade (clustered columns)** — the selection by grade and subject.
* **2026 % proficient by student group (heat table)** — the selection by economic, disability and ELL
  group.

### Page 6 — Key Findings, Data Notes & Next Steps

* **Key findings** — (1) ELA reversed in 2026 while Math and Science kept climbing; (2) student-group
  gaps (25–51 pp) dwarf year-to-year movement, and much of the economic gap reflects which school a
  student attends; (3) struggling schools concentrate by place and subject (525 flagged; 69 on both
  criteria; Brooklyn and the Bronx hold nearly two-thirds of ELA flags; Queens is over-represented in
  Science flags).
* **Data quality, assumptions & limitations** — non-comparable years before 2023/2024; computer-based
  testing phase-in overlapping the 2026 ELA swing; suppression of groups ≤ 5 students (13–32% of rows);
  District 75 and charter exclusions; 2025 attribution change for out-of-district placements; 50+ tested
  threshold for the attention list.
* **Recommended next steps** — verify the 2026 ELA decline against NYSED notes; start outreach with the
  69 schools on both criteria; add growth data; track flagged schools over more years; add charter
  results; study schools that beat their demographic odds.

---

## 8. Operations and performance notes

* First SQL Server load: 1,112,629 rows inserted (index build + MERGE ≈ 12.7 min on this laptop while
  heavily loaded). The first attempt used row-parameter inserts (`pyodbc` `fast_executemany`), which ran
  at ~1,200 rows/s; the pipeline now uses `bcp`.
* Re-run with unchanged data (`python extract.py --mssql-only`): `bcp` staged 1,112,629 rows in ~6 min
  and the MERGE compared them in ~10 min — 0 inserted, 0 updated, 969 s end to end. Both steps were
  CPU-bound on a laptop running at 100% CPU (Power BI, browser and desktop apps open); on an idle
  machine or a server they should take a small fraction of that.
* Power BI refresh from SQL Server: ~2 minutes for all 1,112,629 rows (vs. ~15 minutes from the CSV and
  ~25 minutes from the Excel files), with identical results (screenshot `08_powerbi_refreshed_from_sqlserver.png`).
* Power BI connects with Windows authentication ("use my current credentials"). The local instance has no
  TLS certificate, so the connection was accepted as unencrypted (local-only traffic); this is stored in
  Power BI ▸ File ▸ Options and settings ▸ Data source settings and can be changed there.
