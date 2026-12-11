"""Replay offline dell'HAR: nessuna richiesta di rete.

Un trasporto finto serve le risposte registrate nell'HAR in base al percorso, poi si esegue
Client.cerca per la ricerca catturata (trieste.bakeca.it/annunci/vendita-case/, tutta l'area,
pagina 1) e si controllano i risultati. La ricerca dei luoghi del sito (lws/comune/suggestion) la serve
`suggerimenti`, con la forma vista dal vivo il 12/12/2026.
"""
from __future__ import annotations

import json
import pathlib
from urllib.parse import urlencode, urlsplit

from motore.clienti.bakeca import SUGGERIMENTI, ErroreStruttura, TUTTA_AREA, Client, Pagina, leggi_pagina
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "bakeca.har"
TRIESTE = "https://trieste.bakeca.it"
LUOGHI = [  # (nome, contesto, vhost): comuni con contesto "" o "comune", province con "provincia"
    ("Trieste", "provincia", "trieste"), ("Trieste", "comune", "trieste"), ("Muggia", "", "trieste"),
    ("Duino Aurisina - Devin Nabrezina", "", "trieste"), ("Milano", "provincia", "milano"), ("Milano", "comune", "milano"),
    ("Sesto San Giovanni", "", "milano"), ("Torino", "comune", "torino"), ("San Giorgio a Cremano", "", "napoli"),
    ("San Giorgio Canavese", "", "torino"),
]


def suggerimenti(query: str) -> Risposta:
    q = query.lower()
    voci = [{"value": {"name": n, "context": c}, "data": None, "vhost": v, "regione": "", "comune": "" if c == "provincia" else n}
            for n, c, v in LUOGHI if n.lower().startswith(q)]
    return Risposta(200, json.dumps({"query": query, "suggestions": voci}), "x")


def _chiave(url: str) -> tuple[str, str]:
    u = urlsplit(url)
    return u.path, u.query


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
        if percorso == SUGGERIMENTI:
            return suggerimenti(params["query"])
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
    assert n == 23, n
    assert p.totale == 23, p.totale
    assert p.pagine == 1, p.pagine
    pieni = sum(1 for a in p.annunci
                if a.id and a.url.startswith(TRIESTE + "/dettaglio/vendita-case/") and a.prezzo)
    assert pieni >= 0.8 * n, f"solo {pieni}/{n} annunci con id/url/prezzo"
    assert len({a.id for a in p.annunci}) == n, "id duplicati"
    for a in p.annunci:
        assert a.portale == "bakeca" and a.letto_il.endswith("Z")
        assert a.url.endswith(a.id), (a.id, a.url)
        assert a.mq and a.zona and a.lat and a.lon, a


