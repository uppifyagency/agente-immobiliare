"""Annunci: dalla scheda Immobile ai passi di compilazione, e i passi rigiocati in Chrome su moduli finti.

I moduli finti in tests/fixtures/moduli imitano Getrix e idealista (campi, etichette, tendine, riga modello nascosta)
e registrano gli eventi input/change/blur/keyup che ricevono. La compilazione gira con una Scheda finta che raccoglie
il JavaScript mandato a Chrome; lo stesso JavaScript, nello stesso ordine, si rigioca nel modulo finto con Chrome
headless (profilo temporaneo, nessuna rete). Così si prova il codice vero dei portali senza aprire un portale.
"""
import json
import pathlib
import re
import subprocess
import sys
import tempfile

import pytest

from motore.portali import riservate
from tests.conftest import usa_agenzia

RADICE = pathlib.Path(__file__).resolve().parents[1]
ANNUNCI = RADICE / "plugin" / "strumenti" / "annunci"
MODULI = pathlib.Path(__file__).parent / "fixtures" / "moduli"
sys.path.insert(0, str(ANNUNCI))
import annuncio  # noqa: E402
import compila_getrix  # noqa: E402
import compila_idealista  # noqa: E402
import revisione_modulo  # noqa: E402

SCHEDA = {"indirizzo": "Via delle Prove 5", "citta": "Gorizia", "tipologia": "appartamento", "superficie_mq": 85,
          "locali": 3, "bagni": 1, "piano": "2", "stato_immobile": "buono_o_abitabile", "classe_energetica": "e",
          "descrizione_annuncio": "Trilocale luminoso di prova, scritto per i test."}


def test_getrix_mette_i_campi_nell_ordine_delle_tendine_dipendenti():
    passi = dict(compila_getrix.passi(SCHEDA))
    assert list(passi)[:3] == ["gruppo", "tipologia", "tipoProprieta"]
    assert passi["etichetta:totale locali"] == "Trilocale" and passi["stato"] == "Buono / Abitabile"
    assert passi["classe_energetica"] == "E" and passi["sup_superficie"] == "85" and passi["codice"] == "Via delle Prove 5"
    assert dict(compila_getrix.passi({**SCHEDA, "bagni": 5}))["bagni"] == ">3"
    # Delera può dare i numeri con il decimale: le tendine vogliono "85", "2", "Trilocale"
    decimali = dict(compila_getrix.passi({**SCHEDA, "superficie_mq": 85.0, "bagni": 2.0, "locali": 3.0}))
    assert (decimali["sup_superficie"], decimali["bagni"], decimali["etichetta:totale locali"]) == ("85", "2", "Trilocale")


def test_un_dato_che_manca_nella_scheda_non_diventa_un_campo_vuoto():
    passi = dict(compila_getrix.passi({"indirizzo": "Via delle Prove 5"}))
    assert set(passi) == {"tipoProprieta", "sup_consistenza", "sup_percent", "codice"}
    assert ("testoCampo", "Numero", "5") in compila_idealista.passi({"indirizzo": "Via delle Prove 5"})
    assert not any(a == "m² commerciali" for _, a, _ in compila_idealista.passi({"indirizzo": "Via delle Prove 5"}))


def test_idealista_separa_via_e_civico_e_traduce_tipo_e_stato():
    passi = compila_idealista.passi(SCHEDA)
    assert passi[0] == ("scegli", "#typology", "Appartamento")
    assert ("testoCampo", "Nome della via", "Via delle Prove") in passi and ("spunta", "Buono stato", None) in passi
    assert ("tendinaDopo", "Classe di consumo energetico", "E") in passi


class SchedaFinta:
    """Al posto del Chrome vero: registra ogni JavaScript che compila() manda e risponde come il ponte (testo)."""

    def __init__(self, nuova_finestra=False):
        self.js: list[str] = []
        self.url = None
        self._tab = 7
        self._conn = type("Conn", (), {"close": lambda self: None})()

    def __enter__(self):
        return self

    def vai(self, url):
        self.url = url

    def esegui(self, js):
        self.js.append(js)
        if js.startswith("JSON.stringify"):
            return "[]" if "__guardiaInvio" in js else "{}"
        return "false" if js.startswith("!!") else "ok"


def registra(modulo, monkeypatch, tmp_path) -> tuple[SchedaFinta, dict]:
    aperte = []
    monkeypatch.setattr(modulo, "Scheda", lambda **k: aperte.append(SchedaFinta(**k)) or aperte[-1])
    monkeypatch.setattr(modulo.time, "sleep", lambda s: None)
    esito = modulo.compila(SCHEDA, tmp_path / "istantanea.html")
    return aperte[0], esito


def test_la_compilazione_apre_la_pagina_giusta_mette_la_guardia_e_non_chiude_la_tab(monkeypatch, tmp_path):
    for modulo, url in ((compila_getrix, compila_getrix.URL_NUOVO), (compila_idealista, compila_idealista.URL)):
        scheda, esito = registra(modulo, monkeypatch, tmp_path)
        assert scheda.url == url and scheda.js[0] == riservate.GUARDIA_INVIO
        assert esito["tab"] == 7 and esito["sfida_captcha"] is False and esito["bloccati_dalla_guardia"] == []
        assert not any(re.search(r"\.click\(\)\s*;?\s*$", js) and "Salva" in js for js in scheda.js)


CHROME = next((c for c in revisione_modulo.CHROME.get(sys.platform, []) if pathlib.Path(c).exists()), None)


