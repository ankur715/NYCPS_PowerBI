"""Extract NYC Public Schools state test results (ELA, Math, Science; grades 3-8) from InfoHub.

Downloads one Excel file per reporting subject, stacks every sheet into one table
and saves it to a SQLite database (data/nycps_results.db, table `results`) for analysis.py.
It then upserts the same table into SQL Server (NYCPS.dbo.results) for the Power BI dashboard:
rows are bulk-loaded into dbo.results_stage with bcp and merged by dbo.usp_merge_results (see sql/).

Usage: python extract.py [--refresh] [--mssql-only]
  --refresh     re-download every Excel file
  --mssql-only  skip the Excel files and upsert the existing SQLite table into SQL Server

"""
import os  # reads the optional NYCPS_MSSQL_SERVER / NYCPS_MSSQL_DATABASE overrides
import sqlite3  # built-in SQLite database driver, used to save the combined table
import subprocess  # runs bcp, SQL Server's bulk-copy utility
import sys  # gives access to command-line arguments (sys.argv), used for --refresh
import time  # times the SQL Server load
import urllib.request  # built-in HTTP client, used to download the Excel files
from pathlib import Path  # object-oriented file paths (joining with /, .exists(), .mkdir())

import pandas as pd  # reads the Excel files and reshapes them into one table
import pyodbc  # SQL Server driver (ODBC Driver 17 for SQL Server)

# Folder on InfoHub that holds every results file; the file name is appended to this
BASE_URL = "https://infohub.nyced.org/docs/default-source/default-document-library/"
# Subjects tested; each one appears in the file names, e.g. school-math-results-public.xlsx
SUBJECTS = ["ela", "math", "science"]
LEVELS = ["citywide", "borough", "district", "school"]  # reporting level of each file

# script directory
DATA_DIR = Path(__file__).parent / "data"  # the data/ folder next to this script
DB_PATH = DATA_DIR / "nycps_results.db"  # SQLite database file written by main()
# SQL Server target (Windows authentication); set NYCPS_MSSQL_SERVER / NYCPS_MSSQL_DATABASE to point elsewhere
MSSQL_SERVER = os.environ.get("NYCPS_MSSQL_SERVER", r"localhost\ANKUR715")
MSSQL_DATABASE = os.environ.get("NYCPS_MSSQL_DATABASE", "NYCPS")
MSSQL_CONN = (f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={MSSQL_SERVER};"
              f"DATABASE={MSSQL_DATABASE};Trusted_Connection=yes;")
STAGE_FILE = DATA_DIR / "results_stage.tsv"  # temporary bcp input, deleted after each load

# Column that identifies the location in each level's file (citywide files have none)
LOCATION_COLUMN = {"citywide": None, "borough": "Borough", "district": "District", "school": "DBN"}

# Excel column -> database column
EXCEL_TO_DB_COLUMNS = {
    "School Name": "school_name",  # only present in the school-level files
    "Category": "student_group",  # group within the sheet's breakdown, e.g. "Female", "Econ Disadv"
    "Grade": "grade",  # 3-8, or "All Grades" for the total across grades
    "Year": "year",  # school year the test was taken (spring), e.g. 2026
    "Number Tested": "number_tested",  # students who took the test
    "Mean Scale Score": "mean_scale_score",  # average score on the state's scale
    "# Level 1": "num_level_1",  # students well below proficient
    "% Level 1": "pct_level_1",  # share of tested students at Level 1
    "# Level 2": "num_level_2",  # students partially proficient
    "% Level 2": "pct_level_2",  # share at Level 2
    "# Level 3": "num_level_3",  # students proficient
    "% Level 3": "pct_level_3",  # share at Level 3
    "# Level 4": "num_level_4",  # students excelling
    "% Level 4": "pct_level_4",  # share at Level 4
    "# Level 3+4": "num_level_3_4",  # students proficient or above
    "% Level 3+4": "pct_level_3_4",  # share proficient or above - the headline measure
}
# Columns that hold numbers (counts, percents, scores); these get converted from text to numeric
NUMERIC_COLUMNS = [
    c for c in EXCEL_TO_DB_COLUMNS.values()  # go through every database column name ...
    if c.startswith(("num_", "pct_")) or c in ("number_tested", "mean_scale_score")  # ... and keep the numeric ones
]
# Final column order of the database table: identifying columns first, then the numbers
DB_COLUMNS = ["level", "location", "school_name", "subject", "breakdown", "student_group", "grade", "year"] + NUMERIC_COLUMNS


def file_url(level, subject):
    # Build the download URL, e.g. .../school-math-results-public.xlsx
    return f"{BASE_URL}{level}-{subject}-results-public.xlsx"


def download(level, subject, refresh=False):
    """Download one results file into data/ unless it's already there."""
    xlsx_path = DATA_DIR / f"{level}-{subject}.xlsx"  # local file name, e.g. data/school-math.xlsx
    if refresh or not xlsx_path.exists():  # only download if asked to, or if the file isn't saved yet
        # InfoHub rejects requests without a browser-like User-Agent
        request = urllib.request.Request(file_url(level, subject), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request) as response:  # send the request; closes the connection when done
            xlsx_path.write_bytes(response.read())  # save the downloaded bytes to the local file
    return xlsx_path  # hand back the local path so the caller can read it


