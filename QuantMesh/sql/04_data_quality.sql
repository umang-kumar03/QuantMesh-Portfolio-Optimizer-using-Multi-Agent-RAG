-- Data quality checks on Master_Stock_Data.

-- 1. Missing values per column
SELECT
    SUM(CASE WHEN Open IS NULL THEN 1 ELSE 0 END)      AS Missing_Open,
    SUM(CASE WHEN High IS NULL THEN 1 ELSE 0 END)      AS Missing_High,
    SUM(CASE WHEN Low IS NULL THEN 1 ELSE 0 END)       AS Missing_Low,
    SUM(CASE WHEN Close IS NULL THEN 1 ELSE 0 END)     AS Missing_Close,
    SUM(CASE WHEN Adj_Close IS NULL THEN 1 ELSE 0 END) AS Missing_Adj_Close,
    SUM(CASE WHEN Volume IS NULL THEN 1 ELSE 0 END)    AS Missing_Volume
FROM Master_Stock_Data;

-- 2. Duplicate (Stock, Date) keys
SELECT Stock, Date, COUNT(*) AS Copies
FROM Master_Stock_Data
GROUP BY Stock, Date
HAVING COUNT(*) > 1;

-- 3. Invalid prices / negative volume
SELECT * FROM Master_Stock_Data
WHERE Open <= 0 OR High <= 0 OR Low <= 0 OR Close <= 0 OR Adj_Close <= 0 OR Volume < 0;

-- 4. OHLC consistency (High must be the max, Low the min)
SELECT * FROM Master_Stock_Data
WHERE High < MAX(Open, Close) OR Low > MIN(Open, Close) OR High < Low;

-- 5. Adjustment-factor jumps (possible corporate actions) — Adj_Close / Close ratio changes
SELECT Stock, Date, Adj_Close / Close AS Adj_Factor
FROM Master_Stock_Data
WHERE Close > 0
ORDER BY Stock, Date;
