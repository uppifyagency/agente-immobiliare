"""Replay offline dell'HAR: un trasporto finto serve le risposte per percorso, nessuna richiesta di rete."""
from __future__ import annotations

import base64
import json
import pathlib
from urllib.parse import urlencode, urlsplit

from motore.clienti.idealista import Client, Pagina, analizza_pagina
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
MAPPA = RADICE / "plugin" / "motore" / "filtri" / "idealista.json"
HAR = RADICE / "tests" / "fixtures" / "har" / "idealista.har"
# Pagina del comune ridotta ai link delle zone, nella forma vista dal vivo il 12/12/2026 (Bologna, 378 risultati).
PAGINA_COMUNE = ('<a href="/vendita-case/trieste/san-giacomo/">San Giacomo</a>'
                 '<a href="/vendita-case/trieste/roiano/">Roiano</a><a href="/vendita-case/trieste/roiano/">Roiano</a>'
                 '<a href="/vendita-case/muggia/centro/">altro comune</a><a href="/affitto-case/trieste/barcola/">affitto</a>')


class TrasportoHar:
    def __init__(self, percorso_har: pathlib.Path):
        self.risposte: dict[str, Risposta] = {}
        self.chiesti: list[str] = []
        for e in json.loads(percorso_har.read_text(encoding="utf-8"))["log"]["entries"]:
            if e["request"]["method"] != "GET":
                continue
            u = urlsplit(e["request"]["url"])
            c = e["response"]["content"]
            testo = c.get("text") or ""
            if c.get("encoding") == "base64":
                testo = base64.b64decode(testo).decode("utf-8", "replace")
            chiave = u.path + ("?" + u.query if u.query else "")
            self.risposte[chiave] = Risposta(e["response"]["status"], testo, e["request"]["url"])

    def get(self, percorso, params=None, intestazioni=None):
        chiave = percorso + ("?" + urlencode(params) if params else "")
        self.chiesti.append(chiave)
        if chiave not in self.risposte:
            raise AssertionError(f"percorso non presente nell'HAR: {chiave}")
        return _controlla(self.risposte[chiave])


def _verifica_pagina(p: Pagina, nome: str) -> None:
    assert p.totale == 358, (nome, p.totale)
    assert p.pagine == 12, (nome, p.pagine)
    assert len(p.annunci) == 30, (nome, len(p.annunci))
    n = len(p.annunci)
    for campo in ("id", "url", "prezzo"):
        pieni = sum(1 for a in p.annunci if getattr(a, campo))
        assert pieni >= 0.8 * n, f"{nome}: {campo} pieno solo in {pieni}/{n}"
    for campo in ("titolo", "mq", "locali", "zona", "foto", "agenzia"):
        pieni = sum(1 for a in p.annunci if getattr(a, campo))
        print(f"  {nome} {campo}: {pieni}/{n}")
    assert len({a.id for a in p.annunci}) == n, f"{nome}: id duplicati"
    assert all(a.portale == "idealista" and a.url.startswith("https://www.idealista.it/immobile/")
               for a in p.annunci)
    assert all(a.prezzo is None or a.prezzo <= 300000 for a in p.annunci), "prezzo oltre il filtro"


class TrasportoFinto:
    """Cattura la richiesta costruita e risponde con una lista vuota."""

    def __init__(self):
        self.chiesti: list[str] = []

    def get(self, percorso, params=None, intestazioni=None):
        self.chiesti.append(percorso + ("?" + urlencode(params) if params else ""))
        return Risposta(200, '<h1 id="h1-container"><span id="h1-container__text">0 case</span></h1>'
                        '<a href="/vendita-case/trieste/centro-san-vito/">zona</a>', percorso)


