"""Configurazione guidata su un CRM finto: domande, prove, file scritto, e il rilancio che non rifà quello che va."""
import json
import sys
import types

import pytest

from motore import agenzia, configura, delera
from tests import delera_finto
from tests.delera_finto import LOCATION, PIT, CrmFinto


class Risposte(configura.Domande):
    """Risponde in ordine; "" vuol dire Invio (tiene il valore proposto). Registra domande e messaggi."""

    def __init__(self, *risposte):
        self.risposte = list(risposte)
        self.domande: list[str] = []
        self.messaggi: list[str] = []

    def _prossima(self, domanda):
        self.domande.append(domanda)
        assert self.risposte, f"domanda in più: {domanda}"
        return self.risposte.pop(0)

    def testo(self, domanda, predefinito=""):
        return self._prossima(domanda) or predefinito

    def segreto(self, domanda):
        return self._prossima(domanda)

    def si(self, domanda, predefinito=True):
        r = self._prossima(domanda)
        return predefinito if r == "" else r == "s"

    def di(self, messaggio):
        self.messaggi.append(messaggio)


@pytest.fixture
def mondo(monkeypatch, tmp_path):
    """CRM finto, cassaforte in memoria, ponte e Tavolare finti, agenzia.toml in una cartella temporanea."""
    crm = CrmFinto()
    server, base = delera_finto.avvia(crm)
    monkeypatch.setattr(delera, "BASE", base)
    cassaforte: dict[str, str] = {}
    monkeypatch.setattr(configura.segreti, "leggi", lambda nome: cassaforte.get(nome, ""))
    monkeypatch.setattr(configura.segreti, "salva", cassaforte.__setitem__)
    monkeypatch.setattr(delera.segreti, "leggi", lambda nome: cassaforte.get(nome, ""))
    monkeypatch.setattr(configura.browser, "stato_ponte",
                        lambda: {"ponte": "funziona", "script_utente": "acceso", "chrome": "158"})
    monkeypatch.setattr(configura.tavolare, "salvato", lambda: "")
    installazioni = []
    ponte = types.SimpleNamespace(installa=lambda: installazioni.append(1) or ([] if len(installazioni) > 1 else ["host"]))
    monkeypatch.setitem(sys.modules, "installa_ponte", ponte)
    monkeypatch.setenv(agenzia.VARIABILE, str(tmp_path / "config" / "agenzia.toml"))
    yield types.SimpleNamespace(crm=crm, cassaforte=cassaforte, lavoro=tmp_path / "lavoro", installazioni=installazioni)
    server.shutdown()


def prima_volta(mondo) -> Risposte:
    return Risposte("Agenzia di Prova", "Gorizia, Monfalcone", str(mondo.lavoro), "", LOCATION, PIT, "s",
                    "getrix, idealista", "gorizia", "Anna Prova")


def test_la_prima_volta_chiede_tutto_prova_ogni_voce_e_scrive_agenzia_toml(mondo):
    domande = prima_volta(mondo)
    voci = configura.configura(domande)

    a = agenzia.carica()
    assert (a.nome, a.zone, a.delera_location) == ("Agenzia di Prova", ("Gorizia", "Monfalcone"), LOCATION)
    assert a.cartella_consegne == mondo.lavoro / "consegne" and a.cartella_consegne.is_dir()
    assert [(u.nome, u.ruolo) for u in a.utenti] == [("Anna Prova", "amministratore"), ("Luca Prova", "agente")]
    assert a.portali_annunci == ("getrix", "idealista") and a.tavolare == agenzia.Tavolare("Gorizia", "Anna Prova")
    assert PIT not in agenzia.percorso().read_text(encoding="utf-8")
    assert mondo.cassaforte == {delera.NOME_SEGRETO: PIT}
    mappa = json.loads((mondo.lavoro / "delera-mappa.json").read_text(encoding="utf-8"))
    assert mappa["pipeline"][0]["fasi"][1]["nome"] == "Trattativa"
    assert mondo.crm.oggetto and delera.stato_immobile(delera.Delera(PIT, LOCATION))["campi_mancanti"] == []
    assert mondo.installazioni == [1]
    assert {v.nome: v.pronta for v in voci} == {
        "Configurazione": True, "Cartella di lavoro": True, "Cartella consegne": True, "Delera": True,
        "Oggetto Immobile": True, "Portali degli annunci": True, "Ponte con Chrome": True, "Tavolare": False}
    tavolare = next(v for v in voci if v.nome == "Tavolare")
    assert "Anna Prova fa il login SPID" in tavolare.cosa_fare


