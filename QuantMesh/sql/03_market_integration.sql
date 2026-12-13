-- Integrate stock data with Nifty 50 using a LEFT JOIN (keeps every stock row).
DROP VIEW IF EXISTS Integrated_Stock_Data;
CREATE VIEW Integrated_Stock_Data AS
SELECT
    s.Date, s.Stock, s.Sector, s.Open, s.High, s.Low, s.Close, s.Adj_Close, s.Volume,
    n.Open  AS Nifty_Open,
    n.High  AS Nifty_High,
    n.Low   AS Nifty_Low,
    n.Close AS Nifty_Close
FROM Master_Stock_Data s
LEFT JOIN Nifty50 n
    ON DATE(s.Date) = DATE(n.Date);

-- Matched vs unmatched report (unmatched rows are investigated, never forward-filled).
SELECT
    COUNT(*)                                              AS Total_Rows,
    SUM(CASE WHEN Nifty_Close IS NOT NULL THEN 1 ELSE 0 END) AS Matched_Rows,
    SUM(CASE WHEN Nifty_Close IS NULL THEN 1 ELSE 0 END)     AS Unmatched_Rows
FROM Integrated_Stock_Data;

-- Dates on which stocks traded but no benchmark record exists.
SELECT Date, COUNT(*) AS Stocks_On_Date
FROM Integrated_Stock_Data
WHERE Nifty_Close IS NULL
GROUP BY Date
ORDER BY Date;
