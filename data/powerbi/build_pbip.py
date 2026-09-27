"""Generate the semantic model (TMDL) and report pages (PBIR) of analysis.pbip.

Power BI Project files are plain text, so the dashboard is defined here instead of being
clicked together by hand. Run with the project closed in Power BI Desktop, then open
analysis.pbip (and Refresh after --model; the model reads NYCPS.dbo.v_results_powerbi in SQL Server).
"""
import json
import shutil
from pathlib import Path

HERE = Path(__file__).parent
MODEL = HERE / "analysis.SemanticModel" / "definition"
REPORT = HERE / "analysis.Report" / "definition"

# ---------------------------------------------------------------- semantic model

TEXT_COLUMNS = ["level", "location", "school_name", "subject", "breakdown", "student_group", "grade"]
INT_COLUMNS = ["year", "number_tested", "num_level_1", "num_level_2", "num_level_3", "num_level_4", "num_level_3_4"]
DECIMAL_COLUMNS = ["mean_scale_score", "pct_level_1", "pct_level_2", "pct_level_3", "pct_level_4", "pct_level_3_4"]

# Power Query: the SQL Server view that extract.py keeps up to date (sql/04_powerbi_view.sql).
# The view already adds display subject names, district and borough, and the source folds to SQL.
MSSQL_SERVER, MSSQL_DATABASE = r"localhost\ANKUR715", "NYCPS"
RESULTS_M = f'''let
    Source = Sql.Database("{MSSQL_SERVER}", "{MSSQL_DATABASE}"),
    Results = Source{{[Schema = "dbo", Item = "v_results_powerbi"]}}[Data]
in
    Results'''

# name -> (DAX, format string, display folder)
RESULTS_MEASURES = {
    "% Proficient": (
        "DIVIDE(SUM(results[num_level_3_4]), CALCULATE(SUM(results[number_tested]), NOT ISBLANK(results[num_level_3_4])))",
        "0.0%", "Core"),
    "Latest Year": ("CALCULATE(MAX(results[year]), REMOVEFILTERS())", "0", "Core"),
    "% Proficient (Latest)": (
        """VAR y = [Latest Year]
RETURN CALCULATE([% Proficient], results[breakdown] = "All", results[grade] = "All Grades", results[year] = y)""",
        "0.0%", "Core"),
    "% Proficient (Baseline)": (
        """-- First comparable year: 2023 for ELA/Math (new standards), 2024 for Science (new exam)
VAR s = SELECTEDVALUE(results[subject])
VAR b = IF(s = "Science", 2024, 2023)
RETURN IF(NOT ISBLANK(s), CALCULATE([% Proficient], results[breakdown] = "All", results[grade] = "All Grades", results[year] = b))""",
        "0.0%", "Core"),
    "Change vs Baseline (pp)": (
        "IF(NOT ISBLANK([% Proficient (Baseline)]), ([% Proficient (Latest)] - [% Proficient (Baseline)]) * 100)",
        "+0.0;-0.0;0.0", "Core"),
    "% Proficient (Comparable Years)": (
        """-- Hides years before each subject's first comparable year
VAR s = SELECTEDVALUE(results[subject])
VAR y = SELECTEDVALUE(results[year])
VAR b = IF(s = "Science", 2024, 2023)
RETURN IF(y >= b, CALCULATE([% Proficient], results[breakdown] = "All", results[grade] = "All Grades"))""",
        "0.0%", "Trend"),
    "% Proficient by Grade (Latest)": (
        """VAR y = [Latest Year]
RETURN IF(SELECTEDVALUE(results[grade]) <> "All Grades",
    CALCULATE([% Proficient], results[breakdown] = "All", results[year] = y))""",
        "0.0%", "Trend"),
    "% Proficient by Group (Latest)": (
        """VAR y = [Latest Year]
RETURN CALCULATE([% Proficient], results[grade] = "All Grades", results[year] = y)""",
        "0.0%", "Groups"),
}
for subject, base in [("ELA", 2023), ("Math", 2023), ("Science", 2024)]:
    RESULTS_MEASURES[f"{subject} % Proficient"] = (
        f'CALCULATE([% Proficient (Latest)], results[level] = "citywide", results[subject] = "{subject}")',
        "0.0%", "KPI")
    RESULTS_MEASURES[f"{subject} Change Label"] = (
        f'''VAR c = CALCULATE([Change vs Baseline (pp)], results[level] = "citywide", results[subject] = "{subject}")
RETURN IF(c >= 0, "▲ ", "▼ ") & FORMAT(ABS(c), "0.0") & " pp vs {base}"''',
        None, "KPI")
