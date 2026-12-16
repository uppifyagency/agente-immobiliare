"""Configurazione guidata su un CRM finto: domande, prove, file scritto, e il rilancio che non rifà quello che va."""
import http.server
import json
import subprocess
import sys
import threading
import types

import pytest

from motore import agenzia, bot, configura, delera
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
                    "getrix, idealista", "gorizia", "Anna Prova", "")  # ultimo: niente bot Telegram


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
        "Oggetto Immobile": True, "Portali degli annunci": True, "Ponte con Chrome": True, "Tavolare": False,
        "Bot Telegram": True}
    tavolare = next(v for v in voci if v.nome == "Tavolare")
    assert "Anna Prova fa il login SPID" in tavolare.cosa_fare


def test_rilanciata_con_invio_non_richiede_il_pit_e_non_riscrive_nulla_in_delera(mondo):
    configura.configura(prima_volta(mondo))
    prima = agenzia.percorso().read_text(encoding="utf-8")
    scritture = sum(r["metodo"] != "GET" for r in mondo.crm.richieste)

    # nome, zone, lavoro, consegne, location, portali, ufficio, spid, bot
    domande = Risposte("", "", "", "", "", "", "", "", "")
    voci = configura.configura(domande)

    assert not any("PIT" in d for d in domande.domande)
    assert not any("Creo" in d for d in domande.domande)
    assert sum(r["metodo"] != "GET" for r in mondo.crm.richieste) == scritture
    assert agenzia.percorso().read_text(encoding="utf-8") == prima
    assert sum(v.pronta for v in voci) == 8


def test_rilanciata_corregge_solo_la_voce_cambiata(mondo):
    configura.configura(prima_volta(mondo))
    configura.configura(Risposte("Agenzia Nuova", "", "", "", "", "subito", "", "", ""))
    a = agenzia.carica()
    assert a.nome == "Agenzia Nuova" and a.portali_annunci == ("subito",) and a.zone == ("Gorizia", "Monfalcone")


def test_un_pit_rifiutato_non_si_salva_e_si_richiede(mondo):
    domande = Risposte("Agenzia di Prova", "", str(mondo.lavoro), "", LOCATION, "pit-sbagliato", "n", PIT, "s",
                       "", "", "")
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
                       "getrix, casa.it", "idealista", "Atlantide", "", "")
    configura.configura(domande)
    assert agenzia.carica().portali_annunci == ("idealista",) and agenzia.carica().tavolare is None
    assert any("Non conosco casa.it" in m for m in domande.messaggi)
    assert any("«Atlantide» non è un ufficio tavolare" in m for m in domande.messaggi)


def test_senza_creare_l_oggetto_immobile_la_voce_resta_da_fare(mondo):
    voci = configura.configura(Risposte("Agenzia di Prova", "", str(mondo.lavoro), "", LOCATION, PIT, "n", "", "", ""))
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
    configura.configura(Risposte("", "", str(mondo.lavoro), "", LOCATION, PIT, "s", "", "", ""))
    a = agenzia.carica()
    assert (a.nome, a.zone, a.portali_annunci) == ("Vecchia", ("Gorizia",), ("getrix",))


# --- passo Telegram ---

TOKEN_FINTO = "7654321:" + "T" * 35  # 7 cifre: la forma di BotFather, ma non il token di nessun bot


class TelegramFinto(http.server.BaseHTTPRequestHandler):
    """getMe e basta: il token giusto risponde con il bot, gli altri 401 come Telegram."""
    chiamate: list[str] = []

    def do_GET(self):
        TelegramFinto.chiamate.append(self.path)
        if self.path == f"/bot{TOKEN_FINTO}/getMe":
            corpo, codice = {"ok": True, "result": {"id": 7654321, "is_bot": True, "username": "AgenziaProvaBot"}}, 200
        else:
            corpo, codice = {"ok": False, "error_code": 401, "description": "Unauthorized"}, 401
        dati = json.dumps(corpo).encode()
        self.send_response(codice)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)

    def log_message(self, *argomenti):
        pass


