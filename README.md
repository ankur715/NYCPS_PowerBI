# NYC Public Schools — Assessment Performance Dashboard

Data Analyst technical assessment: a dashboard of NYC Public Schools' 2026 ELA, Math and Science
state test results (grades 3–8) for school and network leadership.

Source: [NYC Public Schools — Test Results](https://infohub.nyced.org/reports/academics/test-results)

## Deliverables

| Item | File |
| --- | --- |
| Dashboard (Power BI) | `data/powerbi/analysis.pbip` — open in Power BI Desktop |
| Dashboard (PDF) | `dashboard_powerbi.pdf` |
| Dashboard (HTML version) | `dashboard.html` |
| Key findings, data-quality notes, next steps | Last page of the dashboard ("Findings & Notes") |
| Pipeline, schema and figure-by-figure guide | `docs/PROJECT_DOCUMENTATION.md` (screenshots in `docs/screenshots/`) |
| SQL Server objects | `sql/01`–`04` |

## Dashboard pages

1. **Overview** — citywide % proficient per subject with change since the first comparable year, trend 2023–2026, results by grade, and the number of schools flagged for attention.
2. **Boroughs & Districts** — borough results and change; district heatmap.
3. **Student Groups** — % proficient by economic status, disability, ELL status and ethnicity; gaps vs. peers.
4. **Schools Needing Attention** — schools (50+ tested) in the bottom 10% citywide or down 10+ points from 2025, filterable by subject, borough and district.
5. **School Explorer** — pick a school, district or borough to see its trend, grades and student groups.
6. **Findings & Notes** — three key findings, data-quality notes and limitations, recommended next steps.

## Pipeline

1. `sql/01`–`04` (run once on `localhost\ANKUR715`) create the `NYCPS` database, the `dbo.results` table (primary key = level, location, subject, breakdown, student group, grade, year), the `dbo.results_stage` landing table, the `dbo.usp_merge_results` upsert procedure and the `dbo.v_results_powerbi` view.
2. `extract.py` downloads the 12 InfoHub Excel files (citywide/borough/district/school × ELA/Math/Science) into `data/`, stacks every sheet into one table (1,112,629 rows) and saves it to `data/nycps_results.db` for `analysis.py`. It then bulk-inserts the same rows into `dbo.results_stage` and runs `dbo.usp_merge_results`, which inserts new rows and updates only rows whose values changed. `python extract.py --mssql-only` re-runs just the SQL Server upsert from the SQLite table. Set the `NYCPS_MSSQL` environment variable to use a different server.
3. `analysis.py` runs the analysis (trends, borough/district rankings, flagged schools, gaps, regression, t-tests) and produced `dashboard.html`.
4. The Power BI model reads `NYCPS.dbo.v_results_powerbi`. `data/powerbi/results.pq` is an alternative Power Query script that builds the same table straight from the Excel files (slow: ~25 min to refresh).
5. `data/powerbi/build_pbip.py` generates the Power BI report pages (and, with `--model`, the semantic model: the SQL Server source, measures and the `School Attention` table). Close Power BI Desktop before running it.

Key definitions: **% proficient** = students at Level 3 or 4 ÷ students tested, over non-suppressed results. ELA and Math are comparable from 2023 (new standards) and Science from 2024 (new exam), so earlier years are excluded from trends.
