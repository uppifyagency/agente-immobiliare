"""Sessione Windows senza desktop, con controllo del processo Telegram del bot."""
import os
import threading
import time
from pathlib import Path


def lettore(terminale):
    # Svuota il terminale per non bloccare Claude. Non registrare conversazioni.
    try:
        while terminale.isalive():
            terminale.read(4096)
    except (EOFError, OSError):
        pass


def pid_canale(file: Path):
    try:
        numero = int(file.read_text(encoding="utf-8-sig").strip())
        return numero if numero > 0 else None
    except (ValueError, OSError):
        return None


def controlla(terminale, pronto, pausa=time.sleep):
    assenze = 0
    while terminale.isalive():
        pausa(30)
        if not terminale.isalive():
            break
        assenze = 0 if pronto() else assenze + 1
        if assenze >= 4:
            print("Canale Telegram assente da quattro controlli", flush=True)
            return 1
    return 1  # anche una chiusura normale deve far ripartire il servizio


def esegui(argv, cartella, ambiente, stato):
    import psutil
    from winpty import PtyProcess

    file = stato / "bot.pid"
    precedente = pid_canale(file)
    if precedente and psutil.pid_exists(precedente):
        try:
            if psutil.Process(precedente).name().lower() == "bun.exe":
                print("Canale Telegram già in uso", flush=True)
                return 1
        except psutil.NoSuchProcess:
            pass

    ambiente = {k.upper(): v for k, v in ambiente.items()}
    ambiente["PATH"] = str(Path.home() / ".bun/bin") + os.pathsep + ambiente.get("PATH", "")
    terminale = PtyProcess.spawn(argv, cwd=str(cartella), env=ambiente, dimensions=(40, 125))
    try:
        radice = psutil.Process(terminale.pid)
        threading.Thread(target=lettore, args=(terminale,), daemon=True).start()

        def pronto():
            pid = pid_canale(file)
            try:
                return bool(pid and any(p.pid == pid and p.name().lower() == "bun.exe"
                                        for p in radice.children(recursive=True)))
            except psutil.Error:
                return False

        return controlla(terminale, pronto)
    finally:
        if terminale.isalive():
            terminale.close(force=True)


def file_servizio():
    from .portali import host
    return host.cartella() / "telegram-autonomo.bin"


def prepara_token(token, file=None):
    """S4U non carica le chiavi DPAPI personali. Protegge il solo token del canale."""
    import subprocess
    import tempfile
    from .portali import segreti

    if not token:
        raise segreti.ErroreSegreti("Configurare il token Telegram prima dell'avvio autonomo")
    file = file or file_servizio()
    file.parent.mkdir(parents=True, exist_ok=True)
    dati = segreti._dpapi(token.encode("utf-8"), cifra=True, macchina=True)
    # Imposta i permessi prima di scrivere. Nessun segreto sulla riga di comando.
    script = """
$ErrorActionPreference = 'Stop'
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = New-Object Security.AccessControl.FileSecurity
$acl.SetAccessRuleProtection($true, $false)
$acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($sid, 'FullControl', 'Allow'))
Set-Acl -LiteralPath $env:BOT_FILE_TEMP -AclObject $acl
"""
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as tmp:
        percorso = Path(tmp.name)
    try:
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], check=True,
                       env={**os.environ, "BOT_FILE_TEMP": str(percorso)}, timeout=30)
        percorso.write_bytes(dati)
        percorso.replace(file)
    except (OSError, subprocess.SubprocessError) as exc:
        raise segreti.ErroreSegreti("Impossibile proteggere il token del servizio Windows") from exc
    finally:
        percorso.unlink(missing_ok=True)


def leggi_token():
    from .portali import segreti
    try:
        return segreti._dpapi(file_servizio().read_bytes(), cifra=False).decode("utf-8")
    except FileNotFoundError:
        return ""
