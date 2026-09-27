-- Step 4: the table as Power BI reads it - display subject names plus district and borough for slicing
USE NYCPS;
GO

CREATE OR ALTER VIEW dbo.v_results_powerbi
AS
SELECT
    r.level, r.location, r.school_name,
    CASE r.subject WHEN 'ela' THEN 'ELA' WHEN 'math' THEN 'Math' WHEN 'science' THEN 'Science' END AS subject,
    r.breakdown, r.student_group, r.grade, CAST(r.year AS int) AS year,
    r.number_tested, r.mean_scale_score,
    r.num_level_1, r.pct_level_1, r.num_level_2, r.pct_level_2,
    r.num_level_3, r.pct_level_3, r.num_level_4, r.pct_level_4,
    r.num_level_3_4, r.pct_level_3_4,
    d.district,
    -- DBN letter at school level; district number at district level (D32 is in Brooklyn)
    CASE
        WHEN r.level = 'borough' THEN
            CASE r.location WHEN 'STATEN ISLAND' THEN 'Staten Island'
                 ELSE UPPER(LEFT(r.location, 1)) + LOWER(SUBSTRING(r.location, 2, 50)) END
        WHEN r.level = 'school' THEN
            CASE SUBSTRING(r.location, 3, 1) WHEN 'M' THEN 'Manhattan' WHEN 'X' THEN 'Bronx'
                 WHEN 'K' THEN 'Brooklyn' WHEN 'Q' THEN 'Queens' WHEN 'R' THEN 'Staten Island' END
        WHEN r.level = 'district' THEN
            CASE WHEN d.district <= 6 THEN 'Manhattan' WHEN d.district <= 12 THEN 'Bronx'
                 WHEN d.district <= 23 OR d.district = 32 THEN 'Brooklyn'
                 WHEN d.district <= 30 THEN 'Queens' ELSE 'Staten Island' END
    END AS borough
FROM dbo.results AS r
CROSS APPLY (SELECT CASE
    WHEN r.level = 'district' THEN TRY_CAST(r.location AS int)
    WHEN r.level = 'school' THEN TRY_CAST(LEFT(r.location, 2) AS int)
END AS district) AS d;
GO
