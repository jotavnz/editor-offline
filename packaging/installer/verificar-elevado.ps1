# I-3 (security sign-off 2.7). The installer writes this file into <install>\resources\installer from strings compiled into the
# installer itself, then runs it elevated BEFORE the first elevated step (firewall.ps1, packs.py). electron-builder unpacks the app
# into the user's %TEMP% before copying it to the admin-only install folder, so what arrived there could have been changed on the
# way. Every file under resources\installer and resources\python must match installer\elevado.sha256, and that manifest must
# match -ManifestSha256, which is compiled into the installer. No extra file, no missing file, no link or junction.
# Only .NET and the PowerShell language: no cmdlet that autoloads a module (I-2), PSModulePath pinned anyway.
#   verificar-elevado.ps1 -Resources <install>\resources -ManifestSha256 <hex>
# Exit codes: 0 everything matches, 7 something does not match (nothing elevated must run).
param(
    [Parameter(Mandatory = $true)][string]$Resources,
    [Parameter(Mandatory = $true)][string]$ManifestSha256
)
$env:PSModulePath = Join-Path $PSHOME 'Modules'
$ErrorActionPreference = 'Stop'

function Sha([string]$path) {
    $stream = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    try {
        $sha = [Security.Cryptography.SHA256]::Create()
        return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant()
    } finally { $stream.Dispose() }
}
function Fail([string]$why) {
    [Console]::Out.WriteLine("[verificacion] NO coincide: $why")
    exit 7
}
$reparse = [IO.FileAttributes]::ReparsePoint

try {
    $res = [IO.Path]::GetFullPath($Resources).TrimEnd('\')
    $manifest = $res + '\installer\elevado.sha256'
    if (-not [IO.File]::Exists($manifest)) { Fail 'falta installer\elevado.sha256' }
    if (([IO.File]::GetAttributes($manifest) -band $reparse) -ne 0) { Fail 'el manifiesto es un enlace' }
    if ((Sha $manifest) -ne $ManifestSha256.ToLowerInvariant()) { Fail 'el manifiesto no es el que fija el instalador' }
    $want = @{}
    foreach ($line in [IO.File]::ReadAllLines($manifest)) {
        if ($line -notmatch '^([0-9a-f]{64})  ((?:installer|python)\\[^:*?"<>|]+)$') { Fail "linea no valida en el manifiesto: $line" }
        $want[$Matches[2]] = $Matches[1]
    }
    $skip = @('installer\elevado.sha256', 'installer\verificar-elevado.ps1')
    $seen = 0
    foreach ($top in 'installer', 'python') {
        $dir = New-Object IO.DirectoryInfo ($res + '\' + $top)
        if (-not $dir.Exists) { Fail "falta $top" }
        if (($dir.Attributes -band $reparse) -ne 0) { Fail "$top es un enlace" }
        foreach ($d in $dir.EnumerateDirectories('*', [IO.SearchOption]::AllDirectories)) {
            if (($d.Attributes -band $reparse) -ne 0) { Fail "enlace o union: $($d.FullName)" }
        }
        foreach ($f in $dir.EnumerateFiles('*', [IO.SearchOption]::AllDirectories)) {
            if (($f.Attributes -band $reparse) -ne 0) { Fail "enlace: $($f.FullName)" }
            $rel = $f.FullName.Substring($res.Length + 1)
            if ($skip -contains $rel) { continue }
            if (-not $want.ContainsKey($rel)) { Fail "archivo de mas: $rel" }
            if ((Sha $f.FullName) -ne $want[$rel]) { Fail "cambiado: $rel" }
            $seen++
        }
    }
    if ($seen -ne $want.Count) { Fail "faltan $($want.Count - $seen) archivos" }
} catch {
    Fail $_.Exception.Message
}
[Console]::Out.WriteLine("[verificacion] $seen archivos coinciden con el manifiesto")
exit 0