def main() -> None:
    t = TrasportoHar(TRIESTE)
    c = Client(t, provincia="Trieste")

    p = c.cerca(TUTTA_AREA)
    _verifica(p)
    assert t.richieste == ["https://trieste.bakeca.it/annunci/vendita-case/"], t.richieste

    a = p.annunci[0]
    assert (a.id, a.prezzo, a.mq, a.locali, a.zona, a.agenzia) == (
        "x42a299926560", 131000, 93, "3", "Trieste", "Agenzia Esempio 19"), a
    assert a.titolo.startswith("11/2026 U TS - Tribunale Trieste") and "premium" in a.caratteristiche
    assert a.foto.startswith("https://static.bakeca.it/immagini/") and "è" in a.descrizione
    riservata = next(x for x in p.annunci if x.id == "56kh260320760")
    assert riservata.prezzo is None and riservata.agenzia is None, riservata
    duino = next(x for x in p.annunci if x.id == "zbcr293381344")
    assert (duino.prezzo, duino.mq, duino.zona) == (3950000, 650, "Duino Aurisina - Devin Nabrezina"), duino
    assert next(x for x in p.annunci if x.id == "p3vk299889548").locali == "5+"

    # Percorsi: la forma vista al clic il 03/11/2026 (risultati/scoperta/bakeca/appunti.md).
    r = c.richiesta
    assert r("Trieste") == ("/annunci/vendita-case/luogo/trieste/", None)
    assert r("Duino Aurisina")[0] == "/annunci/vendita-case/luogo/duino+aurisina+-+devin+nabrezina/"
    assert r("Duino-Aurisina")[0] == "/annunci/vendita-case/luogo/duino+aurisina+-+devin+nabrezina/"
    assert r("*", pagina=2)[0] == "/annunci/vendita-case/page/2/"
    assert r("*", tipologia="altro")[0] == "/annunci/vendita-case/tipoimmobile/20/"
    assert r("*", prezzo_max=300000)[0] == "/annunci/vendita-case/prezzoimmobile/0-300000/"
    assert r("*", prezzo_min=100000)[0] == "/annunci/vendita-case/prezzoimmobile/100000-0/"
    assert r("*", mq_min=60)[0] == "/annunci/vendita-case/mqcaseinvendita/60-0/"
    assert r("Trieste", prezzo_max=300000, tipologia="trilocale")[0] == \
        "/annunci/vendita-case/luogo/trieste/prezzoimmobile/0-300000/tipoimmobile/trilocale/"
    assert r("*", pubblicato_da="agenzia", mq_min=40, prezzo_min=100000, tipologia=["trilocale", "bilocale"])[0] == \
        "/annunci/vendita-case/inserzionistacase/agenzia/mqcaseinvendita/40-0/prezzoimmobile/100000-0/tipoimmobile/52,54/"
    assert r("Trieste", prezzo_max=300000, tipologia="trilocale", ordinamento="SBPRICEA")[0] == \
        "/annunci/vendita-case/luogo/trieste/prezzoimmobile/0-300000/tipoimmobile/trilocale/sorting/SBPRICEA/nope/true/"
    assert r("*", "affitto", mq_max=80)[0] == "/annunci/offro-casa/mqoffrocasa/0-80/"
    assert r("*", da_privato=True)[0] == "/annunci/vendita-case/inserzionistacase/privato/"
    assert r("*", nuova_costruzione=True)[0] == "/annunci/nuove-costruzioni/"
    assert r("Trieste", solo_in_evidenza=True)[0] == "/annunci/vendita-case/luogo/trieste/sorting/SBVET/nope/true/"
    assert r("*", parola_chiave="aste") == ("/annunci/vendita-case/", {"keyword": "aste"})
    assert r("Muggia", pagina=3)[0] == "/annunci/vendita-case/luogo/muggia/page/3/"

    # Un'altra provincia: il sottodominio viene dalla ricerca dei luoghi, il trasporto si sposta lì.
    class Spostabile:
        def __init__(self, origine="https://www.bakeca.it", arrivo=None):
            self.origine, self.arrivo, self.chieste, self.spostamenti = origine, arrivo, [], []
        def sposta(self, origine):
            self.spostamenti.append(origine)
            self.origine = origine
        def get(self, percorso, params=None, intestazioni=None):
            if percorso == SUGGERIMENTI:
                return suggerimenti(params["query"])
            self.chieste.append(self.origine + percorso)
            return Risposta(200, "", self.arrivo or self.origine + percorso)
    s = Spostabile()
    rm = Client(s, provincia="Milano").richiesta
    assert rm("Milano") == ("/annunci/vendita-case/luogo/milano/", None) and s.spostamenti == ["https://milano.bakeca.it"]
    assert rm("Sesto San Giovanni", tipologia="attico")[0] == \
        "/annunci/vendita-case/luogo/sesto+san+giovanni/tipoimmobile/attico/"
    assert rm("*", "affitto")[0] == "/annunci/offro-casa/" and s.spostamenti == ["https://milano.bakeca.it"]
    try:
        Client(s).cerca("Torino")  # la risposta finta e' vuota: interessa solo dove va
    except ErroreStruttura:
        pass
    assert s.spostamenti[-1] == "https://torino.bakeca.it" and s.chieste[-1].startswith("https://torino.bakeca.it/")
    # omonimi in province diverse: senza provincia il client chiede la provincia
    for comune, provincia, errore in (("San Giorgio", None, "non trovato"), ("Atlantide", None, "non trovato"),
                                      ("Muggia", "Milano", "non trovato"), ("*", None, "provincia")):
        try:
            Client(Spostabile(), provincia=provincia).cerca(comune)
        except ValueError as e:
            assert errore in str(e), e
        else:
            raise AssertionError(f"{comune} in {provincia} doveva sollevare ValueError")
    # il sito rimanda altrove: il comune non e' in quella provincia
    arrivo = "https://torino.bakeca.it/annunci/vendita-case/"
    try:
        Client(Spostabile("https://milano.bakeca.it", arrivo)).cerca("Milano")
    except ValueError as e:
        assert arrivo in str(e), e
    else:
        raise AssertionError(f"redirect a {arrivo} doveva sollevare ValueError")
    print("ok sottodominio risolto dal sito e comune fuori provincia")

    # Ogni filtro della mappa, col valore della sua prova, cambia la richiesta rispetto a quella senza filtro.
    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / "bakeca.json").read_text(encoding="utf-8"))
    chiavi = {v["chiave"] for v in mappa["filtri"]} - {"comune", "contratto", "pagina"}
    assert chiavi == set(Client.FILTRI), (chiavi ^ set(Client.FILTRI))
    for v in mappa["filtri"]:
        if v["chiave"] not in Client.FILTRI:
            continue
        for pr in v["prova"] if isinstance(v["prova"], list) else [v["prova"]]:
            com, con = pr.get("comune", "Trieste"), pr.get("contratto", "vendita")
            catturate = []
            class Finto:
                origine = TRIESTE
                def get(self, percorso, params=None, intestazioni=None):
                    if percorso == SUGGERIMENTI:
                        return suggerimenti(params["query"])
                    catturate.append((percorso, params))
                    raise KeyError("solo cattura")
            for kw in ({}, {v["chiave"]: pr["valore"]}):
                try:
                    Client(Finto(), provincia="Trieste").cerca(com, con, **kw)
                except KeyError:
                    pass
            assert catturate[0] != catturate[1], (v["chiave"], pr, catturate)
    print("ok ogni filtro cambia la richiesta")

    # Pagine salvate nella scoperta: card <section> degli affitti e ricerca vuota (404 con annunci suggeriti).
    scoperta = RADICE / "tests" / "fixtures" / "scoperta" / "bakeca"
    aff = leggi_pagina((scoperta / "offro-casa.html").read_text(encoding="utf-8"))
    assert (aff.totale, len(aff.annunci)) == (32, 25), (aff.totale, len(aff.annunci))
    assert sum(1 for a in aff.annunci if a.mq) >= 20 and aff.annunci[0].mq == 55, aff.annunci[0]

    class Vuota:
        origine = TRIESTE
        def get(self, percorso, params=None, intestazioni=None):
            if percorso == SUGGERIMENTI:
                return suggerimenti(params["query"])
            return Risposta(404, (scoperta / "vendita-monolocale.html").read_text(encoding="utf-8"), TRIESTE + percorso)
    vuota = Client(Vuota(), provincia="Trieste").cerca("*", tipologia="monolocale")
    assert (vuota.totale, vuota.annunci) == (0, []), vuota
    print("ok card affitto e ricerca vuota")

    # Richieste non catturate: il trasporto finto non le inventa.
    try:
        c.cerca("Trieste")
    except KeyError:
        print("ok luogo/trieste/ non presente nell'HAR (atteso)")

    # Chiavi o valori non ammessi: ValueError, mai ignorati in silenzio.
    for kw in ({"locali_min": 3}, {"contratto": "asta"}, {"pagina": 0}, {"tipologia": "castello"},
               {"pubblicato_da": "costruttore"}, {"arredato": "si"}, {"prezzo_max": "300000"},
               {"prezzo_min": 400000, "prezzo_max": 300000}, {"ordinamento": "SBX"}, {"ordinamento": "SBVET"}, {"comune": "Milano"},
               {"solo_in_evidenza": True, "ordinamento": "SBPRICEA"}, {"solo_in_evidenza": False},
               {"categoria_annuncio": "box-garage", "contratto": "affitto"},
               {"categoria_annuncio": "box-garage", "prezzo_max": 1}, {"da_privato": True, "pubblicato_da": "agenzia"},
               {"nuova_costruzione": False}, {"tipologia": ["bilocale", "bilocale"]}):
        kw = dict(kw)
        try:
            c.cerca(kw.pop("comune", "Trieste"), **kw)
        except ValueError as e:
            print("ok ValueError:", e)
        else:
            raise AssertionError(f"{kw} doveva sollevare ValueError")

    # Pagina Cloudflare: il trasporto solleva Bloccato e il client non riprova.
    try:
        _controlla(Risposta(403, "<html><head><title>Just a moment...</title>", "x"))
    except Bloccato:
        print("ok Bloccato su pagina Cloudflare")
    else:
        raise AssertionError("doveva sollevare Bloccato")
    print("TUTTO OK")


def test_bakeca() -> None:
    main()
