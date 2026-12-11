"""trova() con un Client finto: nessuna richiesta verso i portali."""
import json
import pathlib
from dataclasses import replace

import pytest

from motore import trova as modulo
from motore import trasporto
from motore.portali.modello import Annuncio, ErroreRichiesta, Esito, Pagina, Richiesta
from motore.trasporto import Bloccato, ChromeTrasporto, Risposta
from tests.estensione_finta import chrome  # noqa: F401


def annuncio(id_: str, prezzo: int = 100000) -> Annuncio:
    return Annuncio(portale="finto", id=id_, url=f"https://finto.example/{id_}", titolo=None, prezzo=prezzo, mq=None,
                    locali=None, bagni=None, piano=None, ascensore=None, indirizzo=None, zona=None, lat=None, lon=None,
                    descrizione=None, foto=None, agenzia=None, condizione=None, caratteristiche=[], ribasso_pct=None,
                    letto_il="2026-11-16T10:00:00Z")


class TrasportoFinto:
    aperti: list = []

    def __init__(self, origine, altre_origini=()):
        self.origine = origine
        self.chiuso = False

    def __enter__(self):
        TrasportoFinto.aperti.append(self)
        return self

    def __exit__(self, *exc):
        self.chiuso = True


def client_finto(tipo: str, pagine: list, pagine_portale: int | None | str = "tutte"):
    """Un Client che restituisce `pagine` in ordine; un'eccezione nella lista viene sollevata a quella pagina."""
    class Client:
        TRASPORTO = tipo
        ORIGINE = "https://finto.example"
        FILTRI = frozenset({"prezzo_max", "tipologia"})
        chieste: list = []

        def __init__(self, trasporto):
            self.trasporto = trasporto

        def cerca(self, comune, contratto="vendita", pagina=1, **filtri):
            Client.chieste.append((comune, contratto, pagina, filtri))
            voce = pagine[pagina - 1]
            if isinstance(voce, Exception):
                raise voce
            return Pagina(totale=sum(len(p) for p in pagine if isinstance(p, list)),
                          pagine=len(pagine) if pagine_portale == "tutte" else pagine_portale, annunci=voce)
    return Client


@pytest.fixture
def ambiente(monkeypatch, tmp_path):
    pause: list[float] = []
    TrasportoFinto.aperti = []
    monkeypatch.setattr(trasporto, "TRASPORTI", {"chrome": TrasportoFinto, "http": TrasportoFinto})
    monkeypatch.setattr(trasporto, "dormi", pause.append)

    def lancia(client, max_pagine=5, **filtri):
        monkeypatch.setattr(modulo, "PORTALI", {"finto": client})
        richiesta = Richiesta.da_json({"id": "ricerca", "portale": "finto", "contratto": "vendita",
                                       "comune": "Trieste", "filtri": filtri, "max_pagine": max_pagine})
        return modulo.trova(richiesta, tmp_path)
    lancia.pause = pause
    lancia.cartella = tmp_path
    return lancia


def leggi(percorso):
    return json.loads(percorso.read_text(encoding="utf-8"))


def test_legge_fino_all_ultima_pagina_del_portale_e_salva(ambiente):
    client = client_finto("http", [[annuncio("1"), annuncio("2")], [annuncio("3")], [annuncio("4")]])
    risultato, percorso, nel_file = ambiente(client, max_pagine=5, prezzo_max=200000)
    assert (risultato.stato, risultato.pagine_lette, risultato.totale, nel_file) == (Esito.FATTO, 3, 4, 4)
    assert [c[2] for c in client.chieste] == [1, 2, 3]
    assert client.chieste[0] == ("Trieste", "vendita", 1, {"prezzo_max": 200000})
    contenuto = leggi(percorso)
    assert contenuto["esito"] == "fatto"
    assert [a["id"] for a in contenuto["annunci"]] == ["1", "2", "3", "4"]
    assert contenuto["richiesta"]["filtri"] == {"prezzo_max": 200000}
    assert len(ambiente.pause) == 2 and all(3 <= s <= 6 for s in ambiente.pause)
    assert TrasportoFinto.aperti[0].chiuso


