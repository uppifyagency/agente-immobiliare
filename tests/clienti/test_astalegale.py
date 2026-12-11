"""Client astalegale offline: pagine salvate il 16/11/2026, nessuna richiesta di rete."""
from __future__ import annotations

import json
import pathlib

import pytest

from motore.clienti.astalegale import Client, ErroreStruttura, leggi_pagina
from motore.trasporto import Bloccato, Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
SALVATE = RADICE / "tests" / "fixtures" / "scoperta" / "astalegale"
MAPPA = json.loads((RADICE / "plugin" / "motore" / "filtri" / "astalegale.json").read_text(encoding="utf-8"))


class Salvata:
    """Serve sempre la stessa pagina e ricorda i percorsi chiesti."""

    def __init__(self, nome: str = "comune-trieste.html", testo: str | None = None):
        self.testo = testo if testo is not None else (SALVATE / nome).read_text(encoding="utf-8")
        self.richieste: list[str] = []

    def get(self, percorso, params=None, intestazioni=None):
        self.richieste.append(percorso)
        return Risposta(200, self.testo, "https://www.astalegale.net" + percorso)


def test_trieste_tutte_le_aste_del_comune():
    t = Salvata()
    p = Client(t).cerca("Trieste")
    assert t.richieste == ["/Immobili?comuni=trieste"]
    assert (p.totale, p.pagine, len(p.annunci)) == (5, 1, 5)
    assert len({a.id for a in p.annunci}) == 5
    for a in p.annunci:
        assert a.portale == "astalegale" and a.letto_il.endswith("Z")
        assert a.url.startswith("https://www.astalegale.net/Aste/Detail/" + a.id)
        assert a.prezzo and a.asta and a.asta.data and a.asta.offerta_minima and a.asta.tribunale == "Trieste"

    vergerio = next(a for a in p.annunci if a.id == "P4660626")
    assert vergerio.url == "https://www.astalegale.net/Aste/Detail/P4660626-Abitazione-di-tipo-civile-Via-Pier-Paolo-Vergerio-3-Trieste"
    assert (vergerio.prezzo, vergerio.indirizzo, vergerio.lat, vergerio.lon) == (
        186000, "Via Pier Paolo Vergerio, 3, Trieste", 45.6419982, 13.7906471)
    assert vergerio.asta.data == "2027-01-14T15:00"
    assert (vergerio.asta.offerta_minima, vergerio.asta.procedura, vergerio.asta.lotto, vergerio.asta.modalita) == (
        139500, "35/2026", "LOTTO UNICO", "SincronaMista")
    assert "Fonte: Portale Vendite Pubbliche" in vergerio.caratteristiche

    giulia = next(a for a in p.annunci if a.id == "B2434738")
    assert (giulia.prezzo, giulia.asta.offerta_minima, giulia.asta.data) == (83200, 62400, "2026-11-20T12:00")
    assert giulia.descrizione.startswith("Alloggio al secondo piano in Trieste, via Giulia n.48")

    posto = next(a for a in p.annunci if a.id == "P4656816")
    assert posto.indirizzo == "Trieste" and posto.titolo == "Posto auto, Trieste"


def test_pagina_piena_e_conteggio_pagine():
    p = Client(Salvata("fvg-residenziali.html")).cerca("Regione Friuli Venezia Giulia")
    assert (p.totale, p.pagine, len(p.annunci)) == (54, 5, 12)


def test_zero_risultati():
    ricerca = json.loads((SALVATE / "zero-risultati.json").read_text(encoding="utf-8"))
    p = leggi_pagina(ricerca, Client.ORIGINE)
    assert (p.totale, p.pagine, p.annunci) == (0, 0, [])


