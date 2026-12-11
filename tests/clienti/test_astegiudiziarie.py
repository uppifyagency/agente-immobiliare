"""Client astegiudiziarie offline: risposte di search/map e search/Data salvate il 16/11/2026, nessuna rete."""
from __future__ import annotations

import json
import pathlib

import pytest

from motore.clienti.astegiudiziarie import CORPO_VUOTO, Client, ErroreStruttura
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
SALVATE = RADICE / "tests" / "fixtures" / "scoperta" / "astegiudiziarie"
MAPPA = json.loads((RADICE / "plugin" / "motore" / "filtri" / "astegiudiziarie.json").read_text(encoding="utf-8"))
MAP = json.loads((SALVATE / "map-trieste.json").read_text(encoding="utf-8"))
DATA = json.loads((SALVATE / "data-trieste.json").read_text(encoding="utf-8"))


class Api:
    """Risponde a search/map con i marcatori dati e a search/Data con i dettagli degli id chiesti."""

    def __init__(self, marcatori=MAP, dettagli=DATA):
        self.marcatori, self.dettagli = marcatori, {d["idLotto"]: d for d in dettagli}
        self.chiamate: list[tuple[str, object]] = []

    def post(self, percorso, corpo, intestazioni=None):
        corpo = json.loads(corpo) if isinstance(corpo, str) else corpo
        self.chiamate.append((percorso, corpo))
        if percorso == "/api/search/map":
            return Risposta(200, json.dumps(self.marcatori), percorso)
        return Risposta(200, json.dumps([self.dettagli[i] for i in reversed(corpo)]), percorso)


def test_trieste():
    api = Api()
    p = Client(api).cerca("Trieste")
    (percorso_map, corpo), (percorso_data, ids) = api.chiamate
    assert percorso_map == "/api/search/map" and percorso_data == "/api/search/Data"
    assert corpo == {**CORPO_VUOTO, "comune": "Trieste"}
    assert corpo["idPubblicazione"] is None and corpo["indirizzo"] is None
    assert ids == [m["idLotto"] for m in MAP]
    assert (p.totale, p.pagine) == (6, 1)
    assert [a.id for a in p.annunci] == [str(m["idLotto"]) for m in MAP], "l'ordine è quello di search/map"

    a = p.annunci[0]
    assert a.url == ("https://www.astegiudiziarie.it/vendita-asta-appartamento-trieste-via-pier-paolo-vergerio-3-34138-"
                     "trieste-ts-italia-l2347702-p1323290")
    assert (a.prezzo, a.indirizzo, a.lat, a.lon) == (186000, "Via Pier Paolo Vergerio, 3, 34138 Trieste TS, Italia",
                                                     45.6419982, 13.7906471)
    assert a.titolo == "Abitazione di tipo civile, Via Pier Paolo Vergerio, 3, 34138 Trieste TS, Italia"
    assert a.foto == "https://www.astegiudiziarie.it/Allegato/foto-ts-ei-35-2026-3.jpg/2347702"
    assert a.asta.data == "2027-01-14T15:00"
    assert (a.asta.tribunale, a.asta.procedura, a.asta.lotto, a.asta.modalita, a.asta.offerta_minima) == (
        "Trieste", "35/2026", "LOTTO UNICO", "Sincrona mista", None)
    assert "Vendita telematica" in a.caratteristiche
    aggiudicata = next(x for x in p.annunci if x.id == "2318200")
    assert "Esito: Aggiudicata" in aggiudicata.caratteristiche


def test_pagine_di_venti():
    marcatori = [{**MAP[i % 6], "idLotto": 1000 + i} for i in range(45)]
    dettagli = [{**DATA[i % 6], "idLotto": 1000 + i} for i in range(45)]
    api = Api(marcatori, dettagli)
    p = Client(api).cerca("Trieste", pagina=3)
    assert (p.totale, p.pagine) == (45, 3)
    assert api.chiamate[1][1] == list(range(1040, 1045))
    assert [a.id for a in p.annunci] == [str(i) for i in range(1040, 1045)]
    vuota = Client(Api(marcatori, dettagli)).cerca("Trieste", pagina=4)
    assert (vuota.totale, vuota.annunci) == (45, [])


def test_zero_risultati_senza_seconda_chiamata():
    api = Api([], [])
    p = Client(api).cerca("Trieste", codice_asta=1)
    assert (p.totale, p.pagine, p.annunci) == (0, 0, []) and len(api.chiamate) == 1


