"""Aree riservate: le aree di subito e degli altri back-office, il permesso dell'estensione, la guardia sugli invii."""
import contextlib
import json
import pathlib
from urllib.parse import urlsplit

import pytest

from motore.portali import riservate
from motore.portali.browser import ErroreBrowser

MANIFEST = pathlib.Path(__file__).resolve().parents[1] / "plugin" / "estensione" / "manifest.json"


def test_ogni_area_ha_il_permesso_nell_estensione():
    permessi = {urlsplit(p.replace("*.", "")).netloc for p in json.loads(MANIFEST.read_text(encoding="utf-8"))["host_permissions"]}
    assert riservate.DOMINI <= permessi


def test_subito_ha_inserimento_impresa_piu_aziende_e_modifica_degli_annunci_vecchi():
    assert {urlsplit(riservate.AREE[a]).netloc for a in riservate.AREE if a.startswith("subito")} == {
        "areariservata.subito.it", "inserimento.subito.it", "impresapiu.subito.it", "aziende.subito.it", "www2.subito.it"}


def test_l_url_di_un_area_si_compone_con_il_percorso():
    assert riservate.url_area("subito-modifica-vecchi", "/annunci/modifica?id=1") == "https://www2.subito.it/annunci/modifica?id=1"
    assert riservate.url_area("subito-aziende") == "https://aziende.subito.it/"
    with pytest.raises(ErroreBrowser, match="aree sono"):
        riservate.url_area("ebay")


class Ponte:
    """Il ponte finto: una tab con un url, registra le operazioni."""

    def __init__(self, url):
        self.url, self.fatto = url, []

    def chiama(self, conn, op, **args):
        self.fatto.append((op, args.get("js", args.get("url"))))
        if op == "apri":
            return 9
        if op == "vai":
            self.url = args["url"]
            return ""
        if args.get("js") == "location.href":
            return self.url
        if args.get("js") == riservate.LOGIN:
            return json.dumps({"url": self.url, "titolo": "Area", "login": "login" in self.url})
        return "risultato"


@pytest.fixture
def ponte(monkeypatch):
    finto = Ponte("https://inserimento.subito.it/")
    monkeypatch.setattr(riservate, "_collega", lambda: contextlib.nullcontext())
    monkeypatch.setattr(riservate, "_chiama", finto.chiama)
    return finto


def test_apri_mette_la_guardia_e_dice_se_serve_il_login(ponte):
    ponte.url = ""
    esito = riservate.apri("subito-impresapiu", "/login")
    assert esito["tab"] == 9 and esito["login"] and "login di una persona" in esito["da_fare"]
    assert ("esegui", riservate.GUARDIA_INVIO) in ponte.fatto
    assert not any(op == "chiudi" for op, _ in ponte.fatto)  # la tab resta alla persona


def test_esegui_rimette_la_guardia_prima_dello_script(ponte):
    assert riservate.esegui(9, "document.title") == "risultato"
    js = [x for op, x in ponte.fatto if op == "esegui"]
    assert js == ["location.href", riservate.GUARDIA_INVIO, "document.title"]


def test_esegui_rifiuta_una_tab_fuori_dalle_aree(ponte):
    ponte.url = "https://www.banca.example/conto"
    with pytest.raises(ErroreBrowser, match="fuori dalle aree riservate"):
        riservate.esegui(9, "document.title")
    assert [x for op, x in ponte.fatto if op == "esegui"] == ["location.href"]


def test_la_riga_di_comando_scrive_l_istantanea(ponte, tmp_path, capsys):
    uscita = tmp_path / "pagina.html"
    assert riservate.main(["istantanea", "9", str(uscita)]) == 0
    assert uscita.read_text(encoding="utf-8") == "risultato"
    ponte.url = "https://altro.example/"
    assert riservate.main(["esegui", "9", "1+1"]) == 2
    assert "Fermato" in capsys.readouterr().err
