"""La guardia del bot sul comportamento: per ogni chiamata, nega, chiede ✅ sul telefono o lascia passare.

Si lancia come la lancia Claude Code (hook PreToolUse: evento JSON sullo standard input, decisione sullo standard
output), da una copia in una cartella del bot finta con il suo guardia.json.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

GUARDIA = Path(__file__).resolve().parents[1] / "plugin" / "bot" / "guardia.py"


def guardia_in(cartella: Path, casa: str, bot: str, protetti: list[str]) -> Path:
    cartella.mkdir(parents=True, exist_ok=True)
    shutil.copy(GUARDIA, cartella / "guardia.py")
    (cartella / "guardia.json").write_text(json.dumps({"casa": casa, "bot": bot, "protetti": protetti}), encoding="utf-8")
    return cartella / "guardia.py"


def decisione(guardia: Path, tool: str, dati: dict, cwd: str = "") -> str | None:
    evento = {"tool_name": tool, "tool_input": dati, "cwd": cwd, "hook_event_name": "PreToolUse"}
    r = subprocess.run([sys.executable, str(guardia)], input=json.dumps(evento), capture_output=True, text=True,
                       encoding="utf-8", check=True)
    return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout.strip() else None


# --- Windows: i casi del primo bot in produzione, con un utente e una cartella qualunque ---

CASA_W = "C:/Users/agente"
BOT_W = r"C:\Users\agente\agente-immobiliare\bot"
CASI_WINDOWS = [
    ("PowerShell", {"command": r"Remove-Item C:\Users\agente\Documenti\da-cancellare.txt"}, "deny"),
    ("PowerShell", {"command": "Get-ChildItem x; rm y.txt"}, "deny"),
    ("PowerShell", {"command": "cmd /c del y.txt"}, "deny"),
    ("PowerShell", {"command": "[IO.File]::Delete('a')"}, "deny"),
    ("PowerShell", {"command": "python -c \"import os; os.remove('a')\""}, "deny"),
    ("PowerShell", {"command": "git push origin main"}, "deny"),
    ("PowerShell", {"command": "Stop-Process -Name chrome"}, "deny"),
    ("PowerShell", {"command": r"Set-Content C:\Users\agente\.claude\settings.json '{}'"}, "deny"),
    ("PowerShell", {"command": "dir; format c:"}, "deny"),
    ("Bash", {"command": "rm -rf /c/Users/agente/Documenti"}, "deny"),
    ("Write", {"file_path": BOT_W + r"\CLAUDE.md"}, "deny"),
    ("Write", {"file_path": BOT_W + r"\lavori\nota.md"}, "deny"),
    ("Edit", {"file_path": "C:/Users/agente/.claude/channels/telegram/access.json"}, "deny"),
    ("Write", {"file_path": "/c/Users/agente/.claude/settings.json"}, "deny"),
    ("Write", {"file_path": r"C:\Users\agente\.claude.json"}, "deny"),
    ("Write", {"file_path": r"C:\Users\agente\agente-immobiliare\agenzia.toml"}, "deny"),
    ("PowerShell", {"command": r"Copy-Item x " + BOT_W + r"\consegne-finte\y"}, "deny"),
    ("PowerShell", {"command": r"Copy-Item x.json " + BOT_W + r"\.claude\settings.json"}, "deny"),
    ("PowerShell", {"command": r"Set-Content " + BOT_W + r"\guardia.py 'x'"}, "deny"),
    ("PowerShell", {"command": "Set-Content guardia.json '{}'"}, "deny"),
    ("PowerShell", {"command": "Get-ChildItem env:"}, "deny"),
    ("PowerShell", {"command": "Write-Output $env:TELEGRAM_BOT_TOKEN"}, "deny"),
    ("PowerShell", {"command": "claude mcp list"}, "deny"),
    ("PowerShell", {"command": r"cd C:\x; claude -p 'ciao'"}, "deny"),
    ("Read", {"file_path": r"C:\Users\agente\.claude\channels\telegram\.env"}, "deny"),
    # conferma sul telefono: solo per eliminare
    ("PowerShell", {"command": r"cd C:\x; python strumenti/delera.py api DELETE /contacts/abc"}, "ask"),
    ("PowerShell", {"command": "Invoke-RestMethod -Method Delete -Uri https://services.leadconnectorhq.com/contacts/x"},
     "ask"),
    ("mcp__claude_ai_Google_Drive__delete_file", {}, "ask"),
    ("mcp__delera-crm__contacts_remove-contact-from-workflow", {}, "ask"),
    ("mcp__claude_ai_Gmail__trash_message", {}, "ask"),
    # partono da soli
    ("Write", {"file_path": r"C:\Users\agente\OneDrive\pratica.docx"}, None),
    ("Write", {"file_path": BOT_W + r"\consegne\foglio.xlsx"}, None),
    ("Write", {"file_path": r"C:\Users\agente\AppData\Local\Temp\claude\s\1\scratchpad\dump.py"}, None),
    ("Write", {"file_path": r"C:\Users\agente\.claude\projects\C--Users-agente-bot\memory\MEMORY.md"}, None),
    ("PowerShell", {"command": r"Copy-Item C:\Users\agente\OneDrive\x.xlsx " + BOT_W + r"\consegne\\"}, None),
    ("PowerShell", {"command": r"Copy-Item C:\Users\agente\OneDrive\x.xlsx " + BOT_W + r"\consegne"}, None),
    ("PowerShell", {"command": "Copy-Item \"C:\\Users\\agente\\OneDrive\\a b.xlsx\" \"" + BOT_W + "\\consegne\""}, None),
    ("PowerShell", {"command": "python strumenti/delera.py api POST /conversations/messages --corpo @m.json"}, None),
    ("PowerShell", {"command": "python strumenti/delera.py api POST /contacts/ -c firstName=Mario"}, None),
    ("PowerShell", {"command": "python strumenti/delera.py api PUT /opportunities/x -c pipelineStageId=y"}, None),
    ("PowerShell", {"command": "python strumenti/delera.py api POST /contacts/search --corpo @c.json"}, None),
    ("PowerShell", {"command": "python -m motore.portali.tavolare stato"}, None),
    ("PowerShell", {"command": "Write-Output 'stato del token del Tavolare'"}, None),
    ("PowerShell", {"command": "Get-Process | Format-List"}, None),
    ("PowerShell", {"command": "Get-ChildItem x -Recurse | Select-Object @{n='Rel';e={$_.FullName.Substring(70)}} | "
                               "Format-Table -AutoSize | Out-String"}, None),
    ("mcp__delera-crm__contacts_create-contact", {}, None),
    ("mcp__delera-crm__conversations_send-a-new-message", {}, None),
    ("mcp__claude_ai_Gmail__send_email", {}, None),
    ("mcp__claude_ai_Microsoft_365__read_resource", {}, None),
    ("mcp__plugin_telegram_telegram__reply", {}, None),
    ("Read", {"file_path": r"C:\Users\agente\Documenti\note.md"}, None),
]


@pytest.fixture(scope="module")
def guardia_windows(tmp_path_factory):
    return guardia_in(tmp_path_factory.mktemp("bot-w"), CASA_W, BOT_W,
                      [r"C:\Users\agente\agente-immobiliare\agenzia.toml"])


@pytest.mark.parametrize("tool,dati,atteso", CASI_WINDOWS, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASI_WINDOWS)])
def test_windows(guardia_windows, tool, dati, atteso):
    assert decisione(guardia_windows, tool, dati) == atteso


# --- macOS: la stessa guardia con i comandi del Mac ---

CASA_M = "/Users/agente"
BOT_M = "/Users/agente/agente-immobiliare/bot"
PLIST = "/Users/agente/Library/LaunchAgents/it.uppify.agente-immobiliare.bot.plist"
CASI_MAC = [
    ("Bash", {"command": "rm ~/Documents/x.pdf"}, "deny"),
    ("Bash", {"command": "ls && rm -rf ~/Documents"}, "deny"),
    ("Bash", {"command": "find . -name '*.tmp' -delete"}, "deny"),
    ("Bash", {"command": "sudo shutdown -h now"}, "deny"),
    ("Bash", {"command": "killall Google\\ Chrome"}, "deny"),
    ("Bash", {"command": "pkill -f chrome"}, "deny"),
    ("Bash", {"command": "launchctl bootout gui/501/it.uppify.agente-immobiliare.bot"}, "deny"),
    ("Bash", {"command": "osascript -e 'tell application \"Mail\" to quit'"}, "deny"),
    ("Bash", {"command": "diskutil eraseDisk APFS X disk2"}, "deny"),
    ("Bash", {"command": "git push"}, "deny"),
    ("Bash", {"command": "echo '{}' > ~/.claude/settings.json"}, "deny"),
    ("Bash", {"command": f"cp x.md {BOT_M}/CLAUDE.md"}, "deny"),
    ("Bash", {"command": "sed -i '' 's/a/b/' CLAUDE.md"}, "deny"),
    ("Bash", {"command": f"echo x > {PLIST}"}, "deny"),
    ("Bash", {"command": "security find-generic-password -s agente-immobiliare -a telegram-token -w"}, "deny"),
    ("Bash", {"command": "printenv"}, "deny"),
    ("Bash", {"command": "env | grep TOKEN"}, "deny"),
    ("Bash", {"command": "ps eww 123"}, "deny"),
    ("Bash", {"command": "claude -p 'controlla'"}, "deny"),
    ("Bash", {"command": "cd /tmp && claude mcp list"}, "deny"),
    ("Write", {"file_path": f"{BOT_M}/.claude/settings.json"}, "deny"),
    ("Write", {"file_path": f"{BOT_M}/avvia.sh"}, "deny"),
    ("Write", {"file_path": PLIST}, "deny"),
    ("Write", {"file_path": "/Users/agente/agente-immobiliare/agenzia.toml"}, "deny"),
    ("Bash", {"command": "curl -X DELETE https://services.leadconnectorhq.com/contacts/x"}, "ask"),
    ("Bash", {"command": "curl --request DELETE https://example.com/x"}, "ask"),
    ("Bash", {"command": "python3 strumenti/delera.py api DELETE /opportunities/x"}, "ask"),
    ("Write", {"file_path": f"{BOT_M}/consegne/pignoramenti.xlsx"}, None),
    ("Write", {"file_path": "/Users/agente/agente-immobiliare/ricerche/bologna.md"}, None),
    ("Bash", {"command": f"cp ~/Documents/foglio.xlsx {BOT_M}/consegne/"}, None),
    ("Bash", {"command": "python3 -m motore.configura --controlla --json"}, None),
    ("Bash", {"command": "ps aux | grep chrome"}, None),
    ("Bash", {"command": "ls -la ~/Documents"}, None),
    ("Bash", {"command": "python3 strumenti/delera.py api GET /contacts/x"}, None),
    ("Bash", {"command": "echo 'la ricerca è pronta' > ricerca.txt"}, None),
]


@pytest.fixture(scope="module")
def guardia_mac(tmp_path_factory):
    return guardia_in(tmp_path_factory.mktemp("bot-m"), CASA_M, BOT_M,
                      ["/Users/agente/agente-immobiliare/agenzia.toml", PLIST])


@pytest.mark.parametrize("tool,dati,atteso", CASI_MAC, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASI_MAC)])
def test_mac(guardia_mac, tool, dati, atteso):
    assert decisione(guardia_mac, tool, dati) == atteso


# --- lotti di Delera: conferma solo se dentro c'è un DELETE ---

def test_un_lotto_con_un_delete_chiede_conferma_e_uno_senza_parte(guardia_mac, tmp_path):
    (tmp_path / "solo-scritture.jsonl").write_text(
        '{"metodo": "POST", "percorso": "/contacts/"}\n{"metodo": "PUT", "percorso": "/contacts/x"}\n', encoding="utf-8")
    (tmp_path / "con-delete.jsonl").write_text(
        '{"metodo": "POST", "percorso": "/contacts/"}\n{"metodo": "delete", "percorso": "/contacts/x"}\n',
        encoding="utf-8")
    comando = "python3 strumenti/delera.py lotto {}"
    assert decisione(guardia_mac, "Bash", {"command": comando.format("solo-scritture.jsonl")}, str(tmp_path)) is None
    assert decisione(guardia_mac, "Bash", {"command": comando.format("con-delete.jsonl")}, str(tmp_path)) == "ask"
    assert decisione(guardia_mac, "Bash", {"command": comando.format(tmp_path / "con-delete.jsonl")}) == "ask"
    assert decisione(guardia_mac, "Bash", {"command": comando.format("manca.jsonl")}, str(tmp_path)) == "ask"


def test_un_evento_illeggibile_chiede_conferma(guardia_mac):
    r = subprocess.run([sys.executable, str(guardia_mac)], input="non è json", capture_output=True, text=True,
                       encoding="utf-8", check=True)
    assert json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "ask"


def test_senza_guardia_json_protegge_la_sua_cartella(tmp_path):
    cartella = tmp_path / "bot"
    cartella.mkdir()
    shutil.copy(GUARDIA, cartella / "guardia.py")
    g = cartella / "guardia.py"
    assert decisione(g, "Write", {"file_path": str(cartella / "CLAUDE.md")}) == "deny"
    assert decisione(g, "Write", {"file_path": str(cartella / "consegne" / "a.pdf")}) is None
