USE [TestStockDB]
GO
/****** Object:  View [dbo].[Справочник_Номенклатура]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Номенклатура 1С с понятными именами колонок
CREATE VIEW [dbo].[Справочник_Номенклатура]
AS
SELECT _IDRRef AS Ссылка, _Code AS Код, _Description AS Наименование, _Fld11 AS Артикул,
	_Fld12 AS ЕдиницаИзмерения, _Fld13RRef AS ОсновнойПоставщик
FROM dbo._Reference10
GO
