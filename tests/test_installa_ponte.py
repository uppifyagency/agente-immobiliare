"""installa_ponte.py su una casa finta: idempotente, e l'host che registra parte come lo lancia Chrome."""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

import installa_ponte
from motore.portali import host
from motore.portali.browser import Scheda
from tests.estensione_finta import EstensioneFinta

solo_mac = pytest.mark.skipif(sys.platform == "win32", reason="su Windows registra nel registro di sistema")


@pytest.mark.skipif(sys.platform != "win32", reason="host.bat è solo di Windows")
def test_host_bat_lancia_un_python_con_le_lettere_accentate(monkeypatch, tmp_path):
    """Chrome passa host.bat a cmd.exe: il percorso del Python deve arrivargli intero anche con le accentate."""
    cartella = tmp_path / "Niccolò"
    cartella.mkdir()
    (cartella / "finto.bat").write_bytes(b"@echo partito %1\r\n")
    monkeypatch.setattr(sys, "executable", str(cartella / "finto.bat"))
    nome, contenuto = installa_ponte._lanciatore()
    (tmp_path / nome).write_bytes(contenuto)
    esito = subprocess.run(["cmd", "/d", "/c", str(tmp_path / nome)], capture_output=True, text=True)
    assert esito.stdout.strip() == "partito -u", esito.stderr


@pytest.fixture
def casa(monkeypatch):
    """Una HOME corta (il socket unix sta in 104 caratteri), che vale anche per l'host lanciato a parte."""
    casa = Path(tempfile.mkdtemp(prefix="pp", dir="/tmp"))
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setattr(installa_ponte, "MANIFESTI_MAC", casa / "NativeMessagingHosts")
    yield casa
    shutil.rmtree(casa, ignore_errors=True)


def manifesto(casa: Path) -> dict:
    return json.loads((casa / "NativeMessagingHosts" / f"{host.NOME}.json").read_text(encoding="utf-8"))


@solo_mac
def test_la_seconda_installazione_non_cambia_nulla(casa):
    assert installa_ponte.installa()
    segreto = host.segreto()
    assert installa_ponte.installa() == []
    assert host.segreto() == segreto
    assert manifesto(casa)["allowed_origins"] == [f"chrome-extension://{host.ID_ESTENSIONE}/"]


@solo_mac
def test_rimette_solo_quello_che_manca(casa):
    installa_ponte.installa()
    (host.cartella() / "host.py").unlink()
    assert installa_ponte.installa() == [str(host.cartella() / "host.py")]


@solo_mac
def test_l_estensione_sta_fuori_dalla_cartella_del_plugin(casa):
    """Chrome la carica da una cartella che sopravvive agli aggiornamenti; un file cambiato si ricopia, solo lui."""
    installa_ponte.installa()
    copia = host.cartella() / "estensione"
    sorgente = Path(installa_ponte.__file__).parent / "estensione"
    assert sorted(f.name for f in copia.iterdir()) == sorted(f.name for f in sorgente.iterdir())
    assert (copia / "manifest.json").read_bytes() == (sorgente / "manifest.json").read_bytes()
    (copia / "ponte.js").write_text("// vecchio", encoding="utf-8")
    assert installa_ponte.installa() == [str(copia / "ponte.js")]
    assert (copia / "ponte.js").read_bytes() == (sorgente / "ponte.js").read_bytes()


@solo_mac
def test_un_messaggio_illeggibile_da_chrome_fa_uscire_l_host(casa):
    """Senza id non si accoppiano più le risposte: l'host esce e Chrome lo rilancia, invece di scadere a ogni richiesta."""
    installa_ponte.installa()
    processo = subprocess.Popen([manifesto(casa)["path"], f"chrome-extension://{host.ID_ESTENSIONE}/"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        processo.stdin.write(struct.pack("=I", 5) + b"{rotto")
        processo.stdin.flush()
        assert processo.wait(10) == 1
        assert b"illeggibile" in processo.stderr.read()
    finally:
        processo.kill()


@solo_mac
def test_l_host_registrato_serve_la_scheda_e_muore_con_chrome(casa):
    installa_ponte.installa()
    processo = subprocess.Popen([manifesto(casa)["path"], f"chrome-extension://{host.ID_ESTENSIONE}/"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    estensione = EstensioneFinta()
    estensione.pagina = lambda js: "Forlì"
    threading.Thread(target=estensione.servi, args=(processo.stdout, processo.stdin), daemon=True).start()
    try:
        scadenza = time.monotonic() + 10
        while not os.path.exists(host.indirizzo()) and time.monotonic() < scadenza:
            time.sleep(0.05)
        with Scheda() as scheda:
            assert scheda.esegui("document.title") == "Forlì"
        processo.stdin.close()
        assert processo.wait(10) == 0
    finally:
        processo.kill()
