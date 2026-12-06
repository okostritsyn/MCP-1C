USE [TestStockDB]
GO
/****** Object:  StoredProcedure [dbo].[usp_RecalcPrices]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Пересчёт цен на дату по регистру цен 1С
CREATE PROCEDURE [dbo].[usp_RecalcPrices]
	@Date date
AS
BEGIN
	SET NOCOUNT ON;
	SELECT p.Номенклатура, p.Цена
	FROM dbo.РегистрСведений_ЦеныНоменклатуры p
	WHERE p.Период <= @Date;
END
GO
