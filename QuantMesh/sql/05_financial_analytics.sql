-- Financial analytics with joins and aggregations.

-- Records and price range per sector
SELECT m.Sector, COUNT(*) AS Records, COUNT(DISTINCT p.Stock) AS Stocks,
       MIN(p.Date) AS First_Date, MAX(p.Date) AS Last_Date
FROM Stock_Prices p
JOIN Stock_Master m ON m.Stock = p.Stock
GROUP BY m.Sector
ORDER BY m.Sector;

-- Average daily volume per stock
SELECT p.Stock, m.Sector, AVG(p.Volume) AS Avg_Volume
FROM Stock_Prices p
JOIN Stock_Master m ON m.Stock = p.Stock
GROUP BY p.Stock, m.Sector
ORDER BY Avg_Volume DESC;

-- Daily returns with a window function (SQLite >= 3.25)
SELECT Stock, Date, Adj_Close,
       Adj_Close / LAG(Adj_Close) OVER (PARTITION BY Stock ORDER BY Date) - 1 AS Daily_Return
FROM Stock_Prices
ORDER BY Stock, Date;

-- Latest model test results by dataset
SELECT Model, Dataset, RMSE, MAE, R2, Directional_Accuracy, Rank_IC
FROM Model_Test_Results
ORDER BY Dataset, RMSE;

-- Strategy recommendation history
SELECT h.Analysis_Id, h.Created_At, h.Recommended_Strategy, a.Expected_Return_20D, a.Volatility_20D
FROM Analysis_History h
LEFT JOIN Portfolio_Analysis a
  ON a.Analysis_Id = h.Analysis_Id AND a.Recommended = 1
ORDER BY h.Created_At DESC;
