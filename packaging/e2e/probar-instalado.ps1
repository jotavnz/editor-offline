# End-to-end test of the INSTALLED build (task 2.7). Same script for every place it runs:
#   per-user TEST build on the dev PC (no admin):   -Mode user    -Setup dist\user\BMEdit-PRUEBA-usuario-<v>.exe -Target <new short folder> -WorkDir <new>
#   per-machine build, Job as administrator:        -Mode machine -Setup dist\machine\BMEdit-Setup-<v>.exe -WorkDir <new>
#   Windows Sandbox without network (admin inside): -Mode machine -Inline -NoUi -Setup <mapped>\BMEdit-Setup-<v>.exe -WorkDir <new>
#
# Security sign-off 2.7, I-4 and I-6. Per-machine, the elevated part does ONLY: install, start the unelevated phase, uninstall, and
# check what is left. Everything else (hashes, packs, fuses, firewall rules, canary, ProgramData ACL, the engine editing a clip,
# the installed app, the launch guard) runs WITHOUT elevation, as the interactive user, through a temporary scheduled task
# (\BMEdit\aceptacion-sin-elevar-<stamp>, RunLevel Limited, removed at the end). That is how Job uses the app every day, and no
# unelevated process can reach an elevated app or engine through it.
# The installed per-machine app is never opened with a DevTools port: its launch guard refuses it (exit 2), and that refusal is
# one of the checks. The window is read over DevTools only in the per-user TEST build (BMEDIT_E2E=1, unelevated).
# -Inline (Windows Sandbox only, a throwaway VM): the unelevated checks run in the same elevated process.
# Writes <WorkDir>\resultado.json (UTF-8). Exit 0 only when every check passed.
param(
    [Parameter(Mandatory)][ValidateSet('user', 'machine')][string]$Mode,
    [Parameter(Mandatory)][string]$Setup,
    [string]$Target,
    [Parameter(Mandatory)][string]$WorkDir,
    [ValidateSet('completo', 'usuario')][string]$Phase = 'completo',
    [switch]$NoUi,
    [switch]$KeepInstalled,
    [switch]$Inline
)
$env:PSModulePath = Join-Path $PSHOME 'Modules'   # I-2: no modules from the user's Documents folder
$ErrorActionPreference = 'Stop'
$utf8 = New-Object Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8                 # native output (node, python -X utf8) is decoded as UTF-8
$OutputEncoding = $utf8
$psExe = Join-Path $PSHOME 'powershell.exe'       # I-1: never by name
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$isAdmin = (New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

$results = [ordered]@{ mode = $Mode; phase = $Phase; setup = (Split-Path $Setup -Leaf); elevated = $isAdmin; started = (Get-Date).ToString('s'); checks = [ordered]@{}; info = [ordered]@{} }
function Check($name, [bool]$ok, $detail = '') {
    $results.checks[$name] = [ordered]@{ ok = $ok; detail = "$detail" }
    $c = if ($ok) { 'Green' } else { 'Red' }
    Write-Host ("{0} {1} {2}" -f $(if ($ok) { '[OK]  ' } else { '[FALLA]' }), $name, $detail) -ForegroundColor $c
}
function Step($m) { Write-Host "== $m" -ForegroundColor Cyan }
# PowerShell 5.1 turns each stderr line of a redirected native command into an error record; with 'Stop' the first log line
# would abort the run. Native calls run with 'Continue' and are judged by $LASTEXITCODE.
function Native([scriptblock]$b) { $ErrorActionPreference = 'Continue'; & $b | ForEach-Object { "$_" } }
function WriteUtf8($path, $text) {
    if ((Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "enlace en $path" }
    [IO.File]::WriteAllText($path, $text, $utf8)
}
function Save($dir) { $results.finished = (Get-Date).ToString('s'); WriteUtf8 (Join-Path $dir 'resultado.json') ($results | ConvertTo-Json -Depth 6) }
function Fingerprint($dir) {
    if (-not $dir -or -not (Test-Path $dir)) { return '' }
    (Get-ChildItem $dir -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\(venv|wheelhouse)\\' } |
        Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" }) -join "`n"
}
function AppProcs($root) {
    Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) }
}

if ($Mode -eq 'machine') {
    $Target = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'BMEdit'
    $data = Join-Path ([Environment]::GetFolderPath('CommonApplicationData')) 'BMEdit'
    $group = 'BMEdit (sin internet)'
    $installArgs = @('/S', '/allusers')
} else {
    if (-not $Target) { throw '-Target es obligatorio en modo user' }
    $data = Join-Path $Target 'data'
    $group = 'BMEdit-TEST (sin internet)'
    $installArgs = @('/S', '/currentuser', "/D=$Target")
}
$uninstallName = 'Uninstall BMEdit.exe'   # electron-builder names it after the executable
$res = Join-Path $Target 'resources'
$py = Join-Path $res 'python\python.exe'
$realHome = Join-Path $env:LOCALAPPDATA 'bmedit'

# ------------------------------------------------------------------ checks that run WITHOUT elevation (or -Inline in Sandbox)
function Invoke-InstalledChecks([string]$U) {
    # A workspace like Job's, outside the install: the engine writes the project here; uninstall must leave it alone.
    $ws = Join-Path $U 'espacio'
    New-Item -ItemType Directory -Force (Join-Path $ws 'clientes\cliente-demo') | Out-Null
    $home2 = Join-Path $U 'home'
    New-Item -ItemType Directory -Force $home2 | Out-Null
    # UTF-8 WITHOUT BOM (the engine would not read a BOM)
    WriteUtf8 (Join-Path $home2 'workspaces.json') (@{ workspaces = @(@{ id = 'prueba'; kind = 'agency'; root = $ws; label = 'Prueba instalada' }) } | ConvertTo-Json -Depth 4)
    $results.info.workspace = $ws
    $exe = Join-Path $Target 'BMEdit.exe'

    Step 'primer arranque sin workspaces.json: la app abre y su motor arranca'
    $empty = Join-Path $U 'home-vacio'
    New-Item -ItemType Directory -Force $empty | Out-Null
    $savedHome = $env:BMEDIT_HOME
    $env:BMEDIT_HOME = $empty
    $app = Start-Process -FilePath $exe -ArgumentList "--user-data-dir=$(Join-Path $U 'userdata-vacio')" -PassThru
    $env:BMEDIT_HOME = $savedHome
    $engine = $null
    for ($j = 0; $j -lt 30 -and -not $engine; $j++) { Start-Sleep -Seconds 1; $engine = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -ieq $py } }
    Start-Sleep -Seconds 3
    Check 'primer arranque sin espacios registrados: la app sigue abierta y su motor corre' ([bool]$engine -and -not $app.HasExited)
    AppProcs $Target | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2

    Step 'procedencia y hashes'
    $build = Get-Content (Join-Path $res 'BUILD.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $results.info.commit = $build.commit
    Check 'BUILD.json: arbol limpio' ([bool]$build.clean -or $Mode -eq 'user') "commit $($build.commit) clean=$($build.clean)"
    Check 'sin default_app.asar' (-not (Test-Path (Join-Path $res 'default_app.asar')))
    Check 'sin elevate.exe (I-10)' (-not (Test-Path (Join-Path $res 'elevate.exe')))
    $pins = Get-Content (Join-Path $res 'installer\pins.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $h = (Get-FileHash $py -Algorithm SHA256).Hash.ToLower()
    Check 'python.exe embebido = pins.json' ($h -eq $pins.python.python_exe_sha256) $h
    $sig = Get-AuthenticodeSignature $py
    Check 'python.exe firmado por la PSF' ($sig.Status -eq 'Valid' -and $sig.SignerCertificate.Subject -like '*Python Software Foundation*') $sig.Status
    $tools = Get-Content (Join-Path $res 'motor\tools.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $expect = @{ 'ffmpeg.exe' = $tools.ffmpeg.sha256; 'ffprobe.exe' = $tools.ffprobe.sha256; ($tools.deep_filter.file) = $tools.deep_filter.sha256 }
    foreach ($k in 'whisper_cpp', 'realesrgan_ncnn', 'rife_ncnn') {
        foreach ($f in $tools.$k.files.PSObject.Properties) { $expect["$($tools.$k.dir)\$($f.Name -replace '/', '\')"] = $f.Value }
    }
    $bad = @($expect.Keys | Where-Object { (Get-FileHash (Join-Path $res "bin\$_") -Algorithm SHA256).Hash.ToLower() -ne $expect[$_].ToLower() })
    Check "herramientas = tools.json ($($expect.Count) archivos)" ($bad.Count -eq 0) ($bad -join ', ')
    # I-3: the installer wrote the verifier and checked the elevated tree before its first elevated step; check it again here.
    $manifest = Join-Path $res 'installer\elevado.sha256'
    $verifier = Join-Path $res 'installer\verificar-elevado.ps1'
    if ((Test-Path $manifest) -and (Test-Path $verifier)) {
        $mh = (Get-FileHash $manifest -Algorithm SHA256).Hash
        $out = Native { & $psExe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $verifier -Resources $res -ManifestSha256 $mh 2>&1 }
        Check 'lo que corre elevado = manifiesto (I-3)' ($LASTEXITCODE -eq 0) "$out"
    } else { Check 'lo que corre elevado = manifiesto (I-3)' $false 'falta el manifiesto o el verificador que escribe el instalador' }
    Native { & $py -I -B -X utf8 (Join-Path $res 'installer\packs.py') verify --index (Join-Path $res 'installer\packs.json') --layout (Join-Path $res 'installer\layout.json') --install-dir $Target 2>&1 } | Write-Host
    Check 'componentes verificados (modelos y biblioteca)' ($LASTEXITCODE -eq 0) "codigo $LASTEXITCODE"

    Step 'fusibles de Electron'
    $script:node = Get-Command node -ErrorAction SilentlyContinue
    if ($script:node) {
        $fuses = Native { & $script:node.Source (Join-Path $here 'fuses.mjs') $exe 2>&1 }
        $results.info.fuses = "$fuses"
        Check 'fusibles: RunAsNode off, OnlyLoadAppFromAsar on, integridad del asar on, inspect off' ($LASTEXITCODE -eq 0) "$fuses"
    } else { Check 'fusibles (sin Node en esta maquina: se comprueban en la PC de build)' $true 'omitido' }

    if ($Mode -eq 'machine') {
        Step 'firewall, canario y permisos de ProgramData'
        Native { & $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $res 'installer\firewall.ps1') -Action verify -InstallDir $Target -Group $group 2>&1 } | Write-Host
        Check "grupo de reglas '$group' completo (perfil Any, sin reglas de mas)" ($LASTEXITCODE -eq 0) "codigo $LASTEXITCODE"
        $canary = Native { & $py -I -B -X utf8 (Join-Path $here 'canario_red.py') 2>&1 }
        Check 'canario: el Python del motor no puede abrir una conexion (bloqueo del firewall, WSAEACCES)' ($LASTEXITCODE -eq 0) "$canary"
        $acl = Get-Acl $data
        $weak = @($acl.Access | Where-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value -in 'S-1-5-32-545', 'S-1-5-11', 'S-1-1-0' -and ($_.FileSystemRights.ToString() -match 'Write|Modify|FullControl|Delete|CreateFiles|AppendData') })
        Check 'ProgramData\BMEdit: solo lectura para usuarios, sin herencia' ($acl.AreAccessRulesProtected -and $weak.Count -eq 0) ($weak | ForEach-Object { "$($_.IdentityReference) $($_.FileSystemRights)" })
        $wrongOwner = @(Get-ChildItem $data -Recurse -Force | Where-Object { (Get-Acl $_.FullName).Owner -notmatch 'Administra|SYSTEM' } | Select-Object -First 3)
        Check 'ProgramData\BMEdit: propietario Administradores' ((Get-Acl $data).Owner -match 'Administra' -and $wrongOwner.Count -eq 0) (Get-Acl $data).Owner
        if (-not $isAdmin) {
            $probe = Join-Path $data "escritura-$PID.tmp"
            $wrote = $false
            try { [IO.File]::WriteAllText($probe, 'x'); $wrote = $true; Remove-Item -LiteralPath $probe -Force } catch { }
            Check 'ProgramData\BMEdit: el usuario no puede escribir' (-not $wrote)
        }
    }

    Step 'motor instalado: editar un clip de punta a punta'
    $clipDir = Join-Path $U 'clip'
    New-Item -ItemType Directory -Force $clipDir | Out-Null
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
        HF_HOME = Join-Path $U 'hf-vacio'
    }
    foreach ($k in $engineEnv.Keys) { $saved[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, $engineEnv[$k]) }
    try {
        $out = Native { & $py -I -X utf8 (Join-Path $res 'motor\bmedit_cli.py') --ffmpeg $ff system 2>&1 }
        $results.info.system = ($out | Out-String)
        $t0 = Get-Date
        $out = Native { & $py -I -X utf8 (Join-Path $res 'motor\bmedit_cli.py') --ffmpeg $ff auto --root $ws --kind agency --workspace-id prueba --owner cliente-demo --name prueba-instalada --style base-barketing --format hablado --gpu $clip 2>&1 }
        $code = $LASTEXITCODE
        $results.info.auto_seconds = [int]((Get-Date) - $t0).TotalSeconds
        $results.info.auto_tail = (($out | Select-Object -Last 12) | Out-String)
        $proj = Get-ChildItem (Join-Path $ws 'clientes\cliente-demo\videos') -Directory | Select-Object -First 1
        $pj = Get-Content (Join-Path $proj.FullName 'project.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $words = (Get-Content (Join-Path $proj.FullName 'work\words.json') -Raw -Encoding UTF8 | ConvertFrom-Json).words.Count
        $results.info.transcribe_device = $pj.timings.transcribe_device
        Check 'pasada automatica: borrador con transcripcion real' ($code -eq 0 -and $pj.status -eq 'draft' -and $words -gt 20 -and (Test-Path (Join-Path $proj.FullName 'work\draft.mp4'))) "codigo $code, $words palabras, transcripcion en $($pj.timings.transcribe_device), $($results.info.auto_seconds) s"
        $out = Native { & $py -I -X utf8 (Join-Path $res 'motor\bmedit_cli.py') --ffmpeg $ff export $proj.FullName --yes 2>&1 }
        $final = Join-Path $proj.FullName 'final\prueba-instalada.mp4'
        $results.info.final = $final
        Check 'exportar a final/' ($LASTEXITCODE -eq 0 -and (Test-Path $final)) (($out | Select-Object -Last 2) | Out-String)
    } finally {
        foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    }

    Step 'guarda de arranque (I-4): switches de depuracion rechazados'
    $cases = @(if ($Mode -eq 'machine') {
            @('--remote-debugging-port=0', '1'), @('--remote-debugging-port=0', ''), @('--remote-debugging-pipe', '1'), @('--no-sandbox', '1'),
            @('--renderer-cmd-prefix=cmd', '1'), @('--gpu-launcher=cmd', '1'), @('--inspect=9229', '1'), @('--js-flags=--expose-gc', '1'), @('--disable-web-security', '1')
        } else { , @('--remote-debugging-port=0', '') })   # the TEST build accepts it only with BMEDIT_E2E=1 (the UI check below)
    $savedE2e = $env:BMEDIT_E2E
    $savedHome = $env:BMEDIT_HOME
    $i = 0
    foreach ($c in $cases) {
        $i++
        $ud = Join-Path $U "guarda-$i"
        New-Item -ItemType Directory -Force $ud | Out-Null
        $env:BMEDIT_E2E = $c[1]
        $env:BMEDIT_HOME = $home2
        $p = Start-Process -FilePath $exe -ArgumentList @($c[0], "--user-data-dir=$ud") -PassThru
        $done = $p.WaitForExit(30000)
        if (-not $done) { AppProcs $Target | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } }
        $port = Test-Path (Join-Path $ud 'DevToolsActivePort')
        $label = if ($c[1]) { "$($c[0]) con BMEDIT_E2E=1" } else { $c[0] }
        Check "la app rechaza $label (sale con 2, sin DevToolsActivePort)" ($done -and $p.ExitCode -eq 2 -and -not $port) "termino=$done codigo=$(if ($done) { $p.ExitCode }) puerto=$port"
    }
    $env:BMEDIT_E2E = $savedE2e
    $env:BMEDIT_HOME = $savedHome

    if ($Mode -eq 'user' -and -not $NoUi -and $script:node -and -not $isAdmin) {
        Step 'la app instalada de PRUEBA (ventana real por DevTools, BMEDIT_E2E=1, sin elevar)'
        Native { & $script:node.Source (Join-Path $here 'ui-instalado.mjs') $Target $U (Join-Path $U 'ui.json') 2>&1 } | Write-Host
        Check 'app instalada: abre, lee el espacio, ve modelos y herramientas, motor en el Python embebido' ($LASTEXITCODE -eq 0) (Get-Content (Join-Path $U 'ui.json') -Raw -Encoding UTF8)
    } else {
        Step 'la app instalada arranca y lanza el motor (sin DevTools)'
        $savedHome = $env:BMEDIT_HOME
        $env:BMEDIT_HOME = $home2
        $app = Start-Process -FilePath $exe -ArgumentList "--user-data-dir=$(Join-Path $U 'userdata')" -PassThru
        $env:BMEDIT_HOME = $savedHome
        $engine = $null
        for ($j = 0; $j -lt 30 -and -not $engine; $j++) {
            Start-Sleep -Seconds 1
            $engine = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -ieq $py }
        }
        Check 'app instalada: abre y su motor corre en el Python embebido' ([bool]$engine -and -not $app.HasExited)
        AppProcs $Target | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    }
}

# ------------------------------------------------------------------ the unelevated phase started by the scheduled task
if ($Phase -eq 'usuario') {
    if ($Mode -ne 'machine') { throw '-Phase usuario es solo para el modo machine' }
    $U = Join-Path $WorkDir 'usuario'
    New-Item -ItemType Directory -Force $U | Out-Null
    $failed = 1
    try {
        Check 'esta fase corre SIN elevar (I-6)' (-not $isAdmin) "usuario $([Security.Principal.WindowsIdentity]::GetCurrent().Name)"
        if (-not $isAdmin) { Invoke-InstalledChecks $U }
    } catch {
        Check 'sin errores inesperados (fase sin elevar)' $false $_.Exception.Message
    } finally {
        Save $U
        $failed = @($results.checks.Values | Where-Object { -not $_.ok }).Count
        WriteUtf8 (Join-Path $U 'TERMINADO.txt') "$failed"
    }
    if ($failed) { exit 1 }
    exit 0
}

# ------------------------------------------------------------------ main run
if (Test-Path $WorkDir) { throw "WorkDir ya existe: $WorkDir (use una carpeta nueva)" }
if ($Mode -eq 'machine' -and -not $isAdmin) { throw 'El modo machine necesita una consola de administrador' }
if ($Mode -eq 'user' -and $isAdmin) { throw 'El modo user se corre SIN administrador (I-6)' }
if ($Mode -eq 'user' -and (Test-Path $Target)) { throw "Target ya existe: $Target" }
New-Item -ItemType Directory $WorkDir | Out-Null
$Setup = (Resolve-Path $Setup).Path
$before = Fingerprint $realHome
$preexisting = Test-Path $Target
$final = $null
$ws = $null

function Start-UnelevatedPhase {
    # Scheduled task as the interactive user with a filtered token (RunLevel Limited). Removed in every case.
    $user = (Get-CimInstance Win32_ComputerSystem).UserName
    if (-not $user) { $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name }
    $results.info.unelevated_user = $user
    $name = "aceptacion-sin-elevar-$(Get-Date -Format 'yyMMdd-HHmmss')"
    $argList = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Mode machine -Phase usuario -Setup `"$Setup`" -WorkDir `"$WorkDir`""
    if ($NoUi) { $argList += ' -NoUi' }
    $action = New-ScheduledTaskAction -Execute $psExe -Argument $argList -WorkingDirectory $WorkDir
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 45) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $done = Join-Path $WorkDir 'usuario\TERMINADO.txt'
    try {
        Register-ScheduledTask -TaskName $name -TaskPath '\BMEdit\' -Action $action -Principal $principal -Settings $settings -Force | Out-Null
        Start-ScheduledTask -TaskName $name -TaskPath '\BMEdit\'
        Write-Host "Fase sin elevar en marcha como $user (tarea \BMEdit\$name): se abre una ventana de PowerShell y luego la app."
        $t0 = Get-Date
        while (-not (Test-Path $done) -and ((Get-Date) - $t0).TotalMinutes -lt 45) {
            Start-Sleep -Seconds 5
            $state = "$((Get-ScheduledTask -TaskName $name -TaskPath '\BMEdit\').State)"
            if ($state -eq 'Ready' -and ((Get-Date) - $t0).TotalSeconds -gt 30) {
                Start-Sleep -Seconds 5
                if (-not (Test-Path $done)) { throw "la tarea termino sin resultado (codigo $((Get-ScheduledTaskInfo -TaskName $name -TaskPath '\BMEdit\').LastTaskResult))" }
            }
        }
        if (-not (Test-Path $done)) { throw 'la fase sin elevar no termino en 45 min' }
    } finally {
        Unregister-ScheduledTask -TaskName $name -TaskPath '\BMEdit\' -Confirm:$false -ErrorAction SilentlyContinue
        try { $svc = New-Object -ComObject Schedule.Service; $svc.Connect(); $svc.GetFolder('\').DeleteFolder('BMEdit', 0) } catch { }   # only if empty
    }
    $sub = Get-Content (Join-Path $WorkDir 'usuario\resultado.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($p in $sub.checks.PSObject.Properties) { Check "(sin elevar) $($p.Name)" ([bool]$p.Value.ok) $p.Value.detail }
    foreach ($p in $sub.info.PSObject.Properties) { $results.info["usuario_$($p.Name)"] = $p.Value }
    Check 'la app y el motor se probaron sin elevar' (-not [bool]$sub.elevated)
    $script:ws = $sub.info.workspace
    $script:final = $sub.info.final
}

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

    if ($Mode -eq 'machine' -and -not $Inline) {
        Start-UnelevatedPhase
    } else {
        Invoke-InstalledChecks $WorkDir
        $ws = $results.info.workspace
        $final = $results.info.final
    }
    $wsPrint = Fingerprint $ws

    if (-not $KeepInstalled) {
        Step 'desinstalar'
        AppProcs $Target | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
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
        Check 'el espacio de trabajo y su video exportado siguen intactos' ([bool]$ws -and (Fingerprint $ws) -eq $wsPrint -and [bool]$final -and (Test-Path $final))
        Check '%LOCALAPPDATA%\bmedit (ajustes, espacios, registro de velocidades) sin cambios' ((Fingerprint $realHome) -eq $before)
    }
} catch {
    Check 'sin errores inesperados' $false $_.Exception.Message
} finally {
    Save $WorkDir
}
$failed = @($results.checks.Values | Where-Object { -not $_.ok }).Count
Write-Host ("`n{0} comprobaciones, {1} fallas. Resultado: {2}" -f $results.checks.Count, $failed, (Join-Path $WorkDir 'resultado.json'))
if ($failed) { exit 1 }
exit 0
