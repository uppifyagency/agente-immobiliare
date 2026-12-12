"""Scelta del token del Tavolare: scadenza letta dal JWT, il più nuovo vince, quelli in scadenza non valgono."""
import base64
import json

from motore.portali import tavolare
from tests.conftest import usa_agenzia


def token(exp: int) -> str:
    corpo = base64.urlsafe_b64encode(json.dumps({"exp": exp, "user": {}}).encode()).decode().rstrip("=")
    return f"eyJhbGciOiJIUzUxMiJ9.{corpo}.firma"


def test_la_scadenza_si_legge_anche_senza_padding():
    for exp in (1797506207, 1797506208, 1797506209):
        assert tavolare.scadenza(token(exp)) == exp


def test_vince_il_token_che_scade_piu_tardi_e_il_vuoto_non_conta():
    vecchio, nuovo = token(1000), token(2000)
    assert tavolare.piu_nuovo(vecchio, nuovo) == nuovo
    assert tavolare.piu_nuovo(nuovo, vecchio) == nuovo
    assert tavolare.piu_nuovo("", vecchio) == vecchio
    assert tavolare.piu_nuovo(vecchio, "") == vecchio


def test_un_token_a_meno_di_dieci_minuti_dalla_scadenza_non_vale():
    adesso = 1_000_000
    assert tavolare.valido(token(adesso + 3600), adesso)
    assert not tavolare.valido(token(adesso + 300), adesso)
    assert not tavolare.valido("", adesso)


def test_il_token_passa_dalla_cassaforte_del_computer(monkeypatch):
    cassaforte = {}
    monkeypatch.setattr(tavolare.segreti, "leggi", lambda nome: cassaforte.get(nome, ""))
    monkeypatch.setattr(tavolare.segreti, "salva", lambda nome, valore: cassaforte.__setitem__(nome, valore))
    vecchio, nuovo = token(2_000_000_000), token(2_000_100_000)
    assert tavolare.salva(vecchio) and cassaforte == {"tavolare-token": vecchio}
    assert not tavolare.salva(token(1_000))  # più vecchio: resta quello salvato
    assert not tavolare.salva(vecchio)  # uguale: niente da scrivere
    assert tavolare.salva(nuovo) and tavolare.salvato() == nuovo


def test_il_login_lo_chiede_alla_persona_della_configurazione(monkeypatch, tmp_path):
    assert "persona_spid in agenzia.toml" in tavolare.richiesta_login()  # agenzia.toml non c'è ancora
    usa_agenzia(monkeypatch, tmp_path, tavolare={"ufficio": "Gorizia", "persona_spid": "la titolare"})
    assert "login SPID di la titolare" in tavolare.richiesta_login()
