USE [TestStockDB]
GO
/****** Object:  Table [dbo].[ext_MoveArchive]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
CREATE TABLE [dbo].[ext_MoveArchive](
	[Id] [int] IDENTITY(1,1) NOT NULL,
	[ItemCode] [nvarchar](25) NOT NULL,
	[Warehouse] [nvarchar](50) NOT NULL,
	[MovementDate] [datetime] NOT NULL,
	[Qty] [numeric](15, 3) NOT NULL
) ON [PRIMARY]
GO
