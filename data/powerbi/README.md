# Power BI Dashboard — Page-by-Page Guide

The dashboard has 6 pages, exported to [`dashboard_powerbi.pdf`](dashboard_powerbi.pdf). This guide
describes every box on every page. Boxes are numbered left to right, then top to bottom; the page title
at the top of each page is not counted.

**Terms used throughout**

* **% proficient** — share of tested students scoring Level 3 or 4 (meeting or exceeding the state
  standard).
* **pp (percentage points)** — the difference between two percentages (e.g. 50% → 53% = +3 pp).
* **First comparable year** — 2023 for ELA and Math (new standards), 2024 for Science (new exam).
  Earlier years aren't comparable.

**How it was built:** `build_pbip.py` generates the Power BI model (data source, DAX measures, the
`School Attention` table) and all six report pages; `results.pq` is an alternative Power Query that reads
the Excel files directly. See the [main README](../../README.md) for the pipeline and methods.

**Contents:** [Page 1 — Overview](#page-1--overview-6-boxes) ·
[Page 2 — Boroughs & Districts](#page-2--boroughs--districts-3-boxes) ·
[Page 3 — Student Groups](#page-3--student-groups-3-boxes) ·
[Page 4 — Schools Needing Attention](#page-4--schools-needing-attention-9-boxes) ·
[Page 5 — School Explorer](#page-5--school-explorer-6-boxes) ·
[Page 6 — Findings & Notes](#page-6--findings--notes-3-boxes)

---

## Page 1 — Overview (6 boxes)

**1. ELA % proficient, 2026: 50.3%, ▼1.4 pp vs 2023**
* Half of NYC students in grades 3–8 met the ELA standard in 2026.
* The strip underneath shows ELA is 1.4 points *lower* than in 2023 — the only subject that went down.

**2. Math % proficient, 2026: 57.0%, ▲7.1 pp vs 2023**
* 57% of students were proficient in Math.
* Up 7.1 points since 2023 — Math is the strongest subject.

**3. Science % proficient, 2026: 44.8%, ▲11.7 pp vs 2024**
* Science is the lowest of the three at 44.8%, but it grew the most: +11.7 points since the exam started
  in 2024.
* Only tested in grades 5 and 8.

**4. Schools flagged for attention: 525 of 1,091 schools (50+ tested)**
* Only schools with 50+ students tested are evaluated — 1,091 of them.
* A school is flagged if, in at least one subject, it's in the bottom 10% citywide or its % proficient
  dropped 10+ points since 2025. Page 4 has the details.

**5. Citywide % proficient by year (line chart)**
* One line per subject: light blue = ELA, dark blue = Math, orange = Science.
* **ELA:** 51.7% → 49.1% → 56.3% → 50.3%. It jumped in 2025, then fell back below where it started.
* **Math:** 49.9% → 53.4% → 56.9% → 57.0%. It rose steadily, then flattened in 2026.
* **Science:** 33.0% → 42.8% → 44.8%. It grew fast, with the growth slowing.
* The vertical axis starts at 30%, not 0, so the slopes look steeper than they are.

**6. 2026 % proficient by grade (clustered columns)**
* For each grade 3–8, one bar per subject.

| Grade | ELA | Math | Science |
| --- | --- | --- | --- |
| 3 | 44.2% | 61.2% | — |
| 4 | 51.1% | 61.9% | — |
| 5 | 46.6% | 57.0% | 43.3% |
| 6 | 50.7% | 51.2% | — |
| 7 | 53.3% | 60.2% | — |
| 8 | 55.2% | 47.6% | 47.2% |

* The grade 8 labels overlap in the PDF; they read ELA **55.2%**, Math **47.6%**, Science **47.2%**.
* **How to read it:** ELA generally rises with grade. Math is strong in the early grades and weakest in
  grade 8. Grade 8 is the only grade where ELA beats Math.

---

## Page 2 — Boroughs & Districts (3 boxes)

**1. Borough % proficient, 2026 and change (table, top-left)**
* One row per borough. Under each subject, "% prof." is the 2026 result and "Change (pp)" is the change
  since the first comparable year.

| Borough | ELA | Math | Science |
| --- | --- | --- | --- |
| Bronx | 39.2% (+2.2) | 43.9% (+10.0) | 35.2% (+13.4) |
| Brooklyn | 53.4% (−1.1) | 61.8% (+7.8) | 49.4% (+12.6) |
| Manhattan | 57.0% (−3.8) | 61.5% (+4.7) | 49.1% (+8.6) |
| Queens | 51.6% (−3.6) | 59.2% (+5.6) | 45.3% (+10.7) |
| Staten Island | 56.2% (−2.0) | 63.2% (+5.2) | 50.5% (+11.7) |

* The Bronx is lowest in every subject, but it improved the most and is the only borough where ELA went
  *up*.

**2. Change since first comparable year (bar chart, bottom-left)**
* The "Change" numbers from box 1 drawn as bars: above zero = gain, below zero = decline.
* Math and Science rose in every borough; ELA fell everywhere except the Bronx.

**3. District % proficient, 2026 (heatmap, right)**
* All 32 community school districts (rows) by subject (columns).
* Colors run red (lowest) → yellow → green (highest) on one scale for the whole table; Science is lower
  overall, so its column looks redder.
* **Strongest:** District 2 (ELA 71.2%, Math 75.2%, Science 63.7%) and District 26 (69.9%, 78.9%, 66.0%),
  then Districts 3, 20 and 25.
* **Weakest:** District 9 (33.5%, 40.7%, 33.3%), District 12 (35.1%, 39.8%, 29.5%) and District 32 (34.6%,
  42.7%, 28.4%), then Districts 5 and 7. The single lowest cell is District 23 Science at 26.1%.
* District 75 (special education) and charter schools don't appear here.

---

## Page 3 — Student Groups (3 boxes)

**1. % proficient by economic status, disability and ELL status (colored table, top-left)**
* Citywide 2026 results for each group, colored red (low) to green (high).

| Group | ELA | Math | Science |
| --- | --- | --- | --- |
| Current ELL (learning English now) | **6.3%** | 28.2% | 18.4% |
| Econ Disadv (low-income) | 43.1% | 50.6% | 39.2% |
| Ever ELL (former English learners) | 62.1% | 73.1% | 57.5% |
| Never ELL | 57.1% | 60.6% | 48.5% |
| Not Econ Disadv | 72.3% | 77.3% | 63.9% |
| Not SWD (no disability) | 58.5% | 65.4% | 51.5% |
| SWD (students with disabilities) | 21.7% | 28.3% | 22.1% |

* **How to read it:** compare each group with its partner row, e.g. SWD with Not SWD.
* Former ELLs outperform students who were never ELLs — a common pattern once students finish learning
  English.

**2. % proficient by ethnicity (colored table, top-right)**

| Group | ELA | Math | Science |
| --- | --- | --- | --- |
| Asian | 67.3% | 79.6% | 65.7% |
| Black | 41.9% | 43.6% | 33.2% |
| Hispanic | 37.4% | 43.7% | 33.9% |
| Multi-Racial | 71.6% | 74.1% | 62.2% |
| Native American | 49.0% | 54.6% | 41.0% |
| White | 66.6% | 74.1% | 59.6% |

* A gap of about 25–35 points separates Asian, Multi-Racial and White students from Black and Hispanic
  students.

**3. Gap vs. peers (bar chart, bottom)**
* For each subject, how many points each group trails its comparison group: low-income vs. not
  low-income, SWD vs. not SWD, current ELL vs. never ELL.

| Gap (points behind peers) | ELA | Math | Science |
| --- | --- | --- | --- |
| Economically disadvantaged | 29.2 | 26.7 | 24.7 |
| Students with disabilities | 36.8 | 37.0 | 29.4 |
| Current ELLs | **50.8** | 32.4 | 30.1 |

* **Takeaway:** these gaps (25–51 points) are far bigger than any year-to-year change on page 1 (a few
  points).

---

## Page 4 — Schools Needing Attention (9 boxes)

**1–3. Subject, Borough and District filters (dropdowns, top-left)**
* They filter everything else on the page; all show "All" in the PDF.
* In Power BI you can pick, for example, "Math" + "Bronx" to see only those flags.

**4. Schools flagged: 525**
* Number of different schools flagged in at least one subject.

**5. Bottom 10% flags: 281**
* School-and-subject combinations where the school ranks in the lowest 10% of schools citywide for that
  subject (ELA 109, Math 108, Science 64).

**6. 10+ pt drop flags: 505**
* School-and-subject combinations where % proficient fell 10+ points from 2025. Most are ELA (366),
  matching the citywide ELA drop.

**7. Both criteria: 78**
* School-and-subject combinations that are *both* in the bottom 10% *and* dropped 10+ points — the most
  urgent cases. They cover 69 different schools.

*Boxes 5–7 count per school and subject, so one school can be flagged up to three times; that's why
281 + 505 is more than 525.*

**8. Flags by borough and subject (stacked bars, left)**
* Each bar is a borough, split by subject (light blue = ELA, dark blue = Math, orange = Science).

| Borough | ELA | Math | Science |
| --- | --- | --- | --- |
| Brooklyn | 136 | 43 | 24 |
| Queens | 107 | 29 | 37 |
| Bronx | 86 | 58 | 34 |
| Manhattan | 60 | 26 | 13 |
| Staten Island | 38 | 8 | 9 |

* Brooklyn and Queens lead in ELA flags, mostly one-year drops; the Bronx has the most Math flags.

**9. Flagged schools (table, right)**
* All 708 flagged school-and-subject rows, lowest 2026 % proficient first (the PDF shows the first ~20;
  in Power BI you can scroll). Columns:
  * **DBN** — school ID: first 2 digits = district, letter = borough (e.g. 31R078 = District 31,
    Staten Island).
  * **School** and **Subject.**
  * **Tested** — students tested in 2026.
  * **% prof. 2025** and **% prof. 2026.**
  * **Change (pp)** — 2026 minus 2025.
  * **Bottom 10%** and **10+ pt drop** — which rule flagged it (True/False).
* The first row, P.S. 78 Science, fell from 14.5% to 4.0% (−10.5) and meets both rules.

---

## Page 5 — School Explorer (6 boxes)

This page is for looking up one school. In the PDF nothing is selected, so it shows all schools
combined. Those numbers differ slightly from page 1's citywide figures because District 75 and charter
schools aren't in the school files.

**1. School filter** — pick one school by name.
**2. District filter** — pick a district (1–32).
**3. Borough filter** — pick a borough.

**4. % proficient by year (line chart, left)**
* The selection's trend since the first comparable year. For all schools combined:
  * ELA: 53.3% → 50.6% → 57.7% → 50.9%.
  * Math: 51.4% → 54.9% → 56.9% → 57.7%.
  * Science: 33.3% → 43.3% → 45.3%.
* With one school selected, it shows whether that school is improving or declining.

**5. 2026 % proficient by grade (bar chart, top-right)**
* The selection's results for each grade and subject, like page 1 box 6. For one school, it shows which
  grades are pulling results down.

**6. 2026 % proficient by student group (colored table, bottom-right)**
* The selection's results for low-income, disability and ELL groups, like page 3 box 1. For one school,
  it shows which groups need the most support.

---

## Page 6 — Findings & Notes (3 boxes)

**1. Key findings (left column)** — the three main conclusions:
1. ELA fell in 2026 while Math and Science kept rising.
2. Gaps between student groups (25–51 points) are much larger than year-to-year changes, and much of the
   income gap reflects which school a student attends.
3. Struggling schools are concentrated in certain places and subjects: 525 flagged, 69 meeting both
   criteria, most ELA flags in Brooklyn and the Bronx, and a disproportionate share of Science flags in
   Queens.

**2. Data quality, assumptions & limitations (middle column)** — why the numbers should be read
carefully:
* Only 2023+ (Science 2024+) is comparable.
* The switch to computer-based testing overlaps the ELA drop.
* Small groups (5 or fewer students) are hidden for privacy, affecting 13–32% of rows.
* District 75 and charter schools are missing from school and district totals.
* A 2025 change in how some students are assigned to schools can shift a school's numbers.
* Schools with under 50 students tested aren't evaluated for flags.

**3. Recommended next steps (right column)** — what to do next:
* Verify the ELA drop with the state before reporting it.
* Start outreach with the 69 schools meeting both flags.
* Add student-growth data.
* Track flagged schools over more years.
* Add charter-school results.
* Study schools that do far better than their student population predicts, e.g. P.S./M.S. 004 Crotona
  Park West.
