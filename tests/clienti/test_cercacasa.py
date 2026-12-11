"""Replay offline dell'HAR: nessuna richiesta di rete.

Un trasporto finto serve le risposte registrate nell'HAR in base a percorso + query, poi si
esegue Client.cerca per la ricerca catturata (provincia di Trieste, vendita, pagina 1) e si
controllano i risultati. La ricerca delle zone (api/zones/search) la serve `zone_finte`, con la forma
della risposta vista dal vivo il 12/12/2026 ridotta a due zone.
"""
from __future__ import annotations

import json
import pathlib
from urllib.parse import parse_qsl, urlencode, urlsplit

from motore.clienti.cercacasa import URL_API_ZONE, Client, ErroreStruttura, Pagina, zone_da_ricerca
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "cercacasa.har"
ZONE = [  # risposta di api/zones/search?query=Trieste, ridotta
    {"name": "Trieste", "display_name": "Trieste", "type": "Comune", "children": [
        {"name": "Roiano Trieste", "display_name": "Roiano", "type": "Zona"},
        {"name": "San Giacomo Trieste", "display_name": "San Giacomo", "type": "Zona"},
        {"name": "Via Roiano", "display_name": "Via Roiano", "type": "Via"}]},
    {"name": "Provincia di Trieste", "display_name": "Provincia di Trieste", "type": "Provincia", "children": []},
    {"name": "Trieste", "display_name": "Trieste", "type": "Quartiere", "children": [
        {"name": "Altro Trieste", "display_name": "Altro", "type": "Zona"}]},
]


def zone_finte(params: dict) -> Risposta:
    return Risposta(200, json.dumps(ZONE if params["query"].lower() == "trieste" else []), URL_API_ZONE)


def _chiave(url: str) -> tuple[str, tuple]:
    """L'HAR è senza ordine: l'ordine di base del client (ordine=Più Recenti) non entra nella chiave."""
    u = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if (k, v) != ("ordine", "Più Recenti")]
    return u.path.rstrip("/"), tuple(sorted(q))


class TrasportoHar:
    def __init__(self, origine: str, har: pathlib.Path = HAR):
        self.origine = origine
        self.richieste: list[str] = []
        self._risposte: dict = {}
        for e in json.loads(har.read_text(encoding="utf-8"))["log"]["entries"]:
            req, res = e["request"], e["response"]
            if req["method"] != "GET" or urlsplit(req["url"]).netloc != urlsplit(origine).netloc:
                continue
            self._risposte[_chiave(req["url"])] = Risposta(res["status"], res["content"].get("text") or "", req["url"])

    def get(self, percorso: str, params: dict | None = None, intestazioni: dict | None = None) -> Risposta:
        if percorso == URL_API_ZONE:
            return zone_finte(params)
        url = self.origine + percorso
        if params:
            url += "?" + urlencode({k: v for k, v in params.items() if v is not None})
        self.richieste.append(url)
        r = self._risposte.get(_chiave(url))
        if r is None:
            raise KeyError(f"richiesta non presente nell'HAR: {url}")
        return _controlla(r)


def _verifica(p: Pagina) -> None:
    n = len(p.annunci)
    print(f"totale={p.totale} pagine={p.pagine} annunci={n}")
    assert n == 15, n
    assert p.totale == 377, p.totale
    assert p.pagine == 26, p.pagine  # ceil(377 / 15)
    pieni = sum(1 for a in p.annunci if a.id and a.url.startswith(Client.ORIGINE + "/") and a.prezzo)
    assert pieni >= 0.8 * n, f"solo {pieni}/{n} annunci con id/url/prezzo"
    assert len({a.id for a in p.annunci}) == n, "id duplicati"
    for a in p.annunci:
        assert a.portale == "cercacasa" and a.letto_il.endswith("Z")
        assert a.titolo and a.agenzia, a.id


