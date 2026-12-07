USE [TestStockDB]
GO
/****** Object:  StoredProcedure [dbo].[usp_SyncStock]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Полная синхронизация остатков (регламентное задание 1С)
CREATE PROCEDURE [dbo].[usp_SyncStock]
AS
BEGIN
	SET NOCOUNT ON;
	DELETE FROM dbo.ext_Stock;
	INSERT INTO dbo.ext_Stock (ItemCode, Warehouse, Qty, UpdatedAt)
	SELECT n.Артикул, N'Основной', SUM(r.Количество), GETDATE()
	FROM dbo.РегистрНакопления_ОстаткиТоваров r
	JOIN dbo.Справочник_Номенклатура n ON n.Ссылка = r.Номенклатура
	GROUP BY n.Артикул;
	EXEC dbo.usp_UpdateStock @Key = N'';
END
GO
