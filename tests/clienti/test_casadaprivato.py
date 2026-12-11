"""Replay offline dell'HAR: nessuna richiesta di rete.

Un trasporto finto serve le risposte registrate nell'HAR in base al percorso, poi si esegue
Client.cerca per la ricerca catturata (Trieste, vendita, pagina 1) e si controllano i risultati.
"""
from __future__ import annotations

import json
import pathlib
from urllib.parse import urlencode, urlsplit

from motore.clienti.casadaprivato import Client, Pagina
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "casadaprivato.har"


def _chiave(url: str) -> str:
    u = urlsplit(url)
    return u.path + ("?" + u.query if u.query else "")


class TrasportoHar:
    def __init__(self, origine: str, har: pathlib.Path = HAR):
        self.origine = origine
        self.richieste: list[str] = []
        self._risposte: dict[str, Risposta] = {}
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


class Finto:
    def __init__(self):
        self.url = None

    def get(self, percorso, params=None, intestazioni=None):
        self.url = percorso
        return Risposta(200, 'class="total-properties"><h2><strong>0</strong>', percorso)


def main() -> None:
    t = TrasportoHar(Client.ORIGINE)
    c = Client(t)

    p: Pagina = c.cerca("Trieste")
    n = len(p.annunci)
    print(f"totale={p.totale} pagine={p.pagine} annunci={n}")
    assert t.richieste == ["https://www.casadaprivato.it/annunci-vendita/immobili/trieste-trieste"], t.richieste
    assert n == 15, n
    assert p.totale == 30 and p.pagine == 2, (p.totale, p.pagine)
    pieni = sum(1 for a in p.annunci if a.id and a.url.startswith(Client.ORIGINE + "/") and a.prezzo)
    assert pieni >= 0.8 * n, f"solo {pieni}/{n} annunci con id/url/prezzo"
    assert len({a.id for a in p.annunci}) == n, "id duplicati"
    for a in p.annunci:
        assert a.portale == "casadaprivato" and a.letto_il.endswith("Z") and a.agenzia is None
        assert a.url.endswith("-" + a.id)

    a = p.annunci[0]
    assert (a.id, a.prezzo, a.mq, a.locali, a.bagni, a.zona, a.indirizzo, a.piano) == (
        "424457", 139000, 54, "2", "1", "Centro città", "via de Amicis 4", "Quarto piano"), a
    assert a.url == "https://www.casadaprivato.it/appartamenti/vendo-bilocale-a-san-vito-trieste-trieste-424457"
    assert a.foto.startswith("https://static.casadaprivato.it/images/properties/mediumthumbs/424457/")
    assert a.caratteristiche == ["Semi-arredato", "Climatizzazione", "Quarto piano"]
    villa = next(x for x in p.annunci if x.id == "381594")
    assert villa.prezzo is None and villa.locali == "5+" and villa.ascensore is True  # Trattativa Riservata
    assert villa.condizione == "Nuovo/In costruzione"
    print("primo:", a.id, a.prezzo, a.mq, a.locali, a.zona, a.url)

    # Percorsi come li restituisce /handler/ricerca.ashx (il costruttore del bottone Cerca, vedi README).
    assert c.percorso("Trieste", pagina=2) == "/annunci-vendita/immobili/trieste-trieste/pagina-2"
    assert c.percorso("trieste", "affitto") == "/annunci-affitto/immobili/trieste-trieste"
    assert Client(None, provincia="Trieste").percorso("Muggia") == "/annunci-vendita/immobili/trieste-muggia"
    assert Client(None, provincia="Trieste").percorso("Trieste") == "/annunci-vendita/immobili/trieste-trieste"
    assert c.percorso("Provincia di Trieste") == "/annunci-vendita/immobili/trieste-provincia"
    assert c.percorso("Milano", zona="Centro Storico") == "/annunci-vendita/immobili/milano-zona-centro_storico"
    assert c.percorso("Trieste", tipologia="attici-mansarde") == "/annunci-vendita/attici-mansarde/trieste-trieste"
    assert c.percorso("Trieste", tipologia=["appartamenti", "attici-mansarde"]) == (
        "/annunci-vendita/immobili/trieste-trieste?tipologie=1%2C2")
    assert c.percorso("Trieste", tipologia="appartamenti", mq_min=100, mq_max=300, prezzo_min=50000, prezzo_max=150000,
                      locali_min=2, locali_max=4) == (
        "/annunci-vendita/appartamenti/trieste-trieste?mqmin=5&mqmax=8&prezzomin=2&prezzomax=5&localimin=2&localimax=4")
    assert c.percorso("Trieste", "affitto", prezzo_max=500) == "/annunci-affitto/immobili/trieste-trieste?prezzomax=3"
    assert c.percorso("Trieste", "affitto", tipo_stanza="doppia") == (
        "/annunci-affitto/stanze-posti-letto/trieste-trieste?tipostanza=2")
    assert c.percorso("Trieste", ordinamento="prezzo") == "/annunci-vendita/immobili/trieste-trieste?sort=prezzo"

    # Ogni filtro della mappa, con il valore della sua prova, cambia la richiesta.
    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / "casadaprivato.json").read_text(encoding="utf-8"))
    chiavi = set()
    for voce in mappa["filtri"]:
        if voce["chiave"] in ("comune", "contratto", "pagina"):
            continue
        chiavi.add(voce["chiave"])
        for pr in voce["prova"] if isinstance(voce["prova"], list) else [voce["prova"]]:
            comune, contratto = pr.get("comune", "Trieste"), pr.get("contratto", "vendita")
            f = Finto()
            Client(f).cerca(comune, contratto, **{voce["chiave"]: pr["valore"]})
            g = Finto()
            Client(g).cerca(comune, contratto)
            assert f.url != g.url, (voce["chiave"], f.url)
    assert chiavi == set(Client.FILTRI), chiavi ^ set(Client.FILTRI)
    print(f"ok {len(chiavi)} filtri cambiano la richiesta")

    # Chiavi sconosciute, valori fuori soglia, combinazioni che l'interfaccia non offre: ValueError.
    for comune, kw in (("Trieste", {"prezzo_max": 300000}), ("Trieste", {"mq_min": 70}), ("Trieste", {"locali_min": 6}),
                       ("Trieste", {"balcone": True}), ("Trieste", {"tipologia": "ville"}),
                       ("Trieste", {"tipologia": ["appartamenti", "terreni"]}), ("Trieste", {"tipologia": "case-vacanza"}),
                       ("Trieste", {"tipologia": "terreni", "locali_min": 2}), ("Trieste", {"tipo_stanza": "quadrupla"}),
                       ("Trieste", {"tipologia": "appartamenti", "posti_letto_min": 2}), ("Trieste", {"ordinamento": "prezzo-asc"}),
                       ("Trieste", {"contratto": "asta"}), ("Trieste", {"pagina": 0}), ("Provincia di Trieste", {"zona": "Roiano"}),
                       ("Muggia", {}), ("Provincia di Atlantide", {})):
        try:
            c.percorso(comune, **kw)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{comune} {kw} doveva sollevare ValueError")
    try:
        Client(None, provincia="Atlantide").percorso("Muggia")
    except ValueError as e:
        assert "Atlantide" in str(e), e
    else:
        raise AssertionError("provincia sconosciuta: ValueError atteso")

    # Zero risultati: la pagina mostra "simili nelle vicinanze" (un altro comune); il client restituisce zero.
    salvata = RADICE / "tests/fixtures/scoperta/casadaprivato/rustici-trieste.html"
    class Salvata:
        def get(self, *a, **k):
            return Risposta(200, salvata.read_text(encoding="utf-8"), "x")
    z = Client(Salvata()).cerca("Trieste", tipologia="rustici-casali")
    assert (z.totale, z.annunci) == (0, []), (z.totale, len(z.annunci))
    print("ok zero risultati senza annunci simili")
    due = RADICE / "tests/fixtures/scoperta/casadaprivato/terreni-trieste.html"
    class Due:
        def get(self, *a, **k):
            return Risposta(200, due.read_text(encoding="utf-8"), "x")
    d = Client(Due()).cerca("Trieste", tipologia="terreni")
    assert d.totale == 2 and [a.id for a in d.annunci] == ["405406", "360338"], (d.totale, [a.id for a in d.annunci])
    print("ok 2 risultati, il simile di San Dorligo resta fuori")

    # Pagina di blocco: il trasporto solleva Bloccato e il client non riprova.
    try:
        _controlla(Risposta(429, "Too Many Requests", "x"))
    except Bloccato:
        print("ok Bloccato su 429")
    else:
        raise AssertionError("429 doveva sollevare Bloccato")
    print("TUTTO OK")


def test_casadaprivato() -> None:
    main()
