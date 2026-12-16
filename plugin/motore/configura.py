"""Configurazione guidata dell'agenzia: chiede i dati, prova ogni voce e scrive agenzia.toml.

    python -m motore.configura              # dalla cartella del plugin: domande, prove, scrittura
    python -m motore.configura --controlla  # solo le prove, nessuna domanda e nessuna scrittura (skill benvenuto)
    python -m motore.configura --controlla --json

Per una persona non tecnica: ogni domanda propone il valore di prima (Invio lo tiene), il PIT di Delera si scrive
senza che compaia sullo schermo e va cifrato in `segreti` (Portachiavi su macOS, DPAPI su Windows), mai nel file.
Rilanciarla corregge senza rifare quello che va già: il PIT che funziona non si richiede, l'oggetto Immobile completo
non si ricrea, il ponte installato non si riscrive.

Voci provate: cartelle (si scrive davvero), Delera (la location risponde con il PIT), mappa del CRM (utenti, pipeline,
campi: registrata in <cartella di lavoro>/delera-mappa.json, utenti in agenzia.toml), oggetto Immobile con i campi
degli annunci, ponte con Chrome (installa_ponte), token del Tavolare se l'ufficio è configurato, bot Telegram (token
da BotFather cifrato come il PIT, persone ammesse in agenzia.toml, cartella del bot, plugin Telegram, avvio automatico).
"""
import argparse
import getpass
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from . import agenzia, bot, delera
from .portali import browser, segreti, tavolare

PLUGIN = Path(__file__).resolve().parents[1]
TENTATIVI_PIT = 3


@dataclass
class Voce:
    nome: str
    pronta: bool
    dettaglio: str
    cosa_fare: str = ""


class Domande:
    """Le domande nel terminale. I test ne passano una versione con le risposte già scritte."""

    def testo(self, domanda: str, predefinito: str = "") -> str:
        coda = f" [{predefinito}]" if predefinito else ""
        risposta = input(f"{domanda}{coda}: ").strip()
        return risposta or predefinito

    def segreto(self, domanda: str) -> str:
        return getpass.getpass(f"{domanda} (non si vede mentre scrivi): ").strip()

    def si(self, domanda: str, predefinito: bool = True) -> bool:
        risposta = input(f"{domanda} [{'S/n' if predefinito else 's/N'}]: ").strip().lower()
        return predefinito if not risposta else risposta.startswith(("s", "y"))

    def di(self, messaggio: str) -> None:
        print(messaggio)


# --- prove, una per voce: le usa sia la configurazione sia --controlla ---

def prova_cartella(nome: str, cartella: Path) -> Voce:
    try:
        cartella.mkdir(parents=True, exist_ok=True)
        sonda = cartella / ".prova-scrittura"
        sonda.write_text("ok", encoding="utf-8")
        sonda.unlink()
    except OSError as errore:
        return Voce(nome, False, f"{cartella}: {errore}", "scegli una cartella in cui il tuo utente può scrivere")
    return Voce(nome, True, str(cartella))


def prova_delera(location: str) -> tuple[Voce, delera.Delera | None]:
    token = segreti.leggi(delera.NOME_SEGRETO)
    if not token:
        return Voce("Delera", False, "PIT non salvato su questo computer", "rilancia la configurazione guidata"), None
    d = delera.Delera(token, location)
    try:
        nome = delera.location(d)["nome"]
    except delera.ErroreDelera as errore:
        return Voce("Delera", False, str(errore), "controlla PIT e id della location nella configurazione guidata"), None
    return Voce("Delera", True, f"location «{nome}» ({location})"), d


def prova_immobile(d: delera.Delera) -> Voce:
    stato = delera.stato_immobile(d)
    mancano = (["l'oggetto"] if not stato["oggetto"] else []) + stato["campi_mancanti"] + stato["collegamenti_mancanti"]
    if mancano:
        return Voce("Oggetto Immobile", False, "mancano: " + ", ".join(mancano),
                    "rilancia la configurazione guidata e rispondi sì a «Creo quello che manca»")
    return Voce("Oggetto Immobile", True, f"{len(delera.CAMPI_IMMOBILE) + 1} campi e {len(delera.COLLEGAMENTI)} collegamenti")