def main() -> None:
    t = TrasportoHar(Client.ORIGINE)
    c = Client(t)

    p = c.cerca("Provincia di Trieste")
    _verifica(p)
    assert t.richieste == ["https://cercacasa.it/vendita/provincia-trieste?ordine=Pi%C3%B9+Recenti"], t.richieste

    a = p.annunci[0]
    assert (a.id, a.prezzo, a.mq, a.locali, a.bagni, a.piano, a.ascensore) == (
        "684aa506d6baee8ab3b391b6", 362000, 191, "6", "3", "5", True), a
    assert a.indirizzo == "Viale Miramare, 29" and a.agenzia == "I AM" and a.zona is None
    assert abs(a.lat - 45.6625) < 1e-3 and abs(a.lon - 13.77) < 1e-3
    assert a.foto.startswith("https://cdn.cercacasa.it/listings/684aa506d6baee8ab3b391b6/")
    assert a.descrizione.startswith("Tra la Stazione Centrale") and a.condizione == "buone condizioni"
    assert a.url == "https://cercacasa.it/in-vendita/viale-miramare-ampio-ultimo-piano-con-ascensore-e-vista-marec6b484f7", a.url

    riservato = next(x for x in p.annunci if x.id == "65530397ba3b01d605fec224")
    assert riservato.prezzo is None and "trattativa riservata" in riservato.caratteristiche
    assert next(x for x in p.annunci if x.id == "69953aaaf915d0c105bbace1").zona == "San Pelagio"

    # Percorsi come li costruisce l'interfaccia (bundle Angular, vedi README).
    PR = ("ordine", "Più Recenti")
    assert c.percorso("trieste", pagina=2) == ("/vendita/comune-trieste", [PR, ("pagina", 2)])
    assert c.percorso("Provincia di La Spezia") == ("/vendita/provincia-la-spezia", [PR])
    assert c.percorso("Trieste", "affitto", tipologia="garage") == ("/affitto/comune-trieste/garage", [PR])
    assert c.percorso("Trieste", sottotipologia=["box", "posto-auto", "garage"])[0] == "/vendita/comune-trieste/garage"
    assert c.percorso("Trieste", stato_immobile=["abitabile", "seminuovo"], balcone=True, cantina=True)[1] == [
        ("condizioni", "abitabile"), ("condizioni", "seminuovo"), ("extra", "balcone"), ("extra", "cantina"), PR]
    assert c.percorso("Trieste", rata_min=500)[1] == [("finanziamentoMax", 500), PR]
    assert c.percorso("Trieste", ordinamento="Meno Costosi")[1] == [("ordine", "Meno Costosi")]
    assert c.percorso("*", raggio="45.6495,13.7768,1000") == (
        "/vendita/", [("metodo", 2), ("coords", 13.7768), ("coords", 45.6495), ("raggio", 1000), PR])
    assert c.percorso("*") == ("/vendita/", [PR])
    assert c.percorso("Trieste", nuova_costruzione=True)[0] == "/vendita/comune-trieste/nuove"
    assert c.percorso("Trieste", nuova_costruzione=True, tipologia="nuove")[0] == "/vendita/comune-trieste/nuove"
    assert c.percorso("Roma", posto_auto=True)[0] == "/vendita/comune-roma/posto-auto"
    assert c.percorso("Roma", posto_auto=True, sottotipologia=["posto-auto"])[0] == "/vendita/comune-roma/posto-auto"
    assert c.percorso("Trieste", balcone=True, terrazzo=True)[1] == [("extra", "balcone"), ("extra", "terrazzo"), PR]

    # Ogni filtro della mappa, con il valore della sua prova, cambia la richiesta.
    class Finto:
        def __init__(self):
            self.url = None
        def get(self, percorso, params=None, intestazioni=None):
            if percorso == URL_API_ZONE:
                return zone_finte(params)
            self.url = percorso
            return Risposta(200, "", percorso)
    def richiesta(comune, **kw):
        f = Finto()
        try:
            Client(f).cerca(comune, **kw)
        except ErroreStruttura:
            pass
        return f.url
    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / "cercacasa.json").read_text(encoding="utf-8"))
    chiavi = set()
    for voce in mappa["filtri"]:
        if voce["chiave"] in ("comune", "contratto", "pagina"):
            continue
        chiavi.add(voce["chiave"])
        prove = voce["prova"] if isinstance(voce["prova"], list) else [voce["prova"]]
        for pr in prove:
            comune = pr.get("comune", "Trieste")
            u = richiesta(comune, **{voce["chiave"]: pr["valore"]})
            assert u != richiesta(comune), (voce["chiave"], u)
    assert chiavi == set(Client.FILTRI), chiavi ^ set(Client.FILTRI)
    print(f"ok {len(chiavi)} filtri cambiano la richiesta")

    # Chiavi sconosciute, valori non ammessi, combinazioni impossibili: ValueError, mai ignorati.
    for kw in ({"prezzo_maxx": 1}, {"prezzo_max": "300000"}, {"stato_immobile": ["nuovo"]}, {"balcone": False},
               {"tipologia": "case", "sottotipologia": ["attici"]}, {"sottotipologia": ["garage"]},
               {"zona": ["roiano-trieste"], "raggio": "45.6,13.7,500"}, {"raggio": "45.6,13.7"},
               {"mappa_area": "45.6,13.7;45.7,13.8"}, {"ordinamento": "prezzo"}, {"contratto": "asta"},
               {"pagina": 0}, {"contratto": "affitto", "rata_max": 500},
               {"raggio": "45.6495,13.7768,1000"}, {"mappa_area": "45.64,13.75;45.64,13.80;45.67,13.80"},
               {"nuova_costruzione": True, "tipologia": "case"}, {"nuova_costruzione": True, "posto_auto": True},
               {"posto_auto": True, "tipologia": "garage"}, {"posto_auto": True, "sottotipologia": ["box", "posto-auto"]},
               {"nuova_costruzione": False}, {"posto_auto": "si"}):
        try:
            c.percorso("Trieste", **kw)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{kw} doveva sollevare ValueError")
    for comune, kw in (("Provincia di Muggia", {}), ("Muggia", {"zona": ["roiano-trieste"]})):
        try:
            c.percorso(comune, **kw)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{comune} {kw} doveva sollevare ValueError")

    # Zone lette dal sito: solo i figli "Zona" del comune cercato, una richiesta per comune.
    assert zone_da_ricerca(ZONE, "trieste") == {"roiano-trieste": "Roiano", "san-giacomo-trieste": "San Giacomo"}
    assert zone_da_ricerca(ZONE, "Bologna") == {}
    prima = len(t.richieste)
    assert c.percorso("Trieste", zona=["san-giacomo-trieste", "roiano-trieste"])[0] == \
        "/vendita/zona-san-giacomo-trieste,roiano-trieste"
    assert c.zone("TRIESTE") is c.zone("trieste") and len(t.richieste) == prima
    for comune, zona in (("Trieste", ["barcola-trieste"]), ("Bologna", ["centro-bologna"])):
        try:
            c.percorso(comune, zona=zona)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{zona} a {comune} doveva sollevare ValueError")

    # Pagina senza TransferState: errore esplicito.
    class Vuoto:
        def get(self, *a, **k):
            return Risposta(200, "<html></html>", "x")
    try:
        Client(Vuoto()).cerca("Trieste")
    except ErroreStruttura as e:
        print("ok ErroreStruttura:", e)
    else:
        raise AssertionError("pagina vuota doveva sollevare ErroreStruttura")

    # Zero risultati: la pagina mostra suggerimenti senza filtri, il client restituisce lo zero vero.
    salvata = RADICE / "tests/fixtures/scoperta/cercacasa/nuove-trieste.html"
    class Salvata:
        def get(self, *a, **k):
            return Risposta(200, salvata.read_text(encoding="utf-8"), "x")
    z = Client(Salvata()).cerca("Trieste", tipologia="nuove")
    assert (z.totale, z.annunci) == (0, []), (z.totale, len(z.annunci))
    print("ok zero risultati senza suggerimenti")

    # Pagina antibot: il trasporto solleva Bloccato e il client non riprova.
    try:
        _controlla(Risposta(403, "<title>Just a moment...</title>", "x"))
    except Bloccato:
        print("ok Bloccato su pagina antibot")
    print("TUTTO OK")


def test_cercacasa() -> None:
    main()
