"""Replay offline dell'HAR: nessuna richiesta di rete.

Un trasporto finto serve le risposte registrate nell'HAR in base a percorso + query,
poi si esegue Client.cerca per la ricerca catturata (Trieste, vendita, pagine 1 e 2)
e si controllano i risultati.
"""
from __future__ import annotations

import json
import pathlib
from urllib.parse import parse_qsl, urlencode, urlsplit

from motore.clienti.gateaway import Client, Pagina, percorso_comune
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "gateaway.har"


def _chiave(url: str) -> tuple[str, tuple]:
    u = urlsplit(url)
    return u.path, tuple(sorted(parse_qsl(u.query, keep_blank_values=True)))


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
        url = self.origine + percorso
        if params:
            url += "?" + urlencode({k: v for k, v in params.items() if v is not None})
        self.richieste.append(url)
        r = self._risposte.get(_chiave(url))
        if r is None:
            raise KeyError(f"richiesta non presente nell'HAR: {url}")
        return _controlla(r)


def _verifica(p: Pagina, pagina: int, attesi: int) -> None:
    n = len(p.annunci)
    print(f"pagina {pagina}: totale={p.totale} pagine={p.pagine} annunci={n}")
    assert n == attesi, n
    assert p.totale == 21, p.totale
    assert p.pagine == 2, p.pagine
    pieni = sum(1 for a in p.annunci
                if a.id and a.url == f"{Client.ORIGINE}/id/{a.id}" and a.prezzo)
    assert pieni >= 0.8 * n, f"solo {pieni}/{n} annunci con id/url/prezzo"
    for a in p.annunci:
        assert a.portale == "gate-away" and a.letto_il.endswith("Z")
        assert a.titolo and a.zona == "TRIESTE", (a.id, a.titolo, a.zona)