def test_percorsi_come_li_costruisce_la_pagina():
    c = Client(None)
    assert c.percorso("Trieste") == "/Immobili?comuni=trieste"
    assert c.percorso("San Dorligo della Valle") == "/Immobili?comuni=san-dorligo-della-valle"
    assert c.percorso("Provincia di Trieste") == "/Immobili?province=ts"
    assert c.percorso("provincia di MI") == "/Immobili?province=mi"
    assert c.percorso("Regione Valle d'Aosta") == "/Immobili?regioni=valle-daosta"
    assert c.percorso("Trieste", pagina=2) == "/Immobili?comuni=trieste&page=2"
    assert c.percorso("Trieste", tipologia="residenziali", sottocategoria=["villa", "appartamento"]) == (
        "/Immobili?categories=residenziali,villa,appartamento&comuni=trieste")
    assert c.percorso("Trieste", prezzo_min=50000, prezzo_max=150000) == (
        "/Immobili?comuni=trieste&prezzo_a=150000&prezzo_da=50000")
    assert c.percorso("Trieste", procedura="35/2026") == "/Immobili?comuni=trieste&proc_anno=2026&proc_numero=35"
    assert c.percorso("Trieste", con_foto=True, con_perizia=True) == "/Immobili?comuni=trieste&tipo_allegati=foto,perizia"
    assert c.percorso("Trieste", includi_aste_passate=True, esito="Aggiudicata") == (
        "/Immobili?aste_passate=true&comuni=trieste&esito=Aggiudicata")
    assert c.percorso("Trieste", sito_provenienza="altri_siti") == "/Immobili?comuni=trieste&sitoEsterno=true"
    assert c.percorso("Trieste", parola_chiave="box auto") == "/Immobili?comuni=trieste&q=box+auto"
    assert c.percorso("Trieste", raggio="45.65,13.77,2000") == "/Immobili?radius=2000&wkt=45.65,13.77"
    assert c.percorso("Trieste", mappa_area="45.6,13.7;45.6,13.8;45.7,13.8") == (
        "/Immobili?wkt=45.6,13.7;45.6,13.8;45.7,13.8")


def _prove(voce):
    return voce["prova"] if isinstance(voce["prova"], list) else [voce["prova"]]


def test_ogni_filtro_della_mappa_cambia_la_richiesta():
    chiavi = set()
    for voce in MAPPA["filtri"]:
        if voce["chiave"] in ("comune", "contratto", "pagina"):
            continue
        chiavi.add(voce["chiave"])
        for pr in _prove(voce):
            comune = pr.get("comune", "Trieste")
            base = {**pr.get("base_filtri", {})}
            con, senza = Salvata(), Salvata()
            for t, filtri in ((con, {**base, voce["chiave"]: pr["valore"]}), (senza, base)):
                try:
                    Client(t).cerca(comune, **filtri)
                except ValueError:
                    pass  # la pagina salvata è di Trieste: il controllo del luogo scatta dopo la richiesta
            assert con.richieste != senza.richieste, (voce["chiave"], con.richieste)
    assert chiavi == set(Client.FILTRI), chiavi ^ set(Client.FILTRI)


@pytest.mark.parametrize("comune, kw", [
    ("Trieste", {"balcone": True}),
    ("Trieste", {"tipologia": "case"}),
    ("Trieste", {"sottocategoria": ["villa", "castello"]}),
    ("Trieste", {"tribunale": "atlantide"}),
    ("Trieste", {"prezzo_min": "100000"}),
    ("Trieste", {"risultati_per_pagina": 50}),
    ("Trieste", {"procedura": "35-2026"}),
    ("Trieste", {"data_asta_da": "01/01/2027"}),
    ("Trieste", {"con_foto": False}),
    ("Trieste", {"includi_aste_passate": "si"}),
    ("Trieste", {"sito_provenienza": "pvp"}),
    ("Trieste", {"ordinamento": "prezzo"}),
    ("Trieste", {"raggio": "45.65,13.77"}),
    ("Trieste", {"mappa_area": "45.6,13.7;45.6,13.8"}),
    ("Trieste", {"raggio": "45.65,13.77,1000", "mappa_area": "45.6,13.7;45.6,13.8;45.7,13.8"}),
    ("Trieste", {"pagina": 0}),
    ("Trieste", {"contratto": "affitto"}),
    ("Provincia di Atlantide", {}),
    ("Regione Padania", {}),
])
def test_valori_non_ammessi(comune, kw):
    with pytest.raises(ValueError):
        Client(None).percorso(comune, **kw)


def test_luogo_non_riconosciuto_dal_sito():
    with pytest.raises(ValueError, match="non riconosciuto"):
        Client(Salvata()).cerca("Muggia")


def test_pagina_senza_ricerca():
    with pytest.raises(ErroreStruttura):
        Client(Salvata(testo="<html><body>scheda</body></html>")).cerca("Trieste")


def test_blocco():
    with pytest.raises(Bloccato):
        _controlla(Risposta(429, "Too Many Requests", "x"))
