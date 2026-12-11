"""Host nativo del ponte tra il motore e l'estensione Chrome dei portali.

Chrome lo lancia quando l'estensione chiama connectNative e gli parla sullo stdio: 4 byte di lunghezza nell'ordine
della macchina, poi il messaggio in JSON UTF-8. Il motore gli parla su una pipe locale protetta da un segreto
(multiprocessing.connection), anche lì in JSON. L'host inoltra ogni richiesta del motore all'estensione, riporta la
risposta e muore quando Chrome chiude lo stdin.

Solo libreria standard e nessun import del pacchetto: installa_ponte.py copia questo file in cartella(), dove Chrome
lo trova anche dopo un aggiornamento del plugin. Il motore lo importa per le costanti e il protocollo, e l'import non
legge l'ambiente: cartella e indirizzo si calcolano quando servono.
"""

import getpass
import itertools
import json
import os
import struct
import sys
import threading
from concurrent.futures import Future
from concurrent.futures import TimeoutError as Scaduto
from dataclasses import dataclass
from multiprocessing.connection import AuthenticationError, Connection, Listener
from pathlib import Path
from typing import BinaryIO

NOME = "it.uppify.agente_immobiliare"
ID_ESTENSIONE = "ldckcjmogccphjflbnbbnmnlnigbjffa"
# Chrome rifiuta i messaggi oltre 1 MB dall'host all'estensione; nell'altro verso, dove viaggiano le pagine e i
# risultati delle fetch, il tetto è 64 MiB e lo controlla l'estensione.
MASSIMO_VERSO_CHROME = 1024 * 1024
MASSIMO_VERSO_HOST = 64 * 1024 * 1024
ATTESA_ESTENSIONE_SECONDI = 60  # più del caricamento di una pagina in ponte.js: test_estensione lo controlla


def cartella() -> Path:
    """Dove installa_ponte.py mette host, lanciatore e segreto (Windows o macOS: altrove non si installa)."""
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "agente-immobiliare-ponte"
    return Path.home() / "Library" / "Application Support" / "agente-immobiliare-ponte"


def indirizzo() -> str:
    # Il nome dell'utente nella pipe: due utenti dello stesso PC non si rubano il ponte.
    if sys.platform == "win32":
        return rf"\\.\pipe\agente-immobiliare-ponte-{getpass.getuser()}"
    return str(cartella() / "ponte.sock")


class MessaggioTroppoGrande(ValueError):
    pass


def segreto() -> bytes:
    """La chiave della pipe, scritta da installa_ponte.py. FileNotFoundError se il ponte non è installato."""
    return (cartella() / "segreto").read_text(encoding="utf-8").strip().encode("utf-8")


def impacchetta(messaggio: dict, massimo: int = MASSIMO_VERSO_CHROME) -> bytes:
    """Un messaggio sullo stdio di Chrome: lunghezza in 4 byte e JSON UTF-8, entro il tetto del verso."""
    corpo = json.dumps(messaggio, ensure_ascii=False).encode("utf-8")
    if len(corpo) > massimo:
        raise MessaggioTroppoGrande(
            f"messaggio di {len(corpo)} byte: Chrome accetta al massimo {massimo} byte in questo verso")
    return struct.pack("=I", len(corpo)) + corpo


def leggi(entrata: BinaryIO) -> dict | None:
    """Il prossimo messaggio di Chrome, o None quando Chrome ha chiuso lo stdin."""
    testa = entrata.read(4)
    if len(testa) < 4:
        return None
    lunghezza = struct.unpack("=I", testa)[0]
    corpo = entrata.read(lunghezza)
    if len(corpo) < lunghezza:
        return None
    return json.loads(corpo.decode("utf-8"))


def manda(conn: Connection, messaggio: dict) -> None:
    """Un messaggio sulla pipe tra il motore e l'host."""
    conn.send_bytes(json.dumps(messaggio, ensure_ascii=False).encode("utf-8"))


def ricevi(conn: Connection) -> dict:
    return json.loads(conn.recv_bytes().decode("utf-8"))