def test_rilanciata_con_invio_non_richiede_il_pit_e_non_riscrive_nulla_in_delera(mondo):
    configura.configura(prima_volta(mondo))
    prima = agenzia.percorso().read_text(encoding="utf-8")
    scritture = sum(r["metodo"] != "GET" for r in mondo.crm.richieste)

    domande = Risposte("", "", "", "", "", "", "", "")  # nome, zone, lavoro, consegne, location, portali, ufficio, spid
    voci = configura.configura(domande)

    assert not any("PIT" in d for d in domande.domande)
    assert not any("Creo" in d for d in domande.domande)
    assert sum(r["metodo"] != "GET" for r in mondo.crm.richieste) == scritture
    assert agenzia.percorso().read_text(encoding="utf-8") == prima
    assert sum(v.pronta for v in voci) == 7


def test_rilanciata_corregge_solo_la_voce_cambiata(mondo):
    configura.configura(prima_volta(mondo))
    configura.configura(Risposte("Agenzia Nuova", "", "", "", "", "subito", "", ""))
    a = agenzia.carica()
    assert a.nome == "Agenzia Nuova" and a.portali_annunci == ("subito",) and a.zone == ("Gorizia", "Monfalcone")


def test_un_pit_rifiutato_non_si_salva_e_si_richiede(mondo):
    domande = Risposte("Agenzia di Prova", "", str(mondo.lavoro), "", LOCATION, "pit-sbagliato", "n", PIT, "s",
                       "", "", )
    configura.configura(domande)
    assert mondo.cassaforte == {delera.NOME_SEGRETO: PIT}
    assert any("Delera ha rifiutato" in m and "401" in m for m in domande.messaggi)


def test_tre_pit_rifiutati_fermano_senza_scrivere_agenzia_toml(mondo):
    domande = Risposte("Agenzia di Prova", "", str(mondo.lavoro), "", LOCATION, "a", "n", "b", "n", "c", "n")
    with pytest.raises(agenzia.ErroreConfigurazione, match="3 tentativi"):
        configura.configura(domande)
    assert not agenzia.percorso().exists() and mondo.cassaforte == {}


def test_un_portale_o_un_ufficio_sconosciuto_si_richiede(mondo):
    domande = Risposte("Agenzia di Prova", "", str(mondo.lavoro), "", LOCATION, PIT, "s",
                       "getrix, casa.it", "idealista", "Atlantide", "")
    configura.configura(domande)
    assert agenzia.carica().portali_annunci == ("idealista",) and agenzia.carica().tavolare is None
    assert any("Non conosco casa.it" in m for m in domande.messaggi)
    assert any("«Atlantide» non è un ufficio tavolare" in m for m in domande.messaggi)


def test_senza_creare_l_oggetto_immobile_la_voce_resta_da_fare(mondo):
    voci = configura.configura(Risposte("Agenzia di Prova", "", str(mondo.lavoro), "", LOCATION, PIT, "n", "", ""))
    immobile = next(v for v in voci if v.nome == "Oggetto Immobile")
    assert not immobile.pronta and "l'oggetto" in immobile.dettaglio and not mondo.crm.oggetto


def test_controlla_senza_configurazione_dice_di_lanciarla_e_non_scrive(mondo, capsys):
    assert configura.main(["--controlla", "--json"]) == 1
    voci = json.loads(capsys.readouterr().out)
    assert voci[0]["nome"] == "Configurazione" and not voci[0]["pronta"]
    assert "python -m motore.configura" in voci[0]["cosa_fare"]
    assert not agenzia.percorso().exists() and mondo.crm.richieste == []


def test_controlla_dopo_la_configurazione_stampa_la_tabella(mondo, capsys):
    configura.configura(prima_volta(mondo))
    assert configura.main(["--controlla"]) == 1  # il Tavolare aspetta il login SPID
    uscita = capsys.readouterr().out
    assert "| Delera | pronta | location «Agenzia di Prova»" in uscita and "Mancano 1 voci." in uscita


def test_il_ponte_spento_dice_cosa_accendere(mondo, monkeypatch):
    monkeypatch.setattr(configura.browser, "stato_ponte",
                        lambda: {"ponte": "funziona", "script_utente": "spento: accendi Consenti script utente"})
    voce = configura.prova_ponte()
    assert not voce.pronta and "Consenti script utente" in voce.dettaglio and "chrome://extensions" in voce.cosa_fare


def test_un_agenzia_toml_scritto_male_si_corregge_rilanciando(mondo):
    agenzia.percorso().parent.mkdir(parents=True, exist_ok=True)
    agenzia.percorso().write_text('[agenzia]\nnome = "Vecchia"\nzone = "Gorizia"\n[annunci]\nportali = "getrix"\n',
                                  encoding="utf-8")
    with pytest.raises(agenzia.ErroreConfigurazione, match=r"manca la sezione \[delera\]"):
        agenzia.carica()
    configura.configura(Risposte("", "", str(mondo.lavoro), "", LOCATION, PIT, "s", "", "", ))
    a = agenzia.carica()
    assert (a.nome, a.zone, a.portali_annunci) == ("Vecchia", ("Gorizia",), ("getrix",))
