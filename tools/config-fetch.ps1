<#
.SYNOPSIS
  Забирає файли вивантаження конфігурації 1С з MCP-сервера 1c-rag у локальний кеш і друкує шлях.
  Вміст файлів не проходить через модель: скіл отримує лише шлях і далі працює з диском.

.DESCRIPTION
  Кеш віддзеркалює структуру вивантаження (Catalogs\..., Documents\..., Configuration.xml), тож друкований
  корінь кешу можна одразу передавати скриптам як -ConfigPath. Кеш очищується, коли на сервері змінюється
  відбиток вивантаження (GET /config/manifest?summary=1).

  Кеш лежить у папці cache всередині проекту: <корінь проекту>\cache\<Ім'я конфігурації>.
  Корінь проекту - найближча від поточного каталогу вгору папка з .git або .claude (інакше поточний каталог).
  У cache створюється .gitignore з "*", тож кеш не потрапляє в git. Інша папка - -CacheRoot або RAG_FILES_CACHE.

  Виводить один рядок:
    -Object / -All  -> корінь кешу (для -ConfigPath)
    -Path           -> повний шлях до файлу в кеші

.EXAMPLE
  $cfg = powershell -NoProfile -File config-fetch.ps1 -Object "Справочник.Номенклатура"
  powershell -NoProfile -File meta-info.ps1 -ConfigPath $cfg ...

.EXAMPLE
  powershell -NoProfile -File config-fetch.ps1 -Path "Catalogs/Адреса/Forms/ФормаСписка/Ext/Form.bin"

.EXAMPLE
  powershell -NoProfile -File config-fetch.ps1 -All     # уся конфігурація (наприклад, для load-config)
#>
[CmdletBinding(DefaultParameterSetName = 'Object')]
param(
    [Parameter(ParameterSetName = 'Object', Mandatory = $true, Position = 0)]
    [string[]]$Object,
    [Parameter(ParameterSetName = 'Path', Mandatory = $true)]
    [string[]]$Path,
    [Parameter(ParameterSetName = 'All', Mandatory = $true)]
    [switch]$All,
    [string]$Server = $(if ($env:RAG_FILES_URL) { $env:RAG_FILES_URL } else { 'http://localhost:9000' }),
    [string]$Token = $env:RAG_FILES_TOKEN,
    [string]$CacheRoot = $env:RAG_FILES_CACHE,
    [switch]$Refresh
)

