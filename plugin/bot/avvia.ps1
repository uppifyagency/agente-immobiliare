# Avvia il bot Telegram dell'agenzia su Windows. Lo lancia l'attivita' {{ATTIVITA}} (all'accesso e ogni 5 minuti;
# se il bot e' gia' acceso l'attivita' risulta in esecuzione e Windows salta il giro). Scritto da
# `python -m motore.bot prepara`: rilancia la configurazione guidata invece di cambiarlo a mano.
# Mai `claude` dalla cartella del bot: accende un secondo poller sullo stesso token e spegne questo.
$env:Path = "$env:USERPROFILE\.bun\bin;$env:USERPROFILE\.local\bin;" + $env:Path
$bot = {{BOT}}
$log = Join-Path $bot 'avvii.log'
$base = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { "$env:USERPROFILE\.claude" }
$stato = if ($env:TELEGRAM_STATE_DIR) { $env:TELEGRAM_STATE_DIR } else { Join-Path $base 'channels\telegram' }

# Chiude bot e poller del giro prima. Il plugin lo farebbe con 'ps', che su Windows non esiste:
# un poller rimasto vivo tiene il token e il nuovo riceve l'errore 409.
$vecchi = @(Get-CimInstance Win32_Process | Where-Object {
  ($_.Name -eq 'claude.exe' -and $_.CommandLine -like '*plugin:telegram@*') -or
  ($_.Name -eq 'bun.exe' -and $_.CommandLine -like '*telegram*') })
foreach ($p in $vecchi) { taskkill /T /F /PID $p.ProcessId 2>$null | Out-Null }
if (Test-Path "$stato\bot.pid") {
  $id = [int](Get-Content "$stato\bot.pid")
  $p = Get-Process -Id $id -ErrorAction SilentlyContinue
  if ($p -and $p.ProcessName -eq 'bun') { Stop-Process -Id $id -Force; $vecchi += $p }
}
Add-Content $log ("{0} avvio, chiusi {1} processi vecchi" -f (Get-Date -Format s), $vecchi.Count)

# Il token lo legge Python da DPAPI e lo passa solo all'ambiente di `claude`: niente file .env in chiaro.
# Niente token di `claude setup-token`: con quel token i connettori di claude.ai (Gmail, Calendar, Drive,
# Microsoft 365) non si caricano. Il bot usa il login normale di Claude, da rinnovare prima che scada.
Set-Location {{PLUGIN}}
& {{PYTHON}} -m motore.bot avvia
Add-Content $log ("{0} sessione chiusa, codice {1}" -f (Get-Date -Format s), $LASTEXITCODE)
