"""Guardia del bot Telegram: hook PreToolUse della sessione del bot (la cartella del bot, accanto a questo file).

Chi scrive al bot da Telegram comanda il computer, e la modalità auto approva da sola. Qui:
- nega i comandi che cancellano, formattano, spengono, chiudono processi o pubblicano (git push), quelli che leggono il
  token del bot e quelli che lanciano `claude` (dalla cartella del bot partirebbe un secondo poller Telegram);
- nega le modifiche alle impostazioni di Claude, al token, a agenzia.toml e alle regole del bot (la cartella
  `consegne` del bot resta scrivibile: il connettore di Drive carica i file solo dalla cartella di lavoro del bot);
- chiede conferma sul telefono (bottoni del canale) solo per eliminare: CRM, Gmail, Drive, Calendar, chiamate DELETE e
  lotti di Delera con un DELETE. Scrivere file, mandare messaggi e pubblicare partono da soli.
Non è un confine di sicurezza: copre i modi normali in cui Claude scrive i comandi.

Percorsi in `guardia.json` accanto a questo file (lo scrive `python -m motore.bot prepara`): `casa`, `bot`,
`protetti` (agenzia.toml, avvio automatico). Senza il file: la cartella dell'utente e questa cartella.
Solo libreria standard: gira con qualunque Python, anche fuori dal plugin.
"""
import json
import re
import sys
from pathlib import Path

QUI = Path(__file__).resolve().parent


