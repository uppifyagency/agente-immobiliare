"""agenzia.toml: l'esempio documentato si legge, gli errori dicono cosa correggere, la scrittura si rilegge uguale."""
import pathlib

import pytest

from motore import agenzia

ESEMPIO = pathlib.Path(__file__).resolve().parents[1] / "agenzia.esempio.toml"


def minimo(**altro) -> dict:
    return {"agenzia": {"nome": "Agenzia di Prova", "zone": []}, "delera": {"location_id": "loc1"}, **altro}


def test_l_esempio_documentato_e_una_configurazione_valida():
    a = agenzia.carica(ESEMPIO)
    assert a.nome == "Agenzia Esempio" and a.zone == ("Gorizia", "Monfalcone")
    assert a.cartella_lavoro == pathlib.Path("~/agente-immobiliare").expanduser()
    assert [u.ruolo for u in a.utenti] == ["amministratore", "agente"]
    assert a.portali_annunci == ("getrix", "idealista", "subito")
    assert a.tavolare == agenzia.Tavolare("Gorizia", "Anna Esempio")


def test_senza_file_dice_di_lanciare_la_configurazione_guidata(tmp_path):
    with pytest.raises(agenzia.ErroreConfigurazione, match="python -m motore.configura"):
        agenzia.carica(tmp_path / "agenzia.toml")


def test_il_minimo_e_nome_e_location_e_il_resto_ha_i_predefiniti():
    a = agenzia.da_dizionario(minimo())
    assert a.cartella_consegne == pathlib.Path("~/agente-immobiliare/consegne").expanduser()
    assert a.utenti == () and a.portali_annunci == () and a.tavolare is None


@pytest.mark.parametrize("dati, messaggio", [
    ({"agenzia": {"nome": "X"}}, r"manca la sezione \[delera\]"),
    (minimo(agenzia={"nome": "  "}), "manca agenzia.nome"),
    (minimo(delera={"location_id": 12}), "delera.location_id deve essere un testo"),
    (minimo(agenzia={"nome": "X", "zone": "Gorizia"}), "agenzia.zone deve essere un elenco"),
    (minimo(agenzia={"nome": "X", "nme": "Y"}), "chiave sconosciuta agenzia.nme"),
    (minimo(pubblicita={}), r"sezione sconosciuta \[pubblicita\]"),
    (minimo(annunci={"portali": ["getrix", "casa.it"]}), "annunci.portali ha casa.it"),
    (minimo(tavolare={"ufficio": "Atlantide", "persona_spid": "X"}), "Atlantide.*non è un ufficio"),
    (minimo(tavolare={"ufficio": "Gorizia"}), "manca tavolare.persona_spid"),
    (minimo(cartelle={"lavoro": "relativa/cartella"}), "cartelle.lavoro deve essere un percorso completo"),
    (minimo(utenti=[{"nome": "X"}]), "manca utenti.delera_id"),
])
def test_ogni_errore_nomina_la_voce_da_correggere(dati, messaggio):
    with pytest.raises(agenzia.ErroreConfigurazione, match=messaggio):
        agenzia.da_dizionario(dati)


def test_l_ufficio_si_scrive_senza_badare_alle_maiuscole():
    a = agenzia.da_dizionario(minimo(tavolare={"ufficio": "gradisca d'isonzo", "persona_spid": "X"}))
    assert a.tavolare.ufficio == "Gradisca d'Isonzo"


def test_un_ufficio_vuoto_vuol_dire_niente_tavolare():
    assert agenzia.da_dizionario(minimo(tavolare={"ufficio": "", "persona_spid": ""})).tavolare is None


def test_scritto_e_riletto_da_lo_stesso_dizionario_anche_con_caratteri_difficili(tmp_path):
    dati = minimo(agenzia={"nome": 'L\'agenzia "Due Torri" \\ più', "zone": ["Sant'Andrea", "Città"]},
                  cartelle={"lavoro": str(tmp_path / "lavoro"), "consegne": str(tmp_path / "consegne")},
                  utenti=[{"nome": "Anna", "delera_id": "u1", "ruolo": "agente"}],
                  annunci={"portali": ["subito"]}, tavolare={"ufficio": "Trieste", "persona_spid": "Anna"})
    file = tmp_path / "agenzia.toml"
    a = agenzia.scrivi(dati, file)
    assert agenzia.leggi_grezzo(file) == dati
    assert a.nome == 'L\'agenzia "Due Torri" \\ più' and a.zone == ("Sant'Andrea", "Città")


def test_non_scrive_una_configurazione_sbagliata(tmp_path):
    file = tmp_path / "agenzia.toml"
    with pytest.raises(agenzia.ErroreConfigurazione):
        agenzia.scrivi(minimo(annunci={"portali": ["altro"]}), file)
    assert not file.exists()


def test_un_file_rotto_dice_quale_e_e_leggi_grezzo_non_si_ferma(tmp_path):
    file = tmp_path / "agenzia.toml"
    file.write_text("[agenzia\nnome = ", encoding="utf-8")
    with pytest.raises(agenzia.ErroreConfigurazione, match="non si legge"):
        agenzia.carica(file)
    assert agenzia.leggi_grezzo(file) == {}


def test_la_variabile_d_ambiente_sposta_il_file(monkeypatch, tmp_path):
    monkeypatch.setenv(agenzia.VARIABILE, str(tmp_path / "altrove.toml"))
    assert agenzia.percorso() == tmp_path / "altrove.toml"


def test_le_sottocartelle_si_creano_sotto_la_cartella_di_lavoro(tmp_path):
    a = agenzia.da_dizionario(minimo(cartelle={"lavoro": str(tmp_path)}))
    assert a.cartella("annunci") == tmp_path / "annunci" and (tmp_path / "annunci").is_dir()
