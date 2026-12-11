"""Segreti cifrati: un'interfaccia, DPAPI su Windows e Portachiavi su macOS. Sul Mac il test usa il Portachiavi vero."""
import subprocess
import sys
import uuid

import pytest

from motore.portali import segreti


def test_un_nome_strano_non_arriva_alla_cassaforte():
    for nome in ("", "Token", "a b", "../x", "-s"):
        with pytest.raises(ValueError):
            segreti.salva(nome, "x")


def test_il_valore_non_passa_negli_argomenti_di_security(monkeypatch):
    chiamate = []

    def finto(argomenti, stdin=None):
        chiamate.append((argomenti, stdin))
        return subprocess.CompletedProcess(argomenti, 0, "", "")
    monkeypatch.setattr(segreti, "_piattaforma", lambda: "darwin")
    monkeypatch.setattr(segreti, "_security", finto)
    segreti.salva("prova", "eyJ.segreto.firma")
    (argomenti, stdin), = chiamate
    assert argomenti == ["-i"] and "segreto" not in " ".join(argomenti)
    assert stdin.startswith("add-generic-password -U -s agente-immobiliare -a prova ") and "eyJ" not in stdin


def test_una_voce_che_manca_e_vuota(monkeypatch):
    monkeypatch.setattr(segreti, "_piattaforma", lambda: "darwin")
    monkeypatch.setattr(segreti, "_security",
                        lambda a, stdin=None: subprocess.CompletedProcess(a, segreti.VOCE_MANCANTE, "", "non trovata"))
    assert segreti.leggi("prova") == "" and segreti.cancella("prova") is False


@pytest.mark.skipif(sys.platform != "darwin", reason="Portachiavi solo su macOS")
def test_portachiavi_vero_salva_legge_aggiorna_cancella():
    nome = f"prova-{uuid.uuid4().hex[:8]}"
    try:
        assert segreti.leggi(nome) == ""
        segreti.salva(nome, 'eyJhbGciOiJIUzUxMiJ9.e30.firma è "x" y')
        assert segreti.leggi(nome) == 'eyJhbGciOiJIUzUxMiJ9.e30.firma è "x" y'
        segreti.salva(nome, "secondo")
        assert segreti.leggi(nome) == "secondo"
    finally:
        assert segreti.cancella(nome) is True
    assert segreti.leggi(nome) == "" and segreti.cancella(nome) is False


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI solo su Windows")
def test_dpapi_vero_salva_legge_cancella(monkeypatch, tmp_path):
    monkeypatch.setattr(segreti.host, "cartella", lambda: tmp_path)
    segreti.salva("prova", "eyJ.segreto.firma")
    assert (tmp_path / "prova.bin").read_bytes() != b"eyJ.segreto.firma"
    assert segreti.leggi("prova") == "eyJ.segreto.firma"
    assert segreti.cancella("prova") and segreti.leggi("prova") == ""
