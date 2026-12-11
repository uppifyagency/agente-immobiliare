"""Il Giornale per atti tavolari letto dalla stessa API che usa l'app del Tavolare, in sola lettura.

    python -m motore.portali.giornale raccogli [--corsia pignoramenti|proprieta] [--ufficio <ufficio>] [--dal gg/mm/aaaa] [--al gg/mm/aaaa] [--massimo N]
    python -m motore.portali.giornale conta [--corsia pignoramenti] [--dal gg/mm/aaaa] [--al gg/mm/aaaa]
    python -m motore.portali.giornale foglio [--ufficio <ufficio>] [--modello <foglio precedente .xlsx>] [--uscita <file .xlsx>]

L'ufficio tavolare (uno di UFFICI) si passa con --ufficio o si legge dalla configurazione dell'agenzia
(variabile d'ambiente AGENTE_IMMOBILIARE_UFFICIO_TAVOLARE). Ogni ufficio ha la sua cartella e il suo foglio.

`raccogli` entra nel Tavolare con il token salvato (tavolare.entra), cerca gli atti della corsia nel periodo
(predefinito: dal 1° gennaio dell'anno a oggi), e per ogni pratica salva il dettaglio e il PDF da leggere con le prime
pagine in PNG, da leggere come immagine: il Titolo per i pignoramenti, la Domanda per le intavolazioni di proprietà
(compravendite e successioni si distinguono solo da lì). Si può rilanciare: rilegge il dettaglio delle pratiche ancora
aperte (lo stato cambia) e non riscarica i PDF già presenti. Con `--massimo N` apre al più N pratiche, prima le nuove
e poi le aperte da rileggere; la corsa dopo riparte da lì.
`conta` fa una sola ricerca per ufficio e dice quante pratiche ci sono, senza aprirle.
`foglio` scrive il foglio Excel sul modello di quello precedente, unendo i dettagli e la lettura dei Titoli
(`titoli-letti.json`, scritto da chi legge le pagine). Senza --modello prende l'ultimo foglio scritto nella cartella
dell'ufficio; la prima volta parte da un modello vuoto (foglio_pignoramenti.modello_vuoto).

Mappa dell'API e prove: references/mappa-tavolare.md nella skill tavolare. Servono openpyxl e pymupdf.
"""
import argparse
import base64
import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

# Uffici tavolari attivi del portale FVG (lista-uffici.json, letta il 10/12/2026; Cormons è soppresso dal 2012).
UFFICI = {
    "Trieste": "0a647231-d99b-44be-bd16-74bf8ce068df",
    "Gorizia": "42386c57-d35f-43ea-a382-5c5ff6e04743",
    "Monfalcone": "eb873370-873c-11e2-9e96-0800200c9a66",
    "Gradisca d'Isonzo": "a84cf3f0-8738-11e2-9e96-0800200c9a66",
    "Cervignano del Friuli": "5dbaf550-873b-11e2-9e96-0800200c9a66",
    "Pontebba": "0a9ad410-873d-11e2-9e96-0800200c9a66",
}
CORSIE = {"pignoramenti": ("A", "569"), "proprieta": ("I", "1")}  # tipo di richiesta e tipologia
# Il documento scansionato da leggere e quante pagine: l'importo è nelle prime 3 pagine del Titolo in 48 su 49 (pilota
# del 10/12/2026); la Domanda di un'intavolazione è di 1-2 pagine e dice il titolo (contratto, certificato di eredità).
DOCUMENTO = {"pignoramenti": ("Titolo", 3), "proprieta": ("Domanda", 2)}
STATI_CHIUSI = {"ritirata", "eseguita"}
DIMENSIONE_PAGINA = 50
PAUSA_FRA_PRATICHE_SECONDI = 3
FILE_TITOLI = "titoli-letti.json"

PRIORITA = {"decretata": "🔴 ALTA", "notificata": "🔴 ALTA", "in istruttoria": "🟡 MEDIA",
            "ritirata": "⚫ BASSA", "eseguita": "🔵 ASTA"}