def test_si_ferma_a_max_pagine_con_il_passo_di_una_persona_su_chrome(ambiente):
    client = client_finto("chrome", [[annuncio(str(i))] for i in range(10)])
    risultato, _percorso, _ = ambiente(client, max_pagine=2)
    assert (risultato.stato, risultato.pagine_lette, len(risultato.annunci)) == (Esito.FATTO, 2, 2)
    assert len(ambiente.pause) == 1 and 8 <= ambiente.pause[0] <= 20


def test_pagina_vuota_ferma_la_lettura_se_il_portale_non_dice_le_pagine(ambiente):
    client = client_finto("http", [[annuncio("1")], [], [annuncio("3")]], pagine_portale=None)
    risultato, _, _ = ambiente(client, max_pagine=5)
    assert (risultato.stato, risultato.pagine_lette, len(risultato.annunci)) == (Esito.FATTO, 2, 1)
    assert [c[2] for c in client.chieste] == [1, 2]


def test_rilanciare_non_duplica_e_tiene_il_dettaglio_gia_letto(ambiente):
    client = client_finto("http", [[annuncio("1"), annuncio("2")]])
    _, percorso, _ = ambiente(client)
    contenuto = leggi(percorso)
    contenuto["annunci"][0]["dettaglio"] = {"descrizione": "letta prima"}
    percorso.write_text(json.dumps(contenuto), encoding="utf-8")

    client = client_finto("http", [[annuncio("1", prezzo=90000), annuncio("2")]])
    _, percorso, nel_file = ambiente(client)
    annunci = {a["id"]: a for a in leggi(percorso)["annunci"]}
    assert nel_file == 2
    assert annunci["1"]["prezzo"] == 90000
    assert annunci["1"]["dettaglio"] == {"descrizione": "letta prima"}


def test_il_file_salvato_porta_i_campi_normalizzati(ambiente):
    grezzo = replace(annuncio("1"), piano="3°, con ascensore", caratteristiche=["Vista mare"])
    _, percorso, _ = ambiente(client_finto("http", [[grezzo]]))
    salvato = leggi(percorso)["annunci"][0]
    assert (salvato["piano"], salvato["ascensore"], salvato["vista"]) == ("3", True, ["mare"])


def test_blocco_su_chrome_e_captcha_e_tiene_le_pagine_lette(ambiente):
    client = client_finto("chrome", [[annuncio("1")], Bloccato("403 su https://finto.example/p2"), [annuncio("3")]])
    risultato, percorso, nel_file = ambiente(client)
    assert (risultato.stato, risultato.pagine_lette, nel_file) == (Esito.CAPTCHA, 1, 1)
    assert "pagina 2" in risultato.messaggio
    assert leggi(percorso)["esito"] == "captcha"


def test_blocco_su_http_e_errore_che_dice_di_non_riprovare_subito(ambiente):
    client = client_finto("http", [Bloccato("429 su https://finto.example/")])
    risultato, percorso, nel_file = ambiente(client)
    assert (risultato.stato, nel_file) == (Esito.ERRORE, 0)
    assert "Non riprovare subito" in risultato.messaggio
    assert leggi(percorso)["esito"] == "errore"


def test_guasto_a_meta_e_errore_con_le_pagine_gia_lette(ambiente):
    client = client_finto("http", [[annuncio("1")], RuntimeError("HTTP 500 su /p2")])
    risultato, _, nel_file = ambiente(client)
    assert (risultato.stato, nel_file) == (Esito.ERRORE, 1)
    assert "HTTP 500" in risultato.messaggio