# Корінь проекту: найближча вгору папка з .git або .claude, інакше поточний каталог
function Get-ProjectRoot {
    $start = (Get-Location).ProviderPath
    $dir = $start
    while ($dir) {
        if ((Test-Path -LiteralPath (Join-Path $dir '.git')) -or (Test-Path -LiteralPath (Join-Path $dir '.claude'))) {
            return $dir
        }
        $parent = Split-Path $dir -Parent
        if (-not $parent -or $parent -eq $dir) { break }
        $dir = $parent
    }
    return $start
}
if (-not $CacheRoot) { $CacheRoot = Join-Path (Get-ProjectRoot) 'cache' }

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.IO.Compression.FileSystem
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Server = $Server.TrimEnd('/')
# powershell -File передає список як один рядок "А,Б" - розбиваємо
if ($Object) { $Object = @($Object | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
if ($Path) { $Path = @($Path | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
$headers = @{}
if ($Token) { $headers['X-Files-Token'] = $Token }

function Invoke-Get([string]$url, [string]$outFile) {
    try {
        if ($outFile) {
            Invoke-WebRequest -Uri $url -Headers $headers -UseBasicParsing -OutFile $outFile | Out-Null
        } else {
            $r = Invoke-WebRequest -Uri $url -Headers $headers -UseBasicParsing
            # Content у PS 5.1 декодується за заголовком; беремо сирі байти й читаємо як UTF-8
            $bytes = $r.RawContentStream.ToArray()
            return [Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json
        }
    } catch {
        $msg = $_.Exception.Message
        # Тіло відповіді з {"error": ...}. Зазвичай PS 5.1 уже декодує його як UTF-8 (кирилиця - символи > 0xFF);
        # якщо ж текст прочитано як Latin-1 (UTF-8 байти розсипались на символи 0x80-0xFF) - перекодовуємо.
        # Перекодовувати правильний текст не можна: символи > 0xFF у Latin-1 стають '?'.
        if ($_.ErrorDetails -and $_.ErrorDetails.Message) {
            try {
                $raw = $_.ErrorDetails.Message
                $candidates = @($raw)
                if (-not ($raw.ToCharArray() | Where-Object { [int]$_ -gt 0xFF } | Select-Object -First 1)) {
                    $candidates = @([Text.Encoding]::UTF8.GetString([Text.Encoding]::GetEncoding(28591).GetBytes($raw)), $raw)
                }
                foreach ($txt in $candidates) {
                    try { $body = $txt | ConvertFrom-Json; if ($body.error) { $msg = $body.error; break } } catch {}
                }
            } catch {}
        }
        # stderr - у UTF-8 (OutputEncoding вище), як і stdout
        [Console]::Error.WriteLine("config-fetch: $msg ($([uri]::UnescapeDataString($url)))")
        exit 1
    }
}

function Expand-Zip([string]$zipFile, [string]$dest) {
    $zip = [IO.Compression.ZipFile]::OpenRead($zipFile)
    try {
        foreach ($e in $zip.Entries) {
            if (-not $e.Name) { continue }
            $target = Join-Path $dest ($e.FullName -replace '/', '\')
            $dir = Split-Path $target -Parent
            if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $target, $true)
        }
    } finally { $zip.Dispose() }
}

# --- Версія вивантаження на сервері і кеш під неї
$m = Invoke-Get "$Server/config/manifest?summary=1"
# Кеш не потрапляє в git проекту, навіть якщо в його .gitignore немає cache/
New-Item -ItemType Directory -Force -Path $CacheRoot | Out-Null
$ignore = Join-Path $CacheRoot '.gitignore'
if (-not (Test-Path -LiteralPath $ignore)) { Set-Content -LiteralPath $ignore -Value '*' -Encoding ASCII }
$cache = Join-Path $CacheRoot $m.config
$marks = Join-Path $cache '.fetched'
$fpFile = Join-Path $cache '.fingerprint'
$cachedFp = if (Test-Path -LiteralPath $fpFile) { (Get-Content -LiteralPath $fpFile -Raw).Trim() } else { '' }
if ($Refresh -or $cachedFp -ne $m.fingerprint) {
    if (Test-Path -LiteralPath $cache) { Remove-Item -LiteralPath $cache -Recurse -Force }
}
New-Item -ItemType Directory -Force -Path $marks | Out-Null
Set-Content -LiteralPath $fpFile -Value $m.fingerprint -Encoding ASCII

function Get-Part([string]$key, [string]$query) {
    $mark = Join-Path $marks (([BitConverter]::ToString(
        [Security.Cryptography.SHA1]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($key)))) -replace '-', '')
    if (Test-Path -LiteralPath $mark) { return }
    $tmp = [IO.Path]::GetTempFileName()
    try {
        Invoke-Get "$Server/config/zip$query" $tmp
        Expand-Zip $tmp $cache
    } finally { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
    Set-Content -LiteralPath $mark -Value $key -Encoding UTF8
}

switch ($PSCmdlet.ParameterSetName) {
    'All' {
        Get-Part '*all*' ''
        Write-Output $cache
    }
    'Object' {
        foreach ($o in $Object) {
            Get-Part "object:$o" ("?object=" + [uri]::EscapeDataString($o))
        }
        Write-Output $cache
    }
    'Path' {
        foreach ($p in $Path) {
            $rel = ($p -replace '\\', '/').TrimStart('/')
            $target = Join-Path $cache ($rel -replace '/', '\')
            if (-not (Test-Path -LiteralPath $target)) {
                $dir = Split-Path $target -Parent
                New-Item -ItemType Directory -Force -Path $dir | Out-Null
                $url = "$Server/config/file/" + (($rel -split '/' | ForEach-Object { [uri]::EscapeDataString($_) }) -join '/')
                Invoke-Get $url $target
            }
            Write-Output $target
        }
    }
}
