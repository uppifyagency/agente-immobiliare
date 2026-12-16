"""Giro settimanale del Tavolare. Eseguire da plugin/ con python -m motore.giro."""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

from motore import agenzia, bot
from motore.portali import giornale, tavolare, segreti
from motore.portali.foglio_pignoramenti import modello_predefinito, scrivi
from . import proprieta_settimana as prop, registro_unico, unisci_pignoramenti


def invia(ids, testo):
    if not ids:
        return
    token = segreti.leggi(bot.NOME_SEGRETO)
    if not token:
        raise RuntimeError("Configurare prima Telegram")
    for chat in ids:
        corpo = json.dumps({"chat_id": chat, "text": testo[:3900]}).encode()
        richiesta = Request(f"https://api.telegram.org/bot{token}/sendMessage", corpo,
                            {"Content-Type": "application/json"})
        try:
            with urlopen(richiesta, timeout=30) as risposta:
                if not json.load(risposta)["ok"]:
                    raise ValueError
        except Exception:
            raise RuntimeError("Invio Telegram non riuscito") from None


def accesso():
    try:
        with tavolare.Scheda() as scheda:
            tavolare.entra(scheda)
        return True
    except tavolare.TokenScaduto:
        return False
    except tavolare.ErrorePortale as errore:
        if "non risulta collegato" in str(errore):
            return False
        raise


def attendi(ids, simula=False):
    if not simula and accesso():
        return
    if not simula:
        time.sleep(120)
    if not simula and accesso():
        return
    if not ids:
        raise RuntimeError("Accesso scaduto, serve SPID")
    invia(ids, ("[Simulazione] " if simula else "") + "Giro Tavolare in attesa. Accedere con SPID nel Chrome dell’agenzia. Riprovo ogni 15 minuti.")
    for _ in range(40):
        time.sleep(900)
        if accesso():
            return
    raise TimeoutError("Accesso ancora assente dopo 10 ore")


def raccogli(uffici, lavoro, inizio):
    oggi = date.today()
    esiti = {u: giornale.raccogli(f"01/01/{oggi.year}", prop.gg(oggi), "pignoramenti", u) for u in uffici}
    prop.scrivi(lavoro / "raccolta-pignoramenti.json", esiti)
    prop.raccogli(uffici, lavoro, inizio)


def fogli(uffici, uscita, mappa):
    oggi = date.today()
    uscita.mkdir(parents=True, exist_ok=True)
    files = {}
    for u in uffici:
        dove = giornale.cartella_corsia("pignoramenti", u)
        dove.mkdir(parents=True, exist_ok=True)
        if giornale.titoli_da_leggere(dove):
            raise ValueError(f"{u}: Titoli da leggere")
        titoli = prop.leggi(prop.cartella(u) / "titoli.json", {})
        if any(t["titolo"] == "da leggere" for t in titoli.values()):
            raise ValueError(f"{u}: Domande da leggere")
        f = dove / f"Pignoramenti_{giornale.nome_breve(u)}_{oggi.year}_{oggi}.xlsx"
        modello = f if f.exists() else modello_predefinito(dove, f)
        scrivi(modello, dove, f, oggi, u)
        files[u] = f
    nomi = ["Pignoramenti_FVG", "Successioni_FVG", "Compravendite_5_anni_FVG", "Registro_unico"]
    risultati = [uscita / f"{n}_{oggi}.xlsx" for n in nomi]
    unisci_pignoramenti.unisci(risultati[0], files)
    prop.fogli(uscita, uffici)
    registro_unico.genera(uscita, mappa, risultati[3])
    return risultati


def claude(prompt, strumenti, cwd):
    comando = [shutil.which("claude") or "claude", "-p", "--allowedTools", strumenti]
    if "Bash" in strumenti:
        comando += ["--tools", "Read,Write,Edit,Bash", "--add-dir", str(prop.PLUGIN), str(giornale.cartella())]
    else:
        comando += ["--tools", "Read"]
    r = subprocess.run(comando,
                       input=prompt, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=7200,
                       check=True)
    return r.stdout.strip()


def verifica_campione(file, avvio):
    report = file.with_name(f"revisione-{file.stem}.json")
    if not report.exists() or report.stat().st_mtime_ns < avvio:
        raise RuntimeError(f"Manca la revisione aggiornata di {file.name}")
    dati = prop.leggi(report, {})
    if not dati["campione"] or any(
        dati["verdetti"].get(k, {}).get("verdetto") not in {"confermato", "sbagliato", "non verificabile"}
        for k in dati["campione"]
    ):
        raise RuntimeError(f"Campione incompleto per {file.name}")


def revisione(lavoro):
    richiesti = []
    for voce in prop.leggi(lavoro / "raccolta-pignoramenti.json", {}).values():
        if voce["titoli_da_leggere"]:
            richiesti.append(Path(voce["file_titoli"]))
    for voce in prop.leggi(lavoro / "settimana.json", {})["uffici"].values():
        file = Path(voce["esiti_settimana"])
        if prop.leggi(file, {}):
            richiesti.append(file)
    avvio = time.time_ns()
    prompt = (prop.PLUGIN / "motore/giro/revisione.txt").read_text(encoding="utf-8")
    esito = claude(f"Plugin: {prop.PLUGIN}\nPython: {sys.executable}\n{prompt}", "Read,Write,Edit,Bash", lavoro)
    (lavoro / "resoconto.txt").write_text(esito, encoding="utf-8")
    if esito.splitlines()[-1:] != ["REVISIONE COMPLETATA"]:
        raise RuntimeError("Revisione incompleta, vedere resoconto.txt")
    for file in richiesti:
        verifica_campione(file, avvio)