def load_results(xlsx_path, level, subject):
    """All sheets of one file stacked into a single tidy DataFrame."""
    sheets = pd.read_excel(xlsx_path, sheet_name=None)  # sheet_name=None reads every sheet: {name: DataFrame}
    sheet_frames = []  # collects one DataFrame per data sheet
    for sheet_name, sheet in sheets.items():  # loop over each sheet's name and its data
        if sheet_name == "NOTES":  # the NOTES sheet is text about the data, not results ...
            continue  # ... so skip it
        sheet["breakdown"] = sheet_name.split(" - ", 1)[1]  # "ELA - Econ Status" -> "Econ Status"
        sheet_frames.append(sheet)  # keep this sheet for stacking
    df = pd.concat(sheet_frames, ignore_index=True)  # stack all sheets into one DataFrame with a fresh 0..n index

    location_column = LOCATION_COLUMN[level]  # which column names the location for this level (None for citywide)
    # Put the location in one common "location" column (removing the original column), or "Citywide" for citywide files
    df["location"] = "Citywide" if location_column is None else df.pop(location_column).astype(str)
    df["level"] = level  # record which reporting level these rows came from
    df["subject"] = subject  # record which subject these rows came from
    df = df.rename(columns=EXCEL_TO_DB_COLUMNS).reindex(columns=DB_COLUMNS)  # rename to database names and set column order
    df["grade"] = df["grade"].astype(str)  # grades mix numbers and "All Grades", so store them all as text
    df[NUMERIC_COLUMNS] = df[NUMERIC_COLUMNS].apply(pd.to_numeric, errors="coerce")  # "s" (suppressed) -> NULL
    return df  # one tidy table for this file


def save_to_mssql(results):
    """Upsert the table into SQL Server: bcp bulk load into staging, then MERGE into dbo.results."""
    # Tab-separated file for bcp; counts as nullable ints so they're written as 12375, not 12375.0
    staged = results[DB_COLUMNS].copy()
    int_columns = [c for c in NUMERIC_COLUMNS if c.startswith("num_") or c == "number_tested"] + ["year"]
    staged[int_columns] = staged[int_columns].astype("Int64")
    staged.to_csv(STAGE_FILE, sep="\t", header=False, index=False, lineterminator="\n")  # missing -> empty field

    start = time.perf_counter()
    with pyodbc.connect(MSSQL_CONN, autocommit=True) as con:
        con.execute("TRUNCATE TABLE dbo.results_stage")  # clear anything left by a failed earlier run
        # bcp streams the file with the bulk-load API: -T Windows login, -c text, tab fields, LF rows,
        # -k keeps empty fields as NULL, -b commits every 100k rows, -C 65001 reads UTF-8
        subprocess.run(["bcp", "dbo.results_stage", "in", str(STAGE_FILE), "-S", MSSQL_SERVER, "-d", MSSQL_DATABASE,
                        "-T", "-c", "-t", r"\t", "-r", "0x0a", "-k", "-b", "100000", "-C", "65001"],
                       check=True, capture_output=True, text=True)
        inserted, updated, total = con.execute("EXEC dbo.usp_merge_results").fetchone()
    STAGE_FILE.unlink()  # the rows now live in SQL Server
    print(f"SQL Server: {inserted or 0:,} inserted, {updated or 0:,} updated, {total:,} rows in "
          f"{MSSQL_DATABASE}.dbo.results ({time.perf_counter() - start:.0f}s)")


def main(refresh=False):
    DATA_DIR.mkdir(exist_ok=True)  # create data/ if it doesn't exist yet

    file_frames = []  # collects one DataFrame per downloaded file
    for level in LEVELS:  # citywide, borough, district, school ...
        for subject in SUBJECTS:  # ... x ela, math, science = 12 files
            xlsx_path = download(level, subject, refresh)  # get the file (downloads only if needed)
            # Show progress: file name and its size in MB
            print(f"{xlsx_path.name:<22} {xlsx_path.stat().st_size / 1e6:6.1f} MB  loading ...")
            file_frames.append(load_results(xlsx_path, level, subject))  # read and tidy the file, then keep it
    results = pd.concat(file_frames, ignore_index=True)  # stack all 12 files into one table

    with sqlite3.connect(DB_PATH) as con:  # open (or create) the database file; commits when the block ends
        # Write the table in 50,000-row batches, replacing any previous version of it
        results.to_sql("results", con, if_exists="replace", index=False, chunksize=50_000)
        # Index the columns most queries filter on, so lookups don't scan all 1.1M rows
        con.execute("CREATE INDEX idx_results_lookup ON results (level, breakdown, grade, year, subject)")
        con.execute("CREATE INDEX idx_results_location ON results (location)")  # speeds up lookups by school/district

    print(f"\n{len(results):,} rows -> {DB_PATH} (table `results`)")  # confirm how many rows were saved and where
    print(results.groupby(["subject", "level"]).size().unstack().to_string())  # row counts per subject x level

    save_to_mssql(results)  # same table into SQL Server for Power BI


if __name__ == "__main__":  # only run when executed directly, not when imported (e.g. `import extract`)
    if "--mssql-only" in sys.argv:  # reuse the SQLite table instead of re-reading the Excel files
        with sqlite3.connect(DB_PATH) as con:
            save_to_mssql(pd.read_sql("SELECT * FROM results", con))
    else:
        main(refresh="--refresh" in sys.argv)  # pass --refresh on the command line to re-download every file
