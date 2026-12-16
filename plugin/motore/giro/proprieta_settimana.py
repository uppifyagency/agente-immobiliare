"""Raccolta incrementale, revisione e fogli delle intavolazioni di proprietà."""
import json
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from motore.portali import giornale
from strumenti.classifica_domande import per_gn, titolo

PLUGIN = Path(__file__).resolve().parents[2]
LETTO_A_VISTA = "letto a vista"


def cartella(ufficio: str) -> Path:
    if ufficio not in giornale.UFFICI:
        raise ValueError("Ufficio sconosciuto")
    return giornale.cartella_corsia("proprieta", ufficio)


def leggi(file: Path, vuoto):
    return json.loads(file.read_text(encoding="utf-8-sig")) if file.exists() else vuoto


def scrivi(file: Path, dati) -> None:
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(file)


def anni(d: date, delta: int) -> date:
    try:
        return d.replace(year=d.year + delta)
    except ValueError:  # 29 febbraio
        return d.replace(year=d.year + delta, day=28)


def gg(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def finestra(corsia, ufficio, stato, oggi, inizio=None):
    dal = inizio or oggi - timedelta(days=6)
    delta = 0 if corsia == "recenti" else -5
    return stato.get(corsia, {}).get(ufficio, gg(anni(dal, delta))), gg(anni(oggi, delta))


def ocr(dove: Path) -> None:
    if not any(dove.glob("*-Domanda-p*.png")):
        return
    strumenti = PLUGIN / "strumenti"
    comando = (["swift", str(strumenti / "ocr_mac.swift")] if sys.platform == "darwin" else
               ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(strumenti / "ocr_windows.ps1")])
    subprocess.run([*comando, str(dove), str(dove / "ocr.json")], check=True)


def raccogli(uffici, lavoro: Path, inizio=None) -> None:
    stato_file = lavoro / "stato-proprieta.json"
    oggi = date.today()
    stato = leggi(stato_file, {})
    riepilogo = {"data": oggi.isoformat(), "uffici": {}, "da_leggere": [], "nuovi_totale": 0}
    for ufficio in uffici:
        dove = cartella(ufficio)
        dove.mkdir(parents=True, exist_ok=True)
        registro = leggi(dove / "registro.json", {})
        nuovi = {}
        for corsia in ("recenti", "cinque_anni"):
            dal, al = finestra(corsia, ufficio, stato, oggi, inizio)
            esito = giornale.raccogli(dal, al, "proprieta", ufficio)
            # Recupera anche i dettagli salvati prima di una precedente interruzione.
            primo, ultimo = (datetime.strptime(d, "%d/%m/%Y").date() for d in (dal, al))
            recuperati = 0
            for file in dove.glob("dettaglio-*.json"):
                gn = file.stem.removeprefix("dettaglio-")
                if gn in registro:
                    continue
                data = da_ms(leggi(file, {}).get("presentato"))
                if gn not in esito["nuove"] and (not data or not primo <= data <= ultimo):
                    continue
                registro[gn] = {"corsia": corsia, "aggiunta": oggi.isoformat()}
                recuperati += 1
            nuovi[corsia] = {"dal": dal, "al": al, "atti_nel_periodo": esito["pratiche_nel_periodo"],
                             "nuovi": recuperati}
            stato.setdefault(corsia, {})[ufficio] = al
            scrivi(dove / "registro.json", registro)
            scrivi(stato_file, stato)  # dopo ogni corsia: un giro interrotto riparte da qui
        ocr(dove)
        titoli = leggi(dove / "titoli.json", {})
        for gn, testo in per_gn(leggi(dove / "ocr.json", {})).items():
            if gn not in titoli:
                t, d = titolo(testo)
                titoli[gn] = {"titolo": t, "dove": d}
        scrivi(dove / "titoli.json", titoli)
        # Le letture di questa settimana in un file a parte, per la revisione avversaria sul solo lavoro nuovo.
        settimana = {gn: titoli[gn] for gn, r in registro.items() if r["aggiunta"] == oggi.isoformat() and gn in titoli}
        scrivi(dove / f"settimana-{oggi.isoformat()}.json", settimana)
        da_leggere = [gn for gn, t in titoli.items() if t["titolo"] == "da leggere"]
        riepilogo["da_leggere"] += [{"ufficio": ufficio, "gn": gn, "pagine": [str(p) for p in sorted(dove.glob(f"{gn}-Domanda-p*.png"))]}
                                    for gn in da_leggere]
        riepilogo["uffici"][ufficio] = {"cartella": str(dove), "corsie": nuovi,
                                        "esiti_settimana": str(dove / f"settimana-{oggi.isoformat()}.json"),
                                        "da_leggere": len(da_leggere),
                                        "senza_domanda": sorted(gn for gn in registro if gn not in titoli)}
        riepilogo["nuovi_totale"] += sum(c["nuovi"] for c in nuovi.values())
    scrivi(lavoro / "settimana.json", riepilogo)
    print(json.dumps({k: v for k, v in riepilogo.items() if k != "da_leggere"} | {"da_leggere": len(riepilogo["da_leggere"])},
                     ensure_ascii=False, indent=1))


