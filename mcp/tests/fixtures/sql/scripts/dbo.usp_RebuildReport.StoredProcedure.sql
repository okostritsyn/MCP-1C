USE [TestStockDB]
GO
/****** Object:  StoredProcedure [dbo].[usp_RebuildReport]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Пересборка помесячного отчёта по складам за три года (запускается заданием SQL Agent)
CREATE PROCEDURE [dbo].[usp_RebuildReport]
	@Year int
AS
BEGIN
	SET NOCOUNT ON;
	CREATE TABLE #Report (MonthNo int, ItemCode nvarchar(25), Warehouse nvarchar(50),
		QtyStart numeric(15, 3), QtyIn numeric(15, 3), QtyOut numeric(15, 3), QtyEnd numeric(15, 3));
	-- Месяц 01: год @Year-2, месяц 01
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 1, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 1, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 1 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 1 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 1;
	DELETE FROM #Report
	WHERE MonthNo = 1
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 02: год @Year-2, месяц 02
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 2, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 2, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 2 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 2 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 2;
	DELETE FROM #Report
	WHERE MonthNo = 2
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 03: год @Year-2, месяц 03
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 3, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 3, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 3 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 3 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 3;
	DELETE FROM #Report
	WHERE MonthNo = 3
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 04: год @Year-2, месяц 04
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 4, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 4, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 4 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 4 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 4;
	DELETE FROM #Report
	WHERE MonthNo = 4
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 05: год @Year-2, месяц 05
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 5, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 5, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 5 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 5 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 5;
	DELETE FROM #Report
	WHERE MonthNo = 5
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 06: год @Year-2, месяц 06
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 6, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 6, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 6 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 6 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 6;
	DELETE FROM #Report
	WHERE MonthNo = 6
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 07: год @Year-2, месяц 07
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 7, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 7, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 7 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 7 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 7;
	DELETE FROM #Report
	WHERE MonthNo = 7
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 08: год @Year-2, месяц 08
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 8, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 8, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 8 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 8 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 8;
	DELETE FROM #Report
	WHERE MonthNo = 8
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 09: год @Year-2, месяц 09
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 9, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 9, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 9 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 9 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 9;
	DELETE FROM #Report
	WHERE MonthNo = 9
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 10: год @Year-2, месяц 10
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 10, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 10, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 10 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 10 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 10;
	DELETE FROM #Report
	WHERE MonthNo = 10
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 11: год @Year-2, месяц 11
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 11, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 11, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 11 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 11 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 11;
	DELETE FROM #Report
	WHERE MonthNo = 11
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 12: год @Year-2, месяц 12
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 12, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 2, 12, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 12 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 12 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 2
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 12;
	DELETE FROM #Report
	WHERE MonthNo = 12
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 13: год @Year-1, месяц 01
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 13, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 1, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 1 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 1 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 13;
	DELETE FROM #Report
	WHERE MonthNo = 13
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 14: год @Year-1, месяц 02
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 14, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 2, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 2 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 2 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 14;
	DELETE FROM #Report
	WHERE MonthNo = 14
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 15: год @Year-1, месяц 03
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 15, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 3, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 3 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 3 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 15;
	DELETE FROM #Report
	WHERE MonthNo = 15
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 16: год @Year-1, месяц 04
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 16, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 4, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 4 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 4 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 16;
	DELETE FROM #Report
	WHERE MonthNo = 16
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 17: год @Year-1, месяц 05
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 17, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 5, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 5 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 5 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 17;
	DELETE FROM #Report
	WHERE MonthNo = 17
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 18: год @Year-1, месяц 06
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 18, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 6, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 6 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 6 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 18;
	DELETE FROM #Report
	WHERE MonthNo = 18
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 19: год @Year-1, месяц 07
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 19, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 7, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 7 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 7 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 19;
	DELETE FROM #Report
	WHERE MonthNo = 19
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 20: год @Year-1, месяц 08
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 20, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 8, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 8 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 8 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 20;
	DELETE FROM #Report
	WHERE MonthNo = 20
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 21: год @Year-1, месяц 09
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 21, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 9, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 9 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 9 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 21;
	DELETE FROM #Report
	WHERE MonthNo = 21
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 22: год @Year-1, месяц 10
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 22, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 10, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 10 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 10 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 22;
	DELETE FROM #Report
	WHERE MonthNo = 22
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 23: год @Year-1, месяц 11
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 23, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 11, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 11 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 11 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 23;
	DELETE FROM #Report
	WHERE MonthNo = 23
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 24: год @Year-1, месяц 12
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 24, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 1, 12, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 12 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 12 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 1
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 24;
	DELETE FROM #Report
	WHERE MonthNo = 24
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 25: год @Year-0, месяц 01
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 25, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 1, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 1 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 1 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 25;
	DELETE FROM #Report
	WHERE MonthNo = 25
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 26: год @Year-0, месяц 02
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 26, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 2, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 2 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 2 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 26;
	DELETE FROM #Report
	WHERE MonthNo = 26
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 27: год @Year-0, месяц 03
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 27, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 3, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 3 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 3 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 27;
	DELETE FROM #Report
	WHERE MonthNo = 27
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 28: год @Year-0, месяц 04
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 28, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 4, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 4 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 4 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 28;
	DELETE FROM #Report
	WHERE MonthNo = 28
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 29: год @Year-0, месяц 05
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 29, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 5, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 5 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 5 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 29;
	DELETE FROM #Report
	WHERE MonthNo = 29
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 30: год @Year-0, месяц 06
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 30, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 6, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 6 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 6 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 30;
	DELETE FROM #Report
	WHERE MonthNo = 30
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 31: год @Year-0, месяц 07
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 31, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 7, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 7 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 7 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 31;
	DELETE FROM #Report
	WHERE MonthNo = 31
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 32: год @Year-0, месяц 08
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 32, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 8, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 8 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 8 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 32;
	DELETE FROM #Report
	WHERE MonthNo = 32
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 33: год @Year-0, месяц 09
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 33, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 9, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 9 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 9 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 33;
	DELETE FROM #Report
	WHERE MonthNo = 33
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 34: год @Year-0, месяц 10
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 34, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 10, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 10 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 10 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 34;
	DELETE FROM #Report
	WHERE MonthNo = 34
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 35: год @Year-0, месяц 11
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 35, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 11, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 11 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 11 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 35;
	DELETE FROM #Report
	WHERE MonthNo = 35
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Месяц 36: год @Year-0, месяц 12
	INSERT INTO #Report (MonthNo, ItemCode, Warehouse, QtyStart, QtyIn, QtyOut, QtyEnd)
	SELECT 36, a.ItemCode, a.Warehouse,
		SUM(CASE WHEN a.MovementDate < DATEFROMPARTS(@Year - 0, 12, 1) THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty > 0 AND MONTH(a.MovementDate) = 12 THEN a.Qty ELSE 0 END),
		SUM(CASE WHEN a.Qty < 0 AND MONTH(a.MovementDate) = 12 THEN -a.Qty ELSE 0 END),
		0
	FROM dbo.ext_MoveArchive a
	WHERE YEAR(a.MovementDate) <= @Year - 0
	GROUP BY a.ItemCode, a.Warehouse;
	UPDATE #Report
	SET QtyEnd = QtyStart + QtyIn - QtyOut
	WHERE MonthNo = 36;
	DELETE FROM #Report
	WHERE MonthNo = 36
		AND QtyStart = 0 AND QtyIn = 0 AND QtyOut = 0;

	-- Итоговая сверка отчёта и запись снимка
	BEGIN TRAN;
	DELETE FROM dbo.ext_ReportSnapshot WHERE YEAR(SnapshotDate) = @Year;
	INSERT INTO dbo.ext_ReportSnapshot (SnapshotDate, ItemCode, Warehouse, Qty)
	SELECT DATEFROMPARTS(@Year, 12, 31), ItemCode, Warehouse, QtyEnd
	FROM #Report
	WHERE MonthNo = 36;
	COMMIT TRAN;
	DROP TABLE #Report;
END
GO
