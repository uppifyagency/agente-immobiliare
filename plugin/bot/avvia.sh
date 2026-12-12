#!/bin/bash
# Avvia il bot Telegram dell'agenzia su macOS. Lo lancia il LaunchAgent {{ETICHETTA}} all'accesso e lo rilancia
# quando la sessione si chiude (al massimo una volta ogni 5 minuti). Scritto da `python -m motore.bot prepara`:
# rilancia la configurazione guidata invece di cambiarlo a mano.
#
# Per riavviarlo a mano: launchctl kickstart -k gui/$(id -u)/{{ETICHETTA}}
# Mai `claude` dalla cartella del bot: accende un secondo poller sullo stesso token e spegne questo.
export PATH="$HOME/.bun/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
BOT={{BOT}}
LOG="$BOT/avvii.log"
STATO="${TELEGRAM_STATE_DIR:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}/channels/telegram}"

# Chiude bot e poller del giro prima: un poller rimasto vivo tiene il token e il nuovo riceve l'errore 409.
chiusi=0
for pid in $(pgrep -f -- 'plugin:telegram@'); do kill "$pid" 2>/dev/null && chiusi=$((chiusi + 1)); done
if [ -f "$STATO/bot.pid" ]; then
  vecchio=$(cat "$STATO/bot.pid")
  if ps -p "$vecchio" -o args= 2>/dev/null | grep -q 'server.ts'; then kill "$vecchio" && chiusi=$((chiusi + 1)); fi
fi
echo "$(date '+%Y-%m-%dT%H:%M:%S') avvio, chiusi $chiusi processi vecchi" >> "$LOG"

# Il token lo legge Python dal Portachiavi e lo passa solo all'ambiente di `claude`: niente file .env in chiaro.
# Niente token di `claude setup-token`: con quel token i connettori di claude.ai (Gmail, Calendar, Drive) non si
# caricano. Il bot usa il login normale di Claude, da rinnovare prima che scada (`claude auth login`).
cd {{PLUGIN}} || exit 1
if [ -t 0 ]; then
  {{PYTHON}} -m motore.bot avvia   # dal Terminale (prima accensione): la sessione si vede qui
else
  {{PYTHON}} -m motore.bot avvia >> "$LOG" 2>&1
fi
codice=$?
echo "$(date '+%Y-%m-%dT%H:%M:%S') sessione chiusa, codice $codice" >> "$LOG"
exit $codice