CHIAMA = r"""(async () => {
  const jwt = sessionStorage.getItem('interrogazioniJwtToken'), prof = sessionStorage.getItem('interrogazioniProfileId');
  const h = { Authorization: 'Bearer ' + jwt, Accept: 'application/json' };
  if (prof) h['Interrogazioni-Profilo-Id'] = prof;
  const r = await fetch('../api/v1/' + %s, { headers: h });
  if (%s) {
    const b = new Uint8Array(await r.arrayBuffer());
    let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768));
    return { stato: r.status, base64: btoa(s) };
  }
  return { stato: r.status, corpo: await r.text() };
})()"""


def cartella() -> Path:
    """Dove restano dettagli, PDF e fogli: sul computer dell'agenzia, mai in Delera."""
    base = Path(os.environ.get("AGENTE_IMMOBILIARE_TAVOLARE") or "~/agente-immobiliare/tavolare").expanduser()
    base.mkdir(parents=True, exist_ok=True)
    return base


def millisecondi(giorno: str) -> int:
    """gg/mm/aaaa come l'app lo manda all'API: mezzanotte locale in millisecondi."""
    return int(datetime.strptime(giorno, "%d/%m/%Y").timestamp() * 1000)


def da_millisecondi(ms) -> datetime | None:
    # Windows non accetta fromtimestamp prima del 1970 (date di nascita). +3 h tiene la mezzanotte italiana
    # (UTC+1 o UTC+2) nello stesso giorno.
    return datetime(1970, 1, 1) + timedelta(milliseconds=ms + 3 * 3600_000) if ms else None


def priorita(stato: str) -> str:
    return PRIORITA.get(stato.lower(), "")


def da_rileggere(stato: str) -> bool:
    """Le pratiche aperte cambiano stato (istruttoria, poi decretata, poi eseguita): si rileggono ogni volta."""
    return stato.lower() not in STATI_CHIUSI


def importo(titolo: dict) -> tuple[float | None, str]:
    """Il credito per cui si procede (totale del precetto) o, se manca, il capitale del titolo, con la fonte."""
    if titolo.get("importo_precetto_totale"):
        return titolo["importo_precetto_totale"], "precetto"
    if titolo.get("importo_capitale"):
        return titolo["importo_capitale"], "capitale del titolo"
    return None, "importo non nelle prime pagine"


def eta(nascita: datetime | None, oggi: date) -> int | None:
    if nascita is None:
        return None
    return oggi.year - nascita.year - ((oggi.month, oggi.day) < (nascita.month, nascita.day))


# --- chiamate, dalla tab del Tavolare aperta dal ponte ---

def chiama(scheda, percorso: str) -> dict:
    r = json.loads(scheda.esegui(CHIAMA % (json.dumps(percorso), "false")))
    if r["stato"] != 200:
        raise RuntimeError(f"Tavolare: {percorso} ha risposto HTTP {r['stato']}")
    return json.loads(r["corpo"])


def ricerca(ufficio: str, dal: str, al: str, corsia: str, pagina: int, dimensione: int) -> str:
    tipo, tipologia = CORSIE[corsia]
    return (f"domande?idUfficio={UFFICI[ufficio]}&dataPresentazioneDal={millisecondi(dal)}"
            f"&dataPresentazioneAl={millisecondi(al)}&idTipoRichiesta={tipo}"
            f"&idTipologiaRichiesta={tipologia}&pageNumber={pagina}&pageSize={dimensione}")


def ufficio_configurato() -> str | None:
    """L'ufficio tavolare dell'agenzia dalla configurazione, se c'è. ValueError se non è un ufficio del portale."""
    valore = os.environ.get("AGENTE_IMMOBILIARE_UFFICIO_TAVOLARE", "").strip()
    if not valore:
        return None
    trovato = next((u for u in UFFICI if u.lower() == valore.lower()), None)
    if trovato is None:
        raise ValueError(f"AGENTE_IMMOBILIARE_UFFICIO_TAVOLARE={valore!r}: gli uffici sono {', '.join(UFFICI)}")
    return trovato


def nome_breve(ufficio: str) -> str:
    """La prima parola dell'ufficio senza apostrofi: il nome della cartella e del foglio."""
    return ufficio.split()[0].replace("'", "")