def applica(file: str) -> None:
    """Letture a vista e correzioni della revisione: {"<Ufficio>|<GN>": "<titolo>"}."""
    cambi = json.loads(Path(file).read_text(encoding="utf-8-sig"))
    for chiave, valore in cambi.items():
        if not isinstance(valore, str) or not valore.strip():
            raise ValueError("Lettura vuota")
        ufficio, gn = chiave.split("|")
        dove = cartella(ufficio)
        titoli = leggi(dove / "titoli.json", {})
        if gn not in titoli:
            raise SystemExit(f"{chiave}: GN non raccolto")
        titoli[gn] = {"titolo": valore, "dove": LETTO_A_VISTA}
        scrivi(dove / "titoli.json", titoli)
        settimana = dove / f"settimana-{date.today().isoformat()}.json"
        if settimana.exists():
            s = leggi(settimana, {})
            if gn in s:
                s[gn] = titoli[gn]
                scrivi(settimana, s)
    print(f"applicate {len(cambi)} letture")


# --- fogli -----------------------------------------------------------------------------------------------------

MESI_CF = "ABCDEHLMPRST"


def nascita_da_cf(cf: str) -> date | None:
    """Data di nascita dal codice fiscale di una persona: anno (2 cifre), mese (lettera), giorno (+40 per le donne).

    Se il secolo è ambiguo lascia la data da verificare."""
    cf = (cf or "").upper()
    if len(cf) != 16 or not cf[6:8].isdigit() or cf[8] not in MESI_CF or not cf[9:11].isdigit():
        return None
    giorno = int(cf[9:11]) % 40
    if int(cf[6:8]) <= date.today().year % 100:
        return None
    anno = 1900 + int(cf[6:8])
    try:
        return date(anno, MESI_CF.index(cf[8]) + 1, giorno)
    except ValueError:
        return None


def da_ms(v) -> date | None:
    # fromtimestamp su Windows rifiuta le date prima del 1970; +2 h per stare sul giorno italiano
    return (datetime(1970, 1, 1) + timedelta(milliseconds=v, hours=2)).date() if isinstance(v, (int, float)) else None


def eta(p: dict, oggi: date) -> int | None:
    n = da_ms(p.get("dataNascita")) or (None if p.get("denominazione") else nascita_da_cf(p.get("codiceFiscale")))
    return oggi.year - n.year - ((oggi.month, oggi.day) < (n.month, n.day)) if n else None


def persone(lista, oggi: date) -> tuple[str, str, str, int, int | None, int | None]:
    lista = lista or []
    nomi = [p.get("denominazione") or f"{p.get('cognome') or ''} {p.get('nome') or ''}".strip() for p in lista]
    cf = [p.get("codiceFiscale") or "" for p in lista]
    eta_ = [eta(p, oggi) for p in lista]
    anni = [e for e in eta_ if e is not None]
    return ("; ".join(nomi), "; ".join(cf), "; ".join("" if e is None else str(e) for e in eta_), len(lista),
            min(anni, default=None), max(anni, default=None))


FOGLI = {
    "successioni": {
        "file": "Successioni_FVG", "corsia": "recenti", "titoli": ("successione",),
        "intestazione": ["Ufficio", "GN", "Presentata", "Stato", "Titolo", "Eredi (nuovi proprietari)", "C.F. eredi",
                         "Età eredi", "N. eredi", "Età min eredi", "Precedenti intestatari", "Età precedenti",
                         "Comune catastale", "Partite tavolari", "Aggiunta il", "Nuova"],
        "leggimi": "Successioni intavolate negli uffici tavolari del FVG: case appena ereditate. Una riga per atto. "
                   "«Nuova» = arrivata con il giro di questa settimana. Eredi = ricorrenti dell'atto, precedenti "
                   "intestatari = controparti (di solito il defunto).",
    },
    "compravendite": {
        "file": "Compravendite_5_anni_FVG", "corsia": "cinque_anni", "titoli": ("compravendita",),
        "intestazione": ["Ufficio", "GN", "Presentata", "Compie 5 anni il", "Stato", "Titolo", "Acquirenti",
                         "C.F. acquirenti", "Età acquirenti oggi", "N. acquirenti", "Età min acquirenti",
                         "Venditori", "Comune catastale", "Partite tavolari", "Aggiunta il", "Nuova"],
        "leggimi": "Compravendite di 5 anni fa negli uffici tavolari del FVG: verificare eventuali vincoli caso per caso. "
                   "Ogni settimana si aggiunge la stessa settimana di 5 "
                   "anni prima. «Nuova» = arrivata con il giro di questa settimana.",
    },
}


