USE [TestStockDB]
GO
/****** Object:  View [dbo].[Документ_ЗаказКлиента_Товары]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Товары заказов клиентов
CREATE VIEW [dbo].[Документ_ЗаказКлиента_Товары]
AS
SELECT _Document40_IDRRef AS Ссылка, _LineNo46 AS НомерСтроки, _Fld47RRef AS Номенклатура,
	_Fld48 AS Количество, _Fld49 AS Цена, _Fld50 AS Сумма
FROM dbo._Document40_VT45
GO