def cartella_corsia(corsia: str, ufficio: str) -> Path:
    """Ogni ufficio ha la sua cartella per corsia, con il suo foglio."""
    return cartella() / f"{corsia}-{nome_breve(ufficio)}"


def cerca(scheda, dal: str, al: str, corsia: str, ufficio: str) -> list[dict]:
    elenco, pagina = [], 0
    while True:
        corpo = chiama(scheda, ricerca(ufficio, dal, al, corsia, pagina, DIMENSIONE_PAGINA))
        elenco += corpo["content"]
        if corpo["last"]:
            return elenco
        pagina += 1


def scarica_titolo(scheda, dettaglio: dict, dove: Path, documento: str = "Titolo") -> Path | None:
    """Il PDF del documento come lo scarica il pulsante dell'app; None se la pratica non lo ha o è riservato."""
    doc = next((x for x in dettaglio.get("documentiDomanda") or []
                if x["descrizioneTipoDocumento"].lower() == documento.lower()), None)
    if doc is None or not doc.get("numeroDocumento"):
        return None
    r = json.loads(scheda.esegui(CHIAMA % (json.dumps(
        f"documentoDownload?idCopia={quote(doc['numeroDocumento'])}&idVersione={quote(doc['idVersione'])}"
        f"&gn={quote(doc['gn'])}"), "true")))
    if r["stato"] != 200:
        raise RuntimeError(f"Tavolare: {documento} del GN {dettaglio['numeroGN']} ha risposto HTTP {r['stato']}")
    pdf = dove / f"{dettaglio['numeroGN']}-{dettaglio['annoGN']}-{documento}.pdf"
    pdf.write_bytes(base64.b64decode(r["base64"]))
    return pdf


def pagine_png(pdf: Path, pagine: int = 3) -> int:
    """Titolo e Domanda sono scansioni senza testo: le prime pagine in PNG grigio, da leggere come immagine."""
    import pymupdf
    with pymupdf.open(pdf) as doc:
        for i, pagina in enumerate(doc):
            if i >= pagine:
                break
            pagina.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY).save(pdf.with_name(f"{pdf.stem}-p{i + 1}.png"))
        return len(doc)


def conta(dal: str, al: str, corsia: str) -> dict:
    """Una ricerca da un risultato per ufficio: quante pratiche ci sono nel periodo, senza aprirle."""
    from .browser import Scheda
    from .tavolare import entra

    conteggi = {}
    with Scheda() as scheda:
        entra(scheda)
        for ufficio in UFFICI:
            conteggi[ufficio] = chiama(scheda, ricerca(ufficio, dal, al, corsia, 0, 1))["totalElements"]
            time.sleep(PAUSA_FRA_PRATICHE_SECONDI)
    return {"corsia": corsia, "dal": dal, "al": al, "pratiche_per_ufficio": conteggi}


def da_aprire(elenco: list[dict], dove: Path, massimo: int | None) -> tuple[list[dict], int]:
    """Le pratiche da aprire in questa corsa, prima le nuove e poi le aperte da rileggere, al più `massimo`.
    Restituisce anche quante restano per la corsa dopo."""
    nuove, aperte = [], []
    for voce in elenco:
        file = dove / f"dettaglio-{voce['numeroGN']}-{voce['annoGN']}.json"
        if not file.exists():
            nuove.append(voce)
        elif da_rileggere(json.loads(file.read_text(encoding="utf-8"))["statoDomanda"]):
            aperte.append(voce)
    tutte = nuove + aperte
    oggi = tutte if massimo is None else tutte[:massimo]
    return oggi, len(tutte) - len(oggi)


