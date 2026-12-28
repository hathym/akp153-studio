@echo off
setlocal
set "AKP153_STOP_DIR=%~dp0"
set "AKP153_STOP_PORT=8765"

if /i "%~1"=="--port" (
  if not "%~2"=="" set "AKP153_STOP_PORT=%~2"
) else if not "%~1"=="" (
  set "AKP153_STOP_PORT=%~1"
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$port = 0; if (-not [int]::TryParse($env:AKP153_STOP_PORT, [ref]$port) -or $port -lt 1 -or $port -gt 65535) { [Console]::Error.WriteLine('Invalid port: ' + $env:AKP153_STOP_PORT); exit 1 }" ^
  "$ErrorActionPreference = 'SilentlyContinue';" ^
  "$dir = (Resolve-Path -LiteralPath $env:AKP153_STOP_DIR).Path.TrimEnd('\');" ^
  "$pids = New-Object System.Collections.Generic.HashSet[int];" ^
  "Get-CimInstance Win32_Process | ForEach-Object {" ^
  "  $n = ($_.Name -as [string]).ToLower();" ^
  "  $cmd = ($_.CommandLine -as [string]);" ^
  "  if ($n -eq 'akp153studio.exe') { [void]$pids.Add([int]$_.ProcessId) }" ^
  "  elseif (($n -in @('python.exe','pythonw.exe','py.exe')) -and $cmd -match '(^|[\s\x22''/\\])run\.py(\s|$|\x22|'')' -and ($cmd.IndexOf($dir, [System.StringComparison]::OrdinalIgnoreCase) -ge 0)) { [void]$pids.Add([int]$_.ProcessId) }" ^
  "};" ^
  "$conns = Get-NetTCPConnection -LocalPort $port -State Listen;" ^
  "foreach ($c in $conns) {" ^
  "  $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $c.OwningProcess);" ^
  "  if ($p) {" ^
  "    $pn = ($p.Name -as [string]).ToLower();" ^
  "    $pcmd = ($p.CommandLine -as [string]);" ^
  "    if ($pn -eq 'akp153studio.exe' -or (($pn -in @('python.exe','pythonw.exe','py.exe')) -and $pcmd -match 'run\.py')) {" ^
  "      [void]$pids.Add([int]$p.ProcessId);" ^
  "    }" ^
  "  }" ^
  "};" ^
  "if ($pids.Count -eq 0) { Write-Host ('AKP153 Studio is not running (checked port ' + $port + ').'); exit 0 }" ^
  "foreach ($id in $pids) {" ^
  "  Write-Host ('Stopping AKP153 Studio (PID ' + $id + ')...');" ^
  "  & taskkill /PID $id /T *> $null;" ^
  "  $deadline = (Get-Date).AddSeconds(3);" ^
  "  while ((Get-Date) -lt $deadline -and (Get-Process -Id $id)) { Start-Sleep -Milliseconds 150 }" ^
  "  if (Get-Process -Id $id) {" ^
  "    & taskkill /PID $id /T /F *> $null;" ^
  "  }" ^
  "}" ^
  "Write-Host 'AKP153 Studio stopped.';" ^
  "exit 0"

exit /b %errorlevel%
