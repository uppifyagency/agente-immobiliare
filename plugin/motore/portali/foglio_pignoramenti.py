"""Il foglio dei pignoramenti dell'agenzia, dai dettagli del Tavolare e dai Titoli letti.

Dal modello (il foglio precedente, o la prima volta quello vuoto di `modello_vuoto`) tiene fogli, colori, legenda, guida e le colonne che compilano le persone
(Telefono, Strategia di Contatto). Il resto viene dai dettagli (`dettaglio-<GN>.json`) e da `titoli-letti.json`.
Aggiunge in fondo indirizzo, età, data del decreto, capitale, tipo di creditore, gli altri debitori e creditori e lo
stato nel foglio precedente. Dove lo stato è cambiato, la strategia di contatto si apre con un avviso: va riletta da
una persona.

Una riga per pratica (GN): la proposta di vendita riguarda tutti i comproprietari. Il foglio «Persone» ha una riga per
debitore, perché telefoni e chiamate sono per persona; tiene telefono, fonte, esito e note del foglio precedente.
Le regole (priorità dallo stato, importo dal precetto o dal capitale, una riga per GN) sono in
references/metodo-pignoramenti.md nella skill tavolare.
"""
import json
from copy import copy
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .giornale import da_millisecondi, eta, importo, priorita, titoli_letti

PRIMA_RIGA = 4  # riga 1 titolo, riga 2 legenda, riga 3 intestazioni
COLONNE_MODELLO = 19
NUOVE = [("Indirizzo immobile", 34), ("Età debitore", 9), ("Data decreto", 12), ("Capitale titolo (€)", 15),
         ("Tipo creditore", 16), ("Altri debitori", 34), ("N. debitori", 9), ("Altri creditori", 30),
         ("Stato nel foglio precedente", 18)]  # lo stato precedente resta l'ultima colonna
FOGLIO_PERSONE = "Persone"
PERSONE = [("GN", 10), ("Data", 11), ("Priorità", 11), ("Debitore", 30), ("C.F.", 19), ("Età", 6),
           ("Anche nei GN", 16), ("Telefono", 16), ("Fonte telefono", 16), ("Esito contatto", 20), ("Note", 34)]
DELLE_PERSONE = ("Telefono", "Fonte telefono", "Esito contatto", "Note")  # scritte da chi chiama: si conservano
ENTI = ("AGENZIA DELLE ENTRATE", "RISCOSSIONE", "EQUITALIA", "COMUNE DI", "INPS", "REGIONE", "MINISTERO", "ERARIO")
COL_STATO, COL_PRIORITA, COL_IMPORTO, COL_NOTA_IMPORTO, COL_TELEFONO, COL_STRATEGIA = 4, 5, 12, 13, 14, 18
MODELLO = [("N°", 5), ("GN", 10), ("Data", 11), ("Stato", 15), ("Priorità", 11), ("Tipo", 9), ("Debitore", 30),
           ("C.F. Debitore", 19), ("Creditore", 30), ("Zona", 22), ("N.Partite", 9), ("Importo Pig. (€)", 15),
           ("Note Importo", 30), ("Telefono", 16), ("Piano", 7), ("Mq", 7), ("Rendita €", 10),
           ("Strategia di Contatto", 40), ("Note", 34)]
FORMATO_EURO = '#,##0.00 "€"'
COLORI_STATO = {"decretata": "F4CCCC", "notificata": "F4CCCC", "in istruttoria": "FFF2CC", "ritirata": "D9D9D9",
                "eseguita": "CFE2F3"}
GUIDA = [  # la terza colonna la scrive l'agenzia: la strategia di contatto è sua
    ("Priorità", "Stato della domanda al Tavolare", "Strategia di contatto dell'agenzia"),
    ("🔴 ALTA", "decretata o notificata", None),
    ("🟡 MEDIA", "in istruttoria", None),
    ("⚫ BASSA", "ritirata", None),
    ("🔵 ASTA", "eseguita", None),
]


