"""Unione per GN e ufficio dei fogli prodotti dal core."""
import json
from copy import copy
from datetime import date

import openpyxl
from openpyxl.styles import Font, Alignment
from openpyxl.utils import get_column_letter

OGGI = date.today()


def copia_riga(src, r_src, dst, r_dst, ncol):
    for c in range(1, ncol + 1):
        a, b = src.cell(r_src, c), dst.cell(r_dst, c)
        b.value = a.value
        if a.has_style:
            b.font, b.fill, b.border = copy(a.font), copy(a.fill), copy(a.border)
            b.alignment, b.number_format = copy(a.alignment), a.number_format


def ultima(ws, prima):
    """Ultima riga di dati: quella con il GN. La riga TOTALE (GN vuoto) resta fuori."""
    r = prima - 1
    for rr in range(prima, ws.max_row + 1):
        v = ws.cell(rr, 1 if ws.cell(1, 1).value == "GN" else 2).value
        if v not in (None, "") and "/" in str(v):
            r = rr
    return r


def aggiungi(ws_dst, hdr, nome_foglio, file_uff, ufficio):
    ncol = ws_dst.max_column if ws_dst.cell(hdr, ws_dst.max_column).value != "Ufficio" else ws_dst.max_column - 1
    wb = openpyxl.load_workbook(file_uff)
    src = wb[nome_foglio] if nome_foglio == "Persone" else next(w for w in wb if w.title.startswith("Pignoramenti"))
    if [c.value for c in src[hdr]] != [c.value for c in ws_dst[hdr]][:-1]:
        raise ValueError(f"Colonne incompatibili per {ufficio}")
    r = ultima(ws_dst, hdr + 1) + 1
    for rs in range(hdr + 1, ultima(src, hdr + 1) + 1):
        copia_riga(src, rs, ws_dst, r, ncol)
        ws_dst.cell(r, ncol + 1).value = ufficio
        r += 1


def unisci(uscita, files):
    primo, *altri = files
    wb = openpyxl.load_workbook(files[primo])
    foglio_pig = next(n for n in wb.sheetnames if n.startswith("Pignoramenti"))
    fogli = [(foglio_pig, 3), ("Persone", 1)]
    # la riga TOTALE del primo ufficio: si toglie e si rifà in fondo con tutti gli uffici
    ws = wb[foglio_pig]
    rt = next(r for r in range(4, ws.max_row + 1) if str(ws.cell(r, 1).value or "").startswith("TOTALE"))
    stile_tot = [copy(ws.cell(rt, c)._style) for c in range(1, ws.max_column + 1)]
    for m in [m for m in ws.merged_cells.ranges if m.min_row == rt]:
        ws.unmerge_cells(str(m))
    for c in range(1, ws.max_column + 1):
        ws.cell(rt, c).value = None
        ws.cell(rt, c).style = "Normal"
    for nome, hdr in fogli:
        ws = wb[nome]
        ncol = ws.max_column
        h = ws.cell(hdr, ncol + 1)
        h.value = "Ufficio"
        src_h = ws.cell(hdr, ncol)
        h.font, h.fill, h.border, h.alignment = copy(src_h.font), copy(src_h.fill), copy(src_h.border), copy(src_h.alignment)
        for r in range(hdr + 1, ultima(ws, hdr + 1) + 1):
            ws.cell(r, ncol + 1).value = primo
        ws.column_dimensions[get_column_letter(ncol + 1)].width = 14
    conteggi = {primo: ultima(wb[foglio_pig], 4) - 3}
    for u in altri:
        f = files[u]
        prima = ultima(wb[foglio_pig], 4)
        for nome, hdr in fogli:
            aggiungi(wb[nome], hdr, nome, f, u)
        conteggi[u] = ultima(wb[foglio_pig], 4) - prima
    persone = wb["Persone"]
    persone.auto_filter.ref = f"A1:{get_column_letter(persone.max_column)}{max(1, ultima(persone, 2))}"
    ws = wb[foglio_pig]
    for i, r in enumerate(range(4, ultima(ws, 4) + 1), 1):
        ws.cell(r, 1).value = i
    fine = ultima(ws, 4)
    noti = sum(1 for r in range(4, fine + 1) if isinstance(ws.cell(r, 12).value, (int, float)))
    rt = fine + 1
    for c, s in enumerate(stile_tot, 1):
        ws.cell(rt, c)._style = s
    ws.cell(rt, 1).value = f"TOTALE IMPORTI NOTI  ({noti} su {fine - 3} pignoramenti, tutti gli uffici)"
    ws.cell(rt, 12).value = f"=SUM(L4:L{fine})" if fine >= 4 else 0
    ws.merge_cells(start_row=rt, start_column=1, end_row=rt, end_column=11)
    ws.title = "Pignoramenti FVG"
    if ws.auto_filter.ref:
        ws.auto_filter.ref = f"A3:{get_column_letter(ws.max_column)}{ultima(ws, 4)}"


    r = wb.create_sheet("Leggimi", 0)
    righe = [
        [f"PIGNORAMENTI DAL TAVOLARE FVG, aggiornati al {OGGI:%d/%m/%Y}"],
        [],
        ["Foglio", "Cosa contiene"],
        ["Pignoramenti FVG", f"Pignoramenti dal 01/01/{OGGI.year}, una riga per pratica. Colonna «Ufficio» in fondo. "
         + ", ".join(f"{k} {v}" for k, v in conteggi.items())],
        ["Guida Strategia Contatto", "La guida del primo ufficio, invariata"],
        ["Persone", "Una riga per debitore e pratica, con età. Telefono, fonte, esito e note li compila chi chiama. Colonna «Ufficio» in fondo"],
        [],
        ["Come sono stati letti", "Verificare le letture dei Titoli prima della consegna."],
        ["Pratiche senza importo", "Senza immagine del Titolo o con un atto diverso dal pignoramento: solo i dati del Tavolare."],
        ["Attenzione", "Il numero GN si ripete fra uffici diversi: la pratica è individuata da GN + Ufficio."],
        ["Successioni e compravendite", "Nei file Successioni_FVG e Compravendite_5_anni_FVG, aggiornati nello stesso giro."],
        ["Riservato", "Dati personali: non inoltrare fuori dall'agenzia."],
    ]
    for row in righe:
        r.append(row)
    r["A1"].font = Font(bold=True, size=14)
    for c in r[3]:
        c.font = Font(bold=True)
    r.column_dimensions["A"].width = 28
    r.column_dimensions["B"].width = 120
    for row in r.iter_rows(min_row=4):
        row[1].alignment = Alignment(wrap_text=True, vertical="top") if len(row) > 1 else None
    wb.save(uscita)
    print(json.dumps({"file": str(uscita), "pignoramenti": conteggi}, ensure_ascii=False))
