"""Replay offline: nessuna richiesta di rete.

Il trasporto dell'HAR serve le risposte per percorso + numero di pagina (`page`, assente = 1): nell'HAR la ricerca
catturata ha tutti i filtri a "no", mentre Client.cerca manda sempre il contratto, per questo i parametri inviati si
controllano a parte.
"""
from __future__ import annotations

import json
import pathlib
from urllib.parse import parse_qsl, urlsplit

import pytest

from motore.clienti.tuttocasa import CONTRATTI, TIPOLOGIE, Client, Pagina
from motore.trasporto import Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "tuttocasa.har"
SCOPERTA = RADICE / "tests" / "fixtures" / "scoperta" / "tuttocasa"
MAPPA = json.loads((RADICE / "plugin" / "motore" / "filtri" / "tuttocasa.json").read_text(encoding="utf-8"))


class TrasportoHar:
    def __init__(self, har: pathlib.Path):
        self.risposte: dict[tuple[str, str], Risposta] = {}
        self.chiamate: list[tuple[str, dict]] = []
        for e in json.loads(har.read_text(encoding="utf-8"))["log"]["entries"]:
            u = urlsplit(e["request"]["url"])
            chiave = (u.path or "/", dict(parse_qsl(u.query)).get("page", "1"))
            self.risposte[chiave] = Risposta(e["response"]["status"], e["response"]["content"].get("text") or "",
                                             e["request"]["url"])

    def get(self, percorso, params=None, intestazioni=None):
        params = params or {}
        self.chiamate.append((percorso, dict(params)))
        return _controlla(self.risposte[(percorso, params.get("page", "1"))])


class Salvata:
    """Serve sempre la stessa pagina salvata e ricorda i parametri ricevuti."""

    def __init__(self, nome: str = "trieste-base"):
        self.testo = (SCOPERTA / f"{nome}.html").read_text(encoding="utf-8")
        self.params: dict | None = None

    def get(self, percorso, params=None, intestazioni=None):
        self.params = dict(params or {})
        return Risposta(200, self.testo, percorso)


def prove(voce: dict) -> list[dict]:
    return voce["prova"] if isinstance(voce["prova"], list) else [voce["prova"]]


def test_replay_har_pagina_1_e_2():
    t = TrasportoHar(HAR)
    c = Client(t)
    p1 = c.cerca("trieste")
    assert isinstance(p1, Pagina) and len(p1.annunci) == 10
    assert p1.totale == 314 and p1.pagine == 32, (p1.totale, p1.pagine)
    primo = p1.annunci[0]
    assert (primo.id, primo.prezzo, primo.mq, primo.locali) == ("2644414", 380000, 126, "3"), primo
    assert primo.agenzia == "Agenzia Esempio 127" and primo.zona == "Trieste (TS)"
    assert primo.foto and primo.foto.startswith("https://img.miogest.com/")
    for a in p1.annunci:
        assert a.portale == "tuttocasa" and a.url == f"https://tuttocasa.it/dettagli/{a.id}"

    p2 = c.cerca("trieste", pagina=2)
    assert len(p2.annunci) == 10 and p2.totale == 314
    assert not {a.id for a in p1.annunci} & {a.id for a in p2.annunci}, "pagine sovrapposte"
    altrove = {a.id: a.comune for a in p1.annunci + p2.annunci if a.comune != "Trieste"}
    assert altrove == {"2637892": "Duino Aurisina-devin Nabrežina", "2635371": "Muggia"}, altrove

    perc, par = t.chiamate[0]
    assert perc == "/" and par["act"] == "annunci" and par["key"] == "trieste" and "page" not in par
    assert par["contratto"] == "1" and par["tipologia"] == par["prezzoda"] == par["privati"] == "no"
    assert t.chiamate[1][1]["page"] == "2"


def test_pagina_salvata_del_16_novembre():
    p = Client(Salvata()).cerca("trieste")
    assert p.totale == 322 and len(p.annunci) == 10 and p.pagine == 33, (p.totale, p.pagine)


