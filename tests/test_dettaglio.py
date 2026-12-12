"""La pagina dell'annuncio letta dalle pagine catturate dal vivo il 17/11/2026, e dettagli() con un trasporto finto."""
import importlib.util
import json
import pathlib

import pytest

from motore import dettagli as modulo
from motore import trasporto, trova
from motore.clienti import PORTALI
from motore.dettaglio import SENZA_LETTORE, LETTORI, lettore_di
from motore.portali.modello import Annuncio, ErrorePortale, ErroreRichiesta, Esito, Richiesta, Risultato
from motore.trasporto import Bloccato, Risposta
from tests.conftest import usa_agenzia

spec = importlib.util.spec_from_file_location(
    "server", pathlib.Path(__file__).resolve().parents[1] / "plugin" / "server" / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)
PAGINE = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "dettaglio"


def leggi(portale: str, id_: str, pagina: str | None = None):
    lettore = lettore_di(portale)
    dati = lettore.dati_da_html((PAGINE / (pagina or f"{portale}-{id_}.html")).read_text(encoding="utf-8"))
    return lettore.estrai_dettaglio(dati, id_, letto_il="2026-11-17T14:00:00Z")


def test_ogni_portale_ha_un_lettore_o_il_motivo_per_cui_non_lo_ha():
    assert LETTORI <= set(PORTALI)
    assert LETTORI.isdisjoint(SENZA_LETTORE)
    assert set(PORTALI) == LETTORI | set(SENZA_LETTORE)


def test_tuttocasa_descrizione_intera_e_inserzionista():
    d = leggi("tuttocasa", "2635371")
    assert d.descrizione.startswith("In trattativa assolutamente riservata")
    assert d.descrizione.endswith("calibrato sull'esclusività del terreno e della posizione.")
    assert d.classe_energetica == "Esente"
    assert "Superficie: 27500 M²" in d.caratteristiche
    assert "Inserzionista: Agenzia Esempio 40" in d.caratteristiche


def test_casadaprivato_sottotitolo_descrizione_e_dati_principali():
    d = leggi("casadaprivato", "352568")
    assert d.descrizione == "Villa parzialmente da ristrutturare\n\nVendo grande villa con grande giardino più bosco."
    assert d.caratteristiche == ["Contratto: Vendita", "Tipologia: Villa", "Superficie: 260 mq", "Locali: Più di 5",
                                 "Prezzo: € 450.000,00"]


def test_casait_descrizione_intera_stato_e_caratteristiche():
    d = leggi("casait", "53986377")
    assert len(d.descrizione) == 846 and d.descrizione.startswith("TRIESTE - MUGGIA in Località Fontanella")
    assert (d.piano, d.classe_energetica, d.stato) == (None, None, "abitabile")
    for voce in ("Box: doppio 35 m²", "Riscaldamento: autonomo", "Prezzo: € 650.000 (box incluso)",
                 "Altre caratteristiche: terrazzo, giardino privato"):
        assert voce in d.caratteristiche


def test_wikicasa_piano_anno_e_dotazioni():
    d = leggi("wikicasa", "30799833")
    assert (d.piano, d.anno_costruzione, d.classe_energetica) == ("3", "2003", "B")
    assert d.caratteristiche == ["terrazzo", "cantina", "parcheggio"]
    assert d.descrizione.startswith("MUGGIA - PORTO SAN ROCCO Esclusivo attico")


def test_bakeca_descrizione_intera_e_indirizzo():
    d = leggi("bakeca", "p3vk299889548")
    assert d.descrizione.endswith("APE E Prezzo: € 1.100.000")
    assert "tranquillità" in d.descrizione
    assert (d.classe_energetica, d.indirizzo) == ("E", "Località Lazzaretto, Muggia")


def test_cercacasa_piano_ascensore_spese_anno():
    d = leggi("cercacasa", "684aa506d6baee8ab3b391b6")
    assert (d.piano, d.spese_condominio, d.classe_energetica, d.anno_costruzione, d.stato) == (
        "5°", "120 € mensili", "E", "1910", "buone condizioni")
    assert d.indirizzo == "Viale Miramare, 29, Trieste"
    assert d.caratteristiche == ["6 locali", "cucina semi-abitabile", "ascensore"]


def test_astegiudiziarie_offerta_minima_disponibilita_e_metri():
    d = leggi("astegiudiziarie", "2347702")
    assert d.piano == "5"
    for voce in ("Offerta minima: € 139.500,00", "Disponibilità: OCCUPATO", "Metri quadri: 112,00",
                 "Termine presentazione offerte: 11/01/2027 ore 12:00"):
        assert voce in d.caratteristiche
    assert sum(v.startswith("Indirizzo:") for v in d.caratteristiche) == 1