def raccogli(dal: str, al: str, corsia: str, ufficio: str, massimo: int | None = None) -> dict:
    from .browser import Scheda
    from .tavolare import entra

    dove = cartella_corsia(corsia, ufficio)
    dove.mkdir(parents=True, exist_ok=True)
    documento, pagine = DOCUMENTO[corsia]
    nuove, aggiornate = [], []
    with Scheda() as scheda:
        entra(scheda)
        elenco = cerca(scheda, dal, al, corsia, ufficio)
        oggi, restano = da_aprire(elenco, dove, massimo)
        for voce in oggi:
            gn = f"{voce['numeroGN']}-{voce['annoGN']}"
            file = dove / f"dettaglio-{gn}.json"
            prima = json.loads(file.read_text(encoding="utf-8")) if file.exists() else None
            dettaglio = chiama(scheda, f"domanda/{voce['id']}")
            pdf = dove / f"{gn}-{documento}.pdf"
            if not pdf.exists():
                pdf = scarica_titolo(scheda, dettaglio, dove, documento)
                if pdf:
                    pagine_png(pdf, pagine)
            file.write_text(json.dumps(dettaglio, ensure_ascii=False, indent=1), encoding="utf-8")  # per ultimo
            if prima is None:
                nuove.append(gn)
            elif prima["statoDomanda"] != dettaglio["statoDomanda"]:
                aggiornate.append(f"{gn}: {prima['statoDomanda']} → {dettaglio['statoDomanda']}")
            time.sleep(PAUSA_FRA_PRATICHE_SECONDI)
    return {"cartella": str(dove), "pratiche_nel_periodo": len(elenco), "aperte_oggi": len(oggi),
            "restano_da_aprire": restano, "nuove": nuove, "stati_cambiati": aggiornate, "titoli_da_leggere": titoli_da_leggere(dove, documento),
            "file_titoli": str(dove / FILE_TITOLI)}


def titoli_letti(dove: Path) -> dict:
    file = dove / FILE_TITOLI
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def titoli_da_leggere(dove: Path, documento: str = "Titolo") -> list[str]:
    """I GN con le pagine del documento pronte e non ancora in titoli-letti.json (anche da una corsa interrotta)."""
    letti = titoli_letti(dove)
    pronti = {p.name.split(f"-{documento}-")[0] for p in dove.glob(f"*-{documento}-p1.png")}
    return sorted((gn for gn in pronti if gn.replace("-", "/") not in letti), key=lambda g: int(g.split("-")[0]))


def main(argv: list[str]) -> None:
    oggi = date.today()
    configurato = ufficio_configurato()
    p = argparse.ArgumentParser(prog="python -m motore.portali.giornale")
    sotto = p.add_subparsers(dest="comando", required=True)
    r = sotto.add_parser("raccogli")
    r.add_argument("--corsia", default="pignoramenti", choices=sorted(CORSIE))
    r.add_argument("--ufficio", default=configurato, required=configurato is None, choices=list(UFFICI))
    r.add_argument("--dal", default=f"01/01/{oggi.year}")
    r.add_argument("--al", default=f"{oggi:%d/%m/%Y}")
    r.add_argument("--massimo", type=int, help="pratiche da aprire al più in questa corsa (predefinito: tutte)")
    c = sotto.add_parser("conta")
    c.add_argument("--corsia", default="pignoramenti", choices=sorted(CORSIE))
    c.add_argument("--dal", default=f"01/01/{oggi.year}")
    c.add_argument("--al", default=f"{oggi:%d/%m/%Y}")
    f = sotto.add_parser("foglio")
    f.add_argument("--corsia", default="pignoramenti", choices=["pignoramenti"])
    f.add_argument("--ufficio", default=configurato, required=configurato is None, choices=list(UFFICI))
    f.add_argument("--modello", help="il foglio precedente; predefinito: l'ultimo scritto, o un modello vuoto")
    f.add_argument("--uscita")
    a = p.parse_args(argv)
    if a.comando == "raccogli":
        print(json.dumps(raccogli(a.dal, a.al, a.corsia, a.ufficio, a.massimo), ensure_ascii=False, indent=1))
    elif a.comando == "conta":
        print(json.dumps(conta(a.dal, a.al, a.corsia), ensure_ascii=False, indent=1))
    else:
        from .foglio_pignoramenti import modello_predefinito, scrivi
        dove = cartella_corsia(a.corsia, a.ufficio)
        dove.mkdir(parents=True, exist_ok=True)
        citta = nome_breve(a.ufficio)
        uscita = Path(a.uscita) if a.uscita else dove / f"Pignoramenti_{citta}_{oggi.year}_{oggi:%Y-%m-%d}.xlsx"
        modello = Path(a.modello) if a.modello else modello_predefinito(dove, uscita)
        print(json.dumps(scrivi(modello, dove, uscita, oggi, a.ufficio), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
