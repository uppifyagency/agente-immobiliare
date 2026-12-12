"""La configurazione dell'agenzia: `agenzia.toml`, letto e controllato solo qui.

Il file sta in `~/agente-immobiliare/agenzia.toml`; la variabile d'ambiente AGENTE_IMMOBILIARE_AGENZIA può indicarne
un altro (per esempio per una prova in una cartella temporanea). Lo scrive la configurazione guidata
(`python -m motore.configura`); lo schema commentato è in `agenzia.esempio.toml` nella radice del repo.

I segreti non stanno qui: il PIT di Delera e il token del Tavolare li tiene `motore.portali.segreti`, cifrati per
l'utente del computer.

    agenzia = carica()               # Agenzia, oppure ErroreConfigurazione con cosa correggere
    agenzia.cartella("ricerche")     # sotto la cartella di lavoro, creata se manca
"""
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - Python 3.10
    import tomli as tomllib

VARIABILE = "AGENTE_IMMOBILIARE_AGENZIA"
PREDEFINITO = Path("~/agente-immobiliare/agenzia.toml")
PORTALI_ANNUNCI = ("getrix", "idealista", "subito")
COMANDO_CONFIGURA = "python -m motore.configura"


class ErroreConfigurazione(ValueError):
    """Il testo dice quale voce di agenzia.toml correggere, o di lanciare la configurazione guidata."""


@dataclass(frozen=True)
class Utente:
    nome: str
    delera_id: str
    ruolo: str


@dataclass(frozen=True)
class Tavolare:
    ufficio: str
    persona_spid: str


@dataclass(frozen=True)
class Ammesso:
    nome: str
    telegram_id: str


@dataclass(frozen=True)
class Telegram:
    cartella: Path               # la cartella del bot: cwd della sessione, con CLAUDE.md, guardia e consegne/
    responsabile: str            # chi fa dal computer quello che il bot non fa (cancellare file, impostazioni, …)
    ammessi: tuple[Ammesso, ...]

    @property
    def consegne(self) -> Path:
        """Dentro la cartella del bot: il bot non vede fuori dal suo cwd, e il connettore di Drive carica da qui."""
        return self.cartella / "consegne"


@dataclass(frozen=True)
class Agenzia:
    nome: str
    zone: tuple[str, ...]
    cartella_lavoro: Path
    cartella_consegne: Path
    delera_location: str
    utenti: tuple[Utente, ...]
    portali_annunci: tuple[str, ...]
    tavolare: Tavolare | None
    telegram: Telegram | None = None

    def cartella(self, nome: str) -> Path:
        """Una sottocartella della cartella di lavoro (ricerche, tavolare, annunci, …), creata se manca."""
        percorso = self.cartella_lavoro / nome
        percorso.mkdir(parents=True, exist_ok=True)
        return percorso


def percorso() -> Path:
    return Path(os.environ.get(VARIABILE) or PREDEFINITO).expanduser()


