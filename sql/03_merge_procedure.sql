-- Step 3: upsert staged rows into dbo.results
USE NYCPS;
GO

CREATE OR ALTER PROCEDURE dbo.usp_merge_results
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;  -- any error rolls back the whole merge

    DECLARE @actions TABLE (action nvarchar(10));

    BEGIN TRANSACTION;

    MERGE dbo.results WITH (HOLDLOCK) AS t
    USING dbo.results_stage AS s
       ON  t.level = s.level AND t.location = s.location AND t.subject = s.subject
       AND t.breakdown = s.breakdown AND t.student_group = s.student_group
       AND t.grade = s.grade AND t.year = s.year
    -- Only touch rows whose values changed (EXCEPT compares NULLs as equal)
    WHEN MATCHED AND EXISTS (
        SELECT s.school_name, s.number_tested, s.mean_scale_score, s.num_level_1, s.pct_level_1,
               s.num_level_2, s.pct_level_2, s.num_level_3, s.pct_level_3, s.num_level_4, s.pct_level_4,
               s.num_level_3_4, s.pct_level_3_4
        EXCEPT
        SELECT t.school_name, t.number_tested, t.mean_scale_score, t.num_level_1, t.pct_level_1,
               t.num_level_2, t.pct_level_2, t.num_level_3, t.pct_level_3, t.num_level_4, t.pct_level_4,
               t.num_level_3_4, t.pct_level_3_4)
    THEN UPDATE SET
        school_name = s.school_name, number_tested = s.number_tested, mean_scale_score = s.mean_scale_score,
        num_level_1 = s.num_level_1, pct_level_1 = s.pct_level_1, num_level_2 = s.num_level_2,
        pct_level_2 = s.pct_level_2, num_level_3 = s.num_level_3, pct_level_3 = s.pct_level_3,
        num_level_4 = s.num_level_4, pct_level_4 = s.pct_level_4, num_level_3_4 = s.num_level_3_4,
        pct_level_3_4 = s.pct_level_3_4, updated_at = SYSUTCDATETIME()
    WHEN NOT MATCHED BY TARGET THEN INSERT
        (level, location, school_name, subject, breakdown, student_group, grade, year, number_tested,
         mean_scale_score, num_level_1, pct_level_1, num_level_2, pct_level_2, num_level_3, pct_level_3,
         num_level_4, pct_level_4, num_level_3_4, pct_level_3_4)
    VALUES
        (s.level, s.location, s.school_name, s.subject, s.breakdown, s.student_group, s.grade, s.year,
         s.number_tested, s.mean_scale_score, s.num_level_1, s.pct_level_1, s.num_level_2, s.pct_level_2,
         s.num_level_3, s.pct_level_3, s.num_level_4, s.pct_level_4, s.num_level_3_4, s.pct_level_3_4)
    OUTPUT $action INTO @actions;

    TRUNCATE TABLE dbo.results_stage;  -- staging is empty again for the next load

    COMMIT;

    -- Summary for the caller: rows inserted / updated, and the table's new size
    SELECT SUM(CASE WHEN action = 'INSERT' THEN 1 ELSE 0 END) AS inserted,
           SUM(CASE WHEN action = 'UPDATE' THEN 1 ELSE 0 END) AS updated,
           (SELECT COUNT(*) FROM dbo.results) AS total_rows
    FROM @actions;
END;
GO
