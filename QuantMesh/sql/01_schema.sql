-- QuantMesh SQLite schema. Idempotent: safe to run repeatedly.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Stock_Master (
    Stock           TEXT PRIMARY KEY,
    Company_Name    TEXT,
    Sector          TEXT,
    In_Universe     INTEGER NOT NULL DEFAULT 0,   -- 1 = part of the 30-company development universe
    Is_Unseen_Holdout INTEGER NOT NULL DEFAULT 0,
    Added_At        TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Normalised central price table used by the production application.
CREATE TABLE IF NOT EXISTS Stock_Prices (
    Stock        TEXT NOT NULL,
    Date         TEXT NOT NULL,          -- ISO yyyy-mm-dd
    Open         REAL,
    High         REAL,
    Low          REAL,
    Close        REAL,
    Adj_Close    REAL,
    Volume       REAL,
    Source       TEXT NOT NULL,          -- 'yahoo' or 'SYNTHETIC_DEMO'
    Downloaded_At TEXT NOT NULL,
    PRIMARY KEY (Stock, Date)
);

CREATE TABLE IF NOT EXISTS Market_Index_Prices (
    Index_Symbol TEXT NOT NULL,
    Date         TEXT NOT NULL,
    Open         REAL,
    High         REAL,
    Low          REAL,
    Close        REAL,
    Source       TEXT NOT NULL,
    Downloaded_At TEXT NOT NULL,
    PRIMARY KEY (Index_Symbol, Date)
);

CREATE VIEW IF NOT EXISTS Nifty50 AS
SELECT Date, Open, High, Low, Close FROM Market_Index_Prices WHERE Index_Symbol = '^NSEI';

CREATE TABLE IF NOT EXISTS Download_Metadata (
    Stock         TEXT NOT NULL,
    Source        TEXT NOT NULL,
    Requested_Start TEXT,
    Requested_End TEXT,
    First_Date    TEXT,
    Last_Date     TEXT,
    Row_Count     INTEGER,
    Status        TEXT,
    Message       TEXT,
    Downloaded_At TEXT NOT NULL
);

-- Development (educational) master table built with UNION ALL from per-stock staging tables.
CREATE TABLE IF NOT EXISTS Master_Stock_Data (
    Date TEXT, Stock TEXT, Sector TEXT, Open REAL, High REAL, Low REAL, Close REAL,
    Adj_Close REAL, Volume REAL
);

CREATE TABLE IF NOT EXISTS Cleaned_Stock_Data (
    Date TEXT, Stock TEXT, Sector TEXT, Open REAL, High REAL, Low REAL, Close REAL,
    Adj_Close REAL, Volume REAL, Nifty_Open REAL, Nifty_High REAL, Nifty_Low REAL, Nifty_Close REAL,
    Extreme_Return_Flag INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS Data_Quality_Report (
    Run_Id TEXT, Dataset TEXT, Metric TEXT, Value REAL, Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Engineered_Features (
    Date TEXT, Stock TEXT, Sector TEXT, Adj_Close REAL,
    Return_1D REAL, Return_5D REAL, Return_10D REAL, Return_20D REAL,
    Lag_Return_1 REAL, Lag_Return_2 REAL, Lag_Return_3 REAL,
    SMA_Ratio_10 REAL, SMA_Ratio_20 REAL, SMA_Ratio_50 REAL,
    Volatility_10D REAL, Volatility_20D REAL, RSI_14 REAL, MACD_Ratio REAL, MACD_Signal_Ratio REAL,
    Volume_Ratio_20 REAL, Intraday_Range REAL, Market_Return REAL, Relative_Return REAL, Rolling_Beta_60 REAL
);

CREATE TABLE IF NOT EXISTS ML_Ready_Data (
    Date TEXT, Stock TEXT, Sector TEXT, Adj_Close REAL,
    Return_1D REAL, Return_5D REAL, Return_10D REAL, Return_20D REAL,
    Lag_Return_1 REAL, Lag_Return_2 REAL, Lag_Return_3 REAL,
    SMA_Ratio_10 REAL, SMA_Ratio_20 REAL, SMA_Ratio_50 REAL,
    Volatility_10D REAL, Volatility_20D REAL, RSI_14 REAL, MACD_Ratio REAL, MACD_Signal_Ratio REAL,
    Volume_Ratio_20 REAL, Intraday_Range REAL, Market_Return REAL, Relative_Return REAL, Rolling_Beta_60 REAL,
    Future_Price_20D REAL, Target_Date TEXT, Target_Return_20D REAL
);

CREATE TABLE IF NOT EXISTS Model_Experiments (
    Experiment_Id TEXT, Model TEXT, Stage TEXT, Params TEXT,
    CV_RMSE REAL, Train_RMSE REAL, Validation_RMSE REAL, Validation_MAE REAL, Validation_R2 REAL,
    Validation_Directional_Accuracy REAL, Validation_Rank_IC REAL,
    Train_Time_Seconds REAL, Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Model_Registry (
    Model_Version TEXT PRIMARY KEY, Model_Name TEXT, Artifact_Path TEXT, Trained_At TEXT,
    Data_Mode TEXT, Feature_Columns TEXT, Horizon INTEGER, Eligible_Seen INTEGER, Eligible_Unseen INTEGER,
    Status TEXT, Metadata TEXT
);

CREATE TABLE IF NOT EXISTS Model_Test_Results (
    Model_Version TEXT, Model TEXT, Dataset TEXT, MAE REAL, RMSE REAL, R2 REAL,
    Directional_Accuracy REAL, Rank_IC REAL, Rank_IC_Days INTEGER, N_Obs INTEGER,
    Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Company_Wise_Performance (
    Model_Version TEXT, Stock TEXT, Sector TEXT, Dataset TEXT, MAE REAL, RMSE REAL,
    Directional_Accuracy REAL, N_Obs INTEGER
);

CREATE TABLE IF NOT EXISTS Stock_Return_Predictions (
    Analysis_Id TEXT, Stock TEXT, As_Of_Date TEXT, Expected_Return_20D REAL, Method TEXT,
    Model_Version TEXT, Seen_Status TEXT, Warning TEXT, Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Risk_Analysis (
    Analysis_Id TEXT, Stock TEXT, Hist_Vol_Annual REAL, EWMA_Vol_Annual REAL, GARCH_Vol_Annual REAL,
    Vol_Method TEXT, Beta REAL, VaR_95 REAL, VaR_99 REAL, CVaR_95 REAL, CVaR_99 REAL, Max_Drawdown REAL,
    Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Portfolio_Analysis (
    Analysis_Id TEXT, Strategy TEXT, Expected_Return_20D REAL, Volatility_20D REAL, Sharpe_20D REAL,
    VaR_95 REAL, CVaR_95 REAL, HHI REAL, Score REAL, Recommended INTEGER, Status TEXT,
    Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Portfolio_Allocations (
    Analysis_Id TEXT, Strategy TEXT, Stock TEXT, Weight REAL, Amount REAL, Reference_Price REAL,
    Shares INTEGER, Invested REAL, Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Backtest_Results (
    Analysis_Id TEXT, Strategy TEXT, Window TEXT, Total_Return REAL, CAGR REAL, Annual_Volatility REAL,
    Sharpe REAL, Sortino REAL, Max_Drawdown REAL, VaR_95 REAL, CVaR_95 REAL, Transaction_Costs REAL,
    Turnover REAL, Final_Value REAL, Created_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Financial_Documents (
    Document_Id TEXT PRIMARY KEY, Session_Id TEXT, File_Name TEXT, Pages INTEGER, Chunks INTEGER,
    Embedding_Method TEXT, Status TEXT, Uploaded_At TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Agent_Execution_Logs (
    Analysis_Id TEXT, Agent TEXT, Status TEXT, Task TEXT, Started_At TEXT, Duration_Seconds REAL,
    Input_Summary TEXT, Output_Summary TEXT, Warnings TEXT, Error TEXT
);

CREATE TABLE IF NOT EXISTS Analysis_History (
    Analysis_Id TEXT PRIMARY KEY, Created_At TEXT, Data_Mode TEXT, Request TEXT, Status TEXT,
    Recommended_Strategy TEXT, Summary TEXT
);
