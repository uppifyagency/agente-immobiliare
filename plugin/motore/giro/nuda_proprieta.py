"""Lista per la nuda proprietà dal foglio unico della mappatura (sul PC dell'agenzia, i dati non escono da lì).

    python nuda_proprieta.py <mappatura.xlsx> <uscita.xlsx>

Prende dal foglio «Persone» chi ha almeno un'abitazione in piena proprietà e:
- «87 anni e oltre»: la lista principale;
- «80-86 anni»: la seconda fila;
- «Età da verificare»: data di nascita assente e codice fiscale con anno compatibile con due secoli, che può voler dire più di 100 anni
  (il CF non dice il secolo).
In ogni foglio prima chi ha un telefono, poi gli altri, con «Come trovare il telefono» compilato.
"""
import sys
from datetime import date, datetime

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

OGGI = date.today()
MESI_CF = "ABCDEHLMPRST"


def nascita(valore, cf: str):
    """(data di nascita, fonte): dal catasto se c'è, altrimenti dal CF quando il secolo è certo."""
    if isinstance(valore, datetime):
        return valore.date(), "catasto"
    if isinstance(valore, date):
        return valore, "catasto"
    if isinstance(valore, str) and valore.strip():
        for formato in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(valore.strip()[:10], formato).date(), "catasto"
            except ValueError:
                pass
    cf = str(cf or "").upper()
    if len(cf) == 16 and cf[6:8].isdigit() and cf[8] in MESI_CF and cf[9:11].isdigit():
        if int(cf[6:8]) <= OGGI.year % 100:
            return None, "CF con secolo incerto"
        try:
            return date(1900 + int(cf[6:8]), MESI_CF.index(cf[8]) + 1, int(cf[9:11]) % 40), "codice fiscale"
        except ValueError:
            pass
    return None, "assente"


def eta(n: date) -> int:
    return OGGI.year - n.year - ((OGGI.month, OGGI.day) < (n.month, n.day))


def main(sorgente: str, uscita: str) -> None:
    wb = openpyxl.load_workbook(sorgente, read_only=True)
    righe = list(wb["Persone"].iter_rows(values_only=True))
    h = {nome: i for i, nome in enumerate(righe[0])}
    gruppi = {"87 anni e oltre": [], "80-86 anni": [], "Età da verificare": []}
    for r in righe[1:]:
        if not r[h["Piena proprietà"]]:
            continue
        n, fonte = nascita(r[h["Data nascita"]], r[h["Codice fiscale"]])
        anni = eta(n) if n else None
        if anni is not None and anni >= 87:
            gruppo = "87 anni e oltre"
        elif anni is not None and anni >= 80:
            gruppo = "80-86 anni"
        elif anni is None and fonte == "CF con secolo incerto":
            gruppo = "Età da verificare"
        else:
            continue
        telefono = r[h["Telefono"]]
        if telefono:
            come = "c'è già"
        elif r[h["Esito AXAS"]]:
            come = "AXAS l'ha già chiamato: chiedere il numero ad AXAS"
        else:
            come = "Real Maps (crediti dell'agenzia), poi elenco telefonico a mano"
        gruppi[gruppo].append([r[h["Zona"]], r[h["Cognome"]], r[h["Nome"]], r[h["Codice fiscale"]], n, anni, fonte,
                               r[h["N. abitazioni"]], r[h["Piena proprietà"]], telefono, r[h["Altri telefoni"]],
                               r[h["Email"]], r[h["Esito AXAS"]], come, "", ""])

    out = openpyxl.Workbook()
    ws = out.active
    ws.title = "Leggimi"
    conteggi = {g: (len(v), sum(1 for x in v if x[9])) for g, v in gruppi.items()}
    for riga in [
        [f"Nuda proprietà: proprietari anziani nelle zone mappate, al {OGGI:%d/%m/%Y}"], [],
        ["Da dove", "Foglio unico della mappatura per zone. Solo persone con almeno un'abitazione in piena proprietà: chi ha già "
                    "nuda proprietà o usufrutto su una casa non è candidato per quella casa."],
        ["Fogli"] + ["; ".join(f"{g}: {n} persone, {t} con telefono" for g, (n, t) in conteggi.items())],
        ["Età", "Dalla data di nascita del catasto; se manca, dal codice fiscale. Il CF non dice il secolo: con anno "
                "compatibile con due secoli la persona può avere più di 100 anni, ed è nel foglio «Età da verificare»."],
        ["Ordine", "In ogni foglio prima chi ha il telefono, poi per età dal più anziano."],
        ["Esito e note", "Colonne vuote da compilare da chi chiama."],
        ["Prima di chiamare", "Verificare i numeri nel Registro delle opposizioni. Dati personali: non vanno in Delera "
                              "e non si inoltrano fuori dall'agenzia."],
    ]:
        ws.append(riga)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 120
    for r in ws.iter_rows(min_row=3):
        if len(r) > 1:
            r[1].alignment = Alignment(wrap_text=True, vertical="top")

    intestazione = ["Zona", "Cognome", "Nome", "Codice fiscale", "Nato il", "Età", "Età da", "N. abitazioni",
                    "Piena proprietà", "Telefono", "Altri telefoni", "Email", "Esito AXAS", "Come trovare il telefono",
                    "Esito chiamata", "Note"]
    for gruppo, elenco in gruppi.items():
        f = out.create_sheet(gruppo)
        f.append(intestazione)
        for c in f[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F4E78")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        elenco.sort(key=lambda x: (not x[9], -(x[5] or 0)))
        for x in elenco:
            f.append(x)
        for r in range(2, f.max_row + 1):
            f.cell(r, 5).number_format = "DD/MM/YYYY"
        for i, w in enumerate([12, 16, 14, 19, 11, 6, 14, 8, 30, 14, 18, 24, 16, 34, 18, 24], 1):
            f.column_dimensions[get_column_letter(i)].width = w
        f.freeze_panes = "C2"
        f.auto_filter.ref = f"A1:{get_column_letter(len(intestazione))}{f.max_row}"
    out.save(uscita)
    print({g: {"persone": n, "con_telefono": t} for g, (n, t) in conteggi.items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
