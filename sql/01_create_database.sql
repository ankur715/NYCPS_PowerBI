-- Step 1: database for the NYC Public Schools test results (run on desktop-6meu5t5\ankur715)
IF DB_ID(N'NYCPS') IS NULL
    CREATE DATABASE NYCPS;
GO
-- Simple recovery: the data is reloaded from InfoHub, so no point-in-time restore is needed,
-- and bulk loads keep the log small
ALTER DATABASE NYCPS SET RECOVERY SIMPLE;
GO