def test_nessun_annuncio_vale_zero():
    p = Client(Salvata("key-roiano")).cerca("roiano")
    assert (p.totale, p.pagine, p.annunci) == (0, 0, [])


def test_parametri_come_il_form():
    par = Client(Salvata()).parametri("Trieste", "affitto", pagina=3, prezzo_min=300, prezzo_max=900, mq_min=50,
                                      mq_max=120, locali_min=2, locali_max=4, tipologia="36", da_privato=True,
                                      agenzia=5366)
    assert list(par) == ["act", "key", "contratto", "tipologia", "prezzoda", "prezzoa", "mqda", "mqa", "vanida",
                         "vania", "agenzia", "privati", "page"]
    assert par == {"act": "annunci", "key": "trieste", "contratto": "2", "tipologia": "36", "prezzoda": "300",
                   "prezzoa": "900", "mqda": "50", "mqa": "120", "vanida": "2", "vania": "4", "agenzia": "5366",
                   "privati": "1", "page": "3"}


def test_mappa_e_client_dicono_gli_stessi_valori():
    voci = {v["chiave"]: v for v in MAPPA["filtri"]}
    assert set(voci) - {"comune", "contratto", "pagina"} == set(Client.FILTRI)
    assert [x["valore"] for x in voci["contratto"]["valori"]] == list(CONTRATTI)
    assert {x["valore"]: x["etichetta"] for x in voci["tipologia"]["valori"]} == TIPOLOGIE
    assert [p["valore"] for p in prove(voci["tipologia"])] == list(TIPOLOGIE)
    assert [p["valore"] for p in prove(voci["contratto"])] == ["affitto", "affitto-vacanze", "vendita"]


@pytest.mark.parametrize("voce", [v for v in MAPPA["filtri"] if v["chiave"] not in ("comune", "contratto", "pagina")],
                         ids=lambda v: v["chiave"])
def test_ogni_filtro_cambia_la_richiesta(voce):
    for pr in prove(voce):
        comune, contratto = pr.get("comune", "Trieste"), pr.get("contratto", "vendita")
        con, senza = Salvata(), Salvata()
        Client(con).cerca(comune, contratto, **{voce["chiave"]: pr["valore"]})
        Client(senza).cerca(comune, contratto)
        assert con.params != senza.params, (voce["chiave"], pr)
        assert con.params[voce["parametro"]] != "no", (voce["chiave"], con.params)


def test_posizionali_cambiano_la_richiesta():
    base = Client(Salvata()).parametri("Trieste")
    assert Client(Salvata()).parametri("Milano")["key"] != base["key"]
    for contratto in CONTRATTI:
        assert Client(Salvata()).parametri("Trieste", contratto)["contratto"] == CONTRATTI[contratto]
    assert Client(Salvata()).parametri("Trieste", pagina=2)["page"] == "2" and "page" not in base


@pytest.mark.parametrize("comune,contratto,kw", [
    ("ts", "vendita", {}),
    ("Trieste", "asta", {}),
    ("Trieste", "vendita", {"pagina": 0}),
    ("Trieste", "vendita", {"balcone": True}),
    ("Trieste", "vendita", {"zona": "Roiano"}),
    ("Trieste", "vendita", {"tipologia": "Appartamento"}),
    ("Trieste", "vendita", {"tipologia": 1}),
    ("Trieste", "vendita", {"tipologia": "57"}),
    ("Trieste", "vendita", {"prezzo_max": "300000"}),
    ("Trieste", "vendita", {"mq_min": -10}),
    ("Trieste", "vendita", {"locali_min": 2.5}),
    ("Trieste", "vendita", {"agenzia": 0}),
    ("Trieste", "vendita", {"da_privato": "si"}),
])
def test_valori_non_ammessi(comune, contratto, kw):
    with pytest.raises(ValueError):
        Client(Salvata()).parametri(comune, contratto, **kw)


def test_il_trattino_nel_nome_del_comune_diventa_spazio():
    assert Client(None).parametri("Duino-Aurisina")["key"] == "duino aurisina"