def righe(tipo: str, oggi: date, uffici) -> list[list]:
    conf = FOGLI[tipo]
    out = []
    for ufficio in uffici:
        dove = cartella(ufficio)
        registro, titoli = leggi(dove / "registro.json", {}), leggi(dove / "titoli.json", {})
        for gn, r in registro.items():
            t = titoli.get(gn, {}).get("titolo", "")
            if r["corsia"] != conf["corsia"] or not t.startswith(conf["titoli"]):
                continue
            x = leggi(dove / f"dettaglio-{gn}.json", None)
            if x is None:
                continue
            presentata = da_ms(x.get("presentato"))
            ric, con = persone(x.get("ricorrenti"), oggi), persone(x.get("controparti"), oggi)
            partite = x.get("partite") or []
            comuni = "; ".join(sorted({p.get("denominazioneComuneCatastale") or "" for p in partite}))
            partite_txt = "; ".join(f"{p.get('tipoPartita') or ''} {p.get('numeroPartita') or ''}".strip() for p in partite)
            nuova = "sì" if r["aggiunta"] == oggi.isoformat() else ""
            gn_txt = gn.replace("-", "/")
            if tipo == "successioni":
                out.append([ufficio, gn_txt, presentata, x.get("statoDomanda"), t, ric[0], ric[1], ric[2], ric[3],
                            ric[4], con[0], con[2], comuni, partite_txt, r["aggiunta"], nuova])
            else:
                cinque = anni(presentata, 5) if presentata else None
                out.append([ufficio, gn_txt, presentata, cinque, x.get("statoDomanda"), t, ric[0], ric[1], ric[2],
                            ric[3], ric[4], con[0], comuni, partite_txt, r["aggiunta"], nuova])
    out.sort(key=lambda r: (r[2] or date.min), reverse=True)
    return out


def fogli(uscita, uffici) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    oggi = date.today()
    fatti = {}
    for tipo, conf in FOGLI.items():
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Leggimi"
        for riga in [[conf["file"].replace("_", " ") + f", aggiornato al {gg(oggi)}"], [], ["Cosa contiene", conf["leggimi"]],
                     ["Da dove", "Tavolare FVG, Domande lette con OCR locale e revisione dei casi dubbi."],
                     ["Età", "Calcolata a oggi dalla data di nascita del Tavolare, o dal codice fiscale se manca."],
                     ["Riservato", "Dati personali di persone che non vi hanno dato il consenso: non vanno in Delera "
                                   "e non si inoltrano fuori dall'agenzia."]]:
            ws.append(riga)
        ws["A1"].font = Font(bold=True, size=14)
        ws.column_dimensions["A"].width = 16
        ws.column_dimensions["B"].width = 120
        for r in ws.iter_rows(min_row=3):
            r[1].alignment = Alignment(wrap_text=True, vertical="top")
        dati = wb.create_sheet("Atti")
        dati.append(conf["intestazione"])
        for c in dati[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F4E78")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        elenco = righe(tipo, oggi, uffici)
        giallo = PatternFill("solid", fgColor="FFF2CC")
        for r in elenco:
            dati.append(r)
            if r[-1] == "sì":
                for c in dati[dati.max_row]:
                    c.fill = giallo
        for col, nome in enumerate(conf["intestazione"], 1):
            if nome in ("Presentata", "Compie 5 anni il"):
                for r in range(2, dati.max_row + 1):
                    dati.cell(r, col).number_format = "DD/MM/YYYY"
            dati.column_dimensions[get_column_letter(col)].width = 30 if "proprietari" in nome or nome in (
                "Eredi (nuovi proprietari)", "Acquirenti", "Venditori", "Precedenti intestatari") else 14
        dati.freeze_panes = "C2"
        dati.auto_filter.ref = f"A1:{get_column_letter(len(conf['intestazione']))}{dati.max_row}"
        file = Path(uscita) / f"{conf['file']}_{oggi.isoformat()}.xlsx"
        wb.save(file)
        fatti[tipo] = {"file": str(file), "righe": len(elenco), "nuove": sum(1 for r in elenco if r[-1] == "sì")}
    print(json.dumps(fatti, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    applica(sys.argv[1])
