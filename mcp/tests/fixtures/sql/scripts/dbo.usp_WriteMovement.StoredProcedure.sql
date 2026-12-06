USE [TestStockDB]
GO
/****** Object:  StoredProcedure [dbo].[usp_WriteMovement]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Записывает изменение остатка товара во внешнюю таблицу остатков
CREATE PROCEDURE [dbo].[usp_WriteMovement]
	@ItemCode nvarchar(25),
	@Warehouse nvarchar(50),
	@Qty numeric(15, 3)
AS
BEGIN
	SET NOCOUNT ON;
	UPDATE dbo.ext_Stock SET Qty = Qty - @Qty, UpdatedAt = GETDATE()
	WHERE ItemCode = @ItemCode AND Warehouse = @Warehouse;
	IF @@ROWCOUNT = 0
		INSERT INTO dbo.ext_Stock (ItemCode, Warehouse, Qty, UpdatedAt) VALUES (@ItemCode, @Warehouse, -@Qty, GETDATE());
END
GO