# Gap between a group and its peers, citywide, latest year (percentage points; positive = group behind)
for name, group, peers in [("Econ Disadv Gap (pp)", "Econ Disadv", "Not Econ Disadv"),
                           ("SWD Gap (pp)", "SWD", "Not SWD"),
                           ("Current ELL Gap (pp)", "Current ELL", "Never ELL")]:
    RESULTS_MEASURES[name] = (
        f'''VAR y = [Latest Year]
VAR peers = CALCULATE([% Proficient], results[level] = "citywide", results[student_group] = "{peers}", results[grade] = "All Grades", results[year] = y)
VAR grp = CALCULATE([% Proficient], results[level] = "citywide", results[student_group] = "{group}", results[grade] = "All Grades", results[year] = y)
RETURN (peers - grp) * 100''',
        "0.0", "Groups")

# Schools needing attention - same rules as section 7 of analysis.py:
# school-level overall result, latest year, 50+ tested, not suppressed; flagged when in the bottom 10%
# of schools for that subject (NTILE(10) = 1) or down 10+ points from the prior year.
ATTENTION_DAX = '''VAR latest = MAX(results[year])
VAR cur =
    SELECTCOLUMNS(
        FILTER(results,
            results[level] = "school" && results[breakdown] = "All" && results[grade] = "All Grades"
                && results[year] = latest && results[number_tested] >= 50 && NOT ISBLANK(results[pct_level_3_4])),
        "subject", results[subject], "dbn", results[location], "school_name", results[school_name],
        "borough", results[borough], "district", results[district], "number_tested", results[number_tested],
        "pct_proficient", results[pct_level_3_4], "pct_level_1", results[pct_level_1])
VAR prev =
    SELECTCOLUMNS(
        FILTER(results,
            results[level] = "school" && results[breakdown] = "All" && results[grade] = "All Grades"
                && results[year] = latest - 1),
        "p_subject", results[subject], "p_dbn", results[location], "p_pct", results[pct_level_3_4])
VAR ranked =
    ADDCOLUMNS(cur,
        // position within the subject, lowest % proficient first (ties broken by DBN)
        "rank", VAR s = [subject] VAR p = [pct_proficient] VAR d = [dbn]
            RETURN COUNTROWS(FILTER(cur, [subject] = s && ([pct_proficient] < p || ([pct_proficient] = p && [dbn] < d)))) + 1,
        "schools_in_subject", VAR s = [subject] RETURN COUNTROWS(FILTER(cur, [subject] = s)),
        "pct_prev", VAR s = [subject] VAR d = [dbn] RETURN MAXX(FILTER(prev, [p_subject] = s && [p_dbn] = d), [p_pct]))
VAR changed =
    ADDCOLUMNS(ranked,
        "change", IF(NOT ISBLANK([pct_prev]), [pct_proficient] - [pct_prev]),
        // NTILE(10): the first group holds CEILING(n / 10) schools
        "bottom_decile", [rank] <= CEILING([schools_in_subject] / 10, 1))
VAR flagged =
    ADDCOLUMNS(changed, "dropped_10", NOT ISBLANK([change]) && [change] <= -10)
RETURN
    ADDCOLUMNS(flagged,
        "both", [bottom_decile] && [dropped_10],
        "flagged", [bottom_decile] || [dropped_10])'''

