USE [TestStockDB]
GO
/****** Object:  Table [dbo].[ext_StockAudit]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
CREATE TABLE [dbo].[ext_StockAudit](
	[Id] [int] IDENTITY(1,1) NOT NULL,
	[ItemCode] [nvarchar](25) NOT NULL,
	[Qty] [numeric](15, 3) NOT NULL,
	[ChangedAt] [datetime] NOT NULL
) ON [PRIMARY]
GO