def test_filtro_sconosciuto_rifiutato_prima_di_aprire_il_trasporto(ambiente):
    client = client_finto("chrome", [[annuncio("1")]])
    with pytest.raises(ErroreRichiesta, match="vistaMare") as errore:
        ambiente(client, vistaMare=True)
    assert "prezzo_max" in str(errore.value)
    assert TrasportoFinto.aperti == [] and client.chieste == []
    assert list(ambiente.cartella.iterdir()) == []


def test_valore_rifiutato_dal_client_diventa_errore_di_richiesta(ambiente):
    client = client_finto("http", [ValueError("filtro tipologia: valore 'castello' non ammesso")])
    with pytest.raises(ErroreRichiesta, match="castello"):
        ambiente(client, tipologia="castello")


def test_portale_sconosciuto(ambiente, monkeypatch):
    monkeypatch.setattr(modulo, "PORTALI", {"finto": client_finto("http", [])})
    richiesta = Richiesta.da_json({"id": "x", "portale": "nessuno", "contratto": "vendita", "comune": "Trieste"})
    with pytest.raises(ErroreRichiesta, match="nessuno"):
        modulo.trova(richiesta, ambiente.cartella)


@pytest.mark.parametrize("status, stato, chiusa", [(403, Esito.CAPTCHA, False), (200, Esito.FATTO, True)])
def test_dopo_un_captcha_la_tab_di_chrome_resta_aperta(chrome, monkeypatch, tmp_path, status, stato, chiusa):
    """La fetch nella tab restituisce `status`, come la leggerebbe ChromeTrasporto."""
    risposta = json.dumps({"s": status, "t": "<html></html>", "u": "https://www.finto.example/p"})
    chrome.pagina = lambda js: risposta if js.endswith("|| ''") else ""
    monkeypatch.setattr("time.sleep", lambda _s: None)

    class Client:
        TRASPORTO = "chrome"
        ORIGINE = "https://www.finto.example"
        FILTRI = frozenset()

        def __init__(self, trasporto):
            self.t = trasporto

        def cerca(self, comune, contratto="vendita", pagina=1, **filtri):
            self.t.get("/p")
            return Pagina(totale=0, pagine=1, annunci=[])

    monkeypatch.setattr(modulo, "PORTALI", {"finto": Client})
    monkeypatch.setattr(trasporto, "TRASPORTI", {"chrome": ChromeTrasporto})
    richiesta = Richiesta.da_json({"id": "x", "portale": "finto", "contratto": "vendita", "comune": "Trieste"})
    risultato, _, _ = modulo.trova(richiesta, tmp_path)
    assert risultato.stato is stato
    assert (not chrome.tab_aperte) is chiusa


def test_il_file_porta_il_nome_del_portale_del_registro(ambiente):
    con_altro_nome = [replace(annuncio("a1"), portale="altro-nome")]
    _risultato, percorso, _ = ambiente(client_finto("http", [con_altro_nome]))
    assert {a["portale"] for a in leggi(percorso)["annunci"]} == {"finto"}


def test_guasto_alla_seconda_pagina_tiene_la_prima(ambiente):
    risultato, percorso, _ = ambiente(client_finto("http", [[annuncio("a1")], ValueError("pagina illeggibile")]))
    assert risultato.stato is Esito.ERRORE
    assert [a["id"] for a in leggi(percorso)["annunci"]] == ["a1"]


def test_il_risultato_porta_gli_stessi_annunci_del_file(ambiente):
    grezzo = replace(annuncio("a1"), portale="altro-nome", piano="3°, con ascensore")
    risultato, percorso, _ = ambiente(client_finto("http", [[grezzo]]))
    assert (risultato.annunci[0].portale, risultato.annunci[0].piano, risultato.annunci[0].ascensore) == ("finto", "3", True)
    assert leggi(percorso)["annunci"][0]["piano"] == "3"