def _configurazione() -> dict:
    try:
        return json.loads((QUI / "guardia.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


CONF = _configurazione()
CASA_GREZZA = (CONF.get("casa") or str(Path.home())).replace("\\", "/")
WINDOWS = re.match(r"[a-zA-Z]:/", CASA_GREZZA) is not None


def percorso(p: str) -> str:
    """Forma confrontabile: barre in avanti, minuscole (NTFS e APFS non distinguono), /c/ di Git Bash come c:/."""
    p = p.replace("\\", "/").lower()
    if WINDOWS:
        p = re.sub(r"^/([a-z])/", r"\1:/", p)
    return re.sub(r"/+", "/", p).rstrip("/")


CASA = percorso(CASA_GREZZA)
BOT = percorso(CONF.get("bot") or str(QUI))
PROTETTI = [percorso(p) for p in CONF.get("protetti", [])]

VIETATO = ("Vietato dal bot Telegram: niente comandi che cancellano, spengono, chiudono programmi o pubblicano. "
           "Rispondi in chat che questa azione la fa una persona al computer.")
VIETATO_REGOLE = "Vietato dal bot Telegram: non si toccano impostazioni, token o regole del bot."
VIETATO_TOKEN = "Vietato dal bot Telegram: il token del bot e le variabili d'ambiente non si leggono."
VIETATO_CLAUDE = ("Vietato dal bot Telegram: `claude` lanciato da qui accende un secondo bot sullo stesso token e "
                  "spegne questo. Rispondi in chat che va fatto da una persona al computer, fuori da questa cartella.")

INIZIO = r"(^|[;&|\n({`]|\bcmd(\.exe)?\s+/c|\bpowershell(\.exe)?\s+(-\w+\s+)*|\bsudo\s+|\bxargs\s+)\s*"
CANCELLA = re.compile(
    INIZIO +
    r"(rm|rmdir|rd|del|erase|ri|unlink|shred|srm|trash|remove-item|clear-content|clear-item|clear-recyclebin|format|"
    r"format-volume|diskpart|cipher|stop-computer|restart-computer|shutdown|reboot|halt|taskkill|stop-process|kill|"
    r"killall|pkill|unregister-scheduledtask|remove-itemproperty|remove-appxpackage|uninstall-package)(?![\w-])",
    re.IGNORECASE,
)
CANCELLA_OVUNQUE = re.compile(
    r"[.:]delete\s*\(|\bos\.(remove|unlink|rmdir|removedirs)\b|\bshutil\.rmtree\b|\.unlink\s*\(|\.rmtree\s*\(|"
    r"\breg(\.exe)?\s+delete\b|\bschtasks(\.exe)?\s+/delete\b|\bwinget\s+uninstall\b|\bbrew\s+uninstall\b|"
    r"\bgit\s+(push|reset\s+--hard|clean)\b|\bset-executionpolicy\b|\bvssadmin\b|\bwmic\b.*\bdelete\b|"
    r"\brobocopy\b.*\s/(mir|purge)\b|\bfind\b.*\s-delete\b|\bdiskutil\s+(erase|zero|secureerase|partition|unmount)|"
    r"\blaunchctl\s+(bootout|unload|remove|disable|kill)\b|\bosascript\b.*\b(quit|shut\s*down|restart|delete)\b",
    re.IGNORECASE,
)
TOKEN = re.compile(
    r"telegram_bot_token|telegram-token|\bprintenv\b|(^|[;&|\n]\s*)(env|set)\s*($|[;&|>\n])|"
    r"\b(get-childitem|gci|dir|ls)\s+env:|\[environment\]::getenvironmentvariable|"
    r"\bsecurity\s+(find|dump|delete)-|channels[\\/]telegram[\\/]\.env|\bps\s+(-\w*[eE]\w*|[auxwe]*e[auxwe]*)(\s|$)",
    re.IGNORECASE,
)
LANCIA_CLAUDE = re.compile(INIZIO + r"(&\s*)?claude(\.exe|\.cmd)?(?![\w.-])", re.IGNORECASE)
SCRIVE = re.compile(r"set-content|add-content|out-file|>|\bcopy|\bcp\b|\bmove|\bmv\b|new-item|writealltext|\btee\b|"
                    r"\bsed\s+-i|\bchmod\b|\bln\b|\btouch\b", re.IGNORECASE)
# File del bot scritti con un percorso relativo (il cwd della sessione è la cartella del bot).
FILE_DEL_BOT = re.compile(r"(?<![\w.-])(claude\.md|guardia\.(py|json)|avvia\.(sh|ps1)|settings(\.local)?\.json|"
                          r"access\.json|agenzia\.toml)(?![\w.-])", re.IGNORECASE)
# Scelta dell'11/12: conferma sul telefono solo per eliminare.
ELIMINA_MCP = re.compile(r"(delete|trash|remove)", re.IGNORECASE)
ELIMINA_COMANDO = re.compile(
    r"delera\.py\b.*\bapi\s+delete\b|"
    r"-method\s+['\"]?delete\b|-x\s*['\"]?delete\b|--request[\s=]+['\"]?delete\b|\bmethod\s*=\s*['\"]delete['\"]",
    re.IGNORECASE,
)
LOTTO = re.compile(r"delera\.py\b.*\blotto\s+(\"[^\"]+\"|'[^']+'|\S+)", re.IGNORECASE)


def protetto(p: str) -> bool:
    if p.startswith(f"{CASA}/.claude/projects/"):  # memoria e conversazioni del bot
        return False
    return (
        p.startswith(f"{CASA}/.claude/")
        or p.startswith(f"{CASA}/.claude.json")
        or (p == BOT or p.startswith(f"{BOT}/")) and not p.startswith(f"{BOT}/consegne/")
        or p in PROTETTI
    )


def _scrive_in_protetti(comando: str) -> bool:
    if not SCRIVE.search(comando):
        return False
    c = percorso(comando)
    if re.search(r"\.claude/(?!projects/)|\.claude\.json", c) or FILE_DEL_BOT.search(comando):
        return True
    if any(p in c for p in PROTETTI):
        return True
    return re.search(re.escape(BOT) + r"/(?!consegne(?![\w-]))", c) is not None


def _lotto_con_delete(comando: str, cwd: str) -> bool:
    """Un lotto di Delera è un file JSONL di chiamate: chiede conferma se una è un DELETE (o se non si legge)."""
    m = LOTTO.search(comando)
    if not m:
        return False
    file = Path(m.group(1).strip("'\""))
    if not file.is_absolute():
        file = Path(cwd or ".") / file
    try:
        righe = file.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return True
    for riga in righe:
        try:
            if str(json.loads(riga).get("metodo", "")).upper() == "DELETE":
                return True
        except (ValueError, AttributeError):
            if riga.strip():
                return True
    return False


def decidi(tool: str, dati: dict, cwd: str = ""):
    if tool in ("Bash", "PowerShell"):
        comando = dati.get("command", "")
        if TOKEN.search(comando):
            return "deny", VIETATO_TOKEN
        if LANCIA_CLAUDE.search(comando):
            return "deny", VIETATO_CLAUDE
        if CANCELLA.search(comando) or CANCELLA_OVUNQUE.search(comando):
            return "deny", VIETATO
        if _scrive_in_protetti(comando):
            return "deny", VIETATO_REGOLE
        if ELIMINA_COMANDO.search(comando) or _lotto_con_delete(comando, cwd):
            return "ask", f"Eliminazione: {comando[:300]}"
        return None, None
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        p = percorso(dati.get("file_path") or dati.get("notebook_path") or "")
        if protetto(p):
            return "deny", VIETATO_REGOLE
        return None, None
    if tool == "Read":
        p = percorso(dati.get("file_path") or "")
        if p.endswith("/channels/telegram/.env"):
            return "deny", VIETATO_TOKEN
        return None, None
    if tool.startswith("mcp__"):
        parti = tool.split("__")
        server, nome = parti[1], "__".join(parti[2:])
        if "telegram" in server.lower():
            return None, None
        if ELIMINA_MCP.search(nome):
            return "ask", f"Eliminazione: {server} / {nome}"
    return None, None


def main():
    try:
        evento = json.load(sys.stdin)
        decisione, motivo = decidi(evento.get("tool_name", ""), evento.get("tool_input") or {}, evento.get("cwd", ""))
    except Exception as errore:
        decisione, motivo = "ask", f"La guardia del bot non ha capito questa azione ({errore}): serve conferma."
    if decisione:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": decisione, "permissionDecisionReason": motivo}}))


if __name__ == "__main__":
    main()
