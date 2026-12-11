"""Replay offline del HAR: nessuna richiesta di rete.

Il HAR contiene la pagina SSR /vendita-case/trieste/?prezzoMassimo=300000&localiMinimo=3 con i 25 annunci nel
__NEXT_DATA__ (query react-query "real-estate-list") e la risposta di /api-next/geography/geography-lists/.
/api-next/search-list/listings/ non è nel HAR: il trasporto finto la serve con i dati della query deidratata
(stessa forma che l'app Next usa per idratare la lista), dopo aver verificato che i parametri chiesti dal
client coincidano con la queryKey registrata. La pagina della zona Centro (idMZona 10189, letta dal vivo il 03/11 in
risultati/scoperta/immobiliare/zona_centro.txt) è ricostruita con la sola queryKey.

Uso: python test_replay.py
"""
from __future__ import annotations

import json
import pathlib
from urllib.parse import parse_qsl, urlsplit

from motore.clienti.immobiliare import VOCI, Client, Pagina, Risposta, leggi_next_data, query_lista

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "immobiliare.har"
MILANO = RADICE / "tests" / "fixtures" / "immobiliare-milano.json"
LISTINGS = "/api-next/search-list/listings/"
CHIAVE_CENTRO = {"fkRegione": "fri", "idProvincia": "TS", "idComune": "6307", "idMZona": ["10189"],
                 "idNazione": "IT", "idContratto": "1", "idCategoria": "1", "__lang": "it"}


