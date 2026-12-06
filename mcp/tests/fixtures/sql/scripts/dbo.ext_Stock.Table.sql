USE [TestStockDB]
GO
/****** Object:  Table [dbo].[ext_Stock]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
CREATE TABLE [dbo].[ext_Stock](
	[ItemCode] [nvarchar](25) NOT NULL,
	[Warehouse] [nvarchar](50) NOT NULL,
	[Qty] [numeric](15, 3) NOT NULL,
	[UpdatedAt] [datetime] NOT NULL,
 CONSTRAINT [PK_ext_Stock] PRIMARY KEY CLUSTERED ([ItemCode] ASC, [Warehouse] ASC)
) ON [PRIMARY]
GO
