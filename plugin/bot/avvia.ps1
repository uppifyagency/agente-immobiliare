# Avvia il bot Telegram dell'agenzia su Windows. Lo lancia l'attivita' {{ATTIVITA}} (al boot e ogni 5 minuti;
# se il bot e' gia' acceso l'attivita' risulta in esecuzione e Windows salta il giro). Scritto da
# `python -m motore.bot prepara`: rilancia la configurazione guidata invece di cambiarlo a mano.
# Mai `claude` dalla cartella del bot: accende un secondo poller sullo stesso token e spegne questo.
param([switch]$Autonomo)
$env:Path = "$env:USERPROFILE\.bun\bin;$env:USERPROFILE\.local\bin;" + $env:Path
$bot = {{BOT}}
$log = Join-Path $bot 'avvii.log'
$ErrorActionPreference = 'Stop'
Set-Location {{PLUGIN}}
if ($Autonomo) {
  Add-Content $log ("{0} avvio senza desktop" -f (Get-Date -Format s))
  & {{PYTHON}} -m motore.bot autonomo
} else {
  & {{PYTHON}} -m motore.bot avvia
}
$codice = $LASTEXITCODE
Add-Content $log ("{0} sessione chiusa, codice {1}" -f (Get-Date -Format s), $codice)
exit $codice
