-- Pure T-SQL version of the same strategy, for running it inside SQL Server.
--   EXEC dbo.usp_Run_Gap_Trend_Strategy @Ticker = 'AA';
--   EXEC dbo.usp_Run_Gap_Trend_Strategy @Ticker = 'AA', @AsOfDate = '2026-12-14', @DryRun = 1;
USE [AnaliticaDev];
GO

CREATE OR ALTER PROCEDURE dbo.usp_Run_Gap_Trend_Strategy
    @Ticker        VARCHAR(16),
    @AsOfDate      DATE          = NULL,   -- default: latest date loaded for the ticker
    @GapThreshold  DECIMAL(9,6)  = 0.02,   -- 2%
    @Quantity      INT           = 100,
    @DryRun        BIT           = 0       -- 1 = evaluate only, do not record the position
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @StrategyName VARCHAR(50) = 'GAP_TREND_5x3';

    IF @AsOfDate IS NULL
        SELECT @AsOfDate = MAX(AA_Eval_Date)
        FROM   Staging.Massive_ticker_aggs_api
        WHERE  ticker = @Ticker;

    -- Last 30 trading days, one row per date, newest first (Rn = 1 is today).
    DECLARE @Bars TABLE (
        Rn         INT           NOT NULL PRIMARY KEY,
        Eval_Date  DATE          NOT NULL,
        Open_Px    DECIMAL(18,6) NOT NULL,
        Adj_Close  DECIMAL(18,6) NOT NULL
    );

    WITH dedup AS (
        SELECT AA_Eval_Date, [open], adjusted_close,
               ROW_NUMBER() OVER (PARTITION BY AA_Eval_Date
                                  ORDER BY OPS_Row_Updated_TmStamp DESC, OPS_File_Row DESC) AS dup_rn
        FROM   Staging.Massive_ticker_aggs_api
        WHERE  ticker = @Ticker
          AND  AA_Eval_Date <= @AsOfDate
    ),
    last30 AS (
        SELECT TOP (30) AA_Eval_Date, [open], adjusted_close
        FROM   dedup
        WHERE  dup_rn = 1
        ORDER  BY AA_Eval_Date DESC
    )
    INSERT INTO @Bars (Rn, Eval_Date, Open_Px, Adj_Close)
    SELECT ROW_NUMBER() OVER (ORDER BY AA_Eval_Date DESC), AA_Eval_Date, [open], adjusted_close
    FROM   last30;

    IF (SELECT COUNT(*) FROM @Bars) < 15
    BEGIN
        SELECT @Ticker AS Ticker, @AsOfDate AS As_Of_Date,
               'Not enough data: need at least 15 trading days' AS Result;
        RETURN;
    END;

    DECLARE @SignalDate DATE, @TodayOpen DECIMAL(18,6), @PrevClose DECIMAL(18,6),
            @Gap DECIMAL(9,6), @W1 DECIMAL(18,6), @W2 DECIMAL(18,6), @W3 DECIMAL(18,6),
            @Trend VARCHAR(4), @Side VARCHAR(5);

    SELECT @SignalDate = Eval_Date, @TodayOpen = Open_Px FROM @Bars WHERE Rn = 1;
    SELECT @PrevClose  = Adj_Close                       FROM @Bars WHERE Rn = 2;

    SET @Gap = CAST(@TodayOpen / NULLIF(@PrevClose, 0) - 1 AS DECIMAL(9,6));

    SELECT @W1 = AVG(CASE WHEN Rn BETWEEN 1  AND 5  THEN Open_Px END),
           @W2 = AVG(CASE WHEN Rn BETWEEN 6  AND 10 THEN Open_Px END),
           @W3 = AVG(CASE WHEN Rn BETWEEN 11 AND 15 THEN Open_Px END)
    FROM   @Bars;

    SET @Trend = CASE WHEN @W1 > @W2 AND @W2 > @W3 THEN 'UP'
                      WHEN @W1 < @W2 AND @W2 < @W3 THEN 'DOWN'
                      ELSE 'NONE' END;

    SET @Side = CASE WHEN @Gap >=  @GapThreshold AND @Trend = 'UP'   THEN 'LONG'
                     WHEN @Gap <= -@GapThreshold AND @Trend = 'DOWN' THEN 'SHORT' END;

    IF @Side IS NOT NULL AND @DryRun = 0
       AND NOT EXISTS (SELECT 1 FROM dbo.Strategy_Positions
                       WHERE Strategy_Name = @StrategyName AND Ticker = @Ticker AND Signal_Date = @SignalDate)
    BEGIN
        INSERT INTO dbo.Strategy_Positions
            (Strategy_Name, Ticker, Signal_Date, Side, Quantity, Entry_Price,
             Prev_Adjusted_Close, Gap_Pct, Avg_Open_W1, Avg_Open_W2, Avg_Open_W3)
        VALUES
            (@StrategyName, @Ticker, @SignalDate, @Side, @Quantity, @TodayOpen,
             @PrevClose, @Gap, @W1, @W2, @W3);
    END;

    SELECT @Ticker                       AS Ticker,
           @SignalDate                   AS Signal_Date,
           @TodayOpen                    AS Today_Open,
           @PrevClose                    AS Prev_Adjusted_Close,
           @Gap                          AS Gap_Pct,
           @W1                           AS Avg_Open_Days_1_5,
           @W2                           AS Avg_Open_Days_6_10,
           @W3                           AS Avg_Open_Days_11_15,
           @Trend                        AS Trend,
           ISNULL(@Side, 'NO TRADE')     AS Action,
           CASE WHEN @Side IS NULL THEN 0 ELSE @Quantity END AS Quantity;
END;
GO
