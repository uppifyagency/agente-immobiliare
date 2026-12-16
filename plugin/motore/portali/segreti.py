"""Segreti dell'agente cifrati per l'utente del computer: una sola interfaccia, due casseforti.

- Windows: DPAPI (CryptProtectData) su un file nella cartella del ponte. Solo l'utente Windows che l'ha scritto può
  rileggerlo. La copia opzionale per il bot senza desktop usa invece DPAPI macchina e ACL (bot_windows.py).
- macOS: il Portachiavi di login, voce "password generica" con servizio `agente-immobiliare` e account = nome del
  segreto. Si usa il comando `security`; il valore passa sullo stdin di `security -i`, mai negli argomenti del
  processo, così non compare in `ps`. Si salva in base64: `find-generic-password -w` stampa in esadecimale i dati
  che non sono ASCII stampabile, e il base64 lo è sempre, quindi la lettura non è mai ambigua.

    salva("tavolare-token", jwt)   leggi("tavolare-token") -> str ("" se manca)   cancella("tavolare-token")
"""
import base64
import binascii
import re
import subprocess
import sys

from . import host

SERVIZIO = "agente-immobiliare"
_NOME_AMMESSO = re.compile(r"[a-z0-9][a-z0-9._-]*\Z")
VOCE_MANCANTE = 44  # errSecItemNotFound, il codice d'uscita di `security` quando la voce non c'è


class ErroreSegreti(OSError):
    pass


def _controlla(nome: str) -> None:
    if not _NOME_AMMESSO.match(nome):
        raise ValueError(f"nome di segreto non ammesso: {nome!r} (minuscole, cifre, punto, trattino)")


# --- Windows: DPAPI su file ---

def _file(nome: str):
    return host.cartella() / f"{nome}.bin"


def _dpapi(dati: bytes, cifra: bool, *, macchina: bool = False) -> bytes:
    """CryptProtectData / CryptUnprotectData: solo l'utente Windows che l'ha scritto può rileggerlo."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    ingresso = Blob(len(dati), ctypes.cast(ctypes.create_string_buffer(dati, len(dati)), ctypes.POINTER(ctypes.c_char)))
    uscita = Blob()
    funzione = ctypes.windll.crypt32.CryptProtectData if cifra else ctypes.windll.crypt32.CryptUnprotectData
    flag = 4 if cifra and macchina else 0  # CRYPTPROTECT_LOCAL_MACHINE
    if not funzione(ctypes.byref(ingresso), None, None, None, None, flag, ctypes.byref(uscita)):
        raise ErroreSegreti(f"DPAPI: errore {ctypes.GetLastError()}")
    try:
        return ctypes.string_at(uscita.pbData, uscita.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(uscita.pbData)


# --- macOS: Portachiavi con `security` ---

def _security(argomenti: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["/usr/bin/security", *argomenti], input=stdin, capture_output=True, text=True,
                          encoding="utf-8", timeout=30)


def _portachiavi_salva(nome: str, valore: str) -> None:
    # Il base64 non ha spazi né virgolette: nessun carattere del segreto si scontra con il parser di `security -i`.
    # -U: aggiorna la voce se c'è già.
    codificato = base64.b64encode(valore.encode("utf-8")).decode("ascii")
    comando = f"add-generic-password -U -s {SERVIZIO} -a {nome} -l {SERVIZIO}-{nome} -w {codificato}\n"
    r = _security(["-i"], stdin=comando)
    if r.returncode != 0 or r.stderr.strip():
        raise ErroreSegreti(f"Portachiavi: scrittura di {nome} non riuscita: {r.stderr.strip() or r.returncode}")


def _portachiavi_leggi(nome: str) -> str:
    r = _security(["find-generic-password", "-s", SERVIZIO, "-a", nome, "-w"])
    if r.returncode == VOCE_MANCANTE:
        return ""
    if r.returncode != 0:
        raise ErroreSegreti(f"Portachiavi: lettura di {nome} non riuscita: {r.stderr.strip() or r.returncode}")
    try:
        return base64.b64decode(r.stdout.strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise ErroreSegreti(f"Portachiavi: la voce {nome} non è stata scritta da questo modulo") from None


def _portachiavi_cancella(nome: str) -> bool:
    r = _security(["delete-generic-password", "-s", SERVIZIO, "-a", nome])
    if r.returncode == VOCE_MANCANTE:
        return False
    if r.returncode != 0:
        raise ErroreSegreti(f"Portachiavi: cancellazione di {nome} non riuscita: {r.stderr.strip() or r.returncode}")
    return True


# --- interfaccia ---

def _piattaforma() -> str:
    if sys.platform in ("win32", "darwin"):
        return sys.platform
    raise ErroreSegreti("i segreti cifrati si salvano solo su Windows (DPAPI) e macOS (Portachiavi)")


def salva(nome: str, valore: str) -> None:
    _controlla(nome)
    if _piattaforma() == "darwin":
        _portachiavi_salva(nome, valore)
        return
    if nome == "telegram-token":
        (host.cartella() / "telegram-autonomo.bin").unlink(missing_ok=True)
    _file(nome).parent.mkdir(parents=True, exist_ok=True)
    _file(nome).write_bytes(_dpapi(valore.encode("utf-8"), cifra=True))


def leggi(nome: str) -> str:
    """Il segreto salvato, o "" se non c'è."""
    _controlla(nome)
    if _piattaforma() == "darwin":
        return _portachiavi_leggi(nome)
    try:
        return _dpapi(_file(nome).read_bytes(), cifra=False).decode("utf-8")
    except FileNotFoundError:
        return ""


def cancella(nome: str) -> bool:
    """True se c'era e l'ha tolto."""
    _controlla(nome)
    if _piattaforma() == "darwin":
        return _portachiavi_cancella(nome)
    if nome == "telegram-token":
        (host.cartella() / "telegram-autonomo.bin").unlink(missing_ok=True)
    try:
        _file(nome).unlink()
        return True
    except FileNotFoundError:
        return False
