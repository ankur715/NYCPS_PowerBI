// Power Query (M) for the `results` table: the Power BI equivalent of load_results() in extract.py.
// Reads the 12 InfoHub files in data/ (citywide|borough|district|school x ela|math|science),
// stacks every sheet and returns the same 20 columns as the SQLite `results` table.
// Use: Transform data > select `results` > Advanced Editor > replace everything with this script.
let
    // Folder holding the downloaded files, e.g. school-math.xlsx (keep the trailing backslash)
    DataFolder = "C:\Users\ankur\Documents\Data Science\Projects\ECS_2\data\",

    // Excel column -> model column (same names as the SQLite table)
    ColumnRenames = {
        {"School Name", "school_name"},        // only in the school-level files
        {"Category", "student_group"},         // group within the sheet's breakdown, e.g. "Female"
        {"Grade", "grade"},                    // 3-8, or "All Grades"
        {"Year", "year"},                      // spring of the school year tested
        {"Number Tested", "number_tested"},
        {"Mean Scale Score", "mean_scale_score"},
        {"# Level 1", "num_level_1"}, {"% Level 1", "pct_level_1"},
        {"# Level 2", "num_level_2"}, {"% Level 2", "pct_level_2"},
        {"# Level 3", "num_level_3"}, {"% Level 3", "pct_level_3"},
        {"# Level 4", "num_level_4"}, {"% Level 4", "pct_level_4"},
        {"# Level 3+4", "num_level_3_4"}, {"% Level 3+4", "pct_level_3_4"}  // headline: % proficient
    },
    WholeNumberColumns = {"year", "number_tested", "num_level_1", "num_level_2", "num_level_3", "num_level_4", "num_level_3_4"},
    DecimalColumns = {"mean_scale_score", "pct_level_1", "pct_level_2", "pct_level_3", "pct_level_4", "pct_level_3_4"},
    // Final column order: identifying columns first, then the numbers
    FinalColumns = {"level", "location", "school_name", "subject", "breakdown", "student_group", "grade", "year",
        "number_tested", "mean_scale_score", "num_level_1", "pct_level_1", "num_level_2", "pct_level_2",
        "num_level_3", "pct_level_3", "num_level_4", "pct_level_4", "num_level_3_4", "pct_level_3_4"},

    // Column that identifies the location in each level's file (citywide files have none)
    LocationColumn = [citywide = null, borough = "Borough", district = "District", school = "DBN"],

    // One sheet -> tidy table: label it with level/subject/breakdown, merge the location into one column, rename
    TidySheet = (sheet as table, level as text, subject as text, breakdown as text) as table =>
        let
            locationColumn = Record.Field(LocationColumn, level),
            withLocation =
                if locationColumn = null then
                    Table.AddColumn(sheet, "location", each "Citywide")
                else
                    // District numbers become text ("1".."32") so all levels share one text column
                    Table.RemoveColumns(
                        Table.AddColumn(sheet, "location", each Text.From(Record.Field(_, locationColumn))),
                        {locationColumn}),
            withLevel = Table.AddColumn(withLocation, "level", each level),
            withSubject = Table.AddColumn(withLevel, "subject", each subject),
            withBreakdown = Table.AddColumn(withSubject, "breakdown", each breakdown),
            renamed = Table.RenameColumns(withBreakdown, ColumnRenames, MissingField.Ignore),
            // school_name doesn't exist above school level; UseNull adds it as an empty column
            selected = Table.SelectColumns(renamed, FinalColumns, MissingField.UseNull)
        in
            selected,

    // Only the .xlsx files directly in DataFolder (Folder.Files also lists subfolders such as powerbi\)
    Files = Table.SelectRows(Folder.Files(DataFolder),
        each [Extension] = ".xlsx" and [Folder Path] = DataFolder),

    // Each file -> all of its data sheets stacked; level/subject come from the file name
    TidyFiles = Table.AddColumn(Files, "Tidy", each
        let
            level = Text.BeforeDelimiter([Name], "-"),                   // "school-math.xlsx" -> "school"
            subject = Text.BetweenDelimiters([Name], "-", "."),          // "school-math.xlsx" -> "math"
            // useHeaders = true promotes row 1; the NOTES sheet is text about the data, not results
            sheets = Table.SelectRows(Excel.Workbook([Content], true, true),
                each [Kind] = "Sheet" and [Name] <> "NOTES"),
            // "ELA - Econ Status" -> "Econ Status"
            tidied = Table.AddColumn(sheets, "T",
                (s) => TidySheet(s[Data], level, subject, Text.AfterDelimiter(s[Name], " - ")))
        in
            Table.Combine(tidied[T])),
    Combined = Table.Combine(TidyFiles[Tidy]),

    // Grades mix numbers and "All Grades", so store them all as text
    GradeAsText = Table.TransformColumns(Combined, {{"grade", Text.From, type text}}),
    // Suppressed values ("s") -> null, so the columns stay numeric
    Numeric = Table.TransformColumns(GradeAsText,
        List.Transform(WholeNumberColumns & DecimalColumns, (c) => {c, (v) => try Number.From(v) otherwise null})),
    Typed = Table.TransformColumnTypes(Numeric,
        {{"level", type text}, {"location", type text}, {"school_name", type text}, {"subject", type text},
         {"breakdown", type text}, {"student_group", type text}}
        & List.Transform(WholeNumberColumns, (c) => {c, Int64.Type})
        & List.Transform(DecimalColumns, (c) => {c, type number}))
in
    Typed
