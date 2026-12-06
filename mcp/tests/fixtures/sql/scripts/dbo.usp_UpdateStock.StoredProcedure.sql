USE [TestStockDB]
GO
/****** Object:  StoredProcedure [dbo].[usp_UpdateStock]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Передача остатков по документу 1С (вызывается из 1С через ВыполнитьПроцедуруSQL)
CREATE PROCEDURE [dbo].[usp_UpdateStock]
	@Key nvarchar(36)
AS
BEGIN
	SET NOCOUNT ON;
	DECLARE @ItemCode nvarchar(25), @Warehouse nvarchar(50), @Qty numeric(15, 3);
	SELECT TOP 1 @ItemCode = n.Артикул, @Warehouse = N'Основной', @Qty = r.Количество
	FROM dbo.РегистрНакопления_ОстаткиТоваров r
	JOIN dbo.Справочник_Номенклатура n ON n.Ссылка = r.Номенклатура;
	EXEC dbo.usp_WriteMovement @ItemCode, @Warehouse, @Qty;
END
GO
