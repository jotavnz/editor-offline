# BMEdit task 2.7: the steps that need an administrator. Job runs this ONCE, from an administrator PowerShell:
#   powershell -ExecutionPolicy Bypass -File "<repo>\packaging\admin\ejecutar-como-administrador.ps1"
# What it does (nothing else):
#   1. Per-machine acceptance on this PC: installs dist\machine\BMEdit-Setup-<v>.exe silently in C:\Program Files\BMEdit, checks the
#      firewall group "BMEdit (sin internet)" (9 rules), the network canary, ProgramData\BMEdit read-only, hashes, fuses, edits a
#      synthetic clip end to end with the installed engine, opens the installed app, then UNINSTALLS and checks nothing is left.
#      With -DejarInstalado it stops before uninstalling, so Job keeps BMEdit installed for daily use.
#   2. Windows Sandbox (no network): if the feature is on, starts the same acceptance inside a throwaway Sandbox. If it is off, it
#      prints the command to turn it on (needs a restart) and does not change anything.
# Results: <repo>\packaging\dist\aceptacion\<fecha>\ (resultado.json per run). No dialogs are expected; the installer is silent.
param([switch]$DejarInstalado, [switch]$SoloSandbox, [switch]$SinSandbox)
$ErrorActionPreference = 'Stop'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host 'Abra PowerShell como administrador (clic derecho > Ejecutar como administrador) y vuelva a correr este archivo.' -ForegroundColor Red
    exit 3
}
$packaging = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$kit = Join-Path $packaging 'dist\machine'
$setup = Get-ChildItem $kit -Filter 'BMEdit-Setup-*.exe' | Select-Object -First 1
if (-not $setup) { Write-Host "No hay instalador en $kit" -ForegroundColor Red; exit 2 }
$stamp = Get-Date -Format 'yyMMdd-HHmmss'
$out = Join-Path $packaging "dist\aceptacion\$stamp"
New-Item -ItemType Directory -Force $out | Out-Null
$codes = [ordered]@{}

if (-not $SoloSandbox) {
    Write-Host "`n=== 1. Instalacion por maquina en esta PC ===" -ForegroundColor Cyan
    if (Test-Path (Join-Path $env:ProgramFiles 'BMEdit')) { Write-Host 'Ya hay un BMEdit en Program Files: desinstalelo primero (Configuracion > Aplicaciones).' -ForegroundColor Red; exit 4 }
    $args1 = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $packaging 'e2e\probar-instalado.ps1'), '-Mode', 'machine', '-Setup', $setup.FullName, '-WorkDir', (Join-Path $out 'esta-pc'))
    if ($DejarInstalado) { $args1 += '-KeepInstalled' }
    & powershell @args1
    $codes['esta-pc'] = $LASTEXITCODE
}

if (-not $SinSandbox) {
    Write-Host "`n=== 2. Windows Sandbox sin red ===" -ForegroundColor Cyan
    $feature = Get-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -ErrorAction SilentlyContinue
    if (-not $feature -or $feature.State -ne 'Enabled') {
        Write-Host 'Windows Sandbox NO esta activado. Para activarlo (pide reiniciar la PC):' -ForegroundColor Yellow
        Write-Host '    Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All' -ForegroundColor Yellow
        Write-Host 'Despues de reiniciar, vuelva a correr este archivo con -SoloSandbox.' -ForegroundColor Yellow
        $codes['sandbox'] = 'no activado'
    } else {
        $sbOut = Join-Path $out 'sandbox'
        New-Item -ItemType Directory -Force $sbOut | Out-Null
        $wsb = Join-Path $out 'bmedit-aceptacion.wsb'
        $inner = 'C:\Users\WDAGUtilityAccount\Desktop'
        @"
<Configuration>
  <Networking>Disable</Networking>
  <vGPU>Disable</vGPU>
  <ClipboardRedirection>Disable</ClipboardRedirection>
  <PrinterRedirection>Disable</PrinterRedirection>
  <MappedFolders>
    <MappedFolder><HostFolder>$kit</HostFolder><SandboxFolder>$inner\kit</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$(Join-Path $packaging 'e2e')</HostFolder><SandboxFolder>$inner\e2e</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$sbOut</HostFolder><SandboxFolder>$inner\resultados</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>powershell -NoProfile -ExecutionPolicy Bypass -Command "&amp; '$inner\e2e\probar-instalado.ps1' -Mode machine -NoUi -Setup '$inner\kit\$($setup.Name)' -WorkDir '$inner\resultados\run' *&gt; '$inner\resultados\consola.txt'; Set-Content '$inner\resultados\TERMINADO.txt' `$LASTEXITCODE"</Command>
  </LogonCommand>
</Configuration>
"@ | Set-Content -Encoding UTF8 $wsb
        Write-Host "Abriendo Windows Sandbox. La prueba corre sola; cuando exista $sbOut\TERMINADO.txt puede cerrar la ventana del Sandbox."
        Start-Process (Join-Path $env:WINDIR 'System32\WindowsSandbox.exe') -ArgumentList "`"$wsb`""
        $t0 = Get-Date
        while (-not (Test-Path (Join-Path $sbOut 'TERMINADO.txt')) -and ((Get-Date) - $t0).TotalMinutes -lt 45) { Start-Sleep -Seconds 10 }
        $codes['sandbox'] = if (Test-Path (Join-Path $sbOut 'TERMINADO.txt')) { (Get-Content (Join-Path $sbOut 'TERMINADO.txt') -Raw).Trim() } else { 'sin terminar en 45 min' }
    }
}

Write-Host "`n=== Resumen ===" -ForegroundColor Cyan
$codes.GetEnumerator() | ForEach-Object { Write-Host ("{0}: {1}" -f $_.Key, $(if ("$($_.Value)" -eq '0') { 'TODO OK' } else { "revisar ($($_.Value))" })) }
Write-Host "Resultados en $out (envie esa carpeta a Claude para registrar la evidencia)."
