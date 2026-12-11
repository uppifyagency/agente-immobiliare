"""Replay offline del HAR: un trasporto finto serve le risposte registrate per percorso. Nessuna rete.

La ricerca geografica (hades /v1/geo/search) la serve `geo`, con la forma della risposta vista dal vivo il
12/12/2026 ridotta a pochi comuni."""
from __future__ import annotations

import json
import pathlib
from urllib.parse import urlsplit

from motore.clienti.subito import GEO_RICERCA, HADES, Client, Pagina, scegli_comune
from motore.trasporto import Risposta

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "subito.har"
MAPPA = RADICE / "plugin" / "motore" / "filtri" / "subito.json"
BASE = "/annunci-friuli-venezia-giulia/vendita/appartamenti/trieste/trieste/"


def _voce(comune, slug, provincia, sigla, slug_prov, regione, slug_reg, lat, lon):
    return {"region": {"value": regione, "friendly_name": slug_reg},
            "city": {"value": provincia, "short_name": sigla, "friendly_name": slug_prov},
            "town": {"value": comune, "friendly_name": slug, "lat": lat, "lon": lon}}


LUOGHI = [
    _voce("Trieste", "trieste", "Trieste", "TS", "trieste", "Friuli Venezia Giulia", "friuli-venezia-giulia", 45.6504, 13.7676),
    _voce("Duino-Aurisina", "duino-aurisina", "Trieste", "TS", "trieste", "Friuli Venezia Giulia", "friuli-venezia-giulia",
          45.75, 13.67),
    _voce("Milano", "milano", "Milano", "MI", "milano", "Lombardia", "lombardia", 45.46, 9.19),
    _voce("Cervia", "cervia", "Ravenna", "RA", "ravenna", "Emilia Romagna", "emilia-romagna", 44.26, 12.35),
    _voce("Calliano", "calliano", "Trento", "TN", "trento", "Trentino Alto Adige", "trentino-alto-adige", 45.93, 11.09),
    _voce("Calliano", "calliano", "Asti", "AT", "asti", "Piemonte", "piemonte", 45.01, 8.25),
]


def geo(chiave: str) -> Risposta:
    dati = [x for x in LUOGHI if x["town"]["value"].lower().startswith(chiave.lower()[:4])]
    return Risposta(200, json.dumps({"data": dati}), HADES + GEO_RICERCA)


class TrasportoHar:
    def __init__(self, har: pathlib.Path):
        self.risposte: dict[str, Risposta] = {}
        self.chiamate: list[tuple[str, dict | None]] = []
        self.geo = 0
        for e in json.loads(har.read_text(encoding="utf-8"))["log"]["entries"]:
            u = urlsplit(e["request"]["url"])
            chiave = u.path if u.netloc == "www.subito.it" else u.netloc + u.path
            self.risposte.setdefault(chiave, Risposta(e["response"]["status"],
                                                      e["response"]["content"].get("text") or "",
                                                      e["request"]["url"]))

    def get(self, percorso, params=None, intestazioni=None):
        if percorso == HADES + GEO_RICERCA:
            self.geo += 1
            return geo(params["key"])
        self.chiamate.append((percorso, params))
        u = urlsplit(percorso)
        chiave = u.netloc + u.path if u.netloc else u.path
        if chiave not in self.risposte:
            raise KeyError(f"percorso non presente nel HAR: {percorso}")
        return self.risposte[chiave]


