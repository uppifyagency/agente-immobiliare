"""Il bot Telegram: i file generati da agenzia.toml, l'elenco degli ammessi, l'avvio automatico e l'accensione.

Nessun bot vero: niente polling, niente token veri. HOME è una cartella temporanea, i comandi esterni (launchctl,
schtasks, claude) passano da un registro finto.
"""
import json
import plistlib
import subprocess
import sys
import types
from pathlib import Path

import pytest

from motore import agenzia, bot
from tests.conftest import usa_agenzia


@pytest.fixture
def casa(monkeypatch, tmp_path):
    home = tmp_path / "casa"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("TELEGRAM_STATE_DIR", raising=False)
    return home


def con_bot(monkeypatch, casa: Path, **altro) -> agenzia.Agenzia:
    usa_agenzia(monkeypatch, casa / "lavoro",
                telegram={"responsabile": "Anna Prova"},
                ammessi=[{"nome": "Anna Prova", "telegram_id": "100000001"},
                         {"nome": "Luca Prova", "telegram_id": "100000002"}], **altro)
    return agenzia.carica()


class Comandi:
    """Registra i comandi esterni e risponde come launchctl e schtasks: caricato dopo bootstrap, tolto dopo bootout."""

    def __init__(self):
        self.fatti: list[list[str]] = []
        self.caricato = False

    def __call__(self, argv, **opzioni):
        self.fatti.append([str(x) for x in argv])
        codice = 0
        if argv[:2] == ["launchctl", "print"] or argv[:2] == ["schtasks", "/query"]:
            codice = 0 if self.caricato else 113
        elif argv[:2] == ["launchctl", "bootstrap"] or argv[0] == "powershell.exe":
            self.caricato = True
        elif argv[:2] == ["launchctl", "bootout"]:
            codice, self.caricato = (0 if self.caricato else 3), False
        return subprocess.CompletedProcess(argv, codice, "", "")


# --- agenzia.toml ---