ATTENTION_COLUMNS = [  # name, dataType, formatString
    ("subject", "string", None), ("dbn", "string", None), ("school_name", "string", None),
    ("borough", "string", None), ("district", "int64", "0"), ("number_tested", "int64", "#,0"),
    ("pct_proficient", "double", "0.0"), ("pct_level_1", "double", "0.0"), ("rank", "int64", "0"),
    ("schools_in_subject", "int64", "0"), ("pct_prev", "double", "0.0"), ("change", "double", "+0.0;-0.0;0.0"),
    ("bottom_decile", "boolean", None), ("dropped_10", "boolean", None), ("both", "boolean", None),
    ("flagged", "boolean", None),
]
ATTENTION_MEASURES = {
    "Flagged Schools": ("CALCULATE(DISTINCTCOUNT('School Attention'[dbn]), 'School Attention'[flagged] = TRUE())", "#,0"),
    "Schools Evaluated": ("DISTINCTCOUNT('School Attention'[dbn])", "#,0"),
    "Flagged Label": ('"of " & FORMAT([Schools Evaluated], "#,0") & " schools (50+ tested)"', None),
    "Flags": ("CALCULATE(COUNTROWS('School Attention'), 'School Attention'[flagged] = TRUE())", "#,0"),
    "Bottom 10% Flags": ("CALCULATE(COUNTROWS('School Attention'), 'School Attention'[bottom_decile] = TRUE())", "#,0"),
    "10pt Drop Flags": ("CALCULATE(COUNTROWS('School Attention'), 'School Attention'[dropped_10] = TRUE())", "#,0"),
    "Both Flags": ("CALCULATE(COUNTROWS('School Attention'), 'School Attention'[both] = TRUE())", "#,0"),
}


def indent(text, tabs):
    return "\n".join(("\t" * tabs + line) if line.strip() else "" for line in text.splitlines())


def tmdl_measure(name, dax, fmt, folder=None):
    out = f"\tmeasure '{name}' =\n{indent(dax, 3)}\n"
    if fmt:
        out += f"\t\tformatString: {fmt}\n"
    if folder:
        out += f"\t\tdisplayFolder: {folder}\n"
    return out + "\n"


def results_tmdl():
    out = "table results\n\n"
    for name, (dax, fmt, folder) in RESULTS_MEASURES.items():
        out += tmdl_measure(name, dax, fmt, folder)
    columns = [(c, "string") for c in TEXT_COLUMNS] + [(c, "int64") for c in INT_COLUMNS] \
        + [(c, "double") for c in DECIMAL_COLUMNS] + [("district", "int64"), ("borough", "string")]
    for name, dtype in columns:
        out += f"\tcolumn {name}\n\t\tdataType: {dtype}\n"
        if dtype == "int64":
            out += "\t\tformatString: 0\n"
        # counts sum by default; everything else (ids, years, percents, scores) doesn't
        out += f"\t\tsummarizeBy: {'sum' if name.startswith('num') or name == 'number_tested' else 'none'}\n"
        out += f"\t\tsourceColumn: {name}\n\n"
    out += "\tpartition results = m\n\t\tmode: import\n\t\tsource =\n" + indent(RESULTS_M, 4) + "\n\n"
    out += "\tannotation PBI_ResultType = Table\n"
    return out


def attention_tmdl():
    out = "table 'School Attention'\n\n"
    for name, (dax, fmt) in ATTENTION_MEASURES.items():
        out += tmdl_measure(name, dax, fmt)
    for name, dtype, fmt in ATTENTION_COLUMNS:
        out += f"\tcolumn {name}\n\t\tdataType: {dtype}\n"
        if fmt:
            out += f"\t\tformatString: {fmt}\n"
        out += f"\t\tsummarizeBy: none\n\t\tisNameInferred\n\t\tsourceColumn: [{name}]\n\n"
    out += "\tpartition 'School Attention' = calculated\n\t\tmode: import\n\t\tsource =\n" + indent(ATTENTION_DAX, 4) + "\n\n"
    return out


