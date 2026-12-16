from types import SimpleNamespace
import subprocess
import sys

import pytest

from motore import bot_windows as servizio
from motore.portali import segreti


def test_quattro_assenze_consecutive():
    eventi = iter([False, False, False, True, False, False, False, False])
    tempi = []
    assert servizio.controlla(SimpleNamespace(isalive=lambda: True), lambda: next(eventi), tempi.append) == 1
    assert tempi == [30] * 8


def test_uscita_richiede_riavvio():
    assert servizio.controlla(SimpleNamespace(isalive=lambda: False), lambda: True) == 1


def test_pid_mancante_o_errato(tmp_path):
    file = tmp_path / "bot.pid"
    assert servizio.pid_canale(file) is None
    for testo in ["", "-1", "abc", "0"]:
        file.write_text(testo, encoding="utf-8")
        assert servizio.pid_canale(file) is None
    file.write_text("123\n", encoding="utf-8-sig")
    assert servizio.pid_canale(file) == 123


def test_non_avvia_un_secondo_canale(tmp_path, monkeypatch):
    (tmp_path / "bot.pid").write_text("123", encoding="utf-8")
    monkeypatch.setitem(sys.modules, "psutil", SimpleNamespace(pid_exists=lambda pid: True,
                        Process=lambda pid: SimpleNamespace(name=lambda: "bun.exe")))
    monkeypatch.setitem(sys.modules, "winpty", SimpleNamespace(PtyProcess=None))
    assert servizio.esegui([], tmp_path, {}, tmp_path) == 1


def test_acl_prima_del_token_e_rotazione(tmp_path, monkeypatch):
    file = tmp_path / "telegram-autonomo.bin"
    monkeypatch.setattr(segreti.host, "cartella", lambda: tmp_path)
    monkeypatch.setattr(segreti, "_piattaforma", lambda: "win32")
    monkeypatch.setattr(segreti, "_dpapi", lambda dati, cifra, macchina=False: b"macchina" if macchina else b"utente")

    def proteggi(argv, env, **kwargs):
        assert "valore-fittizio" not in str(argv)
        assert "SetAccessRuleProtection" in argv[-1]
        assert not file.exists()
        assert next(tmp_path.iterdir()).stat().st_size == 0

    monkeypatch.setattr(subprocess, "run", proteggi)
    servizio.prepara_token("valore-fittizio")
    assert file.read_bytes() == b"macchina"
    segreti.salva("telegram-token", "nuovo")
    assert not file.exists()
    file.write_bytes(b"macchina")
    segreti.cancella("telegram-token")
    assert not file.exists()


def test_acl_negata_non_lascia_copie(tmp_path, monkeypatch):
    def errore(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "powershell")

    monkeypatch.setattr(subprocess, "run", errore)
    monkeypatch.setattr(segreti, "_dpapi", lambda *args, **kwargs: b"cifrato")
    with pytest.raises(segreti.ErroreSegreti):
        servizio.prepara_token("finto", tmp_path / "prova.bin")
    assert not list(tmp_path.iterdir())
