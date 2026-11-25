# End-to-end test of the INSTALLED build (task 2.7). Same script for the three places it runs:
#   per-user TEST build on the dev PC (no admin):   -Mode user    -Setup dist\user\BMEdit-PRUEBA-usuario-<v>.exe -Target <new short folder>
#   per-machine build, Job as administrator:        -Mode machine -Setup dist\machine\BMEdit-Setup-<v>.exe
#   Windows Sandbox without network (admin inside): -Mode machine -Setup <mapped folder>\BMEdit-Setup-<v>.exe -NoUi (if no Node there)
# Steps: install silently -> layout, BUILD.json, hashes (python.exe vs pins, every tool vs tools.json) -> packs verified -> fuses ->
# firewall group verified + network canary (machine) -> data folder read-only (machine) -> engine edits a synthetic clip end to end
# with the installed python, ffmpeg and models, then exports -> the installed app shows it (UI over DevTools) -> uninstall ->
# nothing left outside what is expected, the real %LOCALAPPDATA%\bmedit and the workspace untouched.
# Writes <WorkDir>\resultado.json. Exit 0 only when every check passed.
param(
    [Parameter(Mandatory)][ValidateSet('user', 'machine')][string]$Mode,
    [Parameter(Mandatory)][string]$Setup,
    [string]$Target,
    [Parameter(Mandatory)][string]$WorkDir,
    [switch]$NoUi,
    [switch]$KeepInstalled
)
$ErrorActionPreference = 'Stop'
$results = [ordered]@{ mode = $Mode; setup = (Split-Path $Setup -Leaf); started = (Get-Date).ToString('s'); checks = [ordered]@{}; info = [ordered]@{} }
function Check($name, [bool]$ok, $detail = '') {
    $results.checks[$name] = [ordered]@{ ok = $ok; detail = "$detail" }
    $c = if ($ok) { 'Green' } else { 'Red' }
    Write-Host ("{0} {1} {2}" -f $(if ($ok) { '[OK]  ' } else { '[FALLA]' }), $name, $detail) -ForegroundColor $c
}
function Step($m) { Write-Host "== $m" -ForegroundColor Cyan }
# PowerShell 5.1 turns each stderr line of a redirected native command into an error record; with 'Stop' the first log line
# would abort the run. Native calls run with 'Continue' and are judged by $LASTEXITCODE.
function Native([scriptblock]$b) { $ErrorActionPreference = 'Continue'; & $b | ForEach-Object { "$_" } }
function Save { $results.finished = (Get-Date).ToString('s'); $results | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 (Join-Path $WorkDir 'resultado.json') }
function Fingerprint($dir) {
    if (-not (Test-Path $dir)) { return '' }
    (Get-ChildItem $dir -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\(venv|wheelhouse)\\' } |
        Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" }) -join "`n"
}

if (Test-Path $WorkDir) { throw "WorkDir ya existe: $WorkDir (use una carpeta nueva)" }
New-Item -ItemType Directory $WorkDir | Out-Null
$Setup = (Resolve-Path $Setup).Path
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($Mode -eq 'machine') {
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'El modo machine necesita una consola de administrador' }
    $Target = Join-Path $env:ProgramFiles 'BMEdit'
    $data = Join-Path $env:ProgramData 'BMEdit'
    $group = 'BMEdit (sin internet)'
    $uninstallName = 'Uninstall BMEdit.exe'
    $installArgs = @('/S', '/allusers')
} else {
    if (-not $Target) { throw '-Target es obligatorio en modo user' }
    if (Test-Path $Target) { throw "Target ya existe: $Target" }
    $data = Join-Path $Target 'data'
    $group = 'BMEdit-TEST (sin internet)'
    $uninstallName = 'Uninstall BMEdit.exe'   # electron-builder names it after the executable
    $installArgs = @('/S', '/currentuser', "/D=$Target")
}
$res = Join-Path $Target 'resources'
$py = Join-Path $res 'python\python.exe'
$realHome = Join-Path $env:LOCALAPPDATA 'bmedit'
$before = Fingerprint $realHome
$preexisting = Test-Path $Target

# A workspace like Job's, outside the install: the engine writes the project here; uninstall must leave it alone.
$ws = Join-Path $WorkDir 'espacio'
New-Item -ItemType Directory -Force (Join-Path $ws 'clientes\cliente-demo') | Out-Null
$home2 = Join-Path $WorkDir 'home'
New-Item -ItemType Directory $home2 | Out-Null
# UTF-8 WITHOUT BOM (Set-Content -Encoding UTF8 adds one in PowerShell 5.1 and the engine would not read the file)
[IO.File]::WriteAllText((Join-Path $home2 'workspaces.json'), (@{ workspaces = @(@{ id = 'prueba'; kind = 'agency'; root = $ws; label = 'Prueba instalada' }) } | ConvertTo-Json -Depth 4), (New-Object Text.UTF8Encoding $false))

try {
    Step 'instalar en silencio'
    $t0 = Get-Date
    $p = Start-Process -FilePath $Setup -ArgumentList $installArgs -PassThru -Wait
    $results.info.install_seconds = [int]((Get-Date) - $t0).TotalSeconds
    Check 'instalador termina con codigo 0' ($p.ExitCode -eq 0) "codigo $($p.ExitCode), $($results.info.install_seconds) s"
    Check 'carpeta de instalacion' (Test-Path (Join-Path $Target 'BMEdit.exe')) $Target
    $size = (Get-ChildItem $Target -Recurse -File -Force | Measure-Object Length -Sum).Sum
    $dsize = (Get-ChildItem $data -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    $results.info.installed_mb = [math]::Round($size / 1MB)
    $results.info.data_mb = [math]::Round($dsize / 1MB)
    Write-Host ("instalado: {0:N0} MB en programa + {1:N0} MB de datos (modelos y biblioteca)" -f ($size / 1MB), ($dsize / 1MB))

    Step 'procedencia y hashes'
    $build = Get-Content (Join-Path $res 'BUILD.json') -Raw | ConvertFrom-Json
    $results.info.commit = $build.commit
    Check 'BUILD.json: arbol limpio' ([bool]$build.clean -or $Mode -eq 'user') "commit $($build.commit) clean=$($build.clean)"
    Check 'sin default_app.asar' (-not (Test-Path (Join-Path $res 'default_app.asar')))
    $pins = Get-Content (Join-Path $res 'installer\pins.json') -Raw | ConvertFrom-Json
    $h = (Get-FileHash $py -Algorithm SHA256).Hash.ToLower()
    Check 'python.exe embebido = pins.json' ($h -eq $pins.python.python_exe_sha256) $h
    $sig = Get-AuthenticodeSignature $py
    Check 'python.exe firmado por la PSF' ($sig.Status -eq 'Valid' -and $sig.SignerCertificate.Subject -like '*Python Software Foundation*') $sig.Status
    $tools = Get-Content (Join-Path $res 'motor\tools.json') -Raw | ConvertFrom-Json
    $expect = @{ 'ffmpeg.exe' = $tools.ffmpeg.sha256; 'ffprobe.exe' = $tools.ffprobe.sha256; ($tools.deep_filter.file) = $tools.deep_filter.sha256 }
    foreach ($k in 'whisper_cpp', 'realesrgan_ncnn', 'rife_ncnn') {
        foreach ($f in $tools.$k.files.PSObject.Properties) { $expect["$($tools.$k.dir)\$($f.Name -replace '/', '\')"] = $f.Value }
    }
    $bad = @($expect.Keys | Where-Object { (Get-FileHash (Join-Path $res "bin\$_") -Algorithm SHA256).Hash.ToLower() -ne $expect[$_].ToLower() })
    Check "herramientas = tools.json ($($expect.Count) archivos)" ($bad.Count -eq 0) ($bad -join ', ')
    Native { & $py -I -B (Join-Path $res 'installer\packs.py') verify --index (Join-Path $res 'installer\packs.json') --layout (Join-Path $res 'installer\layout.json') --install-dir $Target 2>&1 } | Write-Host
    Check 'componentes verificados (modelos y biblioteca)' ($LASTEXITCODE -eq 0) "codigo $LASTEXITCODE"

    Step 'fusibles de Electron'
    $node = Get-Command node -ErrorAction SilentlyContinue
    if ($node) {
        $fuses = Native { & node (Join-Path $here 'fuses.mjs') (Join-Path $Target 'BMEdit.exe') 2>&1 }
        $results.info.fuses = "$fuses"
        Check 'fusibles: RunAsNode off, OnlyLoadAppFromAsar on, integridad del asar on, inspect off' ($LASTEXITCODE -eq 0) "$fuses"
    } else { Check 'fusibles (sin Node en esta maquina: se comprueban en la PC de build)' $true 'omitido' }

    if ($Mode -eq 'machine') {
        Step 'firewall y canario'
        Native { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $res 'installer\firewall.ps1') -Action verify -InstallDir $Target -Group $group 2>&1 } | Write-Host
        Check "grupo de reglas '$group' completo" ($LASTEXITCODE -eq 0) "codigo $LASTEXITCODE"
        $canary = Native { & $py -I -B (Join-Path $here 'canario_red.py') 2>&1 }
        Check 'canario: el Python del motor no puede abrir una conexion (bloqueo del firewall, WSAEACCES)' ($LASTEXITCODE -eq 0) "$canary"
        $acl = Get-Acl $data
        $weak = @($acl.Access | Where-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value -in 'S-1-5-32-545', 'S-1-5-11', 'S-1-1-0' -and ($_.FileSystemRights.ToString() -match 'Write|Modify|FullControl|Delete|CreateFiles|AppendData') })
        Check 'ProgramData\BMEdit: solo lectura para usuarios, sin herencia' ($acl.AreAccessRulesProtected -and $weak.Count -eq 0) ($weak | ForEach-Object { "$($_.IdentityReference) $($_.FileSystemRights)" })
        $wrongOwner = @(Get-ChildItem $data -Recurse -Force | Where-Object { (Get-Acl $_.FullName).Owner -notmatch 'Administra|SYSTEM' } | Select-Object -First 3)
        Check 'ProgramData\BMEdit: propietario Administradores' ((Get-Acl $data).Owner -match 'Administra' -and $wrongOwner.Count -eq 0) (Get-Acl $data).Owner
    }

    Step 'motor instalado: editar un clip de punta a punta'
    $clipDir = Join-Path $WorkDir 'clip'
    New-Item -ItemType Directory $clipDir | Out-Null
    $wav = Join-Path $clipDir 'voz.wav'
    Add-Type -AssemblyName System.Speech
    $tts = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $es = $tts.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es-*' } | Select-Object -First 1
    if ($es) { $tts.SelectVoice($es.VoiceInfo.Name) }
    $results.info.voice = $tts.Voice.Name
    $tts.SetOutputToWaveFile($wav)
    $tts.Speak('Hola, bienvenidos a Barketing Media. Hoy vamos a hablar de como editar videos verticales para redes sociales. Primero grabamos con buena luz. ... Luego cortamos los silencios y las pausas largas. Despues agregamos subtitulos palabra por palabra. Al final exportamos el video con el volumen correcto. Si te gusto, siguenos para mas consejos.')
    $tts.Dispose()
    $clip = Join-Path $clipDir 'clip prueba.mp4'
    $ff = Join-Path $res 'bin\ffmpeg.exe'
    Native { & $ff -y -loglevel error -f lavfi -i 'testsrc2=size=720x1280:rate=30' -i $wav -map 0:v -map 1:a -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac -shortest $clip 2>&1 } | Write-Host
    Check 'clip sintetico creado con el ffmpeg instalado' (Test-Path $clip)
    # Same environment the app gives the engine (engine-config.ts, packaged branch); nothing from the developer layout.
    $saved = @{}
    $engineEnv = @{
        BMEDIT_HOME = $home2; BMEDIT_FFMPEG = $ff
        BMEDIT_WHISPER_CPP = Join-Path $res 'bin\whisper-vulkan'; BMEDIT_DEEPFILTER = Join-Path $res 'bin\deep-filter-0.5.6-x86_64-pc-windows-msvc.exe'
        BMEDIT_REALESRGAN = Join-Path $res 'bin\realesrgan'; BMEDIT_RIFE = Join-Path $res 'bin\rife'
        BMEDIT_WHISPER_MODEL = Join-Path $data 'models\ggml-medium.bin'; BMEDIT_FASTER_WHISPER_DIR = Join-Path $data 'models'; BMEDIT_LIBRARY = Join-Path $data 'library'
        HF_HOME = Join-Path $WorkDir 'hf-vacio'
    }
    foreach ($k in $engineEnv.Keys) { $saved[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, $engineEnv[$k]) }
    try {
        $t0 = Get-Date
        $out = Native { & $py -I (Join-Path $res 'motor\bmedit_cli.py') --ffmpeg $ff system 2>&1 }
        $results.info.system = ($out | Out-String)
        $t0 = Get-Date
        $out = Native { & $py -I (Join-Path $res 'motor\bmedit_cli.py') --ffmpeg $ff auto --root $ws --kind agency --workspace-id prueba --owner cliente-demo --name prueba-instalada --style base-barketing --format hablado --gpu $clip 2>&1 }
        $code = $LASTEXITCODE
        $results.info.auto_seconds = [int]((Get-Date) - $t0).TotalSeconds
        $results.info.auto_tail = (($out | Select-Object -Last 12) | Out-String)
        $proj = Get-ChildItem (Join-Path $ws 'clientes\cliente-demo\videos') -Directory | Select-Object -First 1
        $pj = Get-Content (Join-Path $proj.FullName 'project.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $words = (Get-Content (Join-Path $proj.FullName 'work\words.json') -Raw -Encoding UTF8 | ConvertFrom-Json).words.Count
        $results.info.transcribe_device = $pj.timings.transcribe_device
        Check 'pasada automatica: borrador con transcripcion real' ($code -eq 0 -and $pj.status -eq 'draft' -and $words -gt 20 -and (Test-Path (Join-Path $proj.FullName 'work\draft.mp4'))) "codigo $code, $words palabras, transcripcion en $($pj.timings.transcribe_device), $($results.info.auto_seconds) s"
        $out = Native { & $py -I (Join-Path $res 'motor\bmedit_cli.py') --ffmpeg $ff export $proj.FullName --yes 2>&1 }
        $final = Join-Path $proj.FullName 'final\prueba-instalada.mp4'
        Check 'exportar a final/' ($LASTEXITCODE -eq 0 -and (Test-Path $final)) (($out | Select-Object -Last 2) | Out-String)
    } finally {
        foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    }
    $wsPrint = Fingerprint $ws

    if (-not $NoUi -and $node) {
        Step 'la app instalada (ventana real, DevTools local)'
        Native { & node (Join-Path $here 'ui-instalado.mjs') $Target $WorkDir (Join-Path $WorkDir 'ui.json') 2>&1 } | Write-Host
        Check 'app instalada: abre, lee el espacio, ve modelos y herramientas, motor en el Python embebido' ($LASTEXITCODE -eq 0) (Get-Content (Join-Path $WorkDir 'ui.json') -Raw)
    } else {
        Step 'la app instalada arranca y lanza el motor (sin Node: sin lectura de la ventana)'
        $saved = [Environment]::GetEnvironmentVariable('BMEDIT_HOME')
        [Environment]::SetEnvironmentVariable('BMEDIT_HOME', $home2)
        $app = Start-Process -FilePath (Join-Path $Target 'BMEdit.exe') -ArgumentList "--user-data-dir=$(Join-Path $WorkDir 'userdata')" -PassThru
        [Environment]::SetEnvironmentVariable('BMEDIT_HOME', $saved)
        $engine = $null
        for ($i = 0; $i -lt 30 -and -not $engine; $i++) {
            Start-Sleep -Seconds 1
            $engine = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -ieq $py }
        }
        Check 'app instalada: abre y su motor corre en el Python embebido' ([bool]$engine -and -not $app.HasExited)
        Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($Target, [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    }

    if (-not $KeepInstalled) {
        Step 'desinstalar'
        Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($Target, [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        $un = Join-Path $Target $uninstallName
        $uargs = if ($Mode -eq 'machine') { @('/S', '/allusers') } else { @('/S', '/currentuser') }
        Start-Process -FilePath $un -ArgumentList $uargs -Wait
        $t0 = Get-Date
        while ((Test-Path $Target) -and ((Get-Date) - $t0).TotalSeconds -lt 120) { Start-Sleep -Seconds 2 }   # the uninstaller relaunches itself from %TEMP%
        Check 'carpeta del programa eliminada' (-not (Test-Path $Target) -or $preexisting) $(if (Test-Path $Target) { (Get-ChildItem $Target -Recurse -Force | Select-Object -First 5 | ForEach-Object FullName) -join '; ' })
        Check 'carpeta de datos (modelos y biblioteca) eliminada' (-not (Test-Path $data)) $data
        Check "sin reglas del grupo '$group'" (@(Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue).Count -eq 0)
        $keys = @(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue |
            Where-Object { (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).DisplayName -like 'BMEdit*' })
        Check 'sin entrada en Programas instalados' ($keys.Count -eq 0) ($keys | ForEach-Object PSChildName)
        $links = @(Get-ChildItem ([Environment]::GetFolderPath('Desktop')), ([Environment]::GetFolderPath('CommonDesktopDirectory')), ([Environment]::GetFolderPath('Programs')), ([Environment]::GetFolderPath('CommonPrograms')) -Filter 'BMEdit*' -ErrorAction SilentlyContinue)
        Check 'sin accesos directos' ($links.Count -eq 0) ($links | ForEach-Object FullName)
        Check 'el espacio de trabajo y su video exportado siguen intactos' ((Fingerprint $ws) -eq $wsPrint -and (Test-Path $final))
        Check '%LOCALAPPDATA%\bmedit (ajustes, espacios, registro de velocidades) sin cambios' ((Fingerprint $realHome) -eq $before)
    }
} catch {
    Check 'sin errores inesperados' $false $_.Exception.Message
} finally {
    Save
}
$failed = @($results.checks.Values | Where-Object { -not $_.ok }).Count
Write-Host ("`n{0} comprobaciones, {1} fallas. Resultado: {2}" -f $results.checks.Count, $failed, (Join-Path $WorkDir 'resultado.json'))
if ($failed) { exit 1 }
exit 0