def write_model():
    tables = MODEL / "tables"
    for old in tables.glob("ELA - *.tmdl"):  # sheet-by-sheet imports, replaced by `results`
        old.unlink()
    (tables / "results.tmdl").write_text(results_tmdl(), encoding="utf-8")
    (tables / "School Attention.tmdl").write_text(attention_tmdl(), encoding="utf-8")

    model = (MODEL / "model.tmdl").read_text(encoding="utf-8")
    kept = [line for line in model.splitlines()
            if not line.startswith("ref table") and not line.startswith("annotation PBI_QueryOrder")]
    model = "\n".join(kept).rstrip() + '\n\nannotation PBI_QueryOrder = ["results"]\n\nref table results\nref table \'School Attention\'\n'
    model = model.replace("ref cultureInfo en-US\n", "") + "\nref cultureInfo en-US\n"
    (MODEL / "model.tmdl").write_text(model, encoding="utf-8")

    layout_path = MODEL.parent / "diagramLayout.json"
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    for diagram in layout["diagrams"]:
        diagram["nodes"] = [n for n in diagram["nodes"] if not n["nodeIndex"].startswith("ELA - ")]
    layout_path.write_text(json.dumps(layout, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- report

VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"
PAGE_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
PAGES_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json"
PAGE_W, PAGE_H = 1280, 720
ACCENT = "#1F4E79"


def lit(value):
    """Power BI literal: strings quoted, numbers as doubles, booleans lowercase."""
    if isinstance(value, bool):
        return {"expr": {"Literal": {"Value": "true" if value else "false"}}}
    if isinstance(value, (int, float)):
        return {"expr": {"Literal": {"Value": f"{value}D"}}}
    return {"expr": {"Literal": {"Value": "'" + value.replace("'", "''") + "'"}}}


def col(table, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def meas(table, name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def proj(field, display=None):
    kind = "Column" if "Column" in field else "Measure"
    table, name = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    p = {"field": field, "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if display:
        p["displayName"] = display
    return p


def in_filter(field, values, name):
    """Categorical visual filter: field IN (values)."""
    table, prop = field["Column"]["Expression"]["SourceRef"]["Entity"], field["Column"]["Property"]
    alias = "t"
    literal = lambda v: {"Literal": {"Value": ("true" if v else "false") if isinstance(v, bool) else f"'{v}'"}}
    return {
        "name": name,
        "field": field,
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": alias, "Entity": table, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": alias}}, "Property": prop}}],
                "Values": [[literal(v)] for v in values]}}}],
        },
    }


def title_objects(text, size=12):
    return {
        "title": [{"properties": {"show": lit(bool(text)), "text": lit(text), "fontSize": lit(size),
                                  "fontColor": {"solid": {"color": lit(ACCENT)}}}}],
        "subTitle": [{"properties": {"show": lit(False)}}],
    }


