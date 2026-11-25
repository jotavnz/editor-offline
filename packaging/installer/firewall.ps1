# BMEdit firewall rules (outbound BLOCK) for the programs shipped inside the install folder.
# Called by the installer (elevated) and by the uninstaller.  Usage:
#   firewall.ps1 -Action add|remove -InstallDir "<dir>" [-Prefix "BMEdit"]
# Rules are per PROGRAM (embedded python.exe, electron app exe, ffmpeg, ffprobe, deep-filter, whisper-cli).
# Exit code 0 = ok, 3 = not elevated (nothing changed), 4 = a rule could not be created.
param(
    [Parameter(Mandatory = $true)][ValidateSet('add', 'remove')][string]$Action,
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [string]$Prefix = 'BMEdit'
)
$ErrorActionPreference = 'Stop'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host '[firewall] not elevated: no rules changed'
    exit 3
}
$InstallDir = (Resolve-Path -LiteralPath $InstallDir).Path.TrimEnd('\')
$res = Join-Path $InstallDir 'resources'
$programs = [ordered]@{
    'python (engine)' = Join-Path $res 'python\python.exe'
    'ffmpeg'          = Join-Path $res 'bin\ffmpeg.exe'
    'ffprobe'         = Join-Path $res 'bin\ffprobe.exe'
    'deep-filter'     = Join-Path $res 'bin\deep-filter-0.5.6-x86_64-pc-windows-msvc.exe'
    'whisper-cli'     = Join-Path $res 'bin\whisper-vulkan\whisper-cli.exe'
}
# The Electron executable: any .exe in the install root except the uninstaller.
Get-ChildItem -LiteralPath $InstallDir -Filter '*.exe' -File | Where-Object { $_.Name -notmatch '^Uninstall' } | ForEach-Object { $programs["app ($($_.BaseName))"] = $_.FullName }
$failed = 0
foreach ($k in $programs.Keys) {
    $name = "$Prefix $k - no internet"
    Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    if ($Action -eq 'remove') { Write-Host "[removed] $name"; continue }
    if (-not (Test-Path -LiteralPath $programs[$k])) { Write-Host "[skip, missing] $($programs[$k])"; continue }
    try {
        New-NetFirewallRule -DisplayName $name -Group $Prefix -Direction Outbound -Program $programs[$k] -Action Block -Profile Any | Out-Null
        Write-Host "[ok] $name"
    } catch { Write-Host "[fail] $name : $($_.Exception.Message)"; $failed++ }
}
if ($failed) { exit 4 }
exit 0