def pagina_con_chiave(chiave: dict) -> str:
    nd = {"props": {"pageProps": {"dehydratedState": {"queries": [{"queryKey": ["real-estate-list", chiave, "1"]}]}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script>'


class TrasportoHar:
    def __init__(self, har: pathlib.Path):
        self.per_percorso: dict[str, Risposta] = {}
        for e in json.loads(har.read_text(encoding="utf-8"))["log"]["entries"]:
            url = e["request"]["url"]
            if urlsplit(url).netloc != "www.immobiliare.it":
                continue
            testo = e["response"]["content"].get("text") or ""
            self.per_percorso.setdefault(urlsplit(url).path, Risposta(e["response"]["status"], testo, url))
        self.per_percorso["/vendita-case/trieste/centro/"] = Risposta(
            200, pagina_con_chiave(CHIAVE_CENTRO), "https://www.immobiliare.it/vendita-case/trieste/centro/")
        # Milano serve alle prove di tipologia che Trieste non ha: chiave della pagina e geography-lists letti dal vivo.
        self.milano = json.loads(MILANO.read_text(encoding="utf-8"))
        self.per_percorso["/vendita-case/milano/"] = Risposta(
            200, pagina_con_chiave(self.milano["chiave_pagina"]), "https://www.immobiliare.it/vendita-case/milano/")
        self.query = query_lista(leggi_next_data(self.per_percorso["/vendita-case/trieste/"].testo))
        self.chiamate: list[str] = []

    def get(self, percorso: str, params: dict | None = None, intestazioni: dict | None = None) -> Risposta:
        assert params is None, "il client mette la query nel percorso"
        self.chiamate.append(percorso)
        parti = urlsplit(percorso)
        if parti.path == LISTINGS:
            return Risposta(200, json.dumps(self.query["state"]["data"]), "https://www.immobiliare.it" + percorso)
        if f"id={self.milano['chiave_pagina']['idComune']}&" in parti.query and parti.path.endswith("/geography-lists/"):
            return Risposta(200, json.dumps(self.milano["geography_lists"]), "https://www.immobiliare.it" + percorso)
        if parti.path in self.per_percorso:
            return self.per_percorso[parti.path]
        return Risposta(404, "", "https://www.immobiliare.it" + percorso)


def coppie(percorso: str) -> list[tuple[str, str]]:
    return parse_qsl(urlsplit(percorso).query)


def quota(annunci, campo) -> float:
    return sum(1 for a in annunci if getattr(a, campo) not in (None, "", [])) / len(annunci)


def deve_fallire(c: Client, **kwargs) -> None:
    try:
        c.richiesta("Trieste", **kwargs)
    except ValueError:
        return
    raise AssertionError(f"ValueError atteso per {kwargs}")


def prima_prova(voce: dict) -> dict:
    p = voce["prova"]
    return p[0] if isinstance(p, list) else p


def main() -> None:
    t = TrasportoHar(HAR)
    c = Client(t)

    # la ricerca registrata nel HAR: stessi parametri della queryKey, stessa pagina
    pag = c.cerca("Trieste", prezzo_max=300000, locali_min=3, pagina=1)
    inviati = dict(coppie(t.chiamate[-1]))
    for k, v in t.query["queryKey"][1].items():
        assert inviati.get(k) == str(v), f"parametro {k}: atteso {v!r}, inviato {inviati.get(k)!r}"
    assert inviati["path"] == "/vendita-case/trieste/" and inviati["pag"] == t.query["queryKey"][2], inviati
    assert isinstance(pag, Pagina)
    assert len(pag.annunci) == 25, len(pag.annunci)
    assert pag.totale == 351, pag.totale
    assert pag.pagine == 15, pag.pagine
    for campo in ("id", "url", "prezzo"):
        q = quota(pag.annunci, campo)
        assert q >= 0.8, f"{campo} riempito solo per {q:.0%}"
    assert len({a.id for a in pag.annunci}) == 25
    # i progetti (più unità) mostrano l'unità che rispetta il filtro: la ricerca del HAR è localiMinimo=3 e il
    # progetto 129748062 ha l'unità principale "2 - 3" locali ma anche unità da 3
    sotto = [(a.id, a.locali) for a in pag.annunci if a.locali and int(str(a.locali)[0]) < 3]
    assert not sotto, f"annunci sotto localiMinimo=3: {sotto}"
    progetto = next(a for a in pag.annunci if a.id == "129748062")
    assert (progetto.mq, progetto.locali, progetto.prezzo) == (77, "3", 275000), "prezzo e mq della stessa unità"
    assert all(a.portale == "immobiliare" and a.letto_il for a in pag.annunci)
    assert [urlsplit(p).path for p in t.chiamate] == ["/vendita-case/trieste/", "/api-next/geography/geography-lists/",
                                                      LISTINGS], t.chiamate
    geo = c.geo("trieste")
    assert (geo.id_comune, geo.id_provincia, geo.id_regione, geo.id_nazione) == ("6307", "TS", "fri", "IT"), geo

    # la risoluzione del comune è in cache: una seconda ricerca fa una sola richiesta
    n = len(t.chiamate)
    c.cerca("Trieste", prezzo_max=300000, locali_min=3)
    assert len(t.chiamate) == n + 1

    # ogni filtro della mappa, con il valore della sua prova, cambia la richiesta rispetto a quella senza filtro
    assert Client.FILTRI == set(VOCI) - {"comune", "contratto", "pagina"}
    for chiave in sorted(Client.FILTRI):
        p = prima_prova(VOCI[chiave])
        contratto = p.get("contratto", "vendita")
        senza = c.richiesta("Trieste", contratto)
        con = c.richiesta("Trieste", contratto, **{chiave: p["valore"]})
        assert con != senza, f"filtro {chiave}={p['valore']!r}: richiesta uguale a quella senza filtro"
    for p in VOCI["contratto"]["prova"]:
        base = c.richiesta("Trieste", p.get("base_contratto", "vendita"))
        assert c.richiesta("Trieste", p["valore"]) != base, p

    # forma dei parametri, come la costruisce la pagina
    q = coppie(c.richiesta("Trieste", bagni_min=2, box_auto=["1", "4"]))
    assert [v for k, v in q if k == "bathrooms[]"] == ["2", "3", "4"], q
    assert [v for k, v in q if k == "boxAuto[]"] == ["1", "4"], q
    q = coppie(c.richiesta("Trieste", nuda_proprieta=True, a_reddito=True))  # misurati in E: ammessi insieme
    assert [v for k, v in q if k == "ownershipTypes[]"] == ["5", "aReddito"], q
    q = dict(coppie(c.richiesta("Trieste", "affitto", tipo_stanza="1")))
    assert (q["idContratto"], q["idCategoria"], q["idTipologia[]"], q["tipologiaStanza[]"]) == ("2", "4", "2", "1"), q
    q = dict(coppie(c.richiesta("Trieste", "vendita-negozi", tipo_attivita=["93"])))
    assert (q["idCategoria"], q["idTipologia[]"], q["fkLicenza[]"]) == ("26", "2", "93"), q
    q = dict(coppie(c.richiesta("Trieste", ordinamento="criterio=prezzo&ordine=desc", raggio="45.65,13.77,1000")))
    assert (q["criterio"], q["ordine"], q["raggio"], q["centro"]) == ("prezzo", "desc", "1000", "45.65,13.77"), q
    q = dict(coppie(c.richiesta("Trieste", zona="centro", tipologia=["1_4"], classe_energetica="5")))
    assert (q["idMZona[]"], q["idTipologia[]"], q["classeEnergetica"]) == ("10189", "4", "5"), q
    assert "vrt=45.6,13.7;45.7,13.7;45.7,13.8" in c.richiesta("Trieste", mappa_area="45.6,13.7;45.7,13.7;45.7,13.8")
    q = coppie(c.richiesta("Trieste", parola_chiave="terrazzo, camino"))
    assert [(k, v) for k, v in q if k.startswith("keyword")] == [("keyword[0]", "terrazzo"), ("keyword[1]", "camino")], q

    # filtri e input non validi: ValueError che li nomina, mai ignorati
    for kwargs in ({"contratto": "permuta"}, {"pagina": 0}, {"prezzo_max": "300k"}, {"prezzo_max": True},
                   {"filtro_inventato": 1}, {"classe_energetica": "A"}, {"bagni_min": 7}, {"bagni_min": 0},
                   {"bagni_min": ["2"]}, {"bagni_min": "2"},
                   {"ascensore": False}, {"tipologia": ["4"]}, {"raggio": "45.6,13.7"},
                   {"mappa_area": "45.6,13.7;45.7,13.7"}, {"parola_chiave": " "}, {"parola_chiave": "terrazzo,,camino"},
                   {"da_privato": True},                                   # in assenti: il portale non lo filtra
                   {"tipo_stanza": "1"},                                   # stanze solo in affitto
                   {"contratto": "affitto", "nuova_costruzione": True},    # nuove costruzioni solo in vendita
                   {"contratto": "vendita-negozi", "tipologia": ["1_4"]},  # due categorie
                   {"contratto": "affitto", "tipologia": ["4_1"], "tipo_stanza": "1"},  # posto letto, non stanza
                   {"categoria": "22", "uso_edificio": ["1"]}):
        deve_fallire(c, **kwargs)
    # chiavi sullo stesso parametro che il portale unisce in O: insieme vorrebbero dire E, quindi ValueError
    for kwargs in ({"balcone": True, "terrazzo": True}, {"riscaldamento": ["1"], "aria_condizionata": True},
                   {"box_auto": ["1"], "posto_auto": True}):
        try:
            c.richiesta("Trieste", **kwargs)
        except ValueError as e:
            assert " O " in str(e) and all(k in str(e) for k in kwargs), e
        else:
            raise AssertionError(f"ValueError atteso per {kwargs}: il portale li unisce in O")
    try:
        c.richiesta("Trieste", zona="atlantide")
    except ValueError:
        pass
    else:
        raise AssertionError("ValueError atteso per zona sconosciuta")
    try:
        c.cerca("Comune Inesistente")
    except ValueError:
        pass
    else:
        raise AssertionError("ValueError atteso per comune sconosciuto")

    a = pag.annunci[0]
    print(f"OK: {len(pag.annunci)} annunci, totale={pag.totale}, pagine={pag.pagine}, {len(Client.FILTRI)} filtri")
    for campo in ("id", "url", "prezzo", "mq", "locali", "zona", "foto", "agenzia", "lat"):
        print(f"  {campo:8s} {quota(pag.annunci, campo):4.0%}")
    print(f"  es.: {a.id} {a.prezzo} {a.mq}mq {a.locali} loc, {a.zona}, {a.url}")


def test_immobiliare() -> None:
    main()


def test_un_comune_diverso_da_trieste_si_risolve_con_i_suoi_id():
    geo = Client(TrasportoHar(HAR)).geo("Milano")
    assert (geo.id_comune, geo.id_provincia, geo.id_regione, geo.id_nazione) == ("8042", "MI", "lom", "IT"), geo


def test_ascensore_assente_dalla_lista_caratteristiche() -> None:
    # Nella ricerca del HAR 6 annunci su 25 non hanno "elevator" ma dicono "No Ascensore" tra le caratteristiche.
    pag = Client(TrasportoHar(HAR)).cerca("Trieste", prezzo_max=300000, locali_min=3)
    ascensori = [a.ascensore for a in pag.annunci]
    assert (ascensori.count(True), ascensori.count(False), ascensori.count(None)) == (17, 6, 2), ascensori