def prova_ponte() -> Voce:
    stato = browser.stato_ponte()
    if stato["ponte"] == "funziona" and stato.get("script_utente") == "acceso":
        return Voce("Ponte con Chrome", True, f"Chrome {stato.get('chrome', '')}".strip())
    cosa = stato.get("script_utente") if stato["ponte"] == "funziona" else stato["ponte"]
    from .portali import host
    return Voce("Ponte con Chrome", False, cosa,
                f"in Chrome apri chrome://extensions, accendi Modalità sviluppatore, «Carica estensione non "
                f"pacchettizzata» dalla cartella {host.cartella() / 'estensione'}, poi in Dettagli accendi «Consenti "
                f"script utente»")


def prova_tavolare(t: agenzia.Tavolare | None) -> Voce:
    if t is None:
        return Voce("Tavolare", True, "non usato (nessun ufficio tavolare in agenzia.toml)")
    jwt = tavolare.salvato()
    if jwt and tavolare.valido(jwt, time.time()):
        return Voce("Tavolare", True, f"ufficio {t.ufficio}, accesso valido fino al {tavolare._quando(tavolare.scadenza(jwt))}")
    return Voce("Tavolare", False, f"ufficio {t.ufficio}, nessun accesso valido salvato",
                f"{t.persona_spid} fa il login SPID nel Chrome dell'agenzia, poi `python -m motore.portali.tavolare salva`")


def controlla() -> list[Voce]:
    """Tutte le voci, senza domande e senza scrivere nulla fuori dalla sonda di scrittura delle cartelle."""
    try:
        a = agenzia.carica()
    except agenzia.ErroreConfigurazione as errore:
        return [Voce("Configurazione", False, str(errore), f"lancia `{agenzia.COMANDO_CONFIGURA}`"), prova_ponte()]
    voci = [Voce("Configurazione", True, f"{a.nome}, zone: {', '.join(a.zone) or 'nessuna'}"),
            prova_cartella("Cartella di lavoro", a.cartella_lavoro),
            prova_cartella("Cartella consegne", a.cartella_consegne)]
    voce, d = prova_delera(a.delera_location)
    voci.append(voce)
    if d is not None:
        voci.append(prova_immobile(d))
    voci.append(Voce("Portali degli annunci", bool(a.portali_annunci), ", ".join(a.portali_annunci) or "nessuno",
                     "" if a.portali_annunci else "rilancia la configurazione guidata e scegli i portali"))
    voci += [prova_ponte(), prova_tavolare(a.tavolare)]
    voci += [Voce(*v) for v in bot.stato(a)]
    return voci


# --- configurazione guidata ---

def _ammessi(testo: str) -> tuple[list[dict], str]:
    """«Anna Rossi=123456789, Luca=987654321» -> righe di [[ammessi]], oppure l'errore da mostrare."""
    righe = []
    for parte in _elenco(testo):
        nome, _, numero = parte.rpartition("=")
        nome, numero = nome.strip(), numero.strip()
        if not nome or not numero.isdigit():
            return [], f"«{parte}» va scritto nome=numero, per esempio Anna Rossi=123456789 (il numero lo dà @userinfobot)"
        righe.append({"nome": nome, "telegram_id": numero})
    if not righe:
        return [], "serve almeno una persona: senza nessuno nell'elenco il bot non risponde a nessuno"
    return righe, ""


def _token_telegram(domande: Domande) -> None:
    """Il token che funziona già non si richiede. Quello nuovo si prova con getMe e si salva cifrato."""
    salvato = segreti.leggi(bot.NOME_SEGRETO)
    if salvato:
        try:
            domande.di(f"  Bot: @{bot.nome_del_bot(salvato)}, token già salvato")
            return
        except bot.ErroreBot as errore:
            domande.di(f"  Il token salvato non va: {errore}")
    for _ in range(TENTATIVI_PIT):
        token = domande.segreto("Token del bot (in Telegram, @BotFather > /newbot, oppure /mybots > API Token)")
        if not token:
            continue
        try:
            nome = bot.nome_del_bot(token)
        except bot.ErroreBot as errore:
            domande.di(f"  {errore}")
            continue
        segreti.salva(bot.NOME_SEGRETO, token)
        domande.di(f"  Bot: @{nome}, token salvato cifrato su questo computer")
        return
    raise agenzia.ErroreConfigurazione(
        f"Telegram non ha accettato il token dopo {TENTATIVI_PIT} tentativi: copialo di nuovo da @BotFather e rilancia")


