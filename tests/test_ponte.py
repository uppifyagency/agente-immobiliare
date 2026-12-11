"""Il ponte tra il motore e l'estensione: protocollo di Chrome, host e Scheda, senza Chrome."""
import importlib.util
import io
import os
import struct
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

import pytest

from motore.portali import browser, host
from motore.portali.browser import ErroreBrowser, Scheda
from tests.estensione_finta import EstensioneFinta, chrome  # noqa: F401


def test_il_messaggio_verso_chrome_porta_la_lunghezza_in_byte_utf8():
    pacchetto = host.impacchetta({"comune": "Forlì", "prezzo": "250.000 €"})
    lunghezza = struct.unpack("=I", pacchetto[:4])[0]
    assert lunghezza == len(pacchetto) - 4
    assert host.leggi(io.BytesIO(pacchetto)) == {"comune": "Forlì", "prezzo": "250.000 €"}


def test_un_messaggio_verso_chrome_oltre_un_mega_e_rifiutato():
    host.impacchetta({"js": "x" * (host.MASSIMO_VERSO_CHROME - 100)})
    with pytest.raises(host.MessaggioTroppoGrande, match="1048576"):
        host.impacchetta({"js": "x" * host.MASSIMO_VERSO_CHROME})


@pytest.mark.parametrize("flusso", [b"", b"\x05\x00", struct.pack("=I", 10) + b'{"a":'])
def test_chrome_che_chiude_lo_stdin_finisce_la_lettura(flusso):
    assert host.leggi(io.BytesIO(flusso)) is None


def test_il_motore_si_importa_senza_ambiente():
    """Il server MCP importa browser e host: senza LOCALAPPDATA né utente nell'ambiente non deve cadere."""
    plugin = Path(__file__).resolve().parents[1] / "plugin"
    ambiente = {"SYSTEMROOT": os.environ["SYSTEMROOT"]} if sys.platform == "win32" else {}
    esito = subprocess.run([sys.executable, "-c", "import motore.portali.browser"], cwd=plugin, env=ambiente,
                           capture_output=True, text=True)
    assert esito.returncode == 0, esito.stderr


def test_la_scheda_apre_naviga_esegue_e_chiude_la_tab(chrome):
    chrome.pagina = lambda js: "Forlì, 250.000 €"
    with Scheda() as scheda:
        scheda.vai("https://www.idealista.it/")
        assert scheda.esegui("document.title") == "Forlì, 250.000 €"
        assert chrome.tab_aperte
    assert chrome.visitate == ["https://www.idealista.it/"]
    assert chrome.tab_aperte == set()


def test_dopo_un_captcha_la_tab_resta_aperta(chrome):
    with Scheda() as scheda:
        scheda.captcha = True
    assert len(chrome.tab_aperte) == 1


def test_una_pagina_oltre_un_mega_arriva_intera(chrome):
    """Le pagine viaggiano da Chrome all'host, dove il tetto è 64 MiB: 1 MB non le deve fermare."""
    pagina = "è" * (3 * host.MASSIMO_VERSO_CHROME)
    chrome.pagina = lambda js: pagina
    with Scheda() as scheda:
        assert scheda.esegui("document.documentElement.outerHTML") == pagina


def test_uno_script_oltre_un_mega_e_un_errore_chiaro_e_il_ponte_resta_su(chrome):
    with Scheda() as scheda:
        with pytest.raises(ErroreBrowser, match="al massimo 1048576 byte"):
            scheda.esegui("'" + "x" * host.MASSIMO_VERSO_CHROME + "'")
        chrome.pagina = lambda js: "ancora qui"
        assert scheda.esegui("1") == "ancora qui"


def test_l_errore_dell_estensione_arriva_al_motore(chrome):
    chrome.script_utente = False
    with Scheda() as scheda, pytest.raises(ErroreBrowser, match="Consenti script utente"):
        scheda.esegui("1")


def test_due_schede_insieme_non_si_scambiano_le_risposte(chrome):
    chrome.pagina = lambda js: js
    with Scheda() as prima, Scheda() as seconda:
        assert [prima.esegui("'a'"), seconda.esegui("'b'"), prima.esegui("'c'")] == ["'a'", "'b'", "'c'"]


def test_lo_stato_dice_se_gli_script_utente_sono_accesi(chrome):
    assert browser.stato_ponte()["script_utente"] == "acceso"
    chrome.script_utente = False
    stato = browser.stato_ponte()
    assert stato["ponte"] == "funziona"
    assert stato["script_utente"].startswith("spento")


def test_la_ricarica_arriva_all_estensione(chrome):
    browser.ricarica_estensione()
    assert chrome.ricaricata


def test_senza_host_la_scheda_dice_di_aprire_chrome(chrome, monkeypatch, tmp_path):
    assente = host.indirizzo() + "-assente"
    monkeypatch.setattr(host, "indirizzo", lambda: assente)
    with pytest.raises(ErroreBrowser, match="apri Google Chrome"):
        Scheda().__enter__()
    assert browser.stato_ponte()["ponte"].startswith("Chrome non risponde")


def test_senza_installazione_la_scheda_dice_di_installare_il_ponte(monkeypatch, tmp_path):
    monkeypatch.setattr(host, "cartella", lambda: tmp_path)
    with pytest.raises(ErroreBrowser, match="installa_ponte.py"):
        Scheda().__enter__()


def test_dove_giro_riporta_lo_stato_del_ponte(chrome):
    percorso = Path(__file__).resolve().parents[1] / "plugin" / "server" / "server.py"
    spec = importlib.util.spec_from_file_location("server_ponte", percorso)
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    chrome.script_utente = False
    esito = server.dove_giro({})
    assert (esito["ponte"], esito["script_utente"][:6]) == ("funziona", "spento")


@pytest.fixture
def utente_finto(monkeypatch):
    """Cartella e pipe del ponte di un utente inventato, che valgono anche per gli host lanciati a parte."""
    casa = Path(tempfile.mkdtemp(prefix="pp", dir=None if sys.platform == "win32" else "/tmp"))  # socket unix corto
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("LOCALAPPDATA", str(casa))
    utente = f"prova-{uuid.uuid4().hex[:8]}"
    for variabile in ("LOGNAME", "USER", "LNAME", "USERNAME"):  # getpass.getuser le guarda in quest'ordine
        monkeypatch.setenv(variabile, utente)
    host.cartella().mkdir(parents=True)
    (host.cartella() / "segreto").write_text("prova", encoding="utf-8")
    processi = []

    def lancia_host() -> subprocess.Popen:
        processi.append(subprocess.Popen([sys.executable, "-u", host.__file__], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        return processi[-1]

    yield lancia_host
    for processo in processi:
        processo.kill()
        processo.wait()
    shutil.rmtree(casa, ignore_errors=True)


def test_il_secondo_host_esce_e_lascia_il_ponte_al_primo(utente_finto):
    primo = utente_finto()
    estensione = EstensioneFinta()
    estensione.pagina = lambda js: "dal primo"
    threading.Thread(target=estensione.servi, args=(primo.stdout, primo.stdin), daemon=True).start()
    scadenza = time.monotonic() + 10
    while browser.stato_ponte()["ponte"] != "funziona" and time.monotonic() < scadenza:
        time.sleep(0.05)

    secondo = utente_finto()
    assert secondo.wait(10) == 0
    assert "un altro host" in secondo.stderr.read().decode("utf-8")
    with Scheda() as scheda:
        assert scheda.esegui("1") == "dal primo"