@pytest.mark.parametrize("portale, provincia, percorso", [
    ("idealista", "Trieste", "/vendita-case/muggia-trieste/"),
    ("idealista", None, "/vendita-case/muggia-muggia/"),
    ("casadaprivato", "Trieste", "/annunci-vendita/immobili/trieste-muggia"),
    ("wikicasa", "Trieste", "/vendita-case/muggia/"),
])
def test_la_provincia_della_richiesta_arriva_al_client(monkeypatch, tmp_path, portale, provincia, percorso):
    chieste = []

    class Registra(TrasportoFinto):
        def get(self, percorso, params=None, intestazioni=None):
            chieste.append(percorso)
            raise Bloccato("basta la prima richiesta")

    monkeypatch.setattr(trasporto, "TRASPORTI", {"chrome": Registra, "http": Registra})
    richiesta = Richiesta.da_json({"id": "x", "portale": portale, "contratto": "vendita", "comune": "Muggia",
                                   "provincia": provincia})
    modulo.trova(richiesta, tmp_path)
    assert chieste == [percorso]


def test_comune_non_capoluogo_senza_provincia_su_casadaprivato_si_ferma_prima_di_chiedere(monkeypatch, tmp_path):
    monkeypatch.setattr(trasporto, "TRASPORTI", {"http": TrasportoFinto})
    richiesta = Richiesta.da_json({"id": "x", "portale": "casadaprivato", "contratto": "vendita", "comune": "Muggia"})
    with pytest.raises(ErroreRichiesta, match="provincia"):
        modulo.trova(richiesta, tmp_path)


def test_si_scartano_gli_annunci_che_dichiarano_un_altro_comune(monkeypatch, tmp_path):
    # tuttocasa cerca "torino" come testo: la prima pagina salvata il 16/11 ha 3 annunci a Torino su 10.
    pagina = (pathlib.Path(__file__).parent / "fixtures" / "tuttocasa-diagnosi-http.txt").read_text(encoding="utf-8")

    class Salvata(TrasportoFinto):
        def get(self, percorso, params=None, intestazioni=None):
            return Risposta(200, pagina, "https://tuttocasa.it/")

    monkeypatch.setattr(trasporto, "TRASPORTI", {"http": Salvata})
    richiesta = Richiesta.da_json({"id": "x", "portale": "tuttocasa", "contratto": "vendita", "comune": "Torino",
                                   "max_pagine": 1})
    risultato, percorso, nel_file = modulo.trova(richiesta, tmp_path)
    assert [a.comune for a in risultato.annunci] == ["Torino"] * 3 and nel_file == 3
    assert risultato.totale == 4008 and "7 letti e scartati perché fuori da Torino" in risultato.messaggio


def test_una_ricerca_per_provincia_tiene_gli_annunci_di_tutti_i_suoi_comuni(monkeypatch, tmp_path):
    pagina = (pathlib.Path(__file__).parent / "fixtures" / "tuttocasa-diagnosi-http.txt").read_text(encoding="utf-8")

    class Salvata(TrasportoFinto):
        def get(self, percorso, params=None, intestazioni=None):
            return Risposta(200, pagina, "https://tuttocasa.it/")

    monkeypatch.setattr(trasporto, "TRASPORTI", {"http": Salvata})
    richiesta = Richiesta.da_json({"id": "x", "portale": "tuttocasa", "contratto": "vendita",
                                   "comune": "Provincia di Torino", "max_pagine": 1})
    risultato, _, nel_file = modulo.trova(richiesta, tmp_path)
    assert nel_file == 10 and "scartati" not in risultato.messaggio


def test_un_annuncio_senza_comune_dichiarato_resta(ambiente):
    client = client_finto("http", [[replace(annuncio("1"), comune="Muggia"), annuncio("2"),
                                     replace(annuncio("3"), comune="Trieste")]])
    risultato, _, _ = ambiente(client)
    assert [a.id for a in risultato.annunci] == ["2", "3"]
