CREATE INDEX IF NOT EXISTS idx_prices_date ON Stock_Prices(Date);
CREATE INDEX IF NOT EXISTS idx_prices_stock ON Stock_Prices(Stock);
CREATE INDEX IF NOT EXISTS idx_index_date ON Market_Index_Prices(Date);
CREATE INDEX IF NOT EXISTS idx_master_stock_date ON Master_Stock_Data(Stock, Date);
CREATE INDEX IF NOT EXISTS idx_cleaned_stock_date ON Cleaned_Stock_Data(Stock, Date);
CREATE INDEX IF NOT EXISTS idx_mlready_stock_date ON ML_Ready_Data(Stock, Date);
CREATE INDEX IF NOT EXISTS idx_preds_analysis ON Stock_Return_Predictions(Analysis_Id);
CREATE INDEX IF NOT EXISTS idx_alloc_analysis ON Portfolio_Allocations(Analysis_Id);
CREATE INDEX IF NOT EXISTS idx_agentlog_analysis ON Agent_Execution_Logs(Analysis_Id);
