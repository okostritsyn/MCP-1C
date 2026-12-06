USE [TestStockDB]
GO
/****** Object:  UserDefinedFunction [dbo].[fn_StockBalance]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Остаток товара по артикулу во внешней таблице
CREATE FUNCTION [dbo].[fn_StockBalance] (@ItemCode nvarchar(25))
RETURNS numeric(15, 3)
AS
BEGIN
	DECLARE @Qty numeric(15, 3);
	SELECT @Qty = SUM(Qty) FROM dbo.ext_Stock WHERE ItemCode = @ItemCode;
	RETURN ISNULL(@Qty, 0);
END
GO