def consegna(files, cartella):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", cartella):
        raise ValueError("ID cartella Drive non valido")
    nomi = [f.name for f in files]
    prompt = (f"Carica solo questi Excel nella cartella Google Drive con ID {cartella}: {json.dumps(nomi)}. "
              "Mantieni il formato XLSX e i permessi della cartella, senza condividere. "
              "Se il nome esiste aggiorna il file. Verifica nome, cartella e dimensione rileggendo ogni file. "
              "Restituisci solo un oggetto JSON nome file -> ID Drive verificato, senza markdown.")
    risposta = claude(prompt, "Read,mcp__claude_ai_Google_Drive", files[0].parent)
    ids = json.loads(risposta)
    if (not isinstance(ids, dict) or set(ids) != set(nomi)
            or not all(isinstance(v, str) and re.fullmatch(r"[a-zA-Z0-9_-]{10,}", v) for v in ids.values())
            or len(set(ids.values())) != len(files)):
        raise ValueError("Consegna Drive incompleta")
    return "\n".join(f"{n}: https://drive.google.com/file/d/{ids[n]}/view" for n in nomi)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("azione", choices=["prova", "simula", "raccogli", "applica", "fogli", "completo", "installa"])
    parser.add_argument("config", type=Path)
    parser.add_argument("--letture", type=Path)
    parser.add_argument("--agenzia", type=Path)
    args = parser.parse_args()
    if args.agenzia:
        os.environ[agenzia.VARIABILE] = str(args.agenzia)
    cfg = json.loads(args.config.read_text(encoding="utf-8-sig"))
    uffici = cfg["uffici"]
    if not isinstance(uffici, list) or not uffici or len(set(uffici)) != len(uffici) or set(uffici) - giornale.UFFICI.keys():
        parser.error("Specificare uffici validi senza ripetizioni")
    a = agenzia.carica()
    lavoro = a.cartella("giro-tavolare")
    mappa = Path(cfg["mappatura"]).expanduser() if cfg.get("mappatura") else None
    if mappa and (not mappa.is_absolute() or not mappa.is_file()):
        parser.error("Indicare il percorso assoluto della mappatura esistente")
    inizio = date.fromisoformat(cfg["inizio"]) if cfg.get("inizio") else None
    if inizio and inizio > date.today():
        parser.error("Data di inizio futura")
    ammessi = {p.telegram_id for p in a.telegram.ammessi} if a.telegram else set()
    ids, admin = cfg.get("destinatari", []), cfg.get("resoconto", [])
    if not all(isinstance(v, list) and set(v) <= ammessi for v in (ids, admin)):
        parser.error("Usare solo liste di ID Telegram ammessi")
    drive = cfg.get("drive")
    if drive and not re.fullmatch(r"[a-zA-Z0-9_-]+", drive):
        parser.error("ID cartella Drive non valido")
    if args.azione == "installa":
        if sys.platform != "win32":
            parser.error("Su Mac usare il comando completo con launchd")
        comando = subprocess.list2cmdline(["-m", "motore.giro", "completo", str(args.config.resolve()),
                                          "--agenzia", str(agenzia.percorso().resolve())])
        subprocess.run(["powershell", "-NoProfile", "-File", str(Path(__file__).with_name("installa.ps1")),
                        sys.executable, base64.b64encode(comando.encode()).decode(), str(prop.PLUGIN)], check=True)
        return
    if args.azione == "simula":
        if not admin:
            parser.error("Configurare resoconto per la simulazione")
        attendi(admin, simula=True)
        invia(admin, "Simulazione terminata, accesso disponibile. Nessuna raccolta.")
        return
    if args.azione == "prova":
        if not accesso():
            raise SystemExit("Accesso scaduto")
        print("Tavolare collegato")
        return
    if args.azione == "applica":
        if not args.letture or not args.letture.is_file():
            parser.error("Specificare --letture FILE")
        prop.applica(args.letture)
        return
    uscita = a.cartella_consegne / "tavolare" / date.today().isoformat()
    if args.azione == "fogli":
        fogli(uffici, uscita, mappa)
        return
    completo = args.azione == "completo"
    try:
        for tentativo in range(2):
            attendi(ids if completo else [])
            try:
                raccogli(uffici, lavoro, inizio)
                break
            except tavolare.ErrorePortale as errore:
                if tentativo or not (isinstance(errore, tavolare.TokenScaduto) or "non risulta collegato" in str(errore)):
                    raise
        if not completo:
            return
        revisione(lavoro)
        files = fogli(uffici, uscita, mappa)
        if drive:
            link = consegna(files, drive)
            (uscita / "link.txt").write_text(link, encoding="utf-8")
            invia(ids, link)
        dati = prop.leggi(lavoro / "raccolta-pignoramenti.json", {})
        riepilogo = [f"{u}: {len(v['nuove'])} nuove, {len(v['stati_cambiati'])} variazioni" for u, v in dati.items()]
        atti = prop.leggi(lavoro / "settimana.json", {})["nuovi_totale"]
        invia(admin, "\n".join(["Giro Tavolare completato", *riepilogo, f"Nuovi atti di proprietà: {atti}",
                                 "Quattro Excel su Drive" if drive else "Quattro Excel locali",
                                 "Resoconto dettagliato sul PC."]))
    except Exception as errore:
        if completo:
            invia(admin, f"Giro Tavolare interrotto ({type(errore).__name__}). Controllare il PC.")
        raise


if __name__ == "__main__":
    main()