def _verifica_filtri() -> None:
    """Per ogni chiave di FILTRI, la richiesta con il valore di `prova` è diversa da quella senza filtro."""
    mappa = json.loads(MAPPA.read_text(encoding="utf-8"))
    voci = {v["chiave"]: v for v in mappa["filtri"]}
    assert Client.FILTRI == set(voci) - {"comune", "contratto", "pagina"}, "FILTRI e mappa divergono"
    for chiave in sorted(Client.FILTRI):
        p = voci[chiave]["prova"]
        for prova in p if isinstance(p, list) else [p]:
            t = TrasportoFinto()
            c = Client(t)
            comune, contratto = prova.get("comune", "Trieste"), prova.get("contratto", "vendita")
            c.cerca(comune, contratto)
            c.cerca(comune, contratto, **{chiave: prova["valore"]})
            assert t.chiesti[0] != t.chiesti[-1], (chiave, t.chiesti)
            print(f"  {chiave:22} {t.chiesti[-1]}")
    t = TrasportoFinto()
    Client(t).cerca("Trieste", prezzo_min=100000, mq_min=80, mq_max=200, tipo_casa=["appartamenti", "ville"],
                    posto_auto="posto-auto-scoperto", pubblicato_entro="mese")
    assert t.chiesti == ["/vendita-case/trieste-trieste/con-prezzo-min_100000,dimensione_80,dimensione-max_200,"
                         "appartamenti,ville,posto-auto-scoperto,pubblicato_ultimo-mese/"], t.chiesti


class TrasportoFisso:
    """Risponde sempre con la stessa Risposta; `url` None vuol dire l'URL chiesto."""

    def __init__(self, status: int, testo: str, url: str | None = None):
        self.status, self.testo, self.url = status, testo, url

    def get(self, percorso, params=None, intestazioni=None):
        return Risposta(self.status, self.testo, self.url or "https://www.idealista.it" + percorso)


SUGGERITO = '<article class="item" data-element-id="12345"><a href="/immobile/12345/" class="item-link" title="x">x</a>'
ZERO = ('<h1 id="h1-container"><span id="h1-container__text">Non ci sono annunci che corrispondano ai tuoi criteri '
        'a Trieste</span></h1>' + SUGGERITO)


def _verifica_risposte_speciali() -> None:
    # Ricerca valida senza annunci: idealista risponde 404 (prezzo_max 1000, 03/11). Totale 0, nessun suggerito.
    for status in (404, 200):
        p = Client(TrasportoFisso(status, ZERO)).cerca("Trieste", prezzo_max=1000)
        assert (p.totale, p.annunci) == (0, []), (status, p)
    # Comune non capoluogo senza provincia: /muggia-muggia/ è un 404 senza h1 (03/11).
    for t in (TrasportoFisso(404, "<html>pagina non trovata</html>"),
              TrasportoFisso(200, ZERO, "https://www.idealista.it/vendita-case/trieste-trieste/")):
        try:
            Client(t).cerca("Muggia")
        except ValueError as e:
            assert "muggia-muggia" in str(e), e
        else:
            raise AssertionError(f"ValueError atteso: 404 o reindirizzamento ({t.status}, {t.url})")


def _verifica_combinazioni() -> None:
    t = TrasportoFinto()
    for kw in ({"nuda_proprieta": True, "a_reddito": True}, {"libero": True, "a_reddito": True},
               {"box_auto": "garage", "posto_auto": "posto-auto-coperto"},
               {"nuova_costruzione": True, "stato_immobile": "ristrutturare"}):
        try:
            Client(t).cerca("Trieste", **kw)
        except ValueError as e:
            assert " O " in str(e) and all(k in str(e) for k in kw), e
        else:
            raise AssertionError(f"ValueError atteso per {kw}: idealista li unisce in O")
    Client(t).cerca("Trieste", balcone=True, terrazzo=True, ascensore=True, con_planimetria=True)
    assert t.chiesti[-1] == "/vendita-case/trieste-trieste/con-balcone,terrazza,planimetria,ascensori/", t.chiesti


