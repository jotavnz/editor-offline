# BMEdit firewall rule group (outbound BLOCK, one rule per shipped program). ADR-017, task 2.7, security sign-off Q-2/Q-5.
# The elevated installer runs the copy inside the install folder ON PURPOSE: per-machine that folder is fixed to %ProgramFiles%\BMEdit
# (admin-only, Q-2). Do not move it to $PLUGINSDIR: that lives in the user's %TEMP%, writable by the same user's unelevated processes.
#   firewall.ps1 -Action add|remove|verify|list -InstallDir "<dir>" [-Group "BMEdit (sin internet)"]
#   add     (admin) replaces the group's rules; every program must exist and every rule must be created, otherwise exit 4.
#           For the real group the install folder must be "%ProgramFiles%\BMEdit" (fixed, admin-only).
#   remove  (admin) removes the rules of the group (only that group).
#   verify  (no admin needed) checks each rule: enabled, outbound, block, exact program path. Exit 5 if anything is off.
#   list    prints the expected programs as JSON.
# Exit codes: 0 ok, 3 not elevated (nothing changed), 4 a rule could not be created, 5 verify found a problem, 6 bad install dir.
# The updater (when it ships) is deliberately NOT in this list: it is the only program allowed online, and only when Job opens it.
param(
    [Parameter(Mandatory = $true)][ValidateSet('add', 'remove', 'verify', 'list')][string]$Action,
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [ValidateSet('BMEdit (sin internet)', 'BMEdit-TEST (sin internet)')][string]$Group = 'BMEdit (sin internet)'
)
$ErrorActionPreference = 'Stop'
$InstallDir = [IO.Path]::GetFullPath($InstallDir).TrimEnd('\')
$res = Join-Path $InstallDir 'resources'
$programs = [ordered]@{
    'BMEdit'      = Join-Path $InstallDir 'BMEdit.exe'
    'python'      = Join-Path $res 'python\python.exe'
    'pythonw'     = Join-Path $res 'python\pythonw.exe'
    'ffmpeg'      = Join-Path $res 'bin\ffmpeg.exe'
    'ffprobe'     = Join-Path $res 'bin\ffprobe.exe'
    'deep-filter' = Join-Path $res 'bin\deep-filter-0.5.6-x86_64-pc-windows-msvc.exe'
    'whisper-cli' = Join-Path $res 'bin\whisper-vulkan\whisper-cli.exe'
    'realesrgan'  = Join-Path $res 'bin\realesrgan\realesrgan-ncnn-vulkan.exe'
    'rife'        = Join-Path $res 'bin\rife\rife-ncnn-vulkan.exe'
}
function RuleName($k) { "$Group - $k" }

if ($Action -eq 'list') { $programs | ConvertTo-Json; exit 0 }

if ($Action -eq 'verify') {
    $bad = 0
    $rules = @(Get-NetFirewallRule -Group $Group -ErrorAction SilentlyContinue)
    foreach ($k in $programs.Keys) {
        $r = $rules | Where-Object { $_.DisplayName -eq (RuleName $k) } | Select-Object -First 1
        if (-not $r) { Write-Host "[falta] $(RuleName $k)"; $bad++; continue }
        $prog = ($r | Get-NetFirewallApplicationFilter).Program
        $ok = ("$($r.Enabled)" -eq 'True') -and ("$($r.Direction)" -eq 'Outbound') -and ("$($r.Action)" -eq 'Block') -and ($prog -ieq $programs[$k])
        if ($ok) { Write-Host "[ok] $(RuleName $k)" } else { Write-Host "[mal] $(RuleName $k): enabled=$($r.Enabled) dir=$($r.Direction) action=$($r.Action) program=$prog"; $bad++ }
    }
    $names = @($programs.Keys | ForEach-Object { RuleName $_ })
    foreach ($x in @($rules | Where-Object { $names -notcontains $_.DisplayName })) { Write-Host "[sobra] $($x.DisplayName)" }
    if ($bad) { exit 5 }
    exit 0
}

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host '[firewall] sin permisos de administrador: no se cambio ninguna regla'
    exit 3
}

if ($Action -eq 'remove') {
    Get-NetFirewallRule -Group $Group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Write-Host "[quitado] grupo $Group"
    exit 0
}

# add
if ($Group -eq 'BMEdit (sin internet)') {
    $fixed = [IO.Path]::GetFullPath((Join-Path $env:ProgramFiles 'BMEdit')).TrimEnd('\')
    if ($InstallDir -ine $fixed) { Write-Host "[error] la instalacion por maquina debe estar en $fixed (esta en $InstallDir)"; exit 6 }
}
Get-NetFirewallRule -Group $Group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
$failed = 0
foreach ($k in $programs.Keys) {
    if (-not (Test-Path -LiteralPath $programs[$k] -PathType Leaf)) { Write-Host "[falta el programa] $($programs[$k])"; $failed++; continue }
    try {
        New-NetFirewallRule -DisplayName (RuleName $k) -Group $Group -Direction Outbound -Program $programs[$k] -Action Block -Profile Any -Enabled True | Out-Null
        Write-Host "[ok] $(RuleName $k)"
    } catch { Write-Host "[error] $(RuleName $k): $($_.Exception.Message)"; $failed++ }
}
if ($failed) { exit 4 }
exit 0