@dataclass(frozen=True)
class Risposta:
    """L'esito di un'operazione dell'estensione: il risultato, oppure l'errore se non è None."""
    risultato: object = None
    errore: str | None = None

    @classmethod
    def da(cls, messaggio: dict) -> "Risposta":
        if messaggio.get("ok"):
            return cls(risultato=messaggio.get("risultato"))
        return cls(errore=messaggio.get("errore") or "errore senza messaggio")

    def messaggio(self) -> dict:
        if self.errore is not None:
            return {"ok": False, "errore": self.errore}
        return {"ok": True, "risultato": self.risultato}


class Host:
    """Accoppia ogni richiesta del motore con la risposta dell'estensione tramite un id che assegna lui."""

    def __init__(self, uscita: BinaryIO):
        self._uscita = uscita
        self._scrittura = threading.Lock()
        self._attese: dict[int, Future] = {}
        self._contatore = itertools.count(1)

    def leggi_da(self, entrata: BinaryIO) -> None:
        """Smista le risposte dell'estensione finché Chrome tiene aperto lo stdin."""
        while (risposta := leggi(entrata)) is not None:
            attesa = self._attese.get(risposta.get("id"))
            if attesa:
                attesa.set_result(risposta)

    def inoltra(self, op: str, args: dict) -> Risposta:
        n = next(self._contatore)
        try:
            pacchetto = impacchetta({"id": n, "op": op, "args": args})
        except MessaggioTroppoGrande as e:
            return Risposta(errore=f"richiesta troppo grande, {e}")
        attesa = self._attese[n] = Future()
        try:
            with self._scrittura:
                self._uscita.write(pacchetto)
                self._uscita.flush()
            return Risposta.da(attesa.result(ATTESA_ESTENSIONE_SECONDI))
        except Scaduto:
            return Risposta(errore=f"l'estensione non ha risposto in {ATTESA_ESTENSIONE_SECONDI} s")
        finally:
            del self._attese[n]

    def servi(self, conn: Connection) -> None:
        """Una connessione del motore: una richiesta alla volta, finché il motore la chiude."""
        with conn:
            try:
                while True:
                    richiesta = ricevi(conn)
                    manda(conn, self.inoltra(richiesta["op"], richiesta.get("args") or {}).messaggio())
            except (EOFError, OSError):
                pass

    def ascolta(self, ascolto: Listener) -> None:
        while True:
            try:
                conn = ascolto.accept()
            except (AuthenticationError, ConnectionError, EOFError) as e:  # chiave sbagliata, motore caduto
                _log("connessione rifiutata:", e)
                continue
            threading.Thread(target=self.servi, args=(conn,), daemon=True).start()


def _log(*parti) -> None:
    sys.stderr.buffer.write(("host: " + " ".join(map(str, parti)) + "\n").encode("utf-8"))
    sys.stderr.buffer.flush()


def main() -> None:
    if sys.platform == "win32":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    host = Host(sys.stdout.buffer)

    def finche_chrome_resta():
        try:
            host.leggi_da(sys.stdin.buffer)
        except ValueError as e:  # JSON o UTF-8 rotto: le risposte non si accoppiano più, meglio farsi rilanciare
            _log("messaggio illeggibile da Chrome, esco:", e)
            os._exit(1)
        os._exit(0)

    threading.Thread(target=finche_chrome_resta, daemon=True).start()
    # L'estensione caricata in due profili di Chrome lancia due host: il secondo esce e lascia il ponte al primo.
    secondo = "un altro host serve già il ponte (l'estensione è caricata in un altro profilo di Chrome?): esco"
    dove = indirizzo()
    if sys.platform != "win32":
        import fcntl
        blocco = open(cartella() / "host.lock", "wb")  # noqa: SIM115, resta aperto e bloccato finché l'host vive
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            _log(secondo)
            os._exit(0)
        if os.path.exists(dove):
            os.unlink(dove)  # col blocco in mano, il socket è di un host morto
    try:
        ascolto = Listener(dove, authkey=segreto())
    except PermissionError:  # Windows: Listener crea la pipe con FILE_FLAG_FIRST_PIPE_INSTANCE
        _log(secondo)
        os._exit(0)
    with ascolto:
        _log("in ascolto su", dove)
        host.ascolta(ascolto)


if __name__ == "__main__":
    main()