def passo_telegram(domande: Domande, prima: dict) -> dict:
    """Le sezioni [telegram] e [[ammessi]] di agenzia.toml, o {} se l'agenzia non usa il bot."""
    sezione = prima.get("telegram") if isinstance(prima.get("telegram"), dict) else None
    if not domande.si("Bot Telegram dell'agenzia (vi scrivete con l'agente da Telegram): lo usate?", sezione is not None):
        return {}
    _token_telegram(domande)
    ammessi_prima = prima.get("ammessi") if isinstance(prima.get("ammessi"), list) else []
    ammessi_prima = [r for r in ammessi_prima if isinstance(r, dict)]
    proposta = ", ".join(f"{r.get('nome', '')}={r.get('telegram_id', '')}" for r in ammessi_prima)
    while True:
        ammessi, errore = _ammessi(domande.testo(
            "Chi può scrivere al bot: nome=numero Telegram, separati da virgola (il numero lo dà @userinfobot)", proposta))
        if not errore:
            break
        domande.di(f"  {errore}")
    responsabile = ""
    while not responsabile:
        responsabile = domande.testo("Chi fa dal computer quello che il bot non fa (cancellare file, impostazioni)",
                                     (sezione or {}).get("responsabile") or ammessi[0]["nome"])
    nuova = {"responsabile": responsabile}
    if sezione and sezione.get("cartella"):
        nuova = {"cartella": sezione["cartella"], **nuova}
    return {"telegram": nuova, "ammessi": ammessi}


def installa_bot(domande: Domande, a: agenzia.Agenzia) -> None:
    """Cartella del bot, elenco degli ammessi, plugin Telegram, prima accensione, avvio automatico. Rilanciata non
    rifà quello che va: file uguali non si riscrivono, plugin e avvio già installati restano."""
    t = a.telegram
    cambiati = bot.prepara(a)
    domande.di(f"Bot: cartella {t.cartella}, " + (f"scritti {', '.join(cambiati)}" if cambiati else "già a posto"))
    if sys.platform not in ("win32", "darwin"):
        domande.di("Bot: l'avvio automatico c'è solo su macOS e Windows")
        return
    mancano = [n for n in ("claude", "bun") if not bot.programma(n)]
    if mancano:
        domande.di(f"Bot: manca {', '.join(mancano)}: {bot._cosa_installare(mancano, sys.platform)}")
        return
    installazioni = bot.plugin_telegram(t.cartella)
    if not installazioni:
        bot.installa_plugin_telegram(t.cartella)
        domande.di("Bot: plugin Telegram installato, acceso solo nella cartella del bot")
    elif bot.acceso_per_tutti(installazioni):
        domande.di(f"Bot: attenzione, il plugin Telegram è acceso per tutte le sessioni di Claude: ognuna accenderebbe "
                   f"un poller. Spegnilo con `claude plugin disable {bot.PLUGIN_TELEGRAM} --scope user`")
    if not bot.cartella_accettata(t.cartella) and not bot.avvio_installato():
        if not domande.si("Bot: prima accensione qui, per rispondere sì a «Ti fidi di questa cartella?» di Claude Code; "
                          "quando il bot risponde su Telegram chiudilo con /exit. La faccio?"):
            domande.di("Bot: senza la prima accensione l'avvio automatico resterebbe fermo su quella domanda. "
                       "Rilancia la configurazione quando puoi.")
            return
        bot.accendi_qui(a)
    if sys.platform == "win32":
        domande.di("Per partire senza desktop salvo una copia del token Telegram cifrata per questo PC. "
                   "Solo il tuo account ha accesso al file. Chi ne ottiene una copia sul PC può decifrarla.")
    quando = "all’accensione, anche senza desktop" if sys.platform == "win32" else "all’accesso al computer"
    if domande.si(f"Bot: installo l'avvio automatico ({quando}, e riparte da solo)?"):
        domande.di("Bot: avvio automatico " + bot.installa_avvio(a))

