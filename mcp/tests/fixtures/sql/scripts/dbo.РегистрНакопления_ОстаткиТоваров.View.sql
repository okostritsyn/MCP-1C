USE [TestStockDB]
GO
/****** Object:  View [dbo].[РегистрНакопления_ОстаткиТоваров]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Движения регистра остатков товаров
CREATE VIEW [dbo].[РегистрНакопления_ОстаткиТоваров]
AS
SELECT _Period AS Период, _RecordKind AS ВидДвижения, _Fld61RRef AS Номенклатура, _Fld62RRef AS Склад,
	_Fld63 AS Количество
FROM dbo._AccumRg60
GO