def rigioca(modulo_html: str, js: list[str]) -> dict:
    """Il modulo finto con il JavaScript registrato rigiocato in ordine, poi i tentativi di invio, in Chrome headless."""
    pagina = (MODULI / modulo_html).read_text(encoding="utf-8").replace(
        "/*RIGIOCA*/", "const PASSI = " + json.dumps(js, ensure_ascii=False) + ";")
    with tempfile.TemporaryDirectory() as cartella:
        file = pathlib.Path(cartella) / modulo_html
        file.write_text(pagina, encoding="utf-8")
        r = subprocess.run([CHROME, "--headless=new", f"--user-data-dir={cartella}/profilo", "--disable-gpu",
                            "--no-first-run", "--dump-dom", "--virtual-time-budget=3000", file.as_uri()],
                           capture_output=True, text=True, timeout=90)
    trovato = re.search(r'<pre id="esito">(.*?)</pre>', r.stdout, re.S)
    assert trovato, r.stderr[-800:]
    return json.loads(trovato.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


@pytest.mark.skipif(CHROME is None, reason="serve Google Chrome")
def test_getrix_nel_modulo_finto_scrive_i_campi_visibili_e_lancia_gli_eventi(monkeypatch, tmp_path):
    scheda, _ = registra(compila_getrix, monkeypatch, tmp_path)
    esito = rigioca("getrix.html", scheda.js)

    assert esito["errori"] == []
    assert esito["valori"] == {
        "gruppo": "Appartamento", "tipologia": "Appartamento", "tipoProprieta": "Intera proprietà",
        "sup_consistenza": "Abitazione", "sup_superficie": "85", "sup_percent": "100", "locali": "Trilocale",
        "bagni": "1", "piano": "2", "stato": "Buono / Abitabile", "classe_energetica": "E",
        "descrizione": SCHEDA["descrizione_annuncio"], "codice": "Via delle Prove 5"}
    assert esito["riga_modello_nascosta"] == ""  # la superficie va nella riga che si vede
    eventi = set(esito["eventi"])
    for campo in ("sup_superficie", "descrizione", "codice"):
        assert {f"{campo}:input", f"{campo}:keyup", f"{campo}:change"} <= eventi
    assert "stato:change" in eventi and "locali:change" in eventi
    assert esito["contatore_descrizione"] == str(len(SCHEDA["descrizione_annuncio"]))  # ascolta keyup
    assert esito["inviato"] is False and len(esito["bloccati"]) == 3


@pytest.mark.skipif(CHROME is None, reason="serve Google Chrome")
def test_idealista_nel_modulo_finto_scrive_spunta_sceglie_e_lancia_gli_eventi(monkeypatch, tmp_path):
    scheda, _ = registra(compila_idealista, monkeypatch, tmp_path)
    esito = rigioca("idealista.html", scheda.js)

    assert esito["errori"] == []
    assert esito["testi"] == {"Comune": "Gorizia", "Nome della via": "Via delle Prove", "Numero": "5",
                              "m² commerciali": "85", "Numero di locali": "3", "Numero di bagni": "1",
                              "Italiano": SCHEDA["descrizione_annuncio"], "Riferimento interno": "Via delle Prove 5"}
    assert esito["tendine"] == {"typology": "Appartamento", "piano": "2", "classe": "E"}
    assert esito["spuntate"] == ["Vendita", "Buono stato"]
    eventi = set(esito["eventi"])
    for campo in ("Comune", "Numero di locali", "Italiano"):
        assert {f"{campo}:input", f"{campo}:change", f"{campo}:blur"} <= eventi
    assert esito["react_ha_visto"]["Comune"] == "Gorizia"  # il setter nativo passa dal tracker dei valori
    assert esito["inviato"] is False and len(esito["bloccati"]) == 3


def test_il_riepilogo_mette_in_vista_sbagliati_vuoti_e_salvataggio():
    revisione = {"campi": {"piano": {"verdetto": "sbagliato", "pagina": "1", "delera": "2"},
                           "locali": {"verdetto": "confermato"}, "classe": {"verdetto": "non verificabile"}},
                 "obbligatori_vuoti": ["prezzo"], "salvato": "no"}
    r = annuncio.riepilogo({"tab": 7, "bloccati_dalla_guardia": []}, revisione)
    assert r["campi_verificati"] == 3 and list(r["sbagliati"]) == ["piano"] and r["non_verificabili"] == ["classe"]
    assert r["obbligatori_vuoti"] == ["prezzo"] and r["salvato"] == "no" and r["tab"] == 7


def test_un_portale_che_l_agenzia_non_usa_si_ferma_prima_di_aprire_chrome(monkeypatch, tmp_path, capsys):
    usa_agenzia(monkeypatch, tmp_path, annunci={"portali": ["idealista"]})
    assert annuncio.main(["getrix", "r1"]) == 2
    assert "getrix non è fra i portali dell'agenzia" in capsys.readouterr().err


@pytest.mark.skipif(CHROME is None, reason="serve Google Chrome")
def test_il_revisore_riceve_la_pagina_in_parti_leggibili(tmp_path):
    html = tmp_path / "getrix-istantanea.html"
    righe = "".join(f"<p style='height:300px;margin:0;border-left:30px solid #000;background:#{i:02x}{i:02x}ff'>riga {i}</p>" for i in range(0, 250, 25))
    html.write_text(f"<!doctype html><html><body style='margin:0'>{righe}</body></html>", encoding="utf-8")
    parti = revisione_modulo.immagini(html, tmp_path)
    from PIL import Image
    altezze = [Image.open(p).height for p in parti]
    assert len(parti) == 3 and altezze[:2] == [revisione_modulo.ALTEZZA_PARTE] * 2  # 3000 px in parti da 1400
    assert sum(altezze) == 3000  # il fondo vuoto della finestra da 10000 px è tagliato (ogni riga ha il bordo nero: non è vuota)