def main() -> None:
    t = TrasportoHar(Client.ORIGINE)
    c = Client(t)

    p1 = c.cerca("Trieste")
    _verifica(p1, 1, 12)
    a = p1.annunci[0]
    assert (a.id, a.prezzo, a.mq, a.bagni) == ("839664", 730000, 117, "3"), a
    assert a.titolo == "2 Bedrooms Apartment for sale in Trieste", a.titolo
    assert a.agenzia == "Agenzia Esempio 22" and a.condizione == "usato" and a.lat and a.lon
    assert a.foto == "https://images.gate-away.com/properties2/15296/839664/main/800/Main_image.jpg", a.foto
    assert "2 camere da letto" in a.caratteristiche and a.locali is None
    # PositionType 'F' -> coordinate del centro comune, scartate.
    generico = next(x for x in p1.annunci if x.id == "838472")
    assert generico.lat is None and generico.lon is None

    p2 = c.cerca("friuli-venezia-giulia/trieste/trieste", pagina=2)
    _verifica(p2, 2, 9)
    assert not {x.id for x in p1.annunci} & {x.id for x in p2.annunci}, "pagine sovrapposte"
    # additionalResults (comuni vicini, es. Muggia 616527) non deve finire tra i risultati.
    assert "616527" not in {x.id for x in p2.annunci}

    assert t.richieste[0] == "https://www.gate-away.com/properties/friuli-venezia-giulia/trieste/trieste", t.richieste[0]
    assert t.richieste[1] == "https://www.gate-away.com/properties/friuli-venezia-giulia/trieste/trieste?pag=2", t.richieste[1]

    # Forma degli URL vista al clic il 03/11/2026 (risultati/scoperta/gateaway/appunti.md).
    r, base = c.richiesta, "/properties/friuli-venezia-giulia/trieste/trieste"
    assert r("Trieste", tipologia="apartments") == "/apartments/friuli-venezia-giulia/trieste/trieste"
    assert r("Trieste", tipologia=["apartments", "houses"], prezzo_min=100000, prezzo_max=300000,
             stato_immobile="restaurato", camere_min=2, bagni_min=1, box_auto=True, cantina=True, piscina=True,
             terrazzo=True, con_terreno=True, mq_min=60, mq_max=200, terreno_mq_min=500, distanza_sci_max=5) == (
        base + "?cat[]=11&cat[]=1&min_price=100000&max_price=300000&bedrooms=2&bathrooms=1&sqm_min=60&sqm_max=200"
        "&land_sqm=500&conditions[]=1&land=1&garage=1&cellar=1&pool=1&terrace=1&skiresort=5&currency=EUR")
    assert r("Trieste", giardino=True) == base + "?garden=1&currency=EUR"
    assert r("Trieste", ordinamento="priceasc") == base + "?orderby=priceasc"
    assert r("*", regione="tuscany") == "/properties/tuscany"
    assert r("*", provincia="trieste") == "/properties/friuli-venezia-giulia/trieste"
    assert r("*", area_turistica="lake-como") == "/properties/lake-como"
    assert r("*", raggio="45.6495,13.7768,5000") == \
        '/properties?circle[]=%7B%22radius%22%3A5000.5%2C%22center_lat%22%3A45.6495%2C%22center_lon%22%3A13.7768%7D'
    assert r("Trieste", terreno_mq_min=500) == base + "?land_sqm=500&land=1&currency=EUR"
    assert r("Trieste", terreno_mq_min=500, giardino=True) == base + "?land_sqm=500&garden=1&currency=EUR"
    assert r("*", raggio="45.6807,13.756,1131.6") == \
        '/properties?circle[]=%7B%22radius%22%3A1131.6%2C%22center_lat%22%3A45.6807%2C%22center_lon%22%3A13.756%7D'
    assert r("*", mappa_area="45.7 13.7;45.7 13.8;45.6 13.8") == \
        "/properties?polygon[]=[%2245.7%2013.7%22%2C%2245.7%2013.8%22%2C%2245.6%2013.8%22%2C%2245.7%2013.7%22]"
    # Un comune che non e' capoluogo vuole la provincia del client (i capoluoghi bastano da soli).
    rp = Client(t, provincia="Trieste").richiesta
    assert rp("Muggia", pagina=3) == "/properties/friuli-venezia-giulia/trieste/muggia?pag=3"
    assert rp("Duino-Aurisina") == rp("Duino Aurisina") == "/properties/friuli-venezia-giulia/trieste/duino-aurisina"
    assert rp("Trieste") == base
    assert percorso_comune("Cervia", "Ravenna") == "emilia-romagna/ravenna/cervia"
    assert percorso_comune("Cervia", "Provincia di Ravenna") == "emilia-romagna/ravenna/cervia"
    assert percorso_comune("Firenze") == "tuscany/florence/florence"  # capoluogo: slug inglese della provincia
    assert percorso_comune("Milano", "Milano") == "lombardy/milan/milan"
    assert percorso_comune("properties/marche/ancona/osimo") == "marche/ancona/osimo"
    for comune, provincia in (("Muggia", None), ("Cervia", "Atlantide")):
        try:
            percorso_comune(comune, provincia)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{comune} in {provincia} doveva sollevare ValueError")

    # Ogni filtro della mappa, col valore della sua prova, cambia la richiesta rispetto a quella senza filtro.
    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / "gateaway.json").read_text(encoding="utf-8"))
    chiavi = {v["chiave"] for v in mappa["filtri"]} - {"comune", "contratto", "pagina"}
    assert chiavi == set(Client.FILTRI), (chiavi ^ set(Client.FILTRI))
    for v in mappa["filtri"]:
        if v["chiave"] not in Client.FILTRI:
            continue
        for pr in v["prova"] if isinstance(v["prova"], list) else [v["prova"]]:
            catturate = []

            class Finto:
                def get(self, percorso, params=None, intestazioni=None):
                    catturate.append((percorso, params))
                    raise KeyError("solo cattura")
            for kw in ({}, {v["chiave"]: pr["valore"]}):
                try:
                    Client(Finto(), provincia="Trieste").cerca(pr.get("comune", "Trieste"), pr.get("contratto", "vendita"), **kw)
                except KeyError:
                    pass
            assert catturate[0] != catturate[1], (v["chiave"], pr, catturate)
    print("ok ogni filtro cambia la richiesta")

    # Chiavi o valori non ammessi, contratto affitto e comuni sconosciuti: ValueError, mai ignorati in silenzio.
    for kw in ({"locali_min": 3}, {"contratto": "affitto"}, {"pagina": 0}, {"tipologia": "castle"},
               {"prezzo_max": "300000"}, {"prezzo_min": 400000, "prezzo_max": 300000}, {"camere_min": 9},
               {"stato_immobile": "bello"}, {"giardino": 1}, {"distanza_mare_max": 7},
               {"distanza_mare_max": 5, "distanza_sci_max": 5}, {"ordinamento": "mostrel"},
               {"regione": "tuscany"}, {"comune": "*", "regione": "tuscany", "provincia": "trieste"},
               {"comune": "*", "raggio": "45,13"}, {"comune": "*", "mappa_area": "45 13;46 13"},
               {"comune": "*", "provincia": "atlantide"}, {"comune": "Atlantide"}):
        kw = dict(kw)
        try:
            c.cerca(kw.pop("comune", "Trieste"), **kw)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{kw} doveva sollevare ValueError")

    # Pagina Cloudflare: il trasporto solleva Bloccato e il client non riprova.
    try:
        _controlla(Risposta(403, "<html><title>Just a moment...</title></html>", "x"))
    except Bloccato:
        print("ok Bloccato su pagina Cloudflare")
    print("TUTTO OK")


def test_gateaway() -> None:
    main()