def _elenco(testo: str) -> list[str]:
    return [p.strip() for p in testo.replace(";", ",").split(",") if p.strip()]


def _accesso_delera(domande: Domande, prima: str) -> tuple[str, delera.Delera]:
    """Location e PIT che funzionano insieme. Il PIT già salvato che funziona non si richiede."""
    location = domande.testo("Id della location Delera (Impostazioni > Profilo dell'attività > Location ID)", prima)
    for _ in range(TENTATIVI_PIT):
        voce, d = prova_delera(location)
        if d is not None:
            domande.di(f"  Delera: {voce.dettaglio}")
            return location, d
        if segreti.leggi(delera.NOME_SEGRETO):
            domande.di(f"  Delera non accetta il PIT salvato: {voce.dettaglio}")
        token = domande.segreto("PIT di Delera (Impostazioni > Integrazioni private, inizia con pit-)")
        if not token:
            continue
        prova = delera.Delera(token, location)
        try:
            nome = delera.location(prova)["nome"]
        except delera.ErroreDelera as errore:
            domande.di(f"  Delera ha rifiutato: {errore}")
            if not domande.si("  Il PIT è giusto e vuoi cambiare l'id della location?", False):
                continue
            location = domande.testo("Id della location Delera", location)
            continue
        segreti.salva(delera.NOME_SEGRETO, token)
        domande.di(f"  Delera: location «{nome}», PIT salvato cifrato su questo computer")
        return location, prova
    raise agenzia.ErroreConfigurazione(
        f"Delera non ha accettato il PIT dopo {TENTATIVI_PIT} tentativi: controlla in Delera che l'integrazione privata "
        "abbia gli accessi a contatti, opportunità, oggetti, campi e calendari, poi rilancia")