def modello_vuoto(percorso: Path, titolo: str = "PIGNORAMENTI IMMOBILIARI") -> Path:
    """Il primo modello per un'agenzia che non ha ancora un foglio: titolo, legenda, le 19 colonne e la guida.

    Non ha pratiche: `scrivi` usa allora il formato in euro e i colori di stato predefiniti (COLORI_STATO).
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Pignoramenti"
    ws.cell(1, 1, titolo).font = Font(bold=True, size=14)
    ws.cell(2, 1, "Priorità: 🔴 ALTA decretata o notificata · 🟡 MEDIA in istruttoria · ⚫ BASSA ritirata · "
                  "🔵 ASTA eseguita. Telefono e Strategia di Contatto li scrivono le persone e restano.")
    intestazione = PatternFill("solid", fgColor="1F3864")
    for i, (nome, larghezza) in enumerate(MODELLO, 1):
        c = ws.cell(PRIMA_RIGA - 1, i, nome)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), intestazione
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = larghezza
    ws.cell(PRIMA_RIGA, COL_IMPORTO).number_format = FORMATO_EURO
    for i in range(1, len(MODELLO) + 1):
        ws.cell(PRIMA_RIGA, i).alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = ws.cell(PRIMA_RIGA, 3)
    guida = wb.create_sheet("Guida Strategia Contatto")
    for riga_guida in GUIDA:
        guida.append(riga_guida)
    for i, larghezza in enumerate((12, 50, 60), 1):
        guida.column_dimensions[get_column_letter(i)].width = larghezza
        guida.cell(1, i).font = Font(bold=True)
    wb.save(percorso)
    return percorso


def modello_predefinito(dove: Path, uscita: Path) -> Path:
    """L'ultimo foglio scritto nella cartella (non quello che si sta per scrivere), o un modello vuoto nuovo."""
    fogli = sorted((f for f in dove.glob("Pignoramenti_*.xlsx") if f.resolve() != uscita.resolve()),
                   key=lambda f: f.stat().st_mtime)
    return fogli[-1] if fogli else modello_vuoto(dove / "modello-vuoto.xlsx")


def euro(valore: float) -> str:
    return f"{valore:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def nome(parte: dict) -> str:
    return parte.get("denominazione") or f"{(parte.get('cognome') or '').upper()} {parte.get('nome') or ''}".strip()


def tipo_creditore(parte: dict) -> str:
    """Decide il margine: i debiti condominiali sono piccoli, banche e AMCO vanno confrontati con il valore."""
    s = nome(parte).upper()
    if "CONDOMINIO" in s or "COND." in s or "AMMINISTRA" in s:
        return "Condominio"
    if any(k in s for k in ENTI):
        return "Ente"
    return "Banca o società" if parte.get("denominazione") else "Privato"


def debitori(d: dict) -> list[dict]:
    """Le controparti con le persone fisiche prima: la prima è il debitore principale della riga."""
    contro = d.get("controparti") or []
    return sorted(contro, key=lambda p: bool(p.get("denominazione")))


def riga(d: dict, t: dict, vecchia: list | None, n: int, oggi: date) -> list:
    """Le 28 colonne di una pratica. `vecchia` è la riga del foglio precedente con lo stesso GN, se c'è."""
    contro, ricor, partite = debitori(d), d.get("ricorrenti") or [], d.get("partite") or []
    stato = d["statoDomanda"]
    valore, fonte = importo(t) if t else (None, "")
    if not any(x["descrizioneTipoDocumento"] == "Titolo" for x in d.get("documentiDomanda") or []):
        fonte = "Titolo assente"
    elif not t:
        fonte = "Titolo riservato o non ancora letto"
    letti = [x for x in (t.get("importo_precetto_totale"), t.get("importo_capitale")) if x]
    if vecchia and isinstance(vecchia[COL_IMPORTO - 1], (int, float)) and letti \
            and all(abs(vecchia[COL_IMPORTO - 1] - x) > 0.02 for x in letti):
        fonte += f" · nel foglio precedente {euro(vecchia[COL_IMPORTO - 1])}"
    immobili = t.get("immobili") or []
    primo = immobili[0] if immobili else {}
    indirizzo = " ".join(str(x) for x in (primo.get("via"), primo.get("civico")) if x)
    if len(immobili) > 1:
        indirizzo += f" (+{len(immobili) - 1} immobili)"
    persona = bool(contro) and not contro[0].get("denominazione")
    decreti = [da_millisecondi(x["dataAccoglimento"]) for x in d.get("decreti") or [] if x.get("dataAccoglimento")]
    stato_prima = vecchia[COL_STATO - 1] if vecchia else None
    cambiato = stato_prima is not None and str(stato_prima).lower() != stato.lower()
    strategia = vecchia[COL_STRATEGIA - 1] if vecchia else None
    if cambiato:
        strategia = f"⚠ stato cambiato da «{stato_prima}»: rivedere. " + (strategia or "")
    return [
        n, f"{d['numeroGN']}/{d['annoGN']}", da_millisecondi(d["presentato"]).strftime("%d/%m/%Y"), stato,
        priorita(stato), "Persona" if persona else "Azienda",
        nome(contro[0]) if contro else None, (contro[0].get("codiceFiscale") if contro else None),
        nome(ricor[0]) if ricor else None, " · ".join(sorted({p["denominazioneComuneCatastale"] for p in partite})),
        len(partite), valore, fonte,
        vecchia[COL_TELEFONO - 1] if vecchia else None,
        primo.get("piano"), None, None,  # Mq e Rendita vengono dal catasto, non dal Tavolare
        strategia,
        f"Dal Titolo: {t['note']}" if t.get("note") else None,
        indirizzo or None,
        eta(da_millisecondi(contro[0].get("dataNascita")), oggi) if persona else None,
        decreti[0].strftime("%d/%m/%Y") if decreti else None,
        t.get("importo_capitale"),
        tipo_creditore(ricor[0]) if ricor else None,
        "; ".join(nome(p) for p in contro[1:]) or None,
        len(contro),
        "; ".join(nome(p) for p in ricor[1:]) or None,
        stato_prima if cambiato else None,
    ]


def scrivi_persone(wb, dettagli: list[dict], oggi: date, telefono_della_pratica: dict) -> int:
    """Una riga per debitore e GN. Telefono, fonte, esito e note vengono dal foglio «Persone» precedente."""
    vecchie = {}
    if FOGLIO_PERSONE in wb.sheetnames:
        ws = wb[FOGLIO_PERSONE]
        testa = [c.value for c in ws[1]]
        for valori in ws.iter_rows(min_row=2, values_only=True):
            r = dict(zip(testa, valori))
            vecchie[(r.get("GN"), r.get("C.F."))] = {k: r.get(k) for k in DELLE_PERSONE}
        del wb[FOGLIO_PERSONE]
    ws = wb.create_sheet(FOGLIO_PERSONE)
    ws.append([c for c, _ in PERSONE])
    for i, (_, larghezza) in enumerate(PERSONE, 1):
        ws.column_dimensions[get_column_letter(i)].width = larghezza
        ws.cell(1, i).font = Font(bold=True)
    gn_di = {}
    for d in dettagli:
        for p in debitori(d):
            if p.get("codiceFiscale"):
                gn_di.setdefault(p["codiceFiscale"], []).append(f"{d['numeroGN']}/{d['annoGN']}")
    righe = 0
    for d in dettagli:
        gn = f"{d['numeroGN']}/{d['annoGN']}"
        for i, p in enumerate(debitori(d)):
            cf = p.get("codiceFiscale")
            prima = vecchie.get((gn, cf)) or {}
            if not prima and i == 0 and telefono_della_pratica.get(gn):
                prima = {"Telefono": telefono_della_pratica[gn]}
            persona = not p.get("denominazione")
            ws.append([gn, da_millisecondi(d["presentato"]).strftime("%d/%m/%Y"), priorita(d["statoDomanda"]),
                       nome(p), cf, eta(da_millisecondi(p.get("dataNascita")), oggi) if persona else None,
                       ", ".join(x for x in gn_di.get(cf, []) if x != gn) or None]
                      + [prima.get(k) for k in DELLE_PERSONE])
            righe += 1
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(PERSONE))}{max(ws.max_row, 2)}"
    return righe


