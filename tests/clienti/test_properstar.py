"""Replay offline dell'HAR: nessuna richiesta di rete.

Un trasporto finto serve le risposte registrate nell'HAR in base a percorso + query,
poi si esegue Client.cerca per la ricerca catturata (area "uti-giuliana", la provincia di Trieste,
vendita, appartamento-casa, pagine 1 e 2) e si controllano i risultati. Il comune di Trieste (trieste-loc con
exactLocation=true) si serve dallo stato letto dal vivo il 03/11 (fixtures/scoperta/properstar/stato-trieste-loc-esatto.json).
"trieste" da solo il sito lo risolve su un omonimo negli USA: il client riprova con "trieste-loc".
"""
from __future__ import annotations

import json
import pathlib
from urllib.parse import parse_qsl, urlencode, urlsplit

from motore.clienti.properstar import Client, ErroreStruttura, Pagina, _verifica_luogo, estrai_stato
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "properstar.har"
COMUNE = RADICE / "tests/fixtures/scoperta/properstar/stato-trieste-loc-esatto.json"
URL_COMUNE = "https://www.properstar.it/italia/trieste-loc/in-vendita/appartamento-casa?exactLocation=true"


def pagina_html(stato: dict) -> str:
    return f"<html><script>window.__INITIAL_STATE__ = {json.dumps(stato)}</script></html>"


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
        self._risposte[_chiave(URL_COMUNE)] = Risposta(200, pagina_html(json.loads(COMUNE.read_text(encoding="utf-8"))), URL_COMUNE)
        estero = json.loads(COMUNE.read_text(encoding="utf-8"))  # lo stesso stato con il luogo negli USA
        pid = estero["search"]["results"]["params"]["filters"]["location"]["placeId"]
        estero["entities"]["place"][pid] = {**estero["entities"]["place"][pid], "countryISO": "US"}
        url = URL_COMUNE.replace("trieste-loc", "trieste")
        self._risposte[_chiave(url)] = Risposta(200, pagina_html(estero), url)

    def get(self, percorso: str, params: dict | None = None, intestazioni: dict | None = None) -> Risposta:
        url = self.origine + percorso
        if params:
            url += "?" + urlencode({k: v for k, v in params.items() if v is not None})
        self.richieste.append(url)
        r = self._risposte.get(_chiave(url))
        if r is None:
            raise KeyError(f"richiesta non presente nell'HAR: {url}")
        return _controlla(r)


def _verifica(p: Pagina, pagina: int) -> None:
    n = len(p.annunci)
    print(f"pagina {pagina}: totale={p.totale} pagine={p.pagine} annunci={n}")
    assert n == 20, n
    assert p.totale == 89, p.totale
    assert p.pagine == 5, p.pagine
    pieni = sum(1 for a in p.annunci
                if a.id and a.url == f"{Client.ORIGINE}/immobili/{a.id}" and a.prezzo)
    assert pieni >= 0.8 * n, f"solo {pieni}/{n} annunci con id/url/prezzo"
    for a in p.annunci:
        assert a.portale == "properstar" and a.letto_il.endswith("Z")
    con_mq = sum(1 for a in p.annunci if a.mq)
    con_coord = sum(1 for a in p.annunci if a.lat and a.lon)
    con_agenzia = sum(1 for a in p.annunci if a.agenzia)
    print(f"  mq={con_mq}/{n} coordinate={con_coord}/{n} agenzia={con_agenzia}/{n}")
    assert con_coord == n and con_agenzia == n


def _attendi_errore(eccezione, f, *a, **kw) -> None:
    try:
        f(*a, **kw)
    except eccezione as e:
        print(f"ok {eccezione.__name__}:", e)
    else:
        raise AssertionError(f"{a} {kw} doveva sollevare {eccezione.__name__}")