def leggi_grezzo(file: Path | None = None) -> dict:
    """Il contenuto del file così com'è, senza controlli: {} se manca. Serve alla configurazione guidata per
    proporre i valori di prima anche quando il file ha un errore."""
    file = file or percorso()
    try:
        return tomllib.loads(file.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def carica(file: Path | None = None) -> Agenzia:
    file = file or percorso()
    if not file.exists():
        raise ErroreConfigurazione(
            f"manca la configurazione dell'agenzia ({file}): dalla cartella del plugin lancia `{COMANDO_CONFIGURA}`")
    try:
        dati = tomllib.loads(file.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as errore:
        raise ErroreConfigurazione(f"{file} non si legge: {errore}. Correggilo o rilancia `{COMANDO_CONFIGURA}`") from None
    return da_dizionario(dati, str(file))


# --- controllo ---

SCHEMA = {
    "agenzia": {"nome", "zone"},
    "cartelle": {"lavoro", "consegne"},
    "delera": {"location_id"},
    "utenti": {"nome", "delera_id", "ruolo"},
    "annunci": {"portali"},
    "tavolare": {"ufficio", "persona_spid"},
    "telegram": {"cartella", "responsabile"},
    "ammessi": {"nome", "telegram_id"},
}
TABELLE_MULTIPLE = ("utenti", "ammessi")  # si scrivono [[utenti]] e [[ammessi]]
OBBLIGATORIE = ("agenzia", "delera")


def _testo(sezione: dict, nome: str, chiave: str, obbligatorio: bool = True) -> str:
    valore = sezione.get(chiave, "")
    if not isinstance(valore, str):
        raise ErroreConfigurazione(f"{nome}.{chiave} deve essere un testo tra virgolette, non {valore!r}")
    if obbligatorio and not valore.strip():
        raise ErroreConfigurazione(f"manca {nome}.{chiave}")
    return valore.strip()


def _elenco(sezione: dict, nome: str, chiave: str) -> tuple[str, ...]:
    valore = sezione.get(chiave, [])
    if not isinstance(valore, list) or not all(isinstance(v, str) and v.strip() for v in valore):
        raise ErroreConfigurazione(f'{nome}.{chiave} deve essere un elenco di testi, per esempio ["a", "b"]')
    return tuple(v.strip() for v in valore)


def _sconosciute(dati: dict, dove: str) -> None:
    for sezione, valore in dati.items():
        if sezione not in SCHEMA:
            raise ErroreConfigurazione(f"{dove}: sezione sconosciuta [{sezione}]; le sezioni sono {', '.join(SCHEMA)}")
        righe = valore if sezione in TABELLE_MULTIPLE else [valore]
        if not isinstance(righe, list) or not all(isinstance(r, dict) for r in righe):
            forma = f"[[{sezione}]]" if sezione in TABELLE_MULTIPLE else f"[{sezione}]"
            raise ErroreConfigurazione(f"{dove}: {sezione} va scritta come tabella {forma}")
        for riga in righe:
            for chiave in riga:
                if chiave not in SCHEMA[sezione]:
                    raise ErroreConfigurazione(
                        f"{dove}: chiave sconosciuta {sezione}.{chiave}; le chiavi sono {', '.join(sorted(SCHEMA[sezione]))}")


def da_dizionario(dati: dict, dove: str = "agenzia.toml") -> Agenzia:
    _sconosciute(dati, dove)
    for sezione in OBBLIGATORIE:
        if sezione not in dati:
            raise ErroreConfigurazione(f"{dove}: manca la sezione [{sezione}]; rilancia `{COMANDO_CONFIGURA}`")
    agenzia, delera = dati["agenzia"], dati["delera"]
    cartelle = dati.get("cartelle", {})
    lavoro = Path(_testo(cartelle, "cartelle", "lavoro", False) or "~/agente-immobiliare").expanduser()
    consegne = Path(_testo(cartelle, "cartelle", "consegne", False) or str(lavoro / "consegne")).expanduser()
    for nome, cartella in (("cartelle.lavoro", lavoro), ("cartelle.consegne", consegne)):
        if not cartella.is_absolute():
            raise ErroreConfigurazione(f"{dove}: {nome} deve essere un percorso completo (o iniziare con ~), non {cartella}")

    utenti = []
    for riga in dati.get("utenti", []):
        ruolo = _testo(riga, "utenti", "ruolo", False) or "agente"
        utenti.append(Utente(_testo(riga, "utenti", "nome"), _testo(riga, "utenti", "delera_id"), ruolo))

    portali = _elenco(dati.get("annunci", {}), "annunci", "portali")
    sconosciuti = [p for p in portali if p not in PORTALI_ANNUNCI]
    if sconosciuti:
        raise ErroreConfigurazione(
            f"{dove}: annunci.portali ha {', '.join(sconosciuti)}; i portali degli annunci sono {', '.join(PORTALI_ANNUNCI)}")

    tavolare = None
    if "tavolare" in dati and _testo(dati["tavolare"], "tavolare", "ufficio", False):
        from .portali.giornale import UFFICI  # qui e non in cima: giornale legge questo modulo
        scritto = _testo(dati["tavolare"], "tavolare", "ufficio")
        ufficio = next((u for u in UFFICI if u.lower() == scritto.lower()), None)
        if ufficio is None:
            raise ErroreConfigurazione(
                f"{dove}: tavolare.ufficio = {scritto!r} non è un ufficio tavolare; gli uffici sono {', '.join(UFFICI)}")
        tavolare = Tavolare(ufficio, _testo(dati["tavolare"], "tavolare", "persona_spid"))

    return Agenzia(
        nome=_testo(agenzia, "agenzia", "nome"),
        zone=_elenco(agenzia, "agenzia", "zone"),
        cartella_lavoro=lavoro,
        cartella_consegne=consegne,
        delera_location=_testo(delera, "delera", "location_id"),
        utenti=tuple(utenti),
        portali_annunci=portali,
        tavolare=tavolare,
        telegram=_telegram(dati, dove, lavoro),
    )


def _telegram(dati: dict, dove: str, lavoro: Path) -> Telegram | None:
    ammessi = []
    for riga in dati.get("ammessi", []):
        nome, numero = _testo(riga, "ammessi", "nome"), _testo(riga, "ammessi", "telegram_id")
        if not numero.isdigit():
            raise ErroreConfigurazione(
                f"{dove}: ammessi.telegram_id di {nome} deve essere il numero dell'utente Telegram (solo cifre, lo dà "
                f"@userinfobot), non {numero!r}")
        ammessi.append(Ammesso(nome, numero))
    if "telegram" not in dati:
        if ammessi:
            raise ErroreConfigurazione(f"{dove}: ci sono [[ammessi]] ma manca la sezione [telegram]")
        return None
    if not ammessi:
        raise ErroreConfigurazione(f"{dove}: [telegram] senza [[ammessi]]: nessuno potrebbe scrivere al bot")
    sezione = dati["telegram"]
    cartella = Path(_testo(sezione, "telegram", "cartella", False) or str(lavoro / "bot")).expanduser()
    if not cartella.is_absolute():
        raise ErroreConfigurazione(f"{dove}: telegram.cartella deve essere un percorso completo (o iniziare con ~)")
    return Telegram(cartella, _testo(sezione, "telegram", "responsabile", False) or ammessi[0].nome, tuple(ammessi))


# --- scrittura ---

def _valore(v) -> str:
    # Le stringhe JSON sono stringhe TOML valide: stesse virgolette e stesse sequenze \" \\ \n \uXXXX.
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_valore(x) for x in v) + "]"
    return json.dumps(v, ensure_ascii=False)


def in_toml(dati: dict) -> str:
    """Il dizionario nella forma di agenzia.toml: tabelle semplici, [[utenti]] e [[ammessi]], valori testo o elenco di testi."""
    righe = ["# Configurazione dell'agenzia per agente-immobiliare.",
             f"# La scrive `{COMANDO_CONFIGURA}`: rilanciala per cambiare una voce. Schema: agenzia.esempio.toml.", ""]
    for sezione in SCHEMA:
        if sezione not in dati:
            continue
        if sezione in TABELLE_MULTIPLE:
            for utente in dati[sezione]:
                righe.append(f"[[{sezione}]]")
                righe += [f"{k} = {_valore(v)}" for k, v in utente.items()]
                righe.append("")
            continue
        righe.append(f"[{sezione}]")
        righe += [f"{k} = {_valore(v)}" for k, v in dati[sezione].items()]
        righe.append("")
    return "\n".join(righe)


def scrivi(dati: dict, file: Path | None = None) -> Agenzia:
    """Controlla `dati`, li scrive (passando da un file temporaneo) e rilegge il file: torna l'Agenzia riletta."""
    file = file or percorso()
    da_dizionario(dati, str(file))
    file.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = file.with_name(file.name + ".nuovo")
    provvisorio.write_text(in_toml(dati), encoding="utf-8")
    os.replace(provvisorio, file)
    return carica(file)
