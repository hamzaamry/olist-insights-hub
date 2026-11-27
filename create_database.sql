/* =============================================================================
   Olist ML project - database for the dashboard (SQL Server)

   With Docker you do not need this script: docker-compose.yml already creates
   the database. Use it with SQL Server Express or Azure SQL, or to add the
   optional logins and run the checks below.

   How to run it
     - SSMS or Azure Data Studio: open the file, connect as an administrator, Execute.
     - Command line:  sqlcmd -S localhost -U sa -C -i create_database.sql
       (sqlcmd asks for the password; do not put it on the command line)

   The result tables (axe1_kpis, axe3_bar_..., and so on) are NOT created here.
   Each notebook's export cell creates its own tables and replaces them on re-run.
   ============================================================================= */


/* -----------------------------------------------------------------------------
   PART 1 - Create the database (safe to run several times)
   Azure SQL: create the database in the Azure portal instead and skip this part.
   Azure SQL also rejects USE: connect directly to olist_dashboard and skip every
   USE line in this file (parts 1, 3 and 4).
   ----------------------------------------------------------------------------- */
IF DB_ID(N'olist_dashboard') IS NULL
BEGIN
    CREATE DATABASE olist_dashboard;
    PRINT 'Database olist_dashboard created.';
END
ELSE
    PRINT 'Database olist_dashboard already exists.';
GO

USE olist_dashboard;
GO


/* -----------------------------------------------------------------------------
   PART 2 - Check what the notebooks have exported (run it any time)
   One row per result table, with its axis, the chart type and the number of rows.
   ----------------------------------------------------------------------------- */
SELECT
    LEFT(t.name, 4)                                          AS axis,
    CASE
        WHEN t.name LIKE 'axe[1-6][_]kpis'        THEN 'kpis'
        WHEN t.name LIKE 'axe[1-6][_]bar[_]%'     THEN 'bar'
        WHEN t.name LIKE 'axe[1-6][_]line[_]%'    THEN 'line'
        WHEN t.name LIKE 'axe[1-6][_]scatter[_]%' THEN 'scatter'
        WHEN t.name LIKE 'axe[1-6][_]table[_]%'   THEN 'table'
        ELSE 'other'
    END                                                      AS chart_type,
    t.name                                                   AS table_name,
    SUM(p.rows)                                              AS row_count,
    t.modify_date                                            AS last_written
FROM sys.tables AS t
JOIN sys.partitions AS p
    ON p.object_id = t.object_id AND p.index_id IN (0, 1)
WHERE t.name LIKE 'axe[1-6][_]%'
GROUP BY t.name, t.modify_date
ORDER BY t.name;
GO

-- Number of tables per axis: an axis missing here has not been exported yet.
SELECT LEFT(name, 4) AS axis, COUNT(*) AS tables
FROM sys.tables
WHERE name LIKE 'axe[1-6][_]%'
GROUP BY LEFT(name, 4)
ORDER BY axis;
GO


/* -----------------------------------------------------------------------------
   PART 3 - OPTIONAL: separate logins instead of the administrator account
   Useful when the database is shared (Azure SQL, or one machine for the team).
     olist_writer : used by the notebooks' export cells (create / replace tables)
     olist_reader : used by the dashboard (read only)
   The blocks below contain no GO on purpose: a GO inside a comment block breaks the script.
   Remove the comment markers, type a password in place of each <...> when you
   run the block, and do not save the file with the passwords in it.
   Then set OLIST_SQL_USER / OLIST_SQL_PASSWORD in each person's .env file.

   Azure SQL has no server logins by default: use instead, inside the database,
       CREATE USER olist_writer WITH PASSWORD = N'<...>';
       CREATE USER olist_reader WITH PASSWORD = N'<...>';
   and keep the ALTER ROLE lines.
   ----------------------------------------------------------------------------- */
/*
USE master;
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'olist_writer')
    CREATE LOGIN olist_writer WITH PASSWORD = N'<type the writer password here>', CHECK_POLICY = ON;
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'olist_reader')
    CREATE LOGIN olist_reader WITH PASSWORD = N'<type the reader password here>', CHECK_POLICY = ON;

USE olist_dashboard;
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'olist_writer')
    CREATE USER olist_writer FOR LOGIN olist_writer;
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'olist_reader')
    CREATE USER olist_reader FOR LOGIN olist_reader;

-- writer: read, write, and create / drop tables (the export cells replace their tables)
ALTER ROLE db_datareader ADD MEMBER olist_writer;
ALTER ROLE db_datawriter ADD MEMBER olist_writer;
ALTER ROLE db_ddladmin   ADD MEMBER olist_writer;
-- reader: read only
ALTER ROLE db_datareader ADD MEMBER olist_reader;
*/


/* -----------------------------------------------------------------------------
   PART 4 - OPTIONAL: remove all the tables of one axis
   Use it when an export cell stops producing a table that is still shown in the
   dashboard. Set the axis, check the printed list, then remove the comment on EXEC.
   ----------------------------------------------------------------------------- */
/*
USE olist_dashboard;
DECLARE @axis sysname = N'axe2';          -- axe1 ... axe6
DECLARE @sql  nvarchar(max) = N'';

SELECT @sql = @sql + N'DROP TABLE ' + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';' + CHAR(10)
FROM sys.tables
WHERE name LIKE @axis + N'[_]%';

PRINT @sql;                               -- the statements that would run
-- EXEC sp_executesql @sql;               -- remove the two dashes to really drop the tables
*/