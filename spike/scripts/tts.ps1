param($Out,$Reps)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice('Microsoft Sabina Desktop')
$s.Rate = 1
$base = "Hola, bienvenidos a Barketing Media. Hoy vamos a hablar de cómo editar videos verticales para redes sociales. Primero, grabamos con buena luz y buen sonido. Luego, cortamos los silencios y las pausas largas. Después, agregamos subtítulos palabra por palabra para mantener la atención. Rasasi y Lattafa son marcas de perfumes muy populares en Venezuela. Al final, exportamos el video en formato nueve dieciséis con el volumen correcto. Si te gustó este video, síguenos para más consejos de marketing. "
$t = ""
for($i=0;$i -lt [int]$Reps;$i++){ $t += $base + " ... " }
$s.SetOutputToWaveFile($Out)
$s.Speak($t)
$s.Dispose()