@pytest.mark.parametrize("portale, id_", [("tuttocasa", "2635371"), ("casadaprivato", "352568"),
                                          ("casait", "53986377"), ("wikicasa", "30799833"),
                                          ("bakeca", "p3vk299889548"), ("cercacasa", "684aa506d6baee8ab3b391b6"),
                                          ("astegiudiziarie", "2347702")])
def test_la_pagina_di_un_altro_annuncio_e_un_errore(portale, id_):
    with pytest.raises(ErrorePortale, match=id_):
        leggi(portale, "999", pagina=f"{portale}-{id_}.html")


def test_una_pagina_che_non_e_un_annuncio_e_un_errore():
    for portale in LETTORI:
        with pytest.raises(ErrorePortale):
            lettore_di(portale).dati_da_html("<html><body><p>Accesso negato</p></body></html>")


def chiama_server(nome: str, argomenti: dict) -> tuple[bool, object]:
    esito = server.rispondi({"method": "tools/call", "params": {"name": nome, "arguments": argomenti}})
    testo = esito["content"][0]["text"]
    return esito.get("isError", False), (testo if esito.get("isError") else json.loads(testo))


def annuncio(portale: str, id_: str, url: str) -> Annuncio:
    return Annuncio(portale=portale, id=id_, url=url, titolo=None, prezzo=None, mq=None, locali=None, bagni=None,
                    piano=None, ascensore=None, indirizzo=None, zona=None, lat=None, lon=None, descrizione=None,
                    foto=None, agenzia=None, condizione=None, caratteristiche=[], ribasso_pct=None,
                    letto_il="2026-11-17T10:00:00Z")


class Trasporto:
    """Risponde con le pagine catturate o con un codice HTTP senza corpo; un url assente è un blocco del portale."""
    aperti: list = []
    pagine: dict = {}

    def __init__(self, origine, altre_origini=()):
        self.origine, self.chieste = origine, []

    def __enter__(self):
        Trasporto.aperti.append(self)
        return self

    def __exit__(self, *exc):
        pass

    def get(self, url, params=None, intestazioni=None):
        self.chieste.append(url)
        if url not in Trasporto.pagine:
            raise Bloccato(f"403 su {url}")
        pagina = Trasporto.pagine[url]
        return Risposta(pagina, "", url) if isinstance(pagina, int) else Risposta(200, pagina, url)


@pytest.fixture
def ambiente(monkeypatch, tmp_path):
    pause = []
    Trasporto.aperti = []
    monkeypatch.setattr(trasporto, "dormi", pause.append)
    monkeypatch.setitem(trasporto.TRASPORTI, "chrome", Trasporto)
    monkeypatch.setitem(trasporto.TRASPORTI, "http", Trasporto)

    def scrivi(portale: str, annunci: list[Annuncio]) -> pathlib.Path:
        (tmp_path / "ricerche").mkdir(exist_ok=True)
        percorso = tmp_path / "ricerche" / f"{portale}.json"
        richiesta = Richiesta.da_json({"id": portale, "portale": portale, "contratto": "vendita", "comune": "Muggia"})
        trova.salva(percorso, richiesta, Risultato(stato=Esito.FATTO, annunci=annunci, pagine_lette=1))
        return percorso
    return scrivi, pause


def test_chrome_legge_dall_url_dell_annuncio_e_al_blocco_tiene_quello_letto(ambiente):
    scrivi, pause = ambiente
    url = "https://trieste.bakeca.it/dettaglio/vendita-case/villa-p3vk299889548"
    Trasporto.pagine = {url: (PAGINE / "bakeca-p3vk299889548.html").read_text(encoding="utf-8")}
    bloccato = "https://trieste.bakeca.it/dettaglio/vendita-case/altra-p1"
    percorso = scrivi("bakeca", [annuncio("bakeca", "p3vk299889548", url), annuncio("bakeca", "p1", bloccato)])

    risultato, gia_letti = modulo.dettagli(percorso, ["p3vk299889548", "p1"])

    assert [t.origine for t in Trasporto.aperti] == [PORTALI["bakeca"].ORIGINE]
    assert Trasporto.aperti[0].chieste == [url, bloccato]
    assert len(pause) == 1 and 8 <= pause[0] <= 20
    assert risultato.stato is Esito.CAPTCHA and "p1" in risultato.messaggio
    salvati = {a["id"]: a for a in json.loads(percorso.read_text(encoding="utf-8"))["annunci"]}
    assert salvati["p3vk299889548"]["dettaglio"]["indirizzo"] == "Località Lazzaretto, Muggia"
    assert salvati["p1"]["dettaglio"] is None
    assert gia_letti == []