def configura(domande: Domande) -> list[Voce]:
    prima = agenzia.leggi_grezzo()
    sez = lambda nome: prima.get(nome) if isinstance(prima.get(nome), dict) else {}  # noqa: E731
    domande.di(f"Configurazione dell'agenzia in {agenzia.percorso()}. Invio tiene il valore tra parentesi.\n")

    nome = ""
    while not nome:
        nome = domande.testo("Nome dell'agenzia", sez("agenzia").get("nome", ""))
    zone_prima = sez("agenzia").get("zone", [])
    zone = _elenco(domande.testo("Città e zone in cui lavorate, separate da virgola",
                                 ", ".join(zone_prima) if isinstance(zone_prima, list) else str(zone_prima)))

    while True:
        lavoro = domande.testo("Cartella di lavoro (ricerche, Tavolare, annunci)",
                               sez("cartelle").get("lavoro", "~/agente-immobiliare"))
        voce = prova_cartella("Cartella di lavoro", Path(lavoro).expanduser())
        if voce.pronta:
            break
        domande.di(f"  {voce.dettaglio}: {voce.cosa_fare}")
    while True:
        consegne = domande.testo("Cartella consegne (i file da mandare o caricare su Drive)",
                                 sez("cartelle").get("consegne", str(Path(lavoro) / "consegne")))
        voce = prova_cartella("Cartella consegne", Path(consegne).expanduser())
        if voce.pronta:
            break
        domande.di(f"  {voce.dettaglio}: {voce.cosa_fare}")

    location, d = _accesso_delera(domande, sez("delera").get("location_id", ""))
    mappa = delera.mappa(d)
    file_mappa = Path(lavoro).expanduser() / "delera-mappa.json"
    file_mappa.write_text(json.dumps(mappa, ensure_ascii=False, indent=1), encoding="utf-8")
    domande.di(f"  Mappa del CRM: {len(mappa['utenti'])} utenti, {len(mappa['pipeline'])} pipeline, "
               f"{len(mappa['campi_contatto'])} campi dei contatti, registrata in {file_mappa}")
    utenti = [{"nome": u["nome"] or u["id"], "delera_id": u["id"],
               "ruolo": "amministratore" if u.get("ruolo") == "admin" else "agente"} for u in mappa["utenti"]]

    voce = prova_immobile(d)
    if voce.pronta:
        domande.di(f"  Oggetto Immobile: {voce.dettaglio}")
    elif domande.si(f"  Oggetto Immobile di Delera: {voce.dettaglio}. Creo quello che manca? (non tocca i dati)"):
        fatto = delera.prepara_immobile(d)
        domande.di(f"  Creati: {', '.join(fatto)}")

    while True:
        portali_prima = sez("annunci").get("portali", agenzia.PORTALI_ANNUNCI)
        portali = _elenco(domande.testo(f"Portali degli annunci che usate ({', '.join(agenzia.PORTALI_ANNUNCI)})",
                                        ", ".join(portali_prima) if isinstance(portali_prima, (list, tuple))
                                        else str(portali_prima)).lower())
        sconosciuti = [p for p in portali if p not in agenzia.PORTALI_ANNUNCI]
        if not sconosciuti:
            break
        domande.di(f"  Non conosco {', '.join(sconosciuti)}: scegli fra {', '.join(agenzia.PORTALI_ANNUNCI)}")

    from .portali.giornale import UFFICI
    while True:
        ufficio = domande.testo(f"Ufficio tavolare ({', '.join(UFFICI)}; vuoto se non usate il Tavolare)",
                                sez("tavolare").get("ufficio", ""))
        if not ufficio or any(u.lower() == ufficio.lower() for u in UFFICI):
            break
        domande.di(f"  «{ufficio}» non è un ufficio tavolare")
    dati = {"agenzia": {"nome": nome, "zone": zone}, "cartelle": {"lavoro": lavoro, "consegne": consegne},
            "delera": {"location_id": location}, "utenti": utenti, "annunci": {"portali": portali}}
    if ufficio:
        spid = ""
        while not spid:
            spid = domande.testo("Chi fa il login SPID per il Tavolare (nome e cognome)",
                                 sez("tavolare").get("persona_spid", ""))
        dati["tavolare"] = {"ufficio": ufficio, "persona_spid": spid}
    dati.update(passo_telegram(domande, prima))

    scritta = agenzia.scrivi(dati)
    domande.di(f"\nScritto {agenzia.percorso()}: {scritta.nome}, {len(scritta.utenti)} utenti.")

    if sys.platform in ("win32", "darwin"):
        sys.path.insert(0, str(PLUGIN))
        import installa_ponte
        cambiati = installa_ponte.installa()
        domande.di("Ponte con Chrome: " + ("installato" if cambiati else "già installato"))
    if scritta.telegram:
        installa_bot(domande, scritta)
    return controlla()


def stampa(voci: list[Voce], come_json: bool) -> None:
    if come_json:
        print(json.dumps([asdict(v) for v in voci], ensure_ascii=False, indent=1))
        return
    print("\n| Voce | Esito | Dettaglio | Cosa fare |\n|---|---|---|---|")
    for v in voci:
        print(f"| {v.nome} | {'pronta' if v.pronta else 'manca'} | {v.dettaglio} | {v.cosa_fare} |")
    mancano = sum(not v.pronta for v in voci)
    print("\nTutto pronto." if not mancano else f"\nMancano {mancano} voci.")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m motore.configura", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--controlla", action="store_true", help="solo le prove, senza domande e senza scrivere")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        voci = controlla() if a.controlla else configura(Domande())
    except (agenzia.ErroreConfigurazione, delera.ErroreDelera, segreti.ErroreSegreti, bot.ErroreBot) as errore:
        print(f"Fermato: {errore}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nInterrotta: agenzia.toml non è cambiato. Rilanciala quando vuoi: riparte dalle voci che mancano.", file=sys.stderr)
        return 130
    stampa(voci, a.json)
    return 0 if all(v.pronta for v in voci) else 1


if __name__ == "__main__":
    sys.exit(main())
