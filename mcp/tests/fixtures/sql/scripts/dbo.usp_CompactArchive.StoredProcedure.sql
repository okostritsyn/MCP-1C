USE [TestStockDB]
GO
/****** Object:  StoredProcedure [dbo].[usp_CompactArchive]    Script Date: 01.12.2026 10:00:00 ******/
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
-- Свёртка архива движений по складам и месяцам (запускается заданием SQL Agent)
CREATE PROCEDURE [dbo].[usp_CompactArchive]
	@DateTo datetime
AS
BEGIN
	SET NOCOUNT ON;
	-- 1. Отбор строк архива для свёртки
	SELECT ItemCode, Warehouse, MovementDate, Qty
	INTO #ToCompact
	FROM dbo.ext_MoveArchive
	WHERE MovementDate < @DateTo;
	-- 2. Приведение старых кодов складов к новым
	UPDATE #ToCompact SET Warehouse = N'Склад 001' WHERE Warehouse = N'001';
	UPDATE #ToCompact SET Warehouse = N'Склад 002' WHERE Warehouse = N'002';
	UPDATE #ToCompact SET Warehouse = N'Склад 003' WHERE Warehouse = N'003';
	UPDATE #ToCompact SET Warehouse = N'Склад 004' WHERE Warehouse = N'004';
	UPDATE #ToCompact SET Warehouse = N'Склад 005' WHERE Warehouse = N'005';
	UPDATE #ToCompact SET Warehouse = N'Склад 006' WHERE Warehouse = N'006';
	UPDATE #ToCompact SET Warehouse = N'Склад 007' WHERE Warehouse = N'007';
	UPDATE #ToCompact SET Warehouse = N'Склад 008' WHERE Warehouse = N'008';
	UPDATE #ToCompact SET Warehouse = N'Склад 009' WHERE Warehouse = N'009';
	UPDATE #ToCompact SET Warehouse = N'Склад 010' WHERE Warehouse = N'010';
	UPDATE #ToCompact SET Warehouse = N'Склад 011' WHERE Warehouse = N'011';
	UPDATE #ToCompact SET Warehouse = N'Склад 012' WHERE Warehouse = N'012';
	UPDATE #ToCompact SET Warehouse = N'Склад 013' WHERE Warehouse = N'013';
	UPDATE #ToCompact SET Warehouse = N'Склад 014' WHERE Warehouse = N'014';
	UPDATE #ToCompact SET Warehouse = N'Склад 015' WHERE Warehouse = N'015';
	UPDATE #ToCompact SET Warehouse = N'Склад 016' WHERE Warehouse = N'016';
	UPDATE #ToCompact SET Warehouse = N'Склад 017' WHERE Warehouse = N'017';
	UPDATE #ToCompact SET Warehouse = N'Склад 018' WHERE Warehouse = N'018';
	UPDATE #ToCompact SET Warehouse = N'Склад 019' WHERE Warehouse = N'019';
	UPDATE #ToCompact SET Warehouse = N'Склад 020' WHERE Warehouse = N'020';
	UPDATE #ToCompact SET Warehouse = N'Склад 021' WHERE Warehouse = N'021';
	UPDATE #ToCompact SET Warehouse = N'Склад 022' WHERE Warehouse = N'022';
	UPDATE #ToCompact SET Warehouse = N'Склад 023' WHERE Warehouse = N'023';
	UPDATE #ToCompact SET Warehouse = N'Склад 024' WHERE Warehouse = N'024';
	UPDATE #ToCompact SET Warehouse = N'Склад 025' WHERE Warehouse = N'025';
	UPDATE #ToCompact SET Warehouse = N'Склад 026' WHERE Warehouse = N'026';
	UPDATE #ToCompact SET Warehouse = N'Склад 027' WHERE Warehouse = N'027';
	UPDATE #ToCompact SET Warehouse = N'Склад 028' WHERE Warehouse = N'028';
	UPDATE #ToCompact SET Warehouse = N'Склад 029' WHERE Warehouse = N'029';
	UPDATE #ToCompact SET Warehouse = N'Склад 030' WHERE Warehouse = N'030';
	UPDATE #ToCompact SET Warehouse = N'Склад 031' WHERE Warehouse = N'031';
	UPDATE #ToCompact SET Warehouse = N'Склад 032' WHERE Warehouse = N'032';
	UPDATE #ToCompact SET Warehouse = N'Склад 033' WHERE Warehouse = N'033';
	UPDATE #ToCompact SET Warehouse = N'Склад 034' WHERE Warehouse = N'034';
	UPDATE #ToCompact SET Warehouse = N'Склад 035' WHERE Warehouse = N'035';
	UPDATE #ToCompact SET Warehouse = N'Склад 036' WHERE Warehouse = N'036';
	UPDATE #ToCompact SET Warehouse = N'Склад 037' WHERE Warehouse = N'037';
	UPDATE #ToCompact SET Warehouse = N'Склад 038' WHERE Warehouse = N'038';
	UPDATE #ToCompact SET Warehouse = N'Склад 039' WHERE Warehouse = N'039';
	UPDATE #ToCompact SET Warehouse = N'Склад 040' WHERE Warehouse = N'040';
	UPDATE #ToCompact SET Warehouse = N'Склад 041' WHERE Warehouse = N'041';
	UPDATE #ToCompact SET Warehouse = N'Склад 042' WHERE Warehouse = N'042';
	UPDATE #ToCompact SET Warehouse = N'Склад 043' WHERE Warehouse = N'043';
	UPDATE #ToCompact SET Warehouse = N'Склад 044' WHERE Warehouse = N'044';
	UPDATE #ToCompact SET Warehouse = N'Склад 045' WHERE Warehouse = N'045';
	UPDATE #ToCompact SET Warehouse = N'Склад 046' WHERE Warehouse = N'046';
	UPDATE #ToCompact SET Warehouse = N'Склад 047' WHERE Warehouse = N'047';
	UPDATE #ToCompact SET Warehouse = N'Склад 048' WHERE Warehouse = N'048';
	UPDATE #ToCompact SET Warehouse = N'Склад 049' WHERE Warehouse = N'049';
	UPDATE #ToCompact SET Warehouse = N'Склад 050' WHERE Warehouse = N'050';
	UPDATE #ToCompact SET Warehouse = N'Склад 051' WHERE Warehouse = N'051';
	UPDATE #ToCompact SET Warehouse = N'Склад 052' WHERE Warehouse = N'052';
	UPDATE #ToCompact SET Warehouse = N'Склад 053' WHERE Warehouse = N'053';
	UPDATE #ToCompact SET Warehouse = N'Склад 054' WHERE Warehouse = N'054';
	UPDATE #ToCompact SET Warehouse = N'Склад 055' WHERE Warehouse = N'055';
	UPDATE #ToCompact SET Warehouse = N'Склад 056' WHERE Warehouse = N'056';
	UPDATE #ToCompact SET Warehouse = N'Склад 057' WHERE Warehouse = N'057';
	UPDATE #ToCompact SET Warehouse = N'Склад 058' WHERE Warehouse = N'058';
	UPDATE #ToCompact SET Warehouse = N'Склад 059' WHERE Warehouse = N'059';
	UPDATE #ToCompact SET Warehouse = N'Склад 060' WHERE Warehouse = N'060';
	UPDATE #ToCompact SET Warehouse = N'Склад 061' WHERE Warehouse = N'061';
	UPDATE #ToCompact SET Warehouse = N'Склад 062' WHERE Warehouse = N'062';
	UPDATE #ToCompact SET Warehouse = N'Склад 063' WHERE Warehouse = N'063';
	UPDATE #ToCompact SET Warehouse = N'Склад 064' WHERE Warehouse = N'064';
	UPDATE #ToCompact SET Warehouse = N'Склад 065' WHERE Warehouse = N'065';
	UPDATE #ToCompact SET Warehouse = N'Склад 066' WHERE Warehouse = N'066';
	UPDATE #ToCompact SET Warehouse = N'Склад 067' WHERE Warehouse = N'067';
	UPDATE #ToCompact SET Warehouse = N'Склад 068' WHERE Warehouse = N'068';
	UPDATE #ToCompact SET Warehouse = N'Склад 069' WHERE Warehouse = N'069';
	UPDATE #ToCompact SET Warehouse = N'Склад 070' WHERE Warehouse = N'070';
	UPDATE #ToCompact SET Warehouse = N'Склад 071' WHERE Warehouse = N'071';
	UPDATE #ToCompact SET Warehouse = N'Склад 072' WHERE Warehouse = N'072';
	UPDATE #ToCompact SET Warehouse = N'Склад 073' WHERE Warehouse = N'073';
	UPDATE #ToCompact SET Warehouse = N'Склад 074' WHERE Warehouse = N'074';
	UPDATE #ToCompact SET Warehouse = N'Склад 075' WHERE Warehouse = N'075';
	UPDATE #ToCompact SET Warehouse = N'Склад 076' WHERE Warehouse = N'076';
	UPDATE #ToCompact SET Warehouse = N'Склад 077' WHERE Warehouse = N'077';
	UPDATE #ToCompact SET Warehouse = N'Склад 078' WHERE Warehouse = N'078';
	UPDATE #ToCompact SET Warehouse = N'Склад 079' WHERE Warehouse = N'079';
	UPDATE #ToCompact SET Warehouse = N'Склад 080' WHERE Warehouse = N'080';
	UPDATE #ToCompact SET Warehouse = N'Склад 081' WHERE Warehouse = N'081';
	UPDATE #ToCompact SET Warehouse = N'Склад 082' WHERE Warehouse = N'082';
	UPDATE #ToCompact SET Warehouse = N'Склад 083' WHERE Warehouse = N'083';
	UPDATE #ToCompact SET Warehouse = N'Склад 084' WHERE Warehouse = N'084';
	UPDATE #ToCompact SET Warehouse = N'Склад 085' WHERE Warehouse = N'085';
	UPDATE #ToCompact SET Warehouse = N'Склад 086' WHERE Warehouse = N'086';
	UPDATE #ToCompact SET Warehouse = N'Склад 087' WHERE Warehouse = N'087';
	UPDATE #ToCompact SET Warehouse = N'Склад 088' WHERE Warehouse = N'088';
	UPDATE #ToCompact SET Warehouse = N'Склад 089' WHERE Warehouse = N'089';
	UPDATE #ToCompact SET Warehouse = N'Склад 090' WHERE Warehouse = N'090';
	UPDATE #ToCompact SET Warehouse = N'Склад 091' WHERE Warehouse = N'091';
	UPDATE #ToCompact SET Warehouse = N'Склад 092' WHERE Warehouse = N'092';
	UPDATE #ToCompact SET Warehouse = N'Склад 093' WHERE Warehouse = N'093';
	UPDATE #ToCompact SET Warehouse = N'Склад 094' WHERE Warehouse = N'094';
	UPDATE #ToCompact SET Warehouse = N'Склад 095' WHERE Warehouse = N'095';
	UPDATE #ToCompact SET Warehouse = N'Склад 096' WHERE Warehouse = N'096';
	UPDATE #ToCompact SET Warehouse = N'Склад 097' WHERE Warehouse = N'097';
	UPDATE #ToCompact SET Warehouse = N'Склад 098' WHERE Warehouse = N'098';
	UPDATE #ToCompact SET Warehouse = N'Склад 099' WHERE Warehouse = N'099';
	UPDATE #ToCompact SET Warehouse = N'Склад 100' WHERE Warehouse = N'100';
	UPDATE #ToCompact SET Warehouse = N'Склад 101' WHERE Warehouse = N'101';
	UPDATE #ToCompact SET Warehouse = N'Склад 102' WHERE Warehouse = N'102';
	UPDATE #ToCompact SET Warehouse = N'Склад 103' WHERE Warehouse = N'103';
	UPDATE #ToCompact SET Warehouse = N'Склад 104' WHERE Warehouse = N'104';
	UPDATE #ToCompact SET Warehouse = N'Склад 105' WHERE Warehouse = N'105';
	UPDATE #ToCompact SET Warehouse = N'Склад 106' WHERE Warehouse = N'106';
	UPDATE #ToCompact SET Warehouse = N'Склад 107' WHERE Warehouse = N'107';
	UPDATE #ToCompact SET Warehouse = N'Склад 108' WHERE Warehouse = N'108';
	UPDATE #ToCompact SET Warehouse = N'Склад 109' WHERE Warehouse = N'109';
	UPDATE #ToCompact SET Warehouse = N'Склад 110' WHERE Warehouse = N'110';
	UPDATE #ToCompact SET Warehouse = N'Склад 111' WHERE Warehouse = N'111';
	UPDATE #ToCompact SET Warehouse = N'Склад 112' WHERE Warehouse = N'112';
	UPDATE #ToCompact SET Warehouse = N'Склад 113' WHERE Warehouse = N'113';
	UPDATE #ToCompact SET Warehouse = N'Склад 114' WHERE Warehouse = N'114';
	UPDATE #ToCompact SET Warehouse = N'Склад 115' WHERE Warehouse = N'115';
	UPDATE #ToCompact SET Warehouse = N'Склад 116' WHERE Warehouse = N'116';
	UPDATE #ToCompact SET Warehouse = N'Склад 117' WHERE Warehouse = N'117';
	UPDATE #ToCompact SET Warehouse = N'Склад 118' WHERE Warehouse = N'118';
	UPDATE #ToCompact SET Warehouse = N'Склад 119' WHERE Warehouse = N'119';
	UPDATE #ToCompact SET Warehouse = N'Склад 120' WHERE Warehouse = N'120';
	UPDATE #ToCompact SET Warehouse = N'Склад 121' WHERE Warehouse = N'121';
	UPDATE #ToCompact SET Warehouse = N'Склад 122' WHERE Warehouse = N'122';
	UPDATE #ToCompact SET Warehouse = N'Склад 123' WHERE Warehouse = N'123';
	UPDATE #ToCompact SET Warehouse = N'Склад 124' WHERE Warehouse = N'124';
	UPDATE #ToCompact SET Warehouse = N'Склад 125' WHERE Warehouse = N'125';
	UPDATE #ToCompact SET Warehouse = N'Склад 126' WHERE Warehouse = N'126';
	UPDATE #ToCompact SET Warehouse = N'Склад 127' WHERE Warehouse = N'127';
	UPDATE #ToCompact SET Warehouse = N'Склад 128' WHERE Warehouse = N'128';
	UPDATE #ToCompact SET Warehouse = N'Склад 129' WHERE Warehouse = N'129';
	UPDATE #ToCompact SET Warehouse = N'Склад 130' WHERE Warehouse = N'130';
	UPDATE #ToCompact SET Warehouse = N'Склад 131' WHERE Warehouse = N'131';
	UPDATE #ToCompact SET Warehouse = N'Склад 132' WHERE Warehouse = N'132';
	UPDATE #ToCompact SET Warehouse = N'Склад 133' WHERE Warehouse = N'133';
	UPDATE #ToCompact SET Warehouse = N'Склад 134' WHERE Warehouse = N'134';
	UPDATE #ToCompact SET Warehouse = N'Склад 135' WHERE Warehouse = N'135';
	UPDATE #ToCompact SET Warehouse = N'Склад 136' WHERE Warehouse = N'136';
	UPDATE #ToCompact SET Warehouse = N'Склад 137' WHERE Warehouse = N'137';
	UPDATE #ToCompact SET Warehouse = N'Склад 138' WHERE Warehouse = N'138';
	UPDATE #ToCompact SET Warehouse = N'Склад 139' WHERE Warehouse = N'139';
	UPDATE #ToCompact SET Warehouse = N'Склад 140' WHERE Warehouse = N'140';
	UPDATE #ToCompact SET Warehouse = N'Склад 141' WHERE Warehouse = N'141';
	UPDATE #ToCompact SET Warehouse = N'Склад 142' WHERE Warehouse = N'142';
	UPDATE #ToCompact SET Warehouse = N'Склад 143' WHERE Warehouse = N'143';
	UPDATE #ToCompact SET Warehouse = N'Склад 144' WHERE Warehouse = N'144';
	UPDATE #ToCompact SET Warehouse = N'Склад 145' WHERE Warehouse = N'145';
	UPDATE #ToCompact SET Warehouse = N'Склад 146' WHERE Warehouse = N'146';
	UPDATE #ToCompact SET Warehouse = N'Склад 147' WHERE Warehouse = N'147';
	UPDATE #ToCompact SET Warehouse = N'Склад 148' WHERE Warehouse = N'148';
	UPDATE #ToCompact SET Warehouse = N'Склад 149' WHERE Warehouse = N'149';
	UPDATE #ToCompact SET Warehouse = N'Склад 150' WHERE Warehouse = N'150';
	UPDATE #ToCompact SET Warehouse = N'Склад 151' WHERE Warehouse = N'151';
	UPDATE #ToCompact SET Warehouse = N'Склад 152' WHERE Warehouse = N'152';
	UPDATE #ToCompact SET Warehouse = N'Склад 153' WHERE Warehouse = N'153';
	UPDATE #ToCompact SET Warehouse = N'Склад 154' WHERE Warehouse = N'154';
	UPDATE #ToCompact SET Warehouse = N'Склад 155' WHERE Warehouse = N'155';
	UPDATE #ToCompact SET Warehouse = N'Склад 156' WHERE Warehouse = N'156';
	UPDATE #ToCompact SET Warehouse = N'Склад 157' WHERE Warehouse = N'157';
	UPDATE #ToCompact SET Warehouse = N'Склад 158' WHERE Warehouse = N'158';
	UPDATE #ToCompact SET Warehouse = N'Склад 159' WHERE Warehouse = N'159';
	UPDATE #ToCompact SET Warehouse = N'Склад 160' WHERE Warehouse = N'160';
	UPDATE #ToCompact SET Warehouse = N'Склад 161' WHERE Warehouse = N'161';
	UPDATE #ToCompact SET Warehouse = N'Склад 162' WHERE Warehouse = N'162';
	UPDATE #ToCompact SET Warehouse = N'Склад 163' WHERE Warehouse = N'163';
	UPDATE #ToCompact SET Warehouse = N'Склад 164' WHERE Warehouse = N'164';
	UPDATE #ToCompact SET Warehouse = N'Склад 165' WHERE Warehouse = N'165';
	UPDATE #ToCompact SET Warehouse = N'Склад 166' WHERE Warehouse = N'166';
	UPDATE #ToCompact SET Warehouse = N'Склад 167' WHERE Warehouse = N'167';
	UPDATE #ToCompact SET Warehouse = N'Склад 168' WHERE Warehouse = N'168';
	UPDATE #ToCompact SET Warehouse = N'Склад 169' WHERE Warehouse = N'169';
	UPDATE #ToCompact SET Warehouse = N'Склад 170' WHERE Warehouse = N'170';
	UPDATE #ToCompact SET Warehouse = N'Склад 171' WHERE Warehouse = N'171';
	UPDATE #ToCompact SET Warehouse = N'Склад 172' WHERE Warehouse = N'172';
	UPDATE #ToCompact SET Warehouse = N'Склад 173' WHERE Warehouse = N'173';
	UPDATE #ToCompact SET Warehouse = N'Склад 174' WHERE Warehouse = N'174';
	UPDATE #ToCompact SET Warehouse = N'Склад 175' WHERE Warehouse = N'175';
	UPDATE #ToCompact SET Warehouse = N'Склад 176' WHERE Warehouse = N'176';
	UPDATE #ToCompact SET Warehouse = N'Склад 177' WHERE Warehouse = N'177';
	UPDATE #ToCompact SET Warehouse = N'Склад 178' WHERE Warehouse = N'178';
	UPDATE #ToCompact SET Warehouse = N'Склад 179' WHERE Warehouse = N'179';
	UPDATE #ToCompact SET Warehouse = N'Склад 180' WHERE Warehouse = N'180';
	UPDATE #ToCompact SET Warehouse = N'Склад 181' WHERE Warehouse = N'181';
	UPDATE #ToCompact SET Warehouse = N'Склад 182' WHERE Warehouse = N'182';
	UPDATE #ToCompact SET Warehouse = N'Склад 183' WHERE Warehouse = N'183';
	UPDATE #ToCompact SET Warehouse = N'Склад 184' WHERE Warehouse = N'184';
	UPDATE #ToCompact SET Warehouse = N'Склад 185' WHERE Warehouse = N'185';
	UPDATE #ToCompact SET Warehouse = N'Склад 186' WHERE Warehouse = N'186';
	UPDATE #ToCompact SET Warehouse = N'Склад 187' WHERE Warehouse = N'187';
	UPDATE #ToCompact SET Warehouse = N'Склад 188' WHERE Warehouse = N'188';
	UPDATE #ToCompact SET Warehouse = N'Склад 189' WHERE Warehouse = N'189';
	UPDATE #ToCompact SET Warehouse = N'Склад 190' WHERE Warehouse = N'190';
	UPDATE #ToCompact SET Warehouse = N'Склад 191' WHERE Warehouse = N'191';
	UPDATE #ToCompact SET Warehouse = N'Склад 192' WHERE Warehouse = N'192';
	UPDATE #ToCompact SET Warehouse = N'Склад 193' WHERE Warehouse = N'193';
	UPDATE #ToCompact SET Warehouse = N'Склад 194' WHERE Warehouse = N'194';
	UPDATE #ToCompact SET Warehouse = N'Склад 195' WHERE Warehouse = N'195';
	UPDATE #ToCompact SET Warehouse = N'Склад 196' WHERE Warehouse = N'196';
	UPDATE #ToCompact SET Warehouse = N'Склад 197' WHERE Warehouse = N'197';
	UPDATE #ToCompact SET Warehouse = N'Склад 198' WHERE Warehouse = N'198';
	UPDATE #ToCompact SET Warehouse = N'Склад 199' WHERE Warehouse = N'199';
	UPDATE #ToCompact SET Warehouse = N'Склад 200' WHERE Warehouse = N'200';
	UPDATE #ToCompact SET Warehouse = N'Склад 201' WHERE Warehouse = N'201';
	UPDATE #ToCompact SET Warehouse = N'Склад 202' WHERE Warehouse = N'202';
	UPDATE #ToCompact SET Warehouse = N'Склад 203' WHERE Warehouse = N'203';
	UPDATE #ToCompact SET Warehouse = N'Склад 204' WHERE Warehouse = N'204';
	UPDATE #ToCompact SET Warehouse = N'Склад 205' WHERE Warehouse = N'205';
	UPDATE #ToCompact SET Warehouse = N'Склад 206' WHERE Warehouse = N'206';
	UPDATE #ToCompact SET Warehouse = N'Склад 207' WHERE Warehouse = N'207';
	UPDATE #ToCompact SET Warehouse = N'Склад 208' WHERE Warehouse = N'208';
	UPDATE #ToCompact SET Warehouse = N'Склад 209' WHERE Warehouse = N'209';
	UPDATE #ToCompact SET Warehouse = N'Склад 210' WHERE Warehouse = N'210';
	UPDATE #ToCompact SET Warehouse = N'Склад 211' WHERE Warehouse = N'211';
	UPDATE #ToCompact SET Warehouse = N'Склад 212' WHERE Warehouse = N'212';
	UPDATE #ToCompact SET Warehouse = N'Склад 213' WHERE Warehouse = N'213';
	UPDATE #ToCompact SET Warehouse = N'Склад 214' WHERE Warehouse = N'214';
	UPDATE #ToCompact SET Warehouse = N'Склад 215' WHERE Warehouse = N'215';
	UPDATE #ToCompact SET Warehouse = N'Склад 216' WHERE Warehouse = N'216';
	UPDATE #ToCompact SET Warehouse = N'Склад 217' WHERE Warehouse = N'217';
	UPDATE #ToCompact SET Warehouse = N'Склад 218' WHERE Warehouse = N'218';
	UPDATE #ToCompact SET Warehouse = N'Склад 219' WHERE Warehouse = N'219';
	UPDATE #ToCompact SET Warehouse = N'Склад 220' WHERE Warehouse = N'220';
	UPDATE #ToCompact SET Warehouse = N'Склад 221' WHERE Warehouse = N'221';
	UPDATE #ToCompact SET Warehouse = N'Склад 222' WHERE Warehouse = N'222';
	UPDATE #ToCompact SET Warehouse = N'Склад 223' WHERE Warehouse = N'223';
	UPDATE #ToCompact SET Warehouse = N'Склад 224' WHERE Warehouse = N'224';
	UPDATE #ToCompact SET Warehouse = N'Склад 225' WHERE Warehouse = N'225';
	UPDATE #ToCompact SET Warehouse = N'Склад 226' WHERE Warehouse = N'226';
	UPDATE #ToCompact SET Warehouse = N'Склад 227' WHERE Warehouse = N'227';
	UPDATE #ToCompact SET Warehouse = N'Склад 228' WHERE Warehouse = N'228';
	UPDATE #ToCompact SET Warehouse = N'Склад 229' WHERE Warehouse = N'229';
	UPDATE #ToCompact SET Warehouse = N'Склад 230' WHERE Warehouse = N'230';
	UPDATE #ToCompact SET Warehouse = N'Склад 231' WHERE Warehouse = N'231';
	UPDATE #ToCompact SET Warehouse = N'Склад 232' WHERE Warehouse = N'232';
	UPDATE #ToCompact SET Warehouse = N'Склад 233' WHERE Warehouse = N'233';
	UPDATE #ToCompact SET Warehouse = N'Склад 234' WHERE Warehouse = N'234';
	UPDATE #ToCompact SET Warehouse = N'Склад 235' WHERE Warehouse = N'235';
	UPDATE #ToCompact SET Warehouse = N'Склад 236' WHERE Warehouse = N'236';
	UPDATE #ToCompact SET Warehouse = N'Склад 237' WHERE Warehouse = N'237';
	UPDATE #ToCompact SET Warehouse = N'Склад 238' WHERE Warehouse = N'238';
	UPDATE #ToCompact SET Warehouse = N'Склад 239' WHERE Warehouse = N'239';
	UPDATE #ToCompact SET Warehouse = N'Склад 240' WHERE Warehouse = N'240';
	-- 3. Свёртка по месяцам
	SELECT ItemCode, Warehouse, DATEADD(month, DATEDIFF(month, 0, MovementDate), 0) AS MovementDate,
		SUM(Qty) AS Qty
	INTO #Compacted
	FROM #ToCompact
	GROUP BY ItemCode, Warehouse, DATEADD(month, DATEDIFF(month, 0, MovementDate), 0);
	-- 4. Замена строк архива свёрнутыми
	BEGIN TRAN;
	DELETE FROM dbo.ext_MoveArchive WHERE MovementDate < @DateTo;
	INSERT INTO dbo.ext_MoveArchive (ItemCode, Warehouse, MovementDate, Qty)
	SELECT ItemCode, Warehouse, MovementDate, Qty FROM #Compacted;
	COMMIT TRAN;
	-- 5. Очистка пустых строк (динамически: имя таблицы задаётся настройкой)
	EXEC('DELETE FROM dbo.ext_MoveArchive WHERE Qty = 0');
	DROP TABLE #Compacted;
	DROP TABLE #ToCompact;
END
GO