def scrivi(modello: Path, dove: Path, uscita: Path, oggi: date, ufficio: str | None = None) -> dict:
    wb = openpyxl.load_workbook(modello)
    ws = wb.worksheets[0]  # il primo foglio sono i pignoramenti, il secondo la guida
    titoli = titoli_letti(dove)

    vecchie, stile, colore_stato, colore_priorita = {}, {}, {}, {}
    for celle in ws.iter_rows(min_row=PRIMA_RIGA, max_row=ws.max_row):
        gn = celle[1].value
        if not gn or "/" not in str(gn):
            continue
        valori = [c.value for c in celle]
        vecchie[gn] = valori
        colore_stato.setdefault(str(valori[COL_STATO - 1]).lower(), copy(celle[COL_STATO - 1].fill))
        colore_priorita.setdefault(valori[COL_PRIORITA - 1],
                                   (copy(celle[COL_PRIORITA - 1].fill), copy(celle[COL_STRATEGIA - 1].fill)))
        for c in celle[:COLONNE_MODELLO]:
            stile.setdefault(c.column, (copy(c.font), copy(c.alignment), copy(c.border), copy(c.fill),
                                        c.number_format))

    dettagli = sorted((json.loads(f.read_text(encoding="utf-8")) for f in dove.glob("dettaglio-*.json")),
                      key=lambda d: (d["annoGN"], d["numeroGN"]))

    # delete_rows non toglie le celle unite: la riga del TOTALE unita su A:K resterebbe lì e coprirebbe una pratica
    unite_sotto = [m for m in ws.merged_cells.ranges if m.min_row >= PRIMA_RIGA]
    colonne_totale = min(max((m.max_col for m in unite_sotto), default=1), COL_IMPORTO - 1)
    for m in unite_sotto:
        ws.unmerge_cells(str(m))
    ws.delete_rows(PRIMA_RIGA, ws.max_row - PRIMA_RIGA + 1)
    intestazione = ws.cell(PRIMA_RIGA - 1, COLONNE_MODELLO)
    for i, (titolo, larghezza) in enumerate(NUOVE, start=COLONNE_MODELLO + 1):
        c = ws.cell(PRIMA_RIGA - 1, i, titolo)
        c.font, c.alignment, c.border, c.fill = (copy(intestazione.font), copy(intestazione.alignment),
                                                 copy(intestazione.border), copy(intestazione.fill))
        ws.column_dimensions[get_column_letter(i)].width = larghezza

    formato_euro = stile[COL_IMPORTO][4] if COL_IMPORTO in stile and stile[COL_IMPORTO][4] != "General" else FORMATO_EURO
    cambiati = 0
    for n, d in enumerate(dettagli, start=1):
        r = PRIMA_RIGA + n - 1
        gn = f"{d['numeroGN']}/{d['annoGN']}"
        valori = riga(d, titoli.get(gn) or {}, vecchie.get(gn), n, oggi)
        cambiati += valori[-1] is not None
        for col, valore in enumerate(valori, start=1):
            c = ws.cell(r, col, valore)
            base = stile.get(col if col <= COLONNE_MODELLO else COL_NOTA_IMPORTO)
            if base:
                c.font, c.alignment, c.border, c.fill, c.number_format = (copy(base[0]), copy(base[1]),
                                                                          copy(base[2]), copy(base[3]), base[4])
        ws.cell(r, COL_IMPORTO).number_format = formato_euro
        ws.cell(r, COLONNE_MODELLO + 4).number_format = formato_euro
        if valori[COL_STATO - 1].lower() in colore_stato:
            ws.cell(r, COL_STATO).fill = copy(colore_stato[valori[COL_STATO - 1].lower()])
        elif valori[COL_STATO - 1].lower() in COLORI_STATO:  # il modello vuoto non ha ancora colori per stato
            ws.cell(r, COL_STATO).fill = PatternFill("solid", fgColor=COLORI_STATO[valori[COL_STATO - 1].lower()])
        if valori[COL_PRIORITA - 1] in colore_priorita:
            ws.cell(r, COL_PRIORITA).fill, ws.cell(r, COL_STRATEGIA).fill = (
                copy(x) for x in colore_priorita[valori[COL_PRIORITA - 1]])

    totale = PRIMA_RIGA + len(dettagli)
    noti = sum(1 for r in range(PRIMA_RIGA, totale) if isinstance(ws.cell(r, COL_IMPORTO).value, (int, float)))
    ws.cell(totale, 1, f"TOTALE IMPORTI NOTI  ({noti} su {len(dettagli)} pignoramenti)").font = \
        copy(ws.cell(PRIMA_RIGA - 1, 1).font)
    if colonne_totale > 1:
        ws.merge_cells(start_row=totale, start_column=1, end_row=totale, end_column=colonne_totale)
    ws.cell(totale, COL_IMPORTO, f"=SUM(L{PRIMA_RIGA}:L{totale - 1})").number_format = formato_euro
    ws.auto_filter.ref = f"A{PRIMA_RIGA - 1}:{get_column_letter(COLONNE_MODELLO + len(NUOVE))}{totale - 1}"
    dove_ufficio = f" {ufficio.upper()}" if ufficio else ""
    ws.cell(1, 1).value = (f"PIGNORAMENTI IMMOBILIARI{dove_ufficio} {oggi.year} · Dati reali Tavolare FVG · Aggiornamento "
                           f"{oggi:%d/%m/%Y} · generato dall'agente (API del Tavolare e Titoli letti)")
    telefoni = {gn: v[COL_TELEFONO - 1] for gn, v in vecchie.items() if v[COL_TELEFONO - 1]}
    persone = scrivi_persone(wb, dettagli, oggi, telefoni)
    wb.save(uscita)
    return {"file": str(uscita), "pratiche": len(dettagli), "persone": persone, "importi": noti,
            "stati_cambiati": cambiati,
            "nuove_rispetto_al_modello": sorted(set(f"{d['numeroGN']}/{d['annoGN']}" for d in dettagli) - set(vecchie))}
