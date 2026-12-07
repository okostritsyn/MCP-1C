USE [TestStockDB]
GO
/****** Object:  Trigger [dbo].[tr_ext_Stock_Audit]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Аудит изменений внешних остатков
CREATE TRIGGER [dbo].[tr_ext_Stock_Audit] ON [dbo].[ext_Stock]
AFTER INSERT, UPDATE
AS
BEGIN
	SET NOCOUNT ON;
	INSERT INTO dbo.ext_StockAudit (ItemCode, Qty, ChangedAt)
	SELECT i.ItemCode, i.Qty, GETDATE() FROM inserted i;
END
GO
