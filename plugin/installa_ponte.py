"""Installa il ponte tra il motore dei portali e Google Chrome per l'utente di questo computer.

    python installa_ponte.py
    python installa_ponte.py --ricarica    # dopo un aggiornamento dei file dell'estensione

Copia l'host nativo e i file dell'estensione in una cartella che non cambia con gli aggiornamenti del plugin (la
cartella del plugin installato porta la versione nel nome), scrive il lanciatore con il Python che esegue questo file
e registra l'host per Chrome (Windows: HKCU; macOS: NativeMessagingHosts dell'utente). Rilanciarlo quando tutto è
già a posto non cambia nulla. L'estensione si carica a mano una volta da quella cartella; con --ricarica i file
nuovi vi vengono copiati e Chrome li rilegge attraverso il ponte, senza clic.
"""

import json
import os
import sys
import time
from pathlib import Path

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))

from motore.portali import host  # noqa: E402
from motore.portali.browser import NOME_ESTENSIONE, ricarica_estensione, stato_ponte  # noqa: E402

MANIFESTI_MAC = Path.home() / "Library" / "Application Support" / "Google" / "Chrome" / "NativeMessagingHosts"
CHIAVE_WINDOWS = rf"Software\Google\Chrome\NativeMessagingHosts\{host.NOME}"
ATTESA_PONTE_SECONDI = 15  # l'estensione ritenta il collegamento dopo 10 secondi, poi sempre più di rado


def _scrivi(percorso: Path, contenuto: bytes, modo: int = 0o644) -> bool:
    """Scrive solo se il contenuto è diverso, passando da un file temporaneo. True se ha cambiato qualcosa."""
    if percorso.exists() and percorso.read_bytes() == contenuto:
        return False
    provvisorio = percorso.with_name(percorso.name + ".nuovo")
    provvisorio.write_bytes(contenuto)
    os.chmod(provvisorio, modo)
    os.replace(provvisorio, percorso)
    return True


def _lanciatore() -> tuple[str, bytes]:
    if sys.platform == "win32":
        import ctypes
        oem = f"cp{ctypes.windll.kernel32.GetOEMCP()}"  # cmd.exe legge i .bat nella code page OEM, non in UTF-8
        return "host.bat", f'@echo off\r\n"{sys.executable}" -u "%~dp0host.py" %*\r\n'.encode(oem)
    return "host.sh", f'#!/bin/sh\nexec "{sys.executable}" -u "$(dirname "$0")/host.py" "$@"\n'.encode("utf-8")


def _registra_windows(manifesto: Path) -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHIAVE_WINDOWS) as chiave:
            if winreg.QueryValueEx(chiave, "")[0] == str(manifesto):
                return False
    except OSError:
        pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHIAVE_WINDOWS) as chiave:
        winreg.SetValueEx(chiave, "", 0, winreg.REG_SZ, str(manifesto))
    return True


def installa() -> list[str]:
    """Porta il ponte allo stato voluto e restituisce cosa ha cambiato: nulla se era già installato."""
    cambiati = []
    cartella = host.cartella()
    cartella.mkdir(parents=True, exist_ok=True)

    segreto = cartella / "segreto"
    if not segreto.exists():  # quello che c'è resta: l'host già avviato lo usa
        _scrivi(segreto, os.urandom(16).hex().encode("utf-8"), 0o600)
        cambiati.append(str(segreto))

    if _scrivi(cartella / "host.py", Path(host.__file__).read_bytes()):
        cambiati.append(str(cartella / "host.py"))
    (cartella / "estensione").mkdir(exist_ok=True)
    for sorgente in sorted((QUI / "estensione").iterdir()):
        if _scrivi(cartella / "estensione" / sorgente.name, sorgente.read_bytes()):
            cambiati.append(str(cartella / "estensione" / sorgente.name))
    nome, contenuto = _lanciatore()
    if _scrivi(cartella / nome, contenuto, 0o755):
        cambiati.append(str(cartella / nome))

    dove = cartella if sys.platform == "win32" else MANIFESTI_MAC
    dove.mkdir(parents=True, exist_ok=True)
    manifesto = dove / f"{host.NOME}.json"
    corpo = json.dumps({
        "name": host.NOME,
        "description": "Ponte tra il motore dei portali e l'estensione agente-immobiliare",
        "path": str(cartella / nome),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{host.ID_ESTENSIONE}/"],
    }, indent=2, ensure_ascii=False).encode("utf-8")
    if _scrivi(manifesto, corpo):
        cambiati.append(str(manifesto))
    if sys.platform == "win32" and _registra_windows(manifesto):
        cambiati.append("HKCU\\" + CHIAVE_WINDOWS)
    return cambiati


def main() -> None:
    if sys.platform not in ("win32", "darwin"):
        sys.exit("Il ponte si installa solo su Windows e macOS.")
    if "--ricarica" in sys.argv[1:]:
        installa()
        ricarica_estensione()
        print("Chrome rilegge i file dell'estensione.")
        return
    cambiati = installa()
    print("Ponte installato." if cambiati else "Ponte già installato, niente da cambiare.")
    for voce in cambiati:
        print("  scritto", voce)
    scadenza = time.monotonic() + ATTESA_PONTE_SECONDI
    while (stato := stato_ponte())["ponte"] != "funziona" and time.monotonic() < scadenza:
        time.sleep(1)
    if stato["ponte"] == "funziona" and stato["script_utente"] == "acceso":
        print("Chrome risponde: tutto pronto.")
        return
    print(f"\nChrome non è ancora pronto ({stato.get('script_utente', stato['ponte'])}). Una volta sola:")
    print("  1. In Google Chrome apri chrome://extensions e accendi Modalità sviluppatore (in alto a destra).")
    print(f"  2. Carica estensione non pacchettizzata, e scegli la cartella {host.cartella() / 'estensione'}")
    print(f"  3. In Dettagli di {NOME_ESTENSIONE} accendi Consenti script utente.")
    print("Poi rilancia questo comando per controllare.")


if __name__ == "__main__":
    main()
