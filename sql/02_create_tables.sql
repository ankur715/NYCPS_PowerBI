-- Step 2: target table and staging table (same 20 columns as the SQLite `results` table built by extract.py)
USE NYCPS;
GO

-- One row per level x location x subject x breakdown x student group x grade x year
IF OBJECT_ID(N'dbo.results', N'U') IS NULL
CREATE TABLE dbo.results (
    level            varchar(10)  NOT NULL,  -- citywide | borough | district | school
    location         varchar(20)  NOT NULL,  -- 'Citywide', borough name, district number or school DBN
    school_name      varchar(100) NULL,      -- school level only
    subject          varchar(10)  NOT NULL,  -- ela | math | science
    breakdown        varchar(30)  NOT NULL,  -- sheet the row came from: All, Econ Status, Ethnicity, ...
    student_group    varchar(60)  NOT NULL,  -- group within the breakdown, e.g. 'Econ Disadv'
    grade            varchar(10)  NOT NULL,  -- '3'..'8' or 'All Grades'
    year             smallint     NOT NULL,  -- spring of the school year tested
    number_tested    int          NULL,
    mean_scale_score float        NULL,
    num_level_1      int          NULL,
    pct_level_1      float        NULL,
    num_level_2      int          NULL,
    pct_level_2      float        NULL,
    num_level_3      int          NULL,
    pct_level_3      float        NULL,
    num_level_4      int          NULL,
    pct_level_4      float        NULL,
    num_level_3_4    int          NULL,      -- proficient (Level 3 or 4)
    pct_level_3_4    float        NULL,      -- % proficient: the headline measure
    loaded_at        datetime2(0) NOT NULL CONSTRAINT df_results_loaded_at DEFAULT SYSUTCDATETIME(),
    updated_at       datetime2(0) NULL,      -- set when a later load changed the row
    CONSTRAINT pk_results PRIMARY KEY CLUSTERED (level, location, subject, breakdown, student_group, grade, year)
);
GO

-- Landing table for each load: no key or indexes so bulk inserts are cheap; emptied after every merge
IF OBJECT_ID(N'dbo.results_stage', N'U') IS NULL
CREATE TABLE dbo.results_stage (
    level            varchar(10)  NOT NULL,
    location         varchar(20)  NOT NULL,
    school_name      varchar(100) NULL,
    subject          varchar(10)  NOT NULL,
    breakdown        varchar(30)  NOT NULL,
    student_group    varchar(60)  NOT NULL,
    grade            varchar(10)  NOT NULL,
    year             smallint     NOT NULL,
    number_tested    int          NULL,
    mean_scale_score float        NULL,
    num_level_1      int          NULL,
    pct_level_1      float        NULL,
    num_level_2      int          NULL,
    pct_level_2      float        NULL,
    num_level_3      int          NULL,
    pct_level_3      float        NULL,
    num_level_4      int          NULL,
    pct_level_4      float        NULL,
    num_level_3_4    int          NULL,
    pct_level_3_4    float        NULL
);
GO

-- Cluster staging on the same key as dbo.results so the MERGE can stream both tables in key order
-- (merge join). As an unindexed heap, the MERGE picked a row-by-row plan and ran for many minutes.
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'cx_results_stage' AND object_id = OBJECT_ID(N'dbo.results_stage'))
    CREATE CLUSTERED INDEX cx_results_stage
        ON dbo.results_stage (level, location, subject, breakdown, student_group, grade, year);
GO