def test_astegiudiziarie_apre_la_scheda_sul_sito_e_un_rifiuto_http_non_e_un_captcha(ambiente):
    scrivi, _ = ambiente
    url = "https://www.astegiudiziarie.it/vendita-asta-appartamento-trieste-l2347702-p1323290"
    Trasporto.pagine = {}
    percorso = scrivi("astegiudiziarie", [annuncio("astegiudiziarie", "2347702", url)])

    risultato, _ = modulo.dettagli(percorso, ["2347702"])

    assert Trasporto.aperti[0].origine == "https://www.astegiudiziarie.it"
    assert risultato.stato is Esito.ERRORE and "Non riprovare subito" in risultato.messaggio


BAKECA = "https://trieste.bakeca.it/dettaglio/vendita-case/"


def test_un_annuncio_rimosso_si_salta_e_gli_altri_si_leggono(ambiente, monkeypatch):
    scrivi, pause = ambiente
    rimosso, cambiato, vivo = BAKECA + "rimosso-p1", BAKECA + "cambiato-p2", BAKECA + "villa-p3vk299889548"
    Trasporto.pagine = {rimosso: 404, cambiato: "<html><body>Annuncio non più disponibile</body></html>",
                        vivo: (PAGINE / "bakeca-p3vk299889548.html").read_text(encoding="utf-8")}
    percorso = scrivi("bakeca", [annuncio("bakeca", "p1", rimosso), annuncio("bakeca", "p2", cambiato),
                                 annuncio("bakeca", "p3vk299889548", vivo)])
    usa_agenzia(monkeypatch, percorso.parent.parent)

    errore, esito = chiama_server("dettagli", {"file": percorso.name, "id": ["p1", "p2", "p3vk299889548"]})

    assert not errore, esito
    assert Trasporto.aperti[0].chieste == [rimosso, cambiato, vivo] and len(pause) == 2
    assert esito["dettagli_letti_ora"] == 1
    assert [a["id"] for a in esito["annunci"]] == ["p3vk299889548"]
    assert set(esito["non_letti"]) == {"p1", "p2"} and "HTTP 404" in esito["non_letti"]["p1"]
    assert "JSON-LD" in esito["non_letti"]["p2"]
    salvati = {a["id"]: a["dettaglio"] for a in json.loads(percorso.read_text(encoding="utf-8"))["annunci"]}
    assert salvati["p1"] is None and salvati["p2"] is None and salvati["p3vk299889548"]["descrizione"]


def test_dopo_un_annuncio_rimosso_un_blocco_ferma_subito_e_tiene_quello_letto(ambiente, monkeypatch):
    scrivi, _ = ambiente
    rimosso, vivo, bloccato, dopo = BAKECA + "rimosso-p1", BAKECA + "villa-p3vk299889548", BAKECA + "b-p4", BAKECA + "d-p5"
    Trasporto.pagine = {rimosso: 404, vivo: (PAGINE / "bakeca-p3vk299889548.html").read_text(encoding="utf-8")}
    percorso = scrivi("bakeca", [annuncio("bakeca", i, u) for i, u in
                                 (("p1", rimosso), ("p3vk299889548", vivo), ("p4", bloccato), ("p5", dopo))])
    usa_agenzia(monkeypatch, percorso.parent.parent)

    errore, testo = chiama_server("dettagli", {"file": percorso.name, "id": ["p1", "p3vk299889548", "p4", "p5"]})

    assert errore and "CAPTCHA" in testo and "p4" in testo
    assert Trasporto.aperti[0].chieste == [rimosso, vivo, bloccato]
    salvati = {a["id"]: a["dettaglio"] for a in json.loads(percorso.read_text(encoding="utf-8"))["annunci"]}
    assert salvati["p3vk299889548"]["indirizzo"] == "Località Lazzaretto, Muggia"
    assert salvati["p1"] is None and salvati["p5"] is None


def test_portale_senza_lettore_lo_dice_prima_di_aprire_il_portale(ambiente):
    scrivi, _ = ambiente
    percorso = scrivi("subito", [annuncio("subito", "1", "https://www.subito.it/1.htm")])
    with pytest.raises(ErroreRichiesta, match="la lista di subito porta già"):
        modulo.dettagli(percorso, ["1"])
    assert Trasporto.aperti == []
