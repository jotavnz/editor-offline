# Smoke test of the per-user TEST installer: install silently to a test folder, check the payload, launch the app, uninstall, check cleanup.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File packaging\test-install.ps1 -Setup <setup.exe> -Target <empty or new folder>
# Touches only -Target, the test shortcuts/registry of the (prueba) app id, and processes whose executable lives under -Target.
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Target, [string]$UpdaterDir, [string]$WorkDir, [int]$LaunchSeconds = 12)
$ErrorActionPreference = 'Stop'
function Step($m) { Write-Host "== $m" -ForegroundColor Cyan }
if (Test-Path $Target) { throw "Target already exists: $Target (choose a new folder)" }

Step "install /S"
$p = Start-Process -FilePath $Setup -ArgumentList "/S", "/currentuser", "/D=$Target" -PassThru -Wait
"installer exit code: $($p.ExitCode)"
if (-not (Test-Path "$Target\resources\python\python.exe")) { throw 'embedded python missing after install' }
Get-ChildItem $Target -Directory | Select-Object -ExpandProperty Name | Out-String | Write-Host
$size = (Get-ChildItem $Target -Recurse -File | Measure-Object Length -Sum).Sum
"installed size: {0:N0} MB" -f ($size / 1MB)

Step "payload hashes vs motor/tools.json"
$tools = Get-Content "$Target\resources\motor\tools.json" -Raw | ConvertFrom-Json
foreach ($k in 'ffmpeg', 'ffprobe') {
    $h = (Get-FileHash "$Target\resources\bin\$k.exe" -Algorithm SHA256).Hash.ToLower()
    "{0}: {1}" -f $k, $(if ($h -eq $tools.$k.sha256) { 'hash OK' } else { "MISMATCH $h" })
}

Step "engine runs with the embedded python (no venv)"
$env:BMEDIT_FFMPEG = "$Target\resources\bin\ffmpeg.exe"
& "$Target\resources\python\python.exe" -I "$Target\resources\motor\bmedit_cli.py" --help 2>&1 | Select-Object -First 3
"engine --help exit code: $LASTEXITCODE"
Remove-Item Env:BMEDIT_FFMPEG

if ($UpdaterDir -and $WorkDir) {
    Step "updater against local fake releases (no network)"
    $upd = Join-Path $UpdaterDir 'bmedit_update.py'
    $mk = Join-Path $UpdaterDir 'make_fake_release.py'
    $pyE = Join-Path $Target 'resources\python\python.exe'
    $motor = Join-Path $Target 'resources\motor'
    $bad = Join-Path $WorkDir 'rel-bad'
    $good = Join-Path $WorkDir 'rel-good'
    New-Item -ItemType Directory -Force $WorkDir | Out-Null
    python -I $mk --motor $motor --out $bad --bad-engine | Out-Null
    python -I $mk --motor $motor --out $good | Out-Null
    & $pyE -I $upd apply --install $Target --source "folder:$bad" --signers (Join-Path $bad 'allowed_signers')
    "bad engine: exit $LASTEXITCODE (4 expected = health check failed, rolled back); VERSION.txt present: $(Test-Path (Join-Path $motor 'VERSION.txt')) (False expected)"
    & $pyE -I $upd apply --install $Target --source "folder:$good" --signers (Join-Path $good 'allowed_signers')
    "good release: exit $LASTEXITCODE (0 expected); VERSION.txt = $(Get-Content (Join-Path $motor 'VERSION.txt') -ErrorAction SilentlyContinue); pack file present: $(Test-Path (Join-Path $Target 'packs\demo\README.txt'))"
    & $pyE -I $upd rollback --install $Target
    "after rollback: VERSION.txt present: $(Test-Path (Join-Path $motor 'VERSION.txt')) (False expected)"
    & $pyE -I $upd check --install $Target --source "folder:$good" --signers (Join-Path $bad 'allowed_signers')
    "good release checked with the WRONG signers file (other throwaway key): exit $LASTEXITCODE (3 expected = signature refused)"
}

Step "firewall rules (BMEdit-TEST prefix)"
Get-NetFirewallRule -DisplayName 'BMEdit-TEST*' -ErrorAction SilentlyContinue | Select-Object DisplayName, Enabled, Action | Format-Table -AutoSize | Out-String | Write-Host
"(rules present: $((Get-NetFirewallRule -DisplayName 'BMEdit-TEST*' -ErrorAction SilentlyContinue | Measure-Object).Count)  -> 0 expected when the installer was not elevated)"

Step "launch the app $LaunchSeconds s"
$exe = Get-ChildItem $Target -Filter '*.exe' -File | Where-Object { $_.Name -notmatch '^Uninstall' } | Select-Object -First 1
$app = Start-Process -FilePath $exe.FullName -PassThru
Start-Sleep -Seconds $LaunchSeconds
$under = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($Target, [StringComparison]::OrdinalIgnoreCase) }
$under | Select-Object ProcessId, Name, @{n = 'Path'; e = { $_.ExecutablePath.Substring($Target.Length) } } | Format-Table -AutoSize | Out-String | Write-Host
"python engine child running: $([bool]($under | Where-Object { $_.Name -eq 'python.exe' }))"
$under | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

Step "uninstall /S"
$un = Get-ChildItem $Target -Filter 'Uninstall*.exe' | Select-Object -First 1
Start-Process -FilePath $un.FullName -ArgumentList "/S", "/currentuser" -Wait
$t0 = Get-Date
while ((Test-Path $Target) -and ((Get-Date) - $t0).TotalSeconds -lt 90) { Start-Sleep -Seconds 2 }  # the uninstaller relaunches itself from %TEMP%
"target folder after uninstall: $(if (Test-Path $Target) { 'STILL THERE: ' + ((Get-ChildItem $Target -Recurse -File | Measure-Object).Count) + ' files' } else { 'removed' })"
"test firewall rules left: $((Get-NetFirewallRule -DisplayName 'BMEdit-TEST*' -ErrorAction SilentlyContinue | Measure-Object).Count)"
