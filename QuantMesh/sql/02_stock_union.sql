-- Educational workflow: combine per-stock staging tables (raw_<STOCK>) into Master_Stock_Data.
-- The Python helper quantmesh.database.sql_pipeline.build_union_sql() generates the full
-- statement for every staging table present. Pattern for three stocks:
--
-- DELETE FROM Master_Stock_Data;
-- INSERT INTO Master_Stock_Data (Date, Stock, Sector, Open, High, Low, Close, Adj_Close, Volume)
-- SELECT Date, Stock, Sector, Open, High, Low, Close, Adj_Close, Volume FROM raw_TCS
-- UNION ALL
-- SELECT Date, Stock, Sector, Open, High, Low, Close, Adj_Close, Volume FROM raw_INFY
-- UNION ALL
-- SELECT Date, Stock, Sector, Open, High, Low, Close, Adj_Close, Volume FROM raw_WIPRO;

-- Sanity check after the union: rows per stock.
SELECT Stock, COUNT(*) AS Records, MIN(Date) AS First_Date, MAX(Date) AS Last_Date
FROM Master_Stock_Data
GROUP BY Stock
ORDER BY Stock;