def main() -> None:
    t = TrasportoHar(Client.ORIGINE)
    c = Client(t)

    p1 = c.cerca("area:uti-giuliana", "vendita")
    _verifica(p1, 1)
    a = p1.annunci[1]
    assert (a.id, a.prezzo, a.locali, a.bagni, a.indirizzo, a.zona) == (
        "121650618", 345000, "3", "2", "via Carducci", "Trieste"), a
    assert a.agenzia == "Agenzia Esempio 52", a.agenzia
    assert a.foto.startswith("https://files-api.properstar.com/"), a.foto
    assert p1.annunci[0].mq == 103 and p1.annunci[0].agenzia == "Agenzia Esempio 74"
    ribassato = next(x for x in p1.annunci if x.id == "120085381")
    assert ribassato.ribasso_pct == round(10000 / 269000 * 100, 2), ribassato.ribasso_pct
    assert any(x.zona == "Duino-Aurisina" for x in p1.annunci)

    p2 = c.cerca("area:uti-giuliana", pagina=2)
    _verifica(p2, 2)
    assert not {x.id for x in p1.annunci} & {x.id for x in p2.annunci}, "pagine sovrapposte"

    assert t.richieste[0] == "https://www.properstar.it/italia/uti-giuliana/in-vendita/appartamento-casa", t.richieste[0]
    assert t.richieste[1] == "https://www.properstar.it/italia/uti-giuliana/in-vendita/appartamento-casa?p=2", t.richieste[1]

    # Il comune di Trieste e' il comune, non la provincia: solo annunci con city Trieste, luogo di tipo locality.
    pc = c.cerca("Trieste", "vendita")
    assert t.richieste[-2:] == [URL_COMUNE.replace("trieste-loc", "trieste"), URL_COMUNE], t.richieste[-2:]
    n = len(t.richieste)
    assert len(c.cerca("Trieste", "vendita").annunci) == 20 and t.richieste[n:] == [URL_COMUNE], t.richieste[n:]
    assert (pc.totale, pc.pagine, len(pc.annunci)) == (76, 4, 20), pc
    assert {a.zona for a in pc.annunci} == {"Trieste"}, {a.zona for a in pc.annunci}
    assert p1.totale > pc.totale and any(a.zona == "Duino-Aurisina" for a in p1.annunci)

    # Percorsi e query come li costruisce l'interfaccia (generateSearchUrl in app.js).
    assert c.percorso("trieste-loc", "affitto") == "/italia/trieste-loc/affitare/appartamento-casa?exactLocation=true"
    assert c.percorso("TRIESTE") == c.percorso("Trieste") == "/italia/trieste/in-vendita/appartamento-casa?exactLocation=true"
    assert c.percorso("Reggio nell'Emilia") == "/italia/reggio-nell-emilia/in-vendita/appartamento-casa?exactLocation=true"
    assert c.percorso("area:uti-giuliana", "affitto") == "/italia/uti-giuliana/affitare/appartamento-casa"
    assert c.percorso("area:Emilia Romagna") == "/italia/emilia-romagna/in-vendita/appartamento-casa"
    assert c.percorso("Italia") == "/italia/in-vendita/appartamento-casa"
    assert c.percorso("Muggia") == "/italia/muggia/in-vendita/appartamento-casa?exactLocation=true"
    assert c.percorso("Muggia", includi_dintorni=True) == "/italia/muggia/in-vendita/appartamento-casa"
    assert c.percorso("trieste-loc", pagina=3, prezzo_min=150000, ascensore=True, dotazioni=["Garden", "Lift"],
                      tipologia="casa") == (
        "/italia/trieste-loc/in-vendita/casa?price.min=150000&amenities=Lift&amenities=Garden&p=3&exactLocation=true")
    assert c.percorso("area:uti-giuliana", ordinamento="priceAsc", anno_costruzione=["Pre1950s"]) == (
        "/italia/uti-giuliana/in-vendita/appartamento-casa?sort=price&constructionYear.0.max=1949")
    assert c.percorso("trieste-loc", balcone_o_affini=True, posto_auto_o_affini=True) == (
        "/italia/trieste-loc/in-vendita/appartamento-casa?amenities=Balcony&amenities=Parking&exactLocation=true")

    # Ogni filtro, col valore della sua prova nella mappa, cambia le richieste rispetto alla ricerca senza filtro.
    class Cattura:
        """GET servite dall'HAR quando ci sono; POST /auth/token con un token finto; la POST a search-api si
        registra e si ferma."""
        def __init__(self):
            self.richieste = []

        def get(self, percorso, params=None, intestazioni=None):
            self.richieste.append(("GET", percorso, None))
            r = t._risposte.get(_chiave(Client.ORIGINE + percorso))
            if r is None:
                raise LookupError("solo cattura")
            return r

        def post(self, percorso, corpo, intestazioni=None):
            self.richieste.append(("POST", percorso, json.dumps(corpo, sort_keys=True)))
            if percorso == "/auth/token":
                return Risposta(200, json.dumps({"token": "finto", "profile": {}}), percorso)
            assert intestazioni["Authorization"] == "Bearer finto", intestazioni
            raise LookupError("solo cattura")

    def richiesta(comune, contratto, **filtri):
        c = Cattura()
        try:
            Client(c).cerca(comune, contratto, **filtri)
        except LookupError:
            pass
        assert c.richieste, "la richiesta non e' partita"
        return c.richieste

    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / "properstar.json").read_text(encoding="utf-8"))
    chiavi = {v["chiave"] for v in mappa["filtri"]} - {"comune", "contratto", "pagina"}
    assert chiavi == set(Client.FILTRI), (chiavi ^ set(Client.FILTRI))
    for v in mappa["filtri"]:
        if v["chiave"] not in Client.FILTRI:
            continue
        for prova in (v["prova"] if isinstance(v["prova"], list) else [v["prova"]]):
            comune, contratto = prova.get("comune", "trieste-loc"), prova.get("contratto", "vendita")
            con = richiesta(comune, contratto, **{v["chiave"]: prova["valore"]})
            assert con != richiesta(comune, contratto), (v["chiave"], con)
    print(f"ok {len(Client.FILTRI)} filtri cambiano la richiesta")

    # mappa_area: POST a search-api con i filtri della pagina del server e location.polygons = [rettangolo].
    area = "45.635,13.74,45.665,13.79"
    anello = "13.79 45.665,13.74 45.665,13.74 45.635,13.79 45.635,13.79 45.665"
    passi = richiesta("trieste-loc", "vendita", mappa_area=area)
    assert [x[:2] for x in passi] == [
        ("GET", "/italia/trieste-loc/in-vendita/appartamento-casa?exactLocation=true"), ("POST", "/auth/token"),
        ("POST", "https://search-api.listglobally.com/api/v2/searches?count=20&saveInDb=false&mode=Light")], passi
    corpo = json.loads(passi[2][2])["search"]
    assert corpo["portalId"] == 10262 and corpo["currencyId"] == "EUR", corpo
    loc = corpo["filters"]["listings"]["location"]
    assert loc["polygons"] == [anello] and loc["polygon"] == loc["viewport"] == anello, loc
    assert loc["placeId"] == "ChIJM_Xt5AZre0cRUCvd1IQkamY" and loc["exact"] is True, loc
    assert corpo["filters"]["listings"]["transactionType"] == "Sell"
    pag2 = richiesta("trieste-loc", "vendita", pagina=2, mappa_area=area)
    assert pag2[0][1] == "/italia/trieste-loc/in-vendita/appartamento-casa?exactLocation=true", pag2
    assert pag2[2][1].endswith("&skip=20"), pag2

    # Risposta di search-api: annunci letti, totale dell'API, annunci fuori dal rettangolo rifiutati.
    elenco = estrai_stato(t._risposte[_chiave(t.richieste[0])].testo)["search"]["results"]["listings"]

    class Api(Cattura):
        def __init__(self, annunci, poligoni):
            super().__init__()
            self.annunci, self.poligoni = annunci, poligoni

        def post(self, percorso, corpo, intestazioni=None):
            if percorso == "/auth/token":
                return super().post(percorso, corpo, intestazioni)
            loc = {"placeId": "x", "polygons": self.poligoni, "excludedPolygons": [], "exact": True}
            return Risposta(200, json.dumps({"search": {"filters": {"listings": {"location": loc}}}, "total": 58,
                                             "totalRetrievable": 58, "listings": self.annunci}), percorso)

    dentro = [{**x, "location": {**x["location"], "latitude": 45.65, "longitude": 13.77}} for x in elenco[:3]]
    p = Client(Api(dentro, [anello])).cerca("trieste-loc", mappa_area=area)
    assert (p.totale, p.pagine, len(p.annunci)) == (58, 3, 3), p
    assert p.annunci[0].id == str(elenco[0]["id"]) and p.annunci[0].lat == 45.65 and p.annunci[0].agenzia is None
    fuori = [*dentro, {**elenco[3], "location": {**elenco[3]["location"], "latitude": 45.70, "longitude": 13.77}}]
    _attendi_errore(ErroreStruttura, Client(Api(fuori, [anello])).cerca, "trieste-loc", mappa_area=area)
    _attendi_errore(ErroreStruttura, Client(Api(dentro, [])).cerca, "trieste-loc", mappa_area=area)
    for brutto in ("45,13", "45.7,13.74,45.6,13.79", "a,b,c,d", True):
        _attendi_errore(ValueError, c.cerca, "trieste-loc", mappa_area=brutto)

    # Filtri o valori non ammessi: ValueError che li nomina, mai ignorati in silenzio.
    for kw, nome in (({"cucina": True}, "cucina"), ({"tipologia": "castello"}, "tipologia"),
                     ({"dotazioni": ["Piscina"]}, "dotazioni"), ({"ordinamento": "prezzo"}, "ordinamento"),
                     ({"prezzo_min": "100000"}, "prezzo_min"), ({"ascensore": False}, "ascensore"),
                     ({"anno_costruzione": ["1800s"]}, "anno_costruzione"), ({"disponibile_entro": "domani"}, "disponibile_entro"),
                     ({"mappa_area": "45,13"}, "mappa_area"), ({"contratto": "asta"}, "contratto"), ({"pagina": 0}, "pagina")):
        try:
            c.cerca("trieste-loc", **kw)
        except ValueError as e:
            assert nome in str(e), (kw, e)
        else:
            raise AssertionError(f"{kw} doveva sollevare ValueError")
    _attendi_errore(ValueError, c.cerca, "trieste-loc", "affitto", stato_immobile=["New"])
    _attendi_errore(ValueError, c.cerca, "area:uti-giuliana", includi_dintorni=True)

    # balcone e posto_auto: il portale non ha un filtro stretto. ValueError che rimanda alla chiave onesta.
    for kw, onesta in (({"balcone": True}, "balcone_o_affini"), ({"posto_auto": True}, "posto_auto_o_affini"),
                       ({"dotazioni": ["Balcony"]}, "balcone_o_affini"), ({"dotazioni": "Parking"}, "posto_auto_o_affini")):
        try:
            c.percorso("trieste-loc", **kw)
        except ValueError as e:
            assert onesta in str(e) and "stretto" in str(e), (kw, e)
        else:
            raise AssertionError(f"{kw} doveva sollevare ValueError")
    assert not {"balcone", "posto_auto"} & Client.FILTRI

    # Slug risolto fuori Italia (come "trieste" negli USA): ValueError.
    stato = estrai_stato(t._risposte[_chiave(t.richieste[0])].testo)
    filtri = stato["search"]["results"]["params"]["filters"]
    pid = filtri["location"]["placeId"]
    _verifica_luogo(stato, filtri, False)
    _attendi_errore(ValueError, _verifica_luogo, stato, filtri, True)  # la provincia chiesta come comune
    stato["entities"]["place"][pid] = {**stato["entities"]["place"][pid], "countryISO": "US"}
    _attendi_errore(ValueError, _verifica_luogo, stato, filtri, False)

    # Un comune per cui il sito non riporta location.exact: ErroreStruttura, i dintorni non entrano in silenzio.
    largo = json.loads(COMUNE.read_text(encoding="utf-8"))
    largo["search"]["results"]["params"]["filters"]["location"]["exact"] = False

    class Largo:
        def get(self, percorso, params=None, intestazioni=None):
            return Risposta(200, pagina_html(largo), percorso)

    _attendi_errore(ErroreStruttura, Client(Largo()).cerca, "Trieste")
    assert len(Client(Largo()).cerca("Trieste", includi_dintorni=True).annunci) == 20

    # Filtro non applicato dal portale: ErroreStruttura (la pagina HAR e' la ricerca senza filtri).
    par = stato["search"]["results"]["params"]["params"]
    _attendi_errore(ErroreStruttura, Client._verifica_filtri, filtri, par, "vendita", 1, {"prezzo_max": 100000})
    _attendi_errore(ErroreStruttura, Client._verifica_filtri, filtri, par, "affitto", 1, {})
    _attendi_errore(ErroreStruttura, Client._verifica_filtri, filtri, par, "vendita", 1, {"tipologia": "casa"})
    _attendi_errore(ErroreStruttura, Client._verifica_filtri, filtri, par, "vendita", 1, {"ascensore": True})
    Client._verifica_filtri(filtri, par, "vendita", 1, {})

    # Blocco: il trasporto solleva Bloccato su 403 (Azure WAF) e il client non riprova.
    _attendi_errore(Bloccato, _controlla, Risposta(403, "<html>The request is blocked.</html>", "x"))
    _attendi_errore(Bloccato, estrai_stato, "<html><h2>The request is blocked.</h2> Azure Web Application Firewall</html>")
    print("TUTTO OK")


def test_properstar() -> None:
    main()
