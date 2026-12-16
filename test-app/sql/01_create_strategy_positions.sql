-- Positions opened by the Gap + Weekly Trend strategy.
-- Named Strategy_Positions so it does not collide with the existing dbo.Positions.
USE [AnaliticaDev];
GO

IF OBJECT_ID(N'dbo.Strategy_Positions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Strategy_Positions (
        Position_Id          INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Strategy_Positions PRIMARY KEY,
        Strategy_Name        VARCHAR(50)    NOT NULL,
        Ticker               VARCHAR(16)    NOT NULL,
        Signal_Date          DATE           NOT NULL,
        Side                 VARCHAR(5)     NOT NULL CONSTRAINT CK_Strategy_Positions_Side CHECK (Side IN ('LONG', 'SHORT')),
        Quantity             INT            NOT NULL,
        Entry_Price          DECIMAL(18,6)  NOT NULL,   -- today's open
        Prev_Adjusted_Close  DECIMAL(18,6)  NOT NULL,
        Gap_Pct              DECIMAL(9,6)   NOT NULL,   -- 0.021500 = +2.15%
        Avg_Open_W1          DECIMAL(18,6)  NOT NULL,   -- days 1-5
        Avg_Open_W2          DECIMAL(18,6)  NOT NULL,   -- days 6-10
        Avg_Open_W3          DECIMAL(18,6)  NOT NULL,   -- days 11-15
        Status               VARCHAR(10)    NOT NULL CONSTRAINT DF_Strategy_Positions_Status DEFAULT ('OPEN'),
        Exit_Price           DECIMAL(18,6)  NULL,
        Exit_TmStamp         DATETIME2(7)   NULL,
        Created_TmStamp      DATETIME2(7)   NOT NULL CONSTRAINT DF_Strategy_Positions_Created DEFAULT (SYSDATETIME()),
        Created_By           NVARCHAR(128)  NOT NULL CONSTRAINT DF_Strategy_Positions_CreatedBy DEFAULT (SUSER_SNAME()),
        CONSTRAINT UQ_Strategy_Positions UNIQUE (Strategy_Name, Ticker, Signal_Date)
    );
END
GO
