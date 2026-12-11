# OCR con il motore integrato di Windows (Windows.Media.Ocr, italiano), sul PC dell'agenzia: niente servizi esterni.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File ocr_windows.ps1 <cartella con i .png> <uscita.json> [filtro]
#
# Scrive {"<nome del file>": "<testo>"} per i PNG della cartella (filtro predefinito: *-Domanda-p*.png). Riprende da
# un'uscita già scritta: rilegge solo i file che mancano.
param([Parameter(Mandatory)][string]$Cartella, [Parameter(Mandatory)][string]$Uscita, [string]$Filtro = "*-Domanda-p*.png")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]

$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Attendi($op, [Type]$tipo) {
  $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result
}

$italiano = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Where-Object { $_.LanguageTag -eq "it-IT" }
$motore = if ($italiano) { [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($italiano) }
if (-not $motore) { throw "OCR italiano di Windows non disponibile" }
$testi = @{}
if (Test-Path $Uscita) { (Get-Content $Uscita -Raw -Encoding UTF8 | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $testi[$_.Name] = $_.Value } }
$file = Get-ChildItem $Cartella -Filter $Filtro | Where-Object { -not $testi.ContainsKey($_.Name) } | Sort-Object Name
$n = 0
foreach ($f in $file) {
  $sf = Attendi ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f.FullName)) ([Windows.Storage.StorageFile])
  $flusso = Attendi ($sf.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $dec = Attendi ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($flusso)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bmp = Attendi ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $ris = Attendi ($motore.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
  $testi[$f.Name] = ($ris.Lines | ForEach-Object { $_.Text }) -join "`n"
  $flusso.Dispose()
  $n++
  if ($n % 100 -eq 0) {
    $testi | ConvertTo-Json -Depth 2 | Set-Content -Encoding UTF8 $Uscita
    "$n/$($file.Count)"
  }
}
$testi | ConvertTo-Json -Depth 2 | Set-Content -Encoding UTF8 $Uscita
"pagine lette ora: $n, in tutto: $($testi.Count)"