def test_telegram_in_agenzia_toml(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    assert a.telegram.cartella == casa / "lavoro" / "bot" and a.telegram.consegne == casa / "lavoro" / "bot" / "consegne"
    assert [(x.nome, x.telegram_id) for x in a.telegram.ammessi] == [("Anna Prova", "100000001"),
                                                                      ("Luca Prova", "100000002")]


@pytest.mark.parametrize("sezioni,errore", [
    ({"telegram": {}}, r"senza \[\[ammessi\]\]"),
    ({"ammessi": [{"nome": "A", "telegram_id": "1"}]}, r"manca la sezione \[telegram\]"),
    ({"telegram": {}, "ammessi": [{"nome": "A", "telegram_id": "@anna"}]}, "solo cifre"),
    ({"telegram": {"cartella": "bot"}, "ammessi": [{"nome": "A", "telegram_id": "1"}]}, "percorso completo"),
    ({"telegram": {"token": "x"}, "ammessi": [{"nome": "A", "telegram_id": "1"}]}, "chiave sconosciuta telegram.token"),
])
def test_telegram_scritto_male_dice_cosa_correggere(sezioni, errore):
    dati = {"agenzia": {"nome": "X", "zone": []}, "delera": {"location_id": "loc"}, **sezioni}
    with pytest.raises(agenzia.ErroreConfigurazione, match=errore):
        agenzia.da_dizionario(dati)


# --- file della cartella del bot ---

def test_claude_md_dice_chi_scrive_cosa_fa_e_dove_vanno_i_file(monkeypatch, casa):
    a = con_bot(monkeypatch, casa, tavolare={"ufficio": "Gorizia", "persona_spid": "Anna Prova"})
    testo = bot.claude_md(a)
    assert testo.startswith("# Bot Telegram di Agenzia di Prova")
    assert "Ti scrivono da Telegram Anna Prova e Luca Prova" in testo and "Lavorate su Gorizia." in testo
    assert "chiedi di passare da Anna Prova" in testo and "li fa Anna Prova al computer" in testo
    assert "`annunci` per preparare gli annunci su getrix, idealista" in testo and "ufficio di Gorizia" in testo
    assert "tranne eliminare" in testo and "chiede ✅ sui telefoni" in testo
    assert testo.count(str(a.telegram.consegne)) == 2 and "max 50 MB" in testo


def test_claude_md_senza_tavolare_non_lo_nomina(monkeypatch, casa):
    assert "`tavolare`" not in bot.claude_md(con_bot(monkeypatch, casa))


def test_settings_accende_telegram_la_guardia_e_i_divieti(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    s = bot.impostazioni(a, "/usr/bin/python3", "darwin")
    assert s["enabledPlugins"] == {"telegram@claude-plugins-official": True}
    assert s["permissions"]["defaultMode"] == "auto"
    gancio = s["hooks"]["PreToolUse"][0]
    assert gancio["matcher"] == "*" and gancio["hooks"][0]["command"] == \
        f'"/usr/bin/python3" "{a.telegram.cartella / "guardia.py"}"'
    deny = s["permissions"]["deny"]
    bot_regola = "/" + str(a.telegram.cartella)
    assert f"Edit({bot_regola}/*.*)" in deny and f"Edit({bot_regola}/.claude/**)" in deny
    assert not any("consegne" in r for r in deny) and "Bash(rm *)" in deny
    assert f"Edit(/{casa}/.claude.json)" in deny and f"Read(/{casa}/.claude/channels/telegram/.env)" in deny
    assert f"Edit(/{agenzia.percorso().resolve()})" in deny


def test_settings_su_windows_usa_powershell_e_percorsi_con_la_lettera(monkeypatch, casa):
    s = bot.impostazioni(con_bot(monkeypatch, casa), "python", "win32")
    assert "PowerShell(Remove-Item *)" in s["permissions"]["deny"] and "Bash(rm *)" in s["permissions"]["deny"]
    assert bot.regola(Path(r"C:\Users\agente\bot")) == "//c/Users/agente/bot"


def test_avvia_sh_ha_percorsi_veri_e_bash_lo_legge(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    nome, testo = bot.lanciatore(a, "/usr/bin/python3", "darwin")
    assert nome == "avvia.sh" and "{{" not in testo
    assert f"BOT='{a.telegram.cartella}'" in testo and f"cd '{bot.PLUGIN}'" in testo
    assert f"export AGENTE_IMMOBILIARE_AGENZIA='{agenzia.percorso().resolve()}'" in testo
    assert "'/usr/bin/python3' -m motore.bot avvia" in testo and bot.ETICHETTA in testo
    assert "setup-token" in testo and "CLAUDE_CODE_OAUTH_TOKEN=" not in testo
    file = casa / "avvia.sh"
    file.write_text(testo, encoding="utf-8")
    assert subprocess.run(["bash", "-n", str(file)]).returncode == 0


def test_avvia_ps1_ha_percorsi_veri_tra_apici(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    nome, testo = bot.lanciatore(a, r"C:\Programmi\Python 3.12\python.exe", "win32")
    assert nome == "avvia.ps1" and "{{" not in testo
    assert r"& 'C:\Programmi\Python 3.12\python.exe' -m motore.bot avvia" in testo
    assert f"$bot = '{a.telegram.cartella}'" in testo and f"$env:AGENTE_IMMOBILIARE_AGENZIA = '" in testo
    assert "taskkill" not in testo and "motore.bot autonomo" in testo and bot.ATTIVITA in testo
    assert bot._ps("l'agenzia") == "'l''agenzia'"


def test_prepara_scrive_tutto_e_rilanciata_non_cambia_nulla(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    cambiati = bot.prepara(a, "/usr/bin/python3", "darwin")
    t = a.telegram
    assert set(cambiati) == {"CLAUDE.md", ".claude/settings.json", "guardia.py", "guardia.json", "avvia.sh",
                             str(casa / ".claude" / "channels" / "telegram" / "access.json")}
    assert t.consegne.is_dir() and (t.cartella / "avvia.sh").stat().st_mode & 0o111
    guardia = json.loads((t.cartella / "guardia.json").read_text(encoding="utf-8"))
    assert guardia["bot"] == str(t.cartella) and str(bot.file_plist()) in guardia["protetti"]
    assert bot.prepara(a, "/usr/bin/python3", "darwin") == []


def test_la_guardia_generata_protegge_la_cartella_vera(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    bot.prepara(a, sys.executable, "darwin")

    def decide(file):
        evento = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(file)}})
        out = subprocess.run([sys.executable, str(a.telegram.cartella / "guardia.py")], input=evento,
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else None

    assert decide(a.telegram.cartella / "CLAUDE.md") == "deny"
    assert decide(agenzia.percorso()) == "deny"
    assert decide(a.telegram.consegne / "foglio.xlsx") is None


def test_access_json_tiene_le_richieste_in_sospeso_e_segue_agenzia_toml(monkeypatch, casa):
    stato = casa / ".claude" / "channels" / "telegram"
    stato.mkdir(parents=True)
    (stato / "access.json").write_text(json.dumps({
        "dmPolicy": "pairing", "allowFrom": ["999"], "groups": {"-100": {}}, "pending": {"abc": {"senderId": "5"}},
        "ackReaction": "👍", "textChunkLimit": 3000}), encoding="utf-8")
    a = con_bot(monkeypatch, casa)
    assert bot.scrivi_accesso(a.telegram) is True
    dati = json.loads((stato / "access.json").read_text(encoding="utf-8"))
    assert dati == {"dmPolicy": "allowlist", "allowFrom": ["100000001", "100000002"], "groups": {},
                    "pending": {"abc": {"senderId": "5"}}, "ackReaction": "👍", "textChunkLimit": 3000}
    assert (stato / "access.json").stat().st_mode & 0o777 == 0o600
    assert bot.scrivi_accesso(a.telegram) is False


# --- avvio automatico ---

def test_launchagent_si_installa_una_volta_e_si_ricarica_solo_se_cambia(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    comandi = Comandi()
    monkeypatch.setattr(bot, "_esegui", comandi)
    assert bot.installa_avvio(a, "darwin").startswith("installato e acceso")
    file = casa / "Library" / "LaunchAgents" / f"{bot.ETICHETTA}.plist"
    dati = plistlib.loads(file.read_bytes())
    assert dati["ProgramArguments"] == ["/bin/bash", str(a.telegram.cartella / "avvia.sh")]
    assert dati["RunAtLoad"] and dati["KeepAlive"] and dati["ThrottleInterval"] == 300
    assert ["launchctl", "bootstrap", f"gui/{bot.os.getuid()}", str(file)] in comandi.fatti

    comandi.fatti.clear()
    assert bot.installa_avvio(a, "darwin").startswith("già installato")
    assert not any(c[1] in ("bootstrap", "bootout") for c in comandi.fatti)

    file.write_bytes(b"vecchio")
    assert bot.installa_avvio(a, "darwin").startswith("installato e acceso")
    assert file.read_bytes() == bot.plist(a)

    bot.togli_avvio("darwin")
    assert not file.exists() and not comandi.caricato


def test_attivita_di_windows_al_boot_e_ogni_5_minuti_un_giro_alla_volta(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    comandi = Comandi()
    monkeypatch.setattr(bot, "_esegui", comandi)
    monkeypatch.setattr(bot.segreti, "leggi", lambda nome: "prova")
    monkeypatch.setattr("motore.bot_windows.prepara_token", lambda token: None)
    assert "registrata" in bot.installa_avvio(a, "win32")
    comando = comandi.fatti[-1][-1]
    for pezzo in ("-AtStartup", "-RepetitionInterval (New-TimeSpan -Minutes 5)", "-MultipleInstances IgnoreNew",
                  "-LogonType S4U", f"-TaskName '{bot.ATTIVITA}'", "-Force", "-Autonomo", "-RestartCount 3",
                  f'-File "{a.telegram.cartella / "avvia.ps1"}"'):
        assert pezzo in comando
    assert "aggiornata" in bot.installa_avvio(a, "win32")


# --- accensione ---

@pytest.fixture
def accensione(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    cassaforte = {bot.NOME_SEGRETO: "7654321:" + "x" * 35}
    monkeypatch.setattr(bot.segreti, "leggi", lambda nome: cassaforte.get(nome, ""))
    monkeypatch.setattr(bot, "programma", lambda nome: f"/bin/{nome}")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "token-di-setup")
    lanci = []
    monkeypatch.setattr(bot.subprocess, "call", lambda argv, **o: lanci.append((argv, o)) or 0)
    monkeypatch.setattr(bot, "_in_terminale_finto", lambda argv, cartella, ambiente: lanci.append(
        (argv, {"cwd": cartella, "env": ambiente, "pty": True})) or 0)
    return types.SimpleNamespace(agenzia=a, cassaforte=cassaforte, lanci=lanci)


def test_avvia_passa_il_token_solo_nell_ambiente_e_toglie_il_token_di_setup(accensione, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    assert bot.avvia() == 0
    argv, opzioni = accensione.lanci[0]
    assert argv == ["/bin/claude", "--channels", "plugin:telegram@claude-plugins-official", "--plugin-dir",
                    str(bot.PLUGIN)]
    assert opzioni["cwd"] == accensione.agenzia.telegram.cartella
    assert opzioni["env"]["TELEGRAM_BOT_TOKEN"] == accensione.cassaforte[bot.NOME_SEGRETO]
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in opzioni["env"]


@pytest.mark.skipif(sys.platform == "win32", reason="il terminale finto serve solo sotto launchd")
def test_avvia_senza_terminale_apre_un_terminale_finto(accensione, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    assert bot.avvia() == 0
    assert accensione.lanci[0][1]["pty"] and accensione.lanci[0][1]["env"]["TERM"]


def test_avvia_senza_token_si_ferma_prima_di_claude(accensione, capsys):
    accensione.cassaforte.clear()
    assert bot.avvia() == bot.SENZA_TOKEN
    assert accensione.lanci == [] and "configurazione guidata" in capsys.readouterr().out


def test_il_terminale_finto_riporta_le_righe_e_il_codice(tmp_path, capsys):
    if sys.platform == "win32":
        pytest.skip("pty")
    codice = bot._in_terminale_finto([sys.executable, "-c", "import os,sys,select;"
                                      "print('tty', os.isatty(0), os.get_terminal_size(0).columns);"
                                      "print('aspetta', select.select([0],[],[],1.0)[0] == []); sys.exit(7)"],
                                     tmp_path, dict(bot.os.environ))
    uscita = capsys.readouterr().out
    assert codice == 7 and "tty True 160" in uscita and "aspetta True" in uscita


# --- prerequisiti e stato ---

def test_cartella_accettata_legge_claude_json(monkeypatch, casa):
    a = con_bot(monkeypatch, casa)
    assert not bot.cartella_accettata(a.telegram.cartella)
    (casa / ".claude.json").write_text(json.dumps({"projects": {
        str(a.telegram.cartella): {"hasTrustDialogAccepted": True}}}), encoding="utf-8")
    assert bot.cartella_accettata(a.telegram.cartella)


def test_plugin_acceso_per_tutti_si_riconosce(monkeypatch, casa):
    monkeypatch.setattr(bot, "programma", lambda nome: "/bin/claude")
    risposta = [{"id": "altro@x", "scope": "user", "enabled": True},
                {"id": bot.PLUGIN_TELEGRAM, "scope": "user", "enabled": True}]
    monkeypatch.setattr(bot, "_esegui", lambda argv, **o: subprocess.CompletedProcess(argv, 0, json.dumps(risposta), ""))
    installazioni = bot.plugin_telegram(casa)
    assert len(installazioni) == 1 and bot.acceso_per_tutti(installazioni)
    assert not bot.acceso_per_tutti([{"id": bot.PLUGIN_TELEGRAM, "scope": "local", "enabled": True}])


@pytest.mark.parametrize("risposta,pronto,parola", [
    ({"loggedIn": True, "authMethod": "claude.ai", "loginExpiresAt": "2027-01-08T00:30:24Z"}, True, "2027-01-08"),
    ({"loggedIn": True, "authMethod": "oauth_token", "loginExpiresAt": None}, False, "setup-token"),
    ({"loggedIn": False}, False, "auth login"),
])
def test_login_di_claude(monkeypatch, risposta, pronto, parola):
    visti = []
    monkeypatch.setattr(bot, "programma", lambda nome: "/bin/claude")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "x")
    monkeypatch.setattr(bot, "_esegui", lambda argv, **o: visti.append(o["env"]) or
                        subprocess.CompletedProcess(argv, 0, json.dumps(risposta), ""))
    esito = bot.login_claude()
    assert esito[0] is pronto and parola in " ".join(esito[1:])
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in visti[0]


def test_nome_del_bot_rifiuta_un_token_senza_la_forma_giusta():
    with pytest.raises(bot.ErroreBot, match="BotFather"):
        bot.nome_del_bot("pit-123")


def test_senza_telegram_lo_stato_dice_non_usato(monkeypatch, casa):
    usa_agenzia(monkeypatch, casa / "lavoro")
    assert bot.stato(agenzia.carica()) == [("Bot Telegram", True,
                                            "non usato (nessuna sezione [telegram] in agenzia.toml)", "")]