def main() -> None:
    t = TrasportoHar(HAR)
    c = Client(t)
    p = c.cerca("trieste", "vendita")
    assert isinstance(p, Pagina)
    assert t.chiamate == [("/annunci-friuli-venezia-giulia/vendita/appartamenti/trieste/trieste/", None)], t.chiamate
    assert p.totale == 253 and p.pagine == 9, (p.totale, p.pagine)
    assert len(p.annunci) == 30, len(p.annunci)
    n = len(p.annunci)
    for campo in ("id", "url", "prezzo"):
        pieni = sum(getattr(a, campo) not in (None, "") for a in p.annunci)
        assert pieni >= 0.8 * n, f"{campo}: {pieni}/{n}"
    assert len({a.id for a in p.annunci}) == n
    a = p.annunci[0]
    assert a.portale == "subito" and a.id == "666873656" and a.prezzo == 134000 and a.mq == 45
    assert a.url == "https://www.subito.it/appartamenti/pari-primingresso-a-reddito-trieste-666873656.htm"
    assert a.ascensore is True and a.piano == "3" and a.condizione == "Ottimo - ristrutturato"
    assert any(x.lat for x in p.annunci) and any(x.indirizzo for x in p.annunci)

    # parametri dei filtri (costruzione URL, senza rete), forma presa dai clic del 03/11
    t.chiamate.clear()
    c.cerca("trieste", prezzo_min=100000, prezzo_max="250000", locali_min=3, mq_min=60, pagina=2)
    assert t.chiamate[0][1] == {"o": "2", "ps": "100000", "pe": "250000", "szs": "60", "rs": "3"}, t.chiamate
    assert c.richiesta("Trieste", balcone=True, ascensore=True) == (BASE + "con-terrazzo/", {"el": "true"})
    assert c.richiesta("Trieste", pubblicato_da="0,2") == (BASE + "da-privati/", {})
    assert c.richiesta("Trieste", pubblicato_da="1", ordinamento="priceasc") == (BASE, {"order": "priceasc", "advt": "1"})
    assert c.richiesta("Trieste", contratto="cerco")[0] == BASE.replace("/vendita/", "/cerco/")
    assert c.richiesta("Duino-Aurisina")[0] == BASE.replace("/trieste/trieste/", "/trieste/duino-aurisina/")
    assert c.richiesta("Trieste", ordinamento="datedesc") == (BASE, {})
    assert c.richiesta("Trieste", raggio=1000) == (
        "/annunci-locali/vendita/appartamenti/", {"rad": "1000", "lat": "45.6504", "lon": "13.7676"})
    assert c.richiesta("Trieste", posto_auto=["2"], box_auto=True) == (BASE, {"prk": "2,1"})
    for errato in (dict(comune="atlantide"), dict(comune="trieste", contratto="asta"), dict(comune="trieste", pippo=1),
                   dict(comune="trieste", prezzo_max=280000), dict(comune="trieste", contratto="affitto", prezzo_max=250000),
                   dict(comune="trieste", balcone=False), dict(comune="trieste", zona="centro"),
                   dict(comune="trieste", raggio=50), dict(comune="trieste", tipologia="case-vacanza"),
                   dict(comune="trieste", pubblicato_da="1", da_privato=True), dict(comune="trieste", pagina=0),
                   dict(comune="trieste", arredato=True), dict(comune="trieste", giardino=True)):
        try:
            c.cerca(**errato)
        except ValueError:
            pass
        else:
            raise AssertionError(f"atteso ValueError per {errato}")

    # ogni chiave di FILTRI, con il valore della sua prova nella mappa, cambia la richiesta costruita
    mappa = json.loads(MAPPA.read_text(encoding="utf-8"))
    assert {v["chiave"] for v in mappa["filtri"]} - {"comune", "contratto", "pagina"} == Client.FILTRI
    for v in mappa["filtri"]:
        if v["chiave"] not in Client.FILTRI:
            continue
        for prova in v["prova"] if isinstance(v["prova"], list) else [v["prova"]]:
            comune, contratto = prova.get("comune", "Trieste"), prova.get("contratto", "vendita")
            t.chiamate.clear()
            base = {"tipologia": "ville-singole-e-a-schiera"} if v["chiave"] == "giardino" else {}
            for filtri in (base, {**base, v["chiave"]: prova["valore"]}):
                try:
                    c.cerca(comune, contratto, **filtri)
                except KeyError:
                    pass  # percorso fuori dal HAR: conta solo la richiesta catturata
            senza, con = t.chiamate
            assert con != senza, f"{v['chiave']}={prova['valore']!r} non cambia la richiesta: {con}"

    # luogo dalla ricerca geografica: una richiesta per comune, omonimi risolti dalla provincia
    assert c.luogo("Trieste") == ("friuli-venezia-giulia", "trieste", "trieste", (45.6504, 13.7676))
    prima = t.geo
    c.luogo("trieste")
    assert t.geo == prima
    assert c.luogo("friuli-venezia-giulia/trieste/muggia") == ("friuli-venezia-giulia", "trieste", "muggia", None)
    assert Client(t, provincia="Ravenna").richiesta("Cervia")[0] == "/annunci-emilia-romagna/vendita/appartamenti/ravenna/cervia/"
    assert scegli_comune(LUOGHI, "calliano", "Provincia di Asti")[:3] == ("piemonte", "asti", "calliano")
    assert scegli_comune(LUOGHI, "Calliano", "TN")[:3] == ("trentino-alto-adige", "trento", "calliano")
    for comune, provincia in (("Calliano", None), ("Cervia", "Trento"), ("Atlantide", None)):
        try:
            Client(t, provincia=provincia).richiesta(comune)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{comune} in {provincia} doveva sollevare ValueError")
    try:
        c.richiesta("friuli-venezia-giulia/trieste/muggia", raggio=1000)
    except ValueError as e:
        print("ok ValueError:", e)
    else:
        raise AssertionError("raggio senza centro doveva sollevare ValueError")

    # valori di riferimento da hades
    assert [v["key"] for v in c.valori("/v1/values/rooms")][:3] == ["1", "2", "3"]

    print(f"OK: totale={p.totale} pagine={p.pagine} annunci={n}")
    for campo in ("id", "url", "prezzo", "mq", "locali", "agenzia", "lat"):
        print(f"  {campo}: {sum(getattr(x, campo) is not None for x in p.annunci)}/{n}")


def test_subito() -> None:
    main()
