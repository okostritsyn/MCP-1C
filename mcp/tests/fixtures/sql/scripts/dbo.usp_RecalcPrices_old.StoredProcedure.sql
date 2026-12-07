USE [TestStockDB]
GO
/****** Object:  StoredProcedure [dbo].[usp_RecalcPrices_old]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Старая версия пересчёта цен
CREATE PROCEDURE [dbo].[usp_RecalcPrices_old]
	@Date date
AS
BEGIN
	SELECT p.Номенклатура, p.Цена FROM dbo.РегистрСведений_ЦеныНоменклатуры p;
END
GO
