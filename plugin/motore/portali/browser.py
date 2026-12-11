"""L'unico modulo che parla con Chrome: l'estensione in plugin/estensione, tramite l'host nativo di host.py.

Niente CDP: il debug remoto accende navigator.webdriver e DataDome risponde col CAPTCHA
(sonda del 28/10/2026 su immobiliare). L'estensione esegue il JavaScript con chrome.userScripts nel mondo della
pagina, e vale uguale su Mac e Windows.
"""

from multiprocessing.connection import AuthenticationError, Client, Connection

from . import host
from .modello import ErrorePortale

ATTESA_RISPOSTA_SECONDI = host.ATTESA_ESTENSIONE_SECONDI + 10
NOME_ESTENSIONE = "agente-immobiliare"


class ErroreBrowser(ErrorePortale):
    pass


def _collega() -> Connection:
    try:
        chiave = host.segreto()
    except FileNotFoundError:
        raise ErroreBrowser(
            "il ponte con Chrome non è installato su questo computer: dalla cartella del plugin lancia una volta "
            "`python installa_ponte.py`") from None
    try:
        return Client(host.indirizzo(), authkey=chiave)
    except AuthenticationError:
        raise ErroreBrowser("il ponte con Chrome ha un segreto diverso: chiudi e riapri Google Chrome") from None
    except OSError:
        raise ErroreBrowser(
            f"Chrome non risponde: apri Google Chrome. Se è già aperto, in chrome://extensions accendi "
            f"l'estensione {NOME_ESTENSIONE}") from None


def _chiama(conn: Connection, op: str, **args):
    try:
        host.manda(conn, {"op": op, "args": args})
        if not conn.poll(ATTESA_RISPOSTA_SECONDI):
            raise ErroreBrowser(f"{op}: Chrome non ha risposto in {ATTESA_RISPOSTA_SECONDI} s")
        risposta = host.Risposta.da(host.ricevi(conn))
    except (EOFError, OSError):
        raise ErroreBrowser(f"{op}: il ponte con Chrome si è chiuso (Chrome è stato chiuso?)") from None
    if risposta.errore is not None:
        raise ErroreBrowser(f"{op}: {risposta.errore}")
    return risposta.risultato


def stato_ponte() -> dict:
    """Se il motore raggiunge l'estensione e se Chrome le lascia eseguire script: per dove_giro."""
    try:
        with _collega() as conn:
            stato = _chiama(conn, "stato")
    except ErroreBrowser as errore:
        return {"ponte": str(errore)}
    return {
        "ponte": "funziona",
        "script_utente": "acceso" if stato["userScripts"] else (
            f"spento: in chrome://extensions apri Dettagli di {NOME_ESTENSIONE} e accendi Consenti script utente"),
        "chrome": stato["chrome"],
    }


def ricarica_estensione() -> None:
    """Fa rileggere a Chrome i file dell'estensione, per esempio dopo un aggiornamento di ponte.js, senza clic."""
    with _collega() as conn:
        _chiama(conn, "ricarica")


class Scheda:
    """Una tab nel Chrome vero dell'utente, aperta all'ingresso e chiusa all'uscita.

    Dopo un CAPTCHA la tab resta aperta, perché l'umano lo risolve proprio lì.
    """

    def __init__(self, nuova_finestra: bool = False):
        self.nuova_finestra = nuova_finestra
        self.captcha = False
        self._conn: Connection | None = None
        self._tab: int | None = None

    def __enter__(self) -> "Scheda":
        self._conn = _collega()
        try:
            self._tab = _chiama(self._conn, "apri", nuovaFinestra=self.nuova_finestra)
        except ErroreBrowser:
            self._conn.close()
            raise
        return self

    def __exit__(self, *_) -> None:
        try:
            if not self.captcha:
                _chiama(self._conn, "chiudi", tab=self._tab)
        except ErroreBrowser:
            pass  # una tab non chiusa non deve far perdere gli annunci già letti
        finally:
            self._conn.close()

    def esegui(self, js: str) -> str:
        """Il valore dell'ultima espressione di `js` come testo: le stringhe come sono, il resto in JSON."""
        return _chiama(self._conn, "esegui", tab=self._tab, js=js)

    def vai(self, url: str) -> None:
        """Torna a pagina caricata e assestata; ErroreBrowser se non carica entro 45 secondi."""
        _chiama(self._conn, "vai", tab=self._tab, url=url)
