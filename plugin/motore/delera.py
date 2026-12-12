"""Il CRM Delera (white label di GoHighLevel) dall'API v2: l'unico modulo che ci parla.

Accesso: il PIT (Private Integration Token) della location sta cifrato in `segreti` con il nome `delera-pit`, la
location in `agenzia.toml` ([delera] location_id). Li scrive la configurazione guidata.

`_LOCATION_` in percorso, query e corpo diventa l'id della location.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import agenzia
from .portali import segreti
from .trasporto import _contesto_tls

BASE = "https://services.leadconnectorhq.com"
VERSIONE = "2021-07-28"
USER_AGENT = "agente-immobiliare/0.1"  # con l'agente predefinito di urllib l'API risponde 403
NOME_SEGRETO = "delera-pit"
OGGETTO_IMMOBILE = "custom_objects.immobile"


class ErroreDelera(RuntimeError):
    pass


@dataclass
class Delera:
    token: str
    location: str
    base: str = field(default_factory=lambda: BASE)  # letto a ogni istanza: i test lo spostano in locale
    _apri: object = field(default=None, repr=False)

    def __post_init__(self):
        self._apri = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_contesto_tls())).open

    @classmethod
    def da_configurazione(cls) -> "Delera":
        location = agenzia.carica().delera_location
        token = segreti.leggi(NOME_SEGRETO)
        if not token:
            raise ErroreDelera(f"manca il PIT di Delera su questo computer: lancia `{agenzia.COMANDO_CONFIGURA}`")
        return cls(token, location)

    def chiama(self, metodo: str, percorso: str, query: dict | None = None, corpo=None) -> tuple[int, object]:
        """(stato HTTP, risposta letta come JSON o testo). Non solleva per gli errori HTTP: decide chi chiama."""
        percorso = sostituisci(normalizza(percorso), self.location)
        query, corpo = sostituisci(query or {}, self.location), sostituisci(corpo, self.location)
        url = self.base + percorso + (("&" if "?" in percorso else "?") + urllib.parse.urlencode(query) if query else "")
        richiesta = urllib.request.Request(
            url, method=metodo.upper(), data=json.dumps(corpo).encode("utf-8") if corpo is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Version": VERSIONE, "Accept": "application/json",
                     "Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            with self._apri(richiesta, timeout=60) as risposta:
                stato, grezzo = risposta.status, risposta.read()
        except urllib.error.HTTPError as errore:
            stato, grezzo = errore.code, errore.read()
        except urllib.error.URLError as errore:
            raise ErroreDelera(f"Delera non risponde ({errore.reason}): controlla la connessione a internet") from None
        try:
            return stato, json.loads(grezzo) if grezzo else None
        except json.JSONDecodeError:
            return stato, grezzo.decode("utf-8", "replace")

    def ok(self, metodo: str, percorso: str, query: dict | None = None, corpo=None):
        """Come chiama, ma un errore HTTP diventa ErroreDelera con stato e messaggio."""
        stato, dati = self.chiama(metodo, percorso, query, corpo)
        if stato >= 400:
            messaggio = dati.get("message") if isinstance(dati, dict) else dati
            raise ErroreDelera(f"{metodo.upper()} {percorso}: HTTP {stato} {messaggio}")
        return dati


def sostituisci(valore, location: str):
    if isinstance(valore, str):
        return valore.replace("_LOCATION_", location)
    if isinstance(valore, list):
        return [sostituisci(v, location) for v in valore]
    if isinstance(valore, dict):
        return {k: sostituisci(v, location) for k, v in valore.items()}
    return valore


def normalizza(percorso: str) -> str:
    # Git Bash trasforma "/contacts/x" in "C:/Program Files/Git/contacts/x": si toglie il prefisso e si accetta anche
    # il percorso senza barra iniziale.
    percorso = re.sub(r"^[A-Za-z]:/.*?/Git(/usr)?/", "/", percorso.replace("\\", "/"))
    return percorso if percorso.startswith("/") else "/" + percorso


# --- lettura della location ---

def location(d: Delera) -> dict:
    """Il nome della location: la prova che PIT e location vanno insieme."""
    dati = d.ok("GET", "/locations/_LOCATION_")
    return {"id": d.location, "nome": (dati.get("location") or {}).get("name")}


def mappa(d: Delera) -> dict:
    """Utenti, pipeline con le fasi, calendari con i membri, oggetti, campi personalizzati: gli id da usare."""
    def get(percorso, **query):
        stato, dati = d.chiama("GET", percorso, query)
        return dati if stato < 400 and isinstance(dati, dict) else {"errore": stato, "dettaglio": dati}

    utenti = get("/users/", locationId=d.location)
    pipeline = get("/opportunities/pipelines", locationId=d.location)
    calendari = get("/calendars/", locationId=d.location)
    oggetti = get("/objects/", locationId=d.location)
    campi_contatto = get("/locations/_LOCATION_/customFields", model="contact")
    campi_opp = get("/locations/_LOCATION_/customFields", model="opportunity")
    immobile = get(f"/custom-fields/object-key/{OGGETTO_IMMOBILE}", locationId=d.location)
    associazioni = get("/associations/", locationId=d.location)
    errori = {nome: v for nome, v in (("utenti", utenti), ("pipeline", pipeline), ("calendari", calendari),
                                      ("oggetti", oggetti), ("campi_contatto", campi_contatto),
                                      ("campi_opportunita", campi_opp)) if "errore" in v}
    return {
        "location": d.location,
        "utenti": [{"id": u.get("id"), "nome": u.get("name"), "email": u.get("email"),
                    "ruolo": (u.get("roles") or {}).get("role")} for u in utenti.get("users", [])],
        "pipeline": [{"id": p["id"], "nome": p["name"], "fasi": [{"id": s["id"], "nome": s["name"]} for s in p.get("stages", [])]}
                     for p in pipeline.get("pipelines", [])],
        "calendari": [{"id": c["id"], "nome": c.get("name"), "membri": [m.get("userId") for m in c.get("teamMembers") or []]}
                      for c in calendari.get("calendars", [])],
        "oggetti": [{"chiave": o.get("key"), "nome": (o.get("labels") or {}).get("singular")} for o in oggetti.get("objects", [])],
        "campi_contatto": _campi(campi_contatto.get("customFields", [])),
        "campi_opportunita": _campi(campi_opp.get("customFields", [])),
        "campi_immobile": _campi(immobile.get("fields", [])),
        "collegamenti": [{"id": a.get("id"), "chiave": a.get("key"), "da": a.get("firstObjectKey"),
                          "a": a.get("secondObjectKey"), "etichette": [a.get("firstObjectLabel"), a.get("secondObjectLabel")]}
                         for a in associazioni.get("associations", [])],
        **({"errori": errori} if errori else {}),
    }


def _campi(campi: list) -> list:
    return [{"id": c.get("id"), "chiave": c.get("fieldKey"), "nome": c.get("name"), "tipo": c.get("dataType")} for c in campi]


# --- oggetto Immobile ---
# I campi che servono agli annunci (Getrix e idealista) e alla ricerca per indirizzo. Le scelte singole hanno come
# chiave il testo in minuscolo con "_" al posto di spazi e simboli: "Buono o abitabile" -> "buono_o_abitabile".

def _opzioni(*etichette: str) -> list[dict]:
    return [{"key": re.sub(r"[^a-z0-9]+", "_", e.lower()).strip("_"), "label": e} for e in etichette]


CAMPO_PRINCIPALE = {"chiave": "indirizzo", "nome": "Indirizzo", "tipo": "TEXT"}
CAMPI_IMMOBILE = [
    {"chiave": "citta", "nome": "Città", "tipo": "TEXT"},
    {"chiave": "tipologia", "nome": "Tipologia", "tipo": "SINGLE_OPTIONS", "opzioni": _opzioni(
        "Appartamento", "Attico", "Villa o villetta", "Terratetto", "Rustico o casale", "Loft o open space",
        "Box o posto auto", "Ufficio", "Negozio o locale", "Magazzino", "Terreno", "Altro")},
    {"chiave": "superficie_mq", "nome": "Superficie commerciale (m²)", "tipo": "NUMERICAL"},
    {"chiave": "locali", "nome": "Locali", "tipo": "NUMERICAL"},
    {"chiave": "bagni", "nome": "Bagni", "tipo": "NUMERICAL"},
    {"chiave": "piano", "nome": "Piano", "tipo": "TEXT"},
    {"chiave": "stato_immobile", "nome": "Stato dell'immobile", "tipo": "SINGLE_OPTIONS", "opzioni": _opzioni(
        "Nuovo o in costruzione", "Ottimo o ristrutturato", "Buono o abitabile", "Da ristrutturare")},
    {"chiave": "classe_energetica", "nome": "Classe energetica", "tipo": "SINGLE_OPTIONS", "opzioni": _opzioni(
        "A4", "A3", "A2", "A1", "B", "C", "D", "E", "F", "G", "Non classificabile", "In attesa di certificazione",
        "Esente")},
    {"chiave": "descrizione_annuncio", "nome": "Descrizione annuncio", "tipo": "LARGE_TEXT"},
]
# I collegamenti fra contatto e immobile: chi vende, chi è interessato, chi se l'è aggiudicato all'asta.
COLLEGAMENTI = [
    {"chiave": "immobile_venditore", "etichetta_contatto": "Venditore", "etichetta_immobile": "Immobile in vendita"},
    {"chiave": "immobile_acquirente_interessato", "etichetta_contatto": "Acquirente interessato",
     "etichetta_immobile": "Immobile di interesse"},
    {"chiave": "immobile_aggiudicatario", "etichetta_contatto": "Aggiudicatario", "etichetta_immobile": "Immobile aggiudicato"},
]


def stato_immobile(d: Delera) -> dict:
    """Cosa c'è e cosa manca dell'oggetto Immobile: oggetto, campi, collegamenti. Solo lettura."""
    stato, dati = d.chiama("GET", f"/custom-fields/object-key/{OGGETTO_IMMOBILE}", {"locationId": d.location})
    if stato == 400 and "Invalid object key" in json.dumps(dati):
        return {"oggetto": False, "campi_mancanti": [c["chiave"] for c in CAMPI_IMMOBILE],
                "collegamenti_mancanti": [c["chiave"] for c in COLLEGAMENTI], "cartella": None}
    if stato >= 400:
        raise ErroreDelera(f"lettura dell'oggetto Immobile: HTTP {stato} {dati}")
    campi = {c.get("fieldKey"): c for c in dati.get("fields", [])}
    principale = campi.get(f"{OGGETTO_IMMOBILE}.{CAMPO_PRINCIPALE['chiave']}") or next(iter(campi.values()), {})
    collegamenti = {a.get("key") for a in d.ok("GET", "/associations/", {"locationId": d.location}).get("associations", [])}
    return {
        "oggetto": True,
        "campi_mancanti": [c["chiave"] for c in CAMPI_IMMOBILE if f"{OGGETTO_IMMOBILE}.{c['chiave']}" not in campi],
        "collegamenti_mancanti": [c["chiave"] for c in COLLEGAMENTI if c["chiave"] not in collegamenti],
        "cartella": principale.get("parentId"),
    }


def prepara_immobile(d: Delera) -> list[str]:
    """Crea quello che manca dell'oggetto Immobile e torna cosa ha creato ([] se c'era tutto). Non tocca i record.

    Si ferma al primo errore (ErroreDelera): niente tentativi in ciclo. Rilanciarla riprende da dove si era fermata."""
    fatto = []
    stato = stato_immobile(d)
    if not stato["oggetto"]:
        d.ok("POST", "/objects/", corpo={
            "locationId": d.location, "key": OGGETTO_IMMOBILE,
            "labels": {"singular": "Immobile", "plural": "Immobili"},
            "description": "Gli immobili dell'agenzia: indirizzo e dati per gli annunci",
            "primaryDisplayPropertyDetails": {"key": f"{OGGETTO_IMMOBILE}.{CAMPO_PRINCIPALE['chiave']}",
                                              "name": CAMPO_PRINCIPALE["nome"], "dataType": CAMPO_PRINCIPALE["tipo"]}})
        fatto.append("oggetto Immobile")
        stato = stato_immobile(d)
    for campo in (c for c in CAMPI_IMMOBILE if c["chiave"] in stato["campi_mancanti"]):
        corpo = {"locationId": d.location, "name": campo["nome"], "dataType": campo["tipo"],
                 "fieldKey": f"{OGGETTO_IMMOBILE}.{campo['chiave']}", "objectKey": OGGETTO_IMMOBILE,
                 "parentId": stato["cartella"], "showInForms": True}
        if "opzioni" in campo:
            corpo["options"] = campo["opzioni"]
        d.ok("POST", "/custom-fields/", corpo=corpo)
        fatto.append(f"campo {campo['nome']}")
    for c in (c for c in COLLEGAMENTI if c["chiave"] in stato["collegamenti_mancanti"]):
        d.ok("POST", "/associations/", corpo={
            "locationId": d.location, "key": c["chiave"], "firstObjectKey": "contact",
            "firstObjectLabel": c["etichetta_contatto"], "secondObjectKey": OGGETTO_IMMOBILE,
            "secondObjectLabel": c["etichetta_immobile"]})
        fatto.append(f"collegamento {c['etichetta_contatto']}")
    return fatto


def numero(valore) -> str:
    """Un campo NUMERICAL della scheda come lo scrive una persona: 85.0 -> "85", 72.5 -> "72.5", vuoto -> ""."""
    if valore in (None, ""):
        return ""
    try:
        n = float(valore)
    except (TypeError, ValueError):
        return str(valore)
    return str(int(n)) if n.is_integer() else str(n)


def cerca_immobili(d: Delera, parola: str, quanti: int = 20) -> list[dict]:
    dati = d.ok("POST", f"/objects/{OGGETTO_IMMOBILE}/records/search",
                corpo={"locationId": d.location, "page": 1, "pageLimit": quanti, "query": parola})
    return dati.get("records", [])


def scheda_immobile(d: Delera, id_record: str) -> dict:
    """Le proprietà di un record Immobile, con le chiavi senza prefisso (indirizzo, citta, tipologia, …)."""
    dati = d.ok("GET", f"/objects/{OGGETTO_IMMOBILE}/records/{id_record}", {"locationId": d.location})
    return dati["record"]["properties"]


def crea_immobile(d: Delera, proprieta: dict) -> tuple[str, bool]:
    """(id, creato): se c'è già una scheda con lo stesso indirizzo torna quella e non ne crea un'altra."""
    if not proprieta.get("indirizzo"):
        raise ErroreDelera("la scheda Immobile vuole almeno l'indirizzo")
    gia = [r for r in cerca_immobili(d, proprieta["indirizzo"])
           if (r.get("properties") or {}).get("indirizzo") == proprieta["indirizzo"]]
    if gia:
        return gia[0]["id"], False
    # locationId nel corpo e non nell'URL: nell'URL l'API risponde 422
    dati = d.ok("POST", f"/objects/{OGGETTO_IMMOBILE}/records", corpo={"locationId": d.location, "properties": proprieta})
    return dati["record"]["id"], True