@pytest.fixture
def con_telegram(mondo, monkeypatch, tmp_path):
    monkeypatch.setattr("motore.bot_windows.prepara_token", lambda token: None)
    """Sopra il mondo: Telegram finto, HOME temporaneo, Claude Code, launchctl e schtasks finti."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), TelegramFinto)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(bot, "API", f"http://127.0.0.1:{server.server_address[1]}")
    TelegramFinto.chiamate = []
    casa = tmp_path / "casa"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("USERPROFILE", str(casa))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("TELEGRAM_STATE_DIR", raising=False)
    monkeypatch.setattr(bot.segreti, "leggi", lambda nome: mondo.cassaforte.get(nome, ""))
    monkeypatch.setattr(bot, "programma", lambda nome: f"/bin/{nome}")
    stato = types.SimpleNamespace(plugin=[], caricato=False, comandi=[], accensioni=[])

    def esegui(argv, **opzioni):
        stato.comandi.append(([str(x) for x in argv], opzioni.get("cwd")))
        uscita, codice = "", 0
        if argv[1:3] == ["plugin", "list"]:
            uscita = json.dumps(stato.plugin)
        elif argv[1:3] == ["plugin", "install"]:
            stato.plugin = [{"id": bot.PLUGIN_TELEGRAM, "scope": "local", "enabled": True}]
        elif argv[1:3] == ["auth", "status"]:
            uscita = json.dumps({"loggedIn": True, "authMethod": "claude.ai", "loginExpiresAt": "2027-01-08T00:00:00Z"})
        elif argv[:2] in (["launchctl", "print"], ["schtasks", "/query"]):
            codice = 0 if stato.caricato else 113
        elif argv[:2] == ["launchctl", "bootstrap"] or argv[0] == "powershell.exe":
            stato.caricato = True
        return subprocess.CompletedProcess(argv, codice, uscita, "")

    def accendi(argv):
        # La persona risponde sì a «Ti fidi di questa cartella?»: Claude Code lo segna in ~/.claude.json.
        stato.accensioni.append(argv)
        a = agenzia.carica()
        (casa / ".claude.json").write_text(json.dumps({"projects": {
            str(a.telegram.cartella): {"hasTrustDialogAccepted": True}}}), encoding="utf-8")
        return 0

    monkeypatch.setattr(bot, "_esegui", esegui)
    monkeypatch.setattr(bot, "_interattivo", accendi)
    yield types.SimpleNamespace(**vars(mondo), casa=casa, stato=stato)
    server.shutdown()


def con_bot_la_prima_volta(mondo) -> Risposte:
    return Risposte("Agenzia di Prova", "Gorizia", str(mondo.lavoro), "", LOCATION, PIT, "s", "getrix", "", "s",
                    "pit-non-e-un-token", "9999999:" + "x" * 35, TOKEN_FINTO,  # forma sbagliata, 401, giusto
                    "Anna Prova=@anna", "Anna Prova=100000001, Luca Prova=100000002", "",  # responsabile: Invio
                    "s", "s")  # prima accensione, avvio automatico


@pytest.mark.skipif(sys.platform not in ("darwin", "win32"), reason="l'avvio automatico c'è su macOS e Windows")
def test_passo_telegram_la_prima_volta(con_telegram):
    domande = con_bot_la_prima_volta(con_telegram)
    voci = configura.configura(domande)

    assert con_telegram.cassaforte[bot.NOME_SEGRETO] == TOKEN_FINTO
    testo = agenzia.percorso().read_text(encoding="utf-8")
    assert TOKEN_FINTO not in testo and "[[ammessi]]" in testo
    a = agenzia.carica()
    assert [x.telegram_id for x in a.telegram.ammessi] == ["100000001", "100000002"]
    assert a.telegram.responsabile == "Anna Prova" and a.telegram.cartella == mondo_bot(con_telegram)
    assert any("non sembra un token" in m for m in domande.messaggi)
    assert any("Telegram non riconosce il token" in m for m in domande.messaggi)
    assert any("«Anna Prova=@anna» va scritto nome=numero" in m for m in domande.messaggi)
    assert any("@AgenziaProvaBot, token salvato cifrato" in m for m in domande.messaggi)
    assert not any("getUpdates" in c for c in TelegramFinto.chiamate)  # mai polling

    cartella = a.telegram.cartella
    assert (cartella / "CLAUDE.md").read_text(encoding="utf-8").startswith("# Bot Telegram di Agenzia di Prova")
    assert (cartella / "guardia.py").exists() and (cartella / "consegne").is_dir()
    accesso = json.loads((con_telegram.casa / ".claude" / "channels" / "telegram" / "access.json").read_text(encoding="utf-8"))
    assert accesso["allowFrom"] == ["100000001", "100000002"] and accesso["dmPolicy"] == "allowlist"
    installa = next(c for c in con_telegram.stato.comandi if c[0][1:3] == ["plugin", "install"])
    assert installa == (["/bin/claude", "plugin", "install", bot.PLUGIN_TELEGRAM, "--scope", "local"], str(cartella))
    assert len(con_telegram.stato.accensioni) == 1 and con_telegram.stato.caricato

    bot_voci = {v.nome: v.pronta for v in voci if v.nome.startswith("Bot")}
    assert bot_voci == {"Bot Telegram": True, "Bot: regole e guardia": True, "Bot: programmi": True,
                        "Bot: avvio automatico": True, "Bot: login di Claude": True}


def mondo_bot(con_telegram):
    return con_telegram.lavoro / "bot"


@pytest.mark.skipif(sys.platform not in ("darwin", "win32"), reason="l'avvio automatico c'è su macOS e Windows")
def test_passo_telegram_rilanciato_non_richiede_il_token_e_non_rifa_nulla(con_telegram):
    configura.configura(con_bot_la_prima_volta(con_telegram))
    prima = agenzia.percorso().read_text(encoding="utf-8")
    cartella = agenzia.carica().telegram.cartella
    file_prima = {p: p.read_bytes() for p in cartella.rglob("*") if p.is_file()}
    con_telegram.stato.comandi.clear()

    # nome, zone, lavoro, consegne, location, portali, ufficio, bot sì (Invio), ammessi, responsabile, avvio automatico
    domande = Risposte("", "", "", "", "", "", "", "", "", "", "")
    configura.configura(domande)

    assert not any("Token del bot" in d for d in domande.domande)
    assert not any("prima accensione" in d for d in domande.domande)
    assert agenzia.percorso().read_text(encoding="utf-8") == prima
    assert {p: p.read_bytes() for p in cartella.rglob("*") if p.is_file()} == file_prima
    fatti = [c[0][:3] for c in con_telegram.stato.comandi]
    assert ["/bin/claude", "plugin", "install"] not in fatti
    assert ["launchctl", "bootstrap"] not in [f[:2] for f in fatti]
    assert any("già installato" in m or "aggiornata" in m for m in domande.messaggi)


def test_passo_telegram_con_un_token_salvato_che_non_va_lo_richiede(con_telegram):
    con_telegram.cassaforte[bot.NOME_SEGRETO] = "9999999:" + "y" * 35
    domande = Risposte("s", TOKEN_FINTO, "Anna=1", "")
    sezioni = configura.passo_telegram(domande, {})
    assert con_telegram.cassaforte[bot.NOME_SEGRETO] == TOKEN_FINTO
    assert any("Il token salvato non va" in m for m in domande.messaggi)
    assert sezioni == {"telegram": {"responsabile": "Anna"}, "ammessi": [{"nome": "Anna", "telegram_id": "1"}]}


def test_passo_telegram_si_puo_saltare(con_telegram):
    assert configura.passo_telegram(Risposte("n"), {}) == {}
    assert TelegramFinto.chiamate == []


def test_tre_token_sbagliati_fermano(con_telegram):
    with pytest.raises(agenzia.ErroreConfigurazione, match="3 tentativi"):
        configura.passo_telegram(Risposte("s", "a", "b", "c"), {})
    assert bot.NOME_SEGRETO not in con_telegram.cassaforte
