USE [TestStockDB]
GO
/****** Object:  View [dbo].[РегистрСведений_ЦеныНоменклатуры]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Цены номенклатуры
CREATE VIEW [dbo].[РегистрСведений_ЦеныНоменклатуры]
AS
SELECT _Period AS Период, _Fld71RRef AS Номенклатура, _Fld72 AS Цена, _Fld73 AS Комментарий
FROM dbo._InfoRg70
GO
