<#
Ручне вивантаження текстів SQL-об'єктів бази у файли (замість майстра SSMS Generate Scripts).
Запускає адміністратор БД або будь-хто з правом читання + VIEW DEFINITION.

    .\export_sql_modules.ps1 -Server SQLHOST -Database wms_preprod -Out .\in_sql\WMS
    .\export_sql_modules.ps1 -Server SQLHOST -Database wms_preprod -Out .\in_sql\WMS -User reader

Без -User - Windows-автентифікація; з -User пароль питається інтерактивно (у файлі не зберігається).
Беруться процедури, view, SQL-функції, тригери (DML і рівня бази). CLR-функції і структура таблиць -
лише через SSMS (Generate Scripts). Поруч пишеться _object_dates.tsv - дати створення і зміни об'єктів
(sys.objects). Папку -Out перед вивантаженням очищено: видалені на
сервері об'єкти не повинні лишитися в індексі.
Далі: python parse_sql.py in_sql/WMS --name WMS
#>
param(
    [Parameter(Mandatory = $true)][string]$Server,
    [Parameter(Mandatory = $true)][string]$Database,
    [Parameter(Mandatory = $true)][string]$Out,
    [string]$User
)

$query = @'
SELECT s.name AS sch, o.name, o.type_desc, m.definition
FROM sys.sql_modules m
JOIN sys.objects o ON o.object_id = m.object_id
JOIN sys.schemas s ON s.schema_id = o.schema_id
WHERE o.is_ms_shipped = 0 AND o.name NOT LIKE 'sp[_]%diagram%' AND o.name NOT LIKE 'fn[_]diagramobjects'
UNION ALL
SELECT 'database', t.name, 'DATABASE_DDL_TRIGGER', m.definition
FROM sys.triggers t JOIN sys.sql_modules m ON m.object_id = t.object_id
WHERE t.parent_class = 0
'@

$datesQuery = @'
SELECT s.name AS sch, o.name, o.type_desc, o.create_date, o.modify_date
FROM sys.objects o
JOIN sys.schemas s ON s.schema_id = o.schema_id
WHERE o.is_ms_shipped = 0 AND o.type IN ('P', 'V', 'FN', 'IF', 'TF', 'FS', 'FT', 'TR', 'U')
'@

if ($User) {
    $cred = Get-Credential -UserName $User -Message "Пароль SQL-логіну $User"
    $pwd = $cred.GetNetworkCredential().Password
    $cs = "Server=$Server;Database=$Database;User ID=$User;Password=$pwd;TrustServerCertificate=True"
} else {
    $cs = "Server=$Server;Database=$Database;Integrated Security=True;TrustServerCertificate=True"
}

if (Test-Path $Out) { Remove-Item -Path (Join-Path $Out '*.sql') -Force -ErrorAction SilentlyContinue }
New-Item -ItemType Directory -Force $Out | Out-Null

$cn = New-Object System.Data.SqlClient.SqlConnection $cs
$cn.Open()
try {
    $cmd = $cn.CreateCommand(); $cmd.CommandText = $query; $cmd.CommandTimeout = 600
    $r = $cmd.ExecuteReader(); $n = 0; $empty = 0
    $utf8 = New-Object System.Text.UTF8Encoding $false
    while ($r.Read()) {
        if ($r.IsDBNull(3)) { $empty++; continue }
        $name = ('{0}.{1}.{2}.sql' -f $r['sch'], $r['name'], $r['type_desc']) -replace '[\\/:*?"<>|]', '_'
        $header = "USE [$Database]`nGO`n/****** Object:  $($r['type_desc']) [$($r['sch'])].[$($r['name'])]    Script Date: $(Get-Date -Format 'dd.MM.yyyy HH:mm:ss') ******/`n"
        [IO.File]::WriteAllText((Join-Path $Out $name), $header + [string]$r['definition'], $utf8)
        $n++
    }
    $r.Close()

    # Дати створення / зміни об'єктів (у тексті модуля їх немає): за ними MCP обирає діючу з версій
    # X / X3 / X_old, якщо використання однакове. parse_sql.py читає _object_dates.tsv з папки -Out.
    $cmd.CommandText = $datesQuery
    $r = $cmd.ExecuteReader(); $rows = @("schema`tname`ttype`tcreate_date`tmodify_date")
    while ($r.Read()) {
        $rows += ('{0}`t{1}`t{2}`t{3:yyyy-MM-ddTHH:mm:ss}`t{4:yyyy-MM-ddTHH:mm:ss}' -f
                  $r['sch'], $r['name'], $r['type_desc'], $r['create_date'], $r['modify_date'])
    }
    $r.Close()
    [IO.File]::WriteAllLines((Join-Path $Out '_object_dates.tsv'), $rows, $utf8)
    "Дати об'єктів: $($rows.Count - 1) -> _object_dates.tsv"
} finally { $cn.Close() }
"Записано файлів: $n" + $(if ($empty) { "; без тексту (немає VIEW DEFINITION або зашифровані): $empty" } else { "" })