class Page:
    def __init__(self, key, display):
        self.key, self.display, self.visuals = key, display, []

    def add(self, name, x, y, w, h, visual, filters=None):
        container = {"$schema": VC_SCHEMA, "name": name,
                     "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "width": w, "height": h,
                                  "tabOrder": len(self.visuals) * 1000},
                     "visual": visual}
        if filters:
            container["filterConfig"] = {"filters": filters}
        self.visuals.append(container)

    def textbox(self, name, x, y, w, h, paragraphs):
        """paragraphs: list of paragraphs, each a list of (text, style dict) runs."""
        self.add(name, x, y, w, h, {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [
                {"textRuns": [{"value": t, "textStyle": s} for t, s in runs]} for runs in paragraphs]}}]},
            "drillFilterOtherVisuals": True,
        })

    def header(self, title, subtitle):
        self.textbox("header", 20, 8, PAGE_W - 40, 64, [
            [(title, {"fontWeight": "bold", "fontSize": "20pt", "color": ACCENT})],
            [(subtitle, {"fontSize": "10pt", "color": "#605E5C"})],
        ])

    def card(self, name, x, y, w, h, field, title, label_size=28):
        self.add(name, x, y, w, h, {
            "visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(field)]}}},
            "objects": {"labels": [{"properties": {"fontSize": lit(label_size), "color": {"solid": {"color": lit(ACCENT)}}}}],
                        "categoryLabels": [{"properties": {"show": lit(False)}}]},
            "visualContainerObjects": title_objects(title, 11),
            "drillFilterOtherVisuals": True,
        })

    def chart(self, name, x, y, w, h, vtype, title, category, values, series=None, filters=None,
              sort=None, labels=True, extra_objects=None):
        roles = {"Category": {"projections": [proj(category)]},
                 "Y": {"projections": [proj(v) for v in values]}}
        if series:
            roles["Series"] = {"projections": [proj(series)]}
        query = {"queryState": roles}
        if sort:
            query["sortDefinition"] = {"sort": [{"field": f, "direction": d} for f, d in sort], "isDefaultSort": False}
        objects = {"labels": [{"properties": {"show": lit(labels)}}]}
        objects.update(extra_objects or {})
        self.add(name, x, y, w, h, {"visualType": vtype, "query": query, "objects": objects,
                                     "visualContainerObjects": title_objects(title),
                                     "drillFilterOtherVisuals": True}, filters)

    def matrix(self, name, x, y, w, h, title, rows, columns, values, filters=None, gradient=None, font=10, padding=3):
        """values: fields, or (field, display name) pairs."""
        values = [v if isinstance(v, tuple) else (v, None) for v in values]
        roles = {"Rows": {"projections": [proj(r) for r in rows]},
                 "Values": {"projections": [proj(v, d) for v, d in values]}}
        if columns:
            roles["Columns"] = {"projections": [proj(c) for c in columns]}
        objects = {"subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}],
                   "grid": [{"properties": {"rowPadding": lit(padding)}}],
                   "columnHeaders": [{"properties": {"fontSize": lit(font)}}],
                   "rowHeaders": [{"properties": {"fontSize": lit(font)}}],
                   "values": [{"properties": {"fontSize": lit(font)}}]}
        if gradient:  # background colour scale (red -> yellow -> green) on one value
            objects["values"] += [{
                "properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
                    "Input": gradient,
                    "FillRule": {"linearGradient3": {
                        "min": {"color": {"Literal": {"Value": "'#F8696B'"}}},
                        "mid": {"color": {"Literal": {"Value": "'#FFEB84'"}}},
                        "max": {"color": {"Literal": {"Value": "'#63BE7B'"}}},
                        "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}}}}}}},
                "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                             "metadata": proj(gradient)["queryRef"]}}]
        self.add(name, x, y, w, h, {"visualType": "pivotTable", "query": {"queryState": roles}, "objects": objects,
                                     "visualContainerObjects": title_objects(title),
                                     "drillFilterOtherVisuals": True}, filters)

    def table(self, name, x, y, w, h, title, columns, filters=None, sort=None):
        query = {"queryState": {"Values": {"projections": [proj(c, d) for c, d in columns]}}}
        if sort:
            query["sortDefinition"] = {"sort": [{"field": f, "direction": d} for f, d in sort], "isDefaultSort": False}
        objects = {"columnHeaders": [{"properties": {"fontSize": lit(8)}}],
                   "values": [{"properties": {"fontSize": lit(8)}}]}
        self.add(name, x, y, w, h, {"visualType": "tableEx", "query": query, "objects": objects,
                                     "visualContainerObjects": title_objects(title),
                                     "drillFilterOtherVisuals": True}, filters)

    def slicer(self, name, x, y, w, h, field, title):
        self.add(name, x, y, w, h, {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj(field)]}}},
            "objects": {"data": [{"properties": {"mode": lit("Dropdown")}}],
                        "header": [{"properties": {"text": lit(title)}}]},
            "drillFilterOtherVisuals": True,
        })

    def write(self, root):
        folder = root / "pages" / self.key
        folder.mkdir(parents=True, exist_ok=True)
        page = {"$schema": PAGE_SCHEMA, "name": self.key, "displayName": self.display,
                "displayOption": "FitToPage", "height": PAGE_H, "width": PAGE_W}
        (folder / "page.json").write_text(json.dumps(page, indent=2), encoding="utf-8")
        for v in self.visuals:
            vf = folder / "visuals" / v["name"]
            vf.mkdir(parents=True, exist_ok=True)
            (vf / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")


R, A = "results", "School Attention"
SUBJECT, YEAR, GRADE, GROUP = col(R, "subject"), col(R, "year"), col(R, "grade"), col(R, "student_group")
LEVEL, BREAKDOWN = col(R, "level"), col(R, "breakdown")
BOLD = {"fontWeight": "bold", "fontSize": "12pt", "color": ACCENT}
BODY = {"fontSize": "11pt"}
LEAD = {"fontWeight": "bold", "fontSize": "11pt"}


def overview():
    p = Page("overview", "Overview")
    p.header("NYC Public Schools — 2026 State Test Results, Grades 3–8",
             "% proficient = Level 3+4 · ELA & Math comparable from 2023 (new standards), Science from 2024 (new exam) · "
             "Source: infohub.nyced.org/reports/academics/test-results")
    cards = [("ELA", "ELA % proficient, 2026"), ("Math", "Math % proficient, 2026"),
             ("Science", "Science % proficient, 2026")]
    for i, (subject, title) in enumerate(cards):
        x = 20 + i * 312
        p.card(f"kpi{subject}", x, 80, 296, 92, meas(R, f"{subject} % Proficient"), title)
        p.card(f"kpi{subject}Change", x, 170, 296, 56, meas(R, f"{subject} Change Label"), "", label_size=12)
    p.card("kpiFlagged", 956, 80, 304, 92, meas(A, "Flagged Schools"), "Schools flagged for attention, 2026")
    p.card("kpiFlaggedOf", 956, 170, 304, 56, meas(A, "Flagged Label"), "", label_size=12)
    citywide = [in_filter(LEVEL, ["citywide"], "levelCitywide")]
    p.chart("trend", 20, 236, 620, 464, "lineChart", "Citywide % proficient by year",
            YEAR, [meas(R, "% Proficient (Comparable Years)")], SUBJECT, citywide,
            sort=[(YEAR, "Ascending")])
    p.chart("byGrade", 660, 236, 600, 464, "clusteredColumnChart",
            "2026 % proficient by grade (Science is tested in grades 5 and 8 only)",
            GRADE, [meas(R, "% Proficient by Grade (Latest)")], SUBJECT, citywide,
            sort=[(GRADE, "Ascending")])
    return p


def geography():
    p = Page("geography", "Boroughs & Districts")
    p.header("Boroughs & Districts",
             "2026 % proficient and change since each subject's first comparable year (2023 ELA/Math, 2024 Science). "
             "District 75 and charter schools are not reported at district level.")
    borough = [in_filter(LEVEL, ["borough"], "levelBorough")]
    p.matrix("boroughMatrix", 20, 84, 620, 250, "Borough % proficient, 2026 and change (pp)",
             [col(R, "borough")], [SUBJECT],
             [(meas(R, "% Proficient (Latest)"), "% prof."), (meas(R, "Change vs Baseline (pp)"), "Change (pp)")],
             borough)
    p.chart("boroughChange", 20, 350, 620, 350, "clusteredColumnChart",
            "Change in % proficient since first comparable year (pp)",
            col(R, "borough"), [meas(R, "Change vs Baseline (pp)")], SUBJECT, borough)
    p.matrix("districtMatrix", 660, 84, 600, 616, "District % proficient, 2026 (red = lowest, green = highest)",
             [col(R, "district")], [SUBJECT], [meas(R, "% Proficient (Latest)")],
             [in_filter(LEVEL, ["district"], "levelDistrict")], gradient=meas(R, "% Proficient (Latest)"),
             font=9, padding=0)
    return p


def groups():
    p = Page("groups", "Student Groups")
    p.header("Student Groups — Achievement Gaps, 2026",
             "Citywide, all grades. Gap = peers' % proficient minus the group's (Econ Disadv vs. Not Econ Disadv, "
             "SWD vs. Not SWD, Current ELL vs. Never ELL).")
    base = [in_filter(LEVEL, ["citywide"], "levelCitywide")]
    group_pct = meas(R, "% Proficient by Group (Latest)")
    p.matrix("programGroups", 20, 84, 620, 330, "% proficient by economic status, disability and ELL status",
             [GROUP], [SUBJECT], [(group_pct, "% prof.")],
             base + [in_filter(BREAKDOWN, ["Econ Status", "SWD", "ELL"], "programBreakdowns")], gradient=group_pct,
             font=12, padding=5)
    p.matrix("ethnicity", 660, 84, 600, 330, "% proficient by ethnicity",
             [GROUP], [SUBJECT], [(group_pct, "% prof.")],
             base + [in_filter(BREAKDOWN, ["Ethnicity"], "ethnicityBreakdown")], gradient=group_pct,
             font=12, padding=5)
    p.chart("gaps", 20, 430, 1240, 270, "clusteredColumnChart", "Gap vs. peers (percentage points)",
            SUBJECT, [meas(R, "Econ Disadv Gap (pp)"), meas(R, "SWD Gap (pp)"), meas(R, "Current ELL Gap (pp)")],
            None, base)
    return p


def attention():
    p = Page("attention", "Schools Needing Attention")
    p.header("Schools Needing Attention, 2026",
             "Schools with 50+ students tested. Flagged = bottom 10% of schools citywide for the subject, "
             "or % proficient down 10+ points from 2025. One row per school and subject.")
    p.slicer("slicerSubject", 20, 80, 200, 56, col(A, "subject"), "Subject")
    p.slicer("slicerBorough", 230, 80, 200, 56, col(A, "borough"), "Borough")
    p.slicer("slicerDistrict", 440, 80, 200, 56, col(A, "district"), "District")
    for i, (m, t) in enumerate([("Flagged Schools", "Schools flagged"), ("Bottom 10% Flags", "Bottom 10% flags"),
                                ("10pt Drop Flags", "10+ pt drop flags"), ("Both Flags", "Both criteria")]):
        p.card(f"card{i}", 660 + i * 152, 72, 144, 88, meas(A, m), t, label_size=18)
    p.chart("byBorough", 20, 150, 360, 550, "barChart", "Flags by borough and subject",
            col(A, "borough"), [meas(A, "Flags")], col(A, "subject"),
            sort=[(meas(A, "Flags"), "Descending")])
    p.table("flaggedTable", 396, 170, 864, 530, "Flagged schools (lowest % proficient first)",
            [(col(A, "dbn"), "DBN"), (col(A, "school_name"), "School"), (col(A, "subject"), "Subject"),
             (col(A, "number_tested"), "Tested"), (col(A, "pct_prev"), "% prof. 2025"),
             (col(A, "pct_proficient"), "% prof. 2026"), (col(A, "change"), "Change (pp)"),
             (col(A, "bottom_decile"), "Bottom 10%"), (col(A, "dropped_10"), "10+ pt drop")],
            [in_filter(col(A, "flagged"), [True], "flaggedOnly")],
            sort=[(col(A, "pct_proficient"), "Ascending")])
    return p


def explorer():
    p = Page("explorer", "School Explorer")
    p.header("School Explorer",
             "Pick a school (or a district/borough) to see its trend, grades and student groups. "
             "With nothing selected, the charts show all schools combined.")
    p.slicer("slicerSchool", 20, 80, 420, 56, col(R, "school_name"), "School")
    p.slicer("slicerDistrictX", 450, 80, 200, 56, col(R, "district"), "District")
    p.slicer("slicerBoroughX", 660, 80, 200, 56, col(R, "borough"), "Borough")
    school = [in_filter(LEVEL, ["school"], "levelSchool")]
    p.chart("schoolTrend", 20, 150, 620, 550, "lineChart", "% proficient by year",
            YEAR, [meas(R, "% Proficient (Comparable Years)")], SUBJECT, school, sort=[(YEAR, "Ascending")])
    p.chart("schoolGrades", 660, 150, 600, 270, "clusteredColumnChart", "2026 % proficient by grade",
            GRADE, [meas(R, "% Proficient by Grade (Latest)")], SUBJECT, school, sort=[(GRADE, "Ascending")])
    group_pct = meas(R, "% Proficient by Group (Latest)")
    p.matrix("schoolGroups", 660, 430, 600, 270, "2026 % proficient by student group",
             [GROUP], [SUBJECT], [(group_pct, "% prof.")],
             school + [in_filter(BREAKDOWN, ["Econ Status", "SWD", "ELL"], "programBreakdowns")],
             gradient=group_pct, font=9, padding=1)
    return p


def notes():
    p = Page("notes", "Findings & Notes")
    p.header("Key Findings, Data Notes & Next Steps", "Figures are 2026 citywide unless stated; see analysis.py for the calculations.")
    findings = [
        [("Key findings", BOLD)],
        [("1. ELA reversed in 2026 while Math and Science kept climbing. ", LEAD),
         ("ELA went 51.7% (2023) → 49.1% → 56.3% → 50.3%, a 6-point one-year drop to below its 2023 baseline. "
          "Math rose 7.1 pp to 57.0% and Science 11.7 pp to 44.8% since 2024. The ELA swing is the largest in the "
          "comparable data and should be verified before it is read as a change in learning.", BODY)],
        [("2. Student-group gaps dwarf year-to-year movement. ", LEAD),
         ("Students with disabilities trail peers by 29–37 pp, economically disadvantaged students by 25–29 pp and "
          "current ELLs by 30–51 pp (widest in ELA). Within the same school the economic gap is narrower "
          "(median 18 pp in ELA vs. ~29 pp citywide), so which school a student attends explains much of it.", BODY)],
        [("3. Struggling schools concentrate by place and subject. ", LEAD),
         ("525 of ~1,090 schools (50+ tested) are flagged in at least one subject; 69 schools meet both criteria "
          "(78 school-subject flags). Brooklyn and the Bronx hold nearly two-thirds of flagged ELA schools; Queens "
          "carries a disproportionate share of Science flags (37 of 117).", BODY)],
    ]
    quality = [
        [("Data quality, assumptions & limitations", BOLD)],
        [("• ELA/Math cut scores changed in 2023 and Science launched in 2024 (grades 5 and 8 only); earlier years are "
          "not comparable and are excluded.", BODY)],
        [("• Computer-based testing was phased in during 2024–2025 and both modes are blended in the public files; "
          "this overlaps the 2026 ELA swing.", BODY)],
        [("• Results for 5 or fewer students are suppressed (\"s\"), affecting 13–32% of rows, mostly at school level; "
          "% proficient is weighted only over non-suppressed rows.", BODY)],
        [("• District 75 appears only in citywide/borough files and charter schools are excluded, so school and "
          "district totals do not sum to citywide.", BODY)],
        [("• From 2025, out-of-district placements count at the enrolled school, which can move a school's numbers "
          "without any instructional change.", BODY)],
        [("• The attention list only evaluates schools with 50+ tested; smaller schools may also need support.", BODY)],
    ]
    steps = [
        [("Recommended next steps", BOLD)],
        [("• Check the 2026 ELA decline against NYSED's scaling and testing-mode notes before reporting it externally.", BODY)],
        [("• Start outreach with the 69 schools meeting both flags, cross-checked against existing network support.", BODY)],
        [("• Add student-growth data to separate a school's own effect from the population it serves.", BODY)],
        [("• Track flagged schools over more years to separate chronic low performance from a one-year dip.", BODY)],
        [("• Add the separately published charter-school results for a complete citywide picture.", BODY)],
        [("• Study schools that beat their demographic odds (e.g. P.S./M.S. 004 Crotona Park West) as case studies.", BODY)],
    ]
    spaced = lambda paras: [q for para in paras for q in (para, [("", BODY)])][:-1]  # blank line between items
    findings, quality, steps = spaced(findings), spaced(quality), spaced(steps)
    p.textbox("findings", 20, 84, 400, 616, findings)
    p.textbox("quality", 440, 84, 400, 616, quality)
    p.textbox("steps", 860, 84, 400, 616, steps)
    return p


def write_report():
    pages_dir = REPORT / "pages"
    shutil.rmtree(pages_dir, ignore_errors=True)  # regenerate every page from scratch
    pages = [overview(), geography(), groups(), attention(), explorer(), notes()]
    for page in pages:
        page.write(REPORT)
    meta = {"$schema": PAGES_SCHEMA, "pageOrder": [p.key for p in pages], "activePageName": pages[0].key}
    (pages_dir / "pages.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import sys
    if "--model" in sys.argv:  # changes the model; Refresh in Power BI afterwards
        write_model()
    write_report()
    print("Written; open analysis.pbip in Power BI Desktop" + (" and Refresh." if "--model" in sys.argv else "."))
