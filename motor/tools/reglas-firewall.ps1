# Reglas de firewall del Editor Offline (BMEdit): bloquean la SALIDA a internet
# solo de los programas propios del editor. No toca el ffmpeg ni el Python generales.
# Uso: clic derecho > "Ejecutar con PowerShell", o desde cualquier PowerShell:
#   powershell -ExecutionPolicy Bypass -File "<ruta>\reglas-firewall.ps1"
# Si no esta como administrador, se vuelve a abrir pidiendo permiso (aviso de Windows).

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    exit
}

$bin = "C:\Users\Job\AppData\Local\bmedit\bin"
$programas = @(
    @{ Nombre = "BMEdit ffmpeg - sin internet";      Ruta = "$bin\ffmpeg.exe" },
    @{ Nombre = "BMEdit ffprobe - sin internet";     Ruta = "$bin\ffprobe.exe" },
    @{ Nombre = "BMEdit deep-filter - sin internet"; Ruta = "$bin\deep-filter-0.5.6-x86_64-pc-windows-msvc.exe" },
    @{ Nombre = "BMEdit realesrgan - sin internet";  Ruta = "$bin\realesrgan\realesrgan-ncnn-vulkan.exe" },
    @{ Nombre = "BMEdit rife - sin internet";        Ruta = "$bin\rife\rife-ncnn-vulkan.exe" }
)
# whisper.cpp para la GPU (se agrega solo si ya fue compilado)
$whisper = Get-ChildItem "$bin\whisper-vulkan" -Filter "*.exe" -ErrorAction SilentlyContinue
foreach ($w in $whisper) { $programas += @{ Nombre = "BMEdit $($w.BaseName) - sin internet"; Ruta = $w.FullName } }

foreach ($p in $programas) {
    if (-not (Test-Path $p.Ruta)) { Write-Host "[falta] $($p.Ruta) (se omite)" -ForegroundColor Yellow; continue }
    Get-NetFirewallRule -DisplayName $p.Nombre -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $p.Nombre -Direction Outbound -Program $p.Ruta -Action Block -Profile Any | Out-Null
    Write-Host "[ok] $($p.Nombre)" -ForegroundColor Green
}

Write-Host ""
Get-NetFirewallRule -DisplayName "BMEdit*" | Select-Object DisplayName, Enabled, Direction, Action | Format-Table -AutoSize
Read-Host "Listo. Presiona Enter para cerrar"