def main() -> None:
    t = TrasportoHar(HAR)
    t.risposte["/vendita-case/trieste-trieste/"] = Risposta(200, PAGINA_COMUNE, "x")
    c = Client(t)
    assert c.zone("Trieste") == ("san-giacomo", "roiano") and c.zone("trieste") == ("san-giacomo", "roiano")
    assert t.chiesti.count("/vendita-case/trieste-trieste/") == 1, t.chiesti
    assert c.richiesta("Trieste", zona="roiano")[0] == "/vendita-case/trieste/roiano/"

    p1 = c.cerca("Trieste", prezzo_max=300000)
    assert t.chiesti[-1] == "/vendita-case/trieste-trieste/con-prezzo_300000/", t.chiesti
    _verifica_pagina(p1, "pagina 1")
    a = p1.annunci[0]
    assert (a.id, a.prezzo, a.mq, a.locali, a.ascensore) == ("30496037", 250000, 60, "2", False), a
    assert a.zona == "Cologna - Università" and a.indirizzo == "Strada del Pilone, 2", a
    assert a.agenzia == "Agenzia Esempio 54", a.agenzia

    # Gli id della pagina 1 coincidono con quelli del datalayer JSON catturato nello stesso HAR.
    datalayer = t.risposte["//listing/datalayer"].json()["resultsAdId"]
    assert [x.id for x in p1.annunci] == datalayer, "ordine/id diversi dal datalayer"

    p2 = c.cerca("trieste", prezzo_max=300000, pagina=2)
    assert t.chiesti[-1] == "/vendita-case/trieste-trieste/con-prezzo_300000/lista-2.htm", t.chiesti
    _verifica_pagina(p2, "pagina 2")
    assert not {x.id for x in p1.annunci} & {x.id for x in p2.annunci}, "pagine sovrapposte"

    assert any(x.ribasso_pct for x in p1.annunci), "nessun ribasso letto"

    for kw, nome in (({"parola_chiave": "mare"}, "parola_chiave"), ({"ascensore": 1}, "ascensore"),
                     ({"tipo_casa": "castello"}, "tipo_casa"), ({"locali_min": 6}, "locali_min"),
                     ({"locali_min": 4, "locali_max": 2}, "locali_min"), ({"arredato": "ammobiliato"}, "arredato"),
                     ({"ordinamento": "a-caso"}, "ordinamento"), ({"zona": "centro"}, "zona"),
                     ({"tipologia": "case"}, "tipologia"), ({"prezzo_min": "100k"}, "prezzo_min"),
                     ({"mappa_area": "45,13;46,14"}, "mappa_area"), ({"contratto": "asta"}, "contratto")):
        try:
            c.cerca("trieste", **kw)
        except ValueError as e:
            assert nome in str(e), (kw, e)
        else:
            raise AssertionError(f"filtro non ammesso accettato: {kw}")

    _verifica_filtri()

    # Una pagina DataDome deve fermare tutto con Bloccato.
    finto = Risposta(403, '<html><script src="https://ct.captcha-delivery.com/c.js"></script>', "x")
    t.risposte["/vendita-case/trieste-trieste/"] = finto
    try:
        c.cerca("trieste")
    except Bloccato:
        pass
    else:
        raise AssertionError("blocco DataDome non riconosciuto")

    assert analizza_pagina('<h1 id="h1-container"><span id="h1-container__text">0 case</span></h1>').annunci == []

    _verifica_risposte_speciali()
    _verifica_combinazioni()

    print(f"OK: pagina1={len(p1.annunci)} pagina2={len(p2.annunci)} totale={p1.totale} pagine={p1.pagine}")
    for x in p1.annunci[:3]:
        print("  ", x.id, x.prezzo, x.mq, x.locali, x.piano, x.ascensore, x.zona, x.caratteristiche, x.ribasso_pct)


def test_idealista() -> None:
    main()


def test_prezzo_con_data_price() -> None:
    # Dal 20/11 lo span del prezzo porta data-price="...": il prezzo e' quello, non il prezzo al m² che lo segue.
    # Pagina letta dal PC dell'agenzia: trilocali a Trieste fino a 260.000 euro con ascensore, aste escluse.
    pagina = (RADICE / "tests" / "fixtures" / "idealista-filtri.html").read_text(encoding="utf-8")
    p = analizza_pagina(pagina, Client.ORIGINE)
    prezzi = {a.id: a.prezzo for a in p.annunci}
    assert prezzi["36116100"] == 169000, prezzi["36116100"]  # seguito da 1.536 €/m²
    assert prezzi["36118164"] == 189000, prezzi["36118164"]  # con ribasso, senza prezzo al m²
    assert all(x is not None and 20000 < x <= 260000 for x in prezzi.values()), prezzi