def test_corpo_come_lo_costruisce_la_pagina():
    c = Client(None)
    assert c.corpo("Provincia di Trieste")["provincia"] == "Trieste"
    assert c.corpo("Regione Lombardia")["regione"] == "Lombardia"
    corpo = c.corpo("Trieste", tipologia="1", sottocategoria=["2", "11"], prezzo_min=50000, prezzo_max=150000,
                    tribunale="94", procedura="35/2026", tipo_procedura="1", professionista="Ceballos",
                    tipo_vendita="3", modalita_vendita="4", numero_pubblicazione=">1", codice_asta=4361839,
                    data_asta_da="2027-01-01", data_asta_a="2027-02-01", con_foto=True, solo_telematiche=True,
                    escludi_aste_bandite=True, ordinamento="1")
    atteso = {"comune": "Trieste", "idTipologie": [1], "idCategorie": [2, 11], "prezzoDa": 50000, "prezzoA": 150000,
              "idTribunale": 94, "numeroProcedura": "35", "annoProcedura": 2026, "idTipologiaProcedura": 1,
              "professionista": "Ceballos", "idTipologiaVendita": 3, "idModalitaVendita": 4,
              "idPubblicazione": ">1", "codiceAsta": 4361839, "dataVenditaDa": "2027-01-01",
              "dataVenditaA": "2027-02-01", "hasFoto": "true", "telematica": "true", "bandita": "true", "orderBy": 1}
    assert {k: corpo[k] for k in atteso} == atteso
    area = c.corpo("Trieste", mappa_area="45.45,9.21;45.48,9.17")
    assert (area["comune"], area["latitudineNW"], area["longitudineNW"], area["latitudineSE"], area["longitudineSE"]) == (
        None, 45.48, 9.17, 45.45, 9.21)


def _prove(voce):
    return voce["prova"] if isinstance(voce["prova"], list) else [voce["prova"]]


def test_ogni_filtro_della_mappa_cambia_la_richiesta():
    chiavi = set()
    for voce in MAPPA["filtri"]:
        if voce["chiave"] in ("comune", "contratto", "pagina"):
            continue
        chiavi.add(voce["chiave"])
        for pr in _prove(voce):
            comune, base = pr.get("comune", "Trieste"), pr.get("base_filtri", {})
            con, senza = Api(), Api()
            Client(con).cerca(comune, **{**base, voce["chiave"]: pr["valore"]})
            Client(senza).cerca(comune, **base)
            assert con.chiamate[0] != senza.chiamate[0], voce["chiave"]
    assert chiavi == set(Client.FILTRI), chiavi ^ set(Client.FILTRI)


@pytest.mark.parametrize("comune, kw", [
    ("Trieste", {"balcone": True}),
    ("Trieste", {"tipologia": 1}),
    ("Trieste", {"tipologia": "9"}),
    ("Trieste", {"sottocategoria": ["2", "999"]}),
    ("Trieste", {"tribunale": "Trieste"}),
    ("Trieste", {"prezzo_min": "100000"}),
    ("Trieste", {"procedura": "35-2026"}),
    ("Trieste", {"numero_pubblicazione": "7"}),
    ("Trieste", {"codice_asta": "4361839"}),
    ("Trieste", {"data_asta_da": "01/01/2027"}),
    ("Trieste", {"con_foto": False}),
    ("Trieste", {"professionista": ""}),
    ("Trieste", {"giudice": "Rossi"}),
    ("Trieste", {"ordinamento": "prezzo"}),
    ("Trieste", {"mappa_area": "45.6,13.7"}),
    ("Trieste", {"pagina": 0}),
    ("Trieste", {"contratto": "affitto"}),
    ("Provincia di ", {}),
])
def test_valori_non_ammessi(comune, kw):
    with pytest.raises(ValueError):
        Client(Api()).cerca(comune, **kw)


def test_risposta_inattesa():
    class Rotta(Api):
        def post(self, percorso, corpo, intestazioni=None):
            return Risposta(200, '{"errore": 1}', percorso)
    with pytest.raises(ErroreStruttura):
        Client(Rotta()).cerca("Trieste")


def test_blocco():
    with pytest.raises(Bloccato):
        _controlla(Risposta(403, "Forbidden", "x"))
