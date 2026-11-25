# BMEdit task 2.7: the steps that need an administrator. Job runs it from an administrator PowerShell:
#   powershell -ExecutionPolicy Bypass -File "<repo>\packaging\admin\ejecutar-como-administrador.ps1" -Sha256 <hash of the installer> [-DejarInstalado]
# What it does (nothing else):
#   0. Checks the installer before running it (security sign-off 2.7, I-5): exactly one dist\machine\BMEdit-Setup-*.exe, and its
#      SHA-256 must equal -Sha256 (the hash Claude reports after the build) or, without -Sha256, the line in SHA256SUMS.txt.
#   1. Per-machine acceptance on this PC: installs silently in C:\Program Files\BMEdit, then runs every check of the app and the
#      engine WITHOUT elevation (a temporary scheduled task as the logged-on user, removed at the end; I-6): hashes, packs, fuses,
#      the firewall group "BMEdit (sin internet)" (9 rules), the network canary, ProgramData\BMEdit read-only, a synthetic clip
#      edited end to end, the installed app opening, and the launch guard refusing DevTools and other debugging switches (I-4).
#      Then it UNINSTALLS and checks nothing is left. With -DejarInstalado it stops before uninstalling (daily use).
#   2. Windows Sandbox (no network): if the feature is on, the same acceptance inside a throwaway Sandbox. If it is off, it prints
#      the command to turn it on (needs a restart) and changes nothing.
# Results: <repo>\packaging\dist\aceptacion\<fecha>\ (resultado.json per run, consola.txt). The installer is silent.
param([string]$Sha256, [switch]$DejarInstalado, [switch]$SoloSandbox, [switch]$SinSandbox)
$env:PSModulePath = Join-Path $PSHOME 'Modules'   # I-2: no modules from the user's Documents folder
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$psExe = Join-Path $PSHOME 'powershell.exe'       # I-1: never by name
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host 'Abra PowerShell como administrador (clic derecho > Ejecutar como administrador) y vuelva a correr este archivo.' -ForegroundColor Red
    exit 3
}
$packaging = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$kit = Join-Path $packaging 'dist\machine'
$setups = @(Get-ChildItem $kit -Filter 'BMEdit-Setup-*.exe' -File -ErrorAction SilentlyContinue)
if ($setups.Count -ne 1) { Write-Host "Debe haber exactamente un BMEdit-Setup-*.exe en $kit (hay $($setups.Count))." -ForegroundColor Red; exit 2 }
$setup = $setups[0]

# I-5: the installer is not signed (Q-15), so UAC cannot tell a changed one apart. Check its hash before anything runs.
$got = (Get-FileHash $setup.FullName -Algorithm SHA256).Hash.ToLower()
if ($Sha256) {
    $want = $Sha256.Trim().ToLower(); $from = 'el parametro -Sha256'
} else {
    $line = Get-Content (Join-Path $kit 'SHA256SUMS.txt') -ErrorAction SilentlyContinue | Where-Object { $_ -match "^([0-9a-fA-F]{64})\s+\*?$([regex]::Escape($setup.Name))$" } | Select-Object -First 1
    if (-not $line -or $line -notmatch '^([0-9a-fA-F]{64})') { Write-Host 'No hay -Sha256 ni una linea para el instalador en SHA256SUMS.txt.' -ForegroundColor Red; exit 5 }
    $want = $Matches[1].ToLower(); $from = 'SHA256SUMS.txt (esta junto al instalador: mejor pase -Sha256 con el hash del informe)'
}
Write-Host "Instalador: $($setup.Name)`nSHA-256:    $got`nEsperado:   $want ($from)"
if ($got -ne $want) { Write-Host 'EL HASH NO COINCIDE: no se ejecuta nada.' -ForegroundColor Red; exit 5 }

$stamp = Get-Date -Format 'yyMMdd-HHmmss'
$out = Join-Path $packaging "dist\aceptacion\$stamp"
New-Item -ItemType Directory -Force $out | Out-Null
Start-Transcript -Path (Join-Path $out 'consola.txt') | Out-Null
$codes = [ordered]@{}
try {
    if (-not $SoloSandbox) {
        Write-Host "`n=== 1. Instalacion por maquina en esta PC ===" -ForegroundColor Cyan
        if (Test-Path (Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'BMEdit')) { Write-Host 'Ya hay un BMEdit en Program Files: desinstalelo primero (Configuracion > Aplicaciones).' -ForegroundColor Red; exit 4 }
        $args1 = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $packaging 'e2e\probar-instalado.ps1'), '-Mode', 'machine', '-Setup', $setup.FullName, '-WorkDir', (Join-Path $out 'esta-pc'))
        if ($DejarInstalado) { $args1 += '-KeepInstalled' }
        & $psExe @args1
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
            # Inside the throwaway Sandbox the checks run in the same (elevated) process: -Inline, and -NoUi (no DevTools at all).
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
    <Command>C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "&amp; '$inner\e2e\probar-instalado.ps1' -Mode machine -Inline -NoUi -Setup '$inner\kit\$($setup.Name)' -WorkDir '$inner\resultados\run' *&gt; '$inner\resultados\consola.txt'; Set-Content '$inner\resultados\TERMINADO.txt' `$LASTEXITCODE"</Command>
  </LogonCommand>
</Configuration>
"@ | Set-Content -Encoding UTF8 $wsb
            Write-Host "Abriendo Windows Sandbox. La prueba corre sola; cuando exista $sbOut\TERMINADO.txt puede cerrar la ventana del Sandbox."
            Start-Process ([Environment]::SystemDirectory + '\WindowsSandbox.exe') -ArgumentList "`"$wsb`""
            $t0 = Get-Date
            while (-not (Test-Path (Join-Path $sbOut 'TERMINADO.txt')) -and ((Get-Date) - $t0).TotalMinutes -lt 45) { Start-Sleep -Seconds 10 }
            $codes['sandbox'] = if (Test-Path (Join-Path $sbOut 'TERMINADO.txt')) { (Get-Content (Join-Path $sbOut 'TERMINADO.txt') -Raw).Trim() } else { 'sin terminar en 45 min' }
        }
    }

    Write-Host "`n=== Resumen ===" -ForegroundColor Cyan
    $codes.GetEnumerator() | ForEach-Object { Write-Host ("{0}: {1}" -f $_.Key, $(if ("$($_.Value)" -eq '0') { 'TODO OK' } else { "revisar ($($_.Value))" })) }
    Write-Host "Resultados en $out (avise a Claude para registrar la evidencia)."
} finally {
    Stop-Transcript | Out-Null
}
