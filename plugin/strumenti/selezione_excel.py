"""Tutte le case di una ricerca in un Excel, accanto alla proposta corta in chat (Vlad, 14/12/2026).

    python strumenti/selezione_excel.py <file di unione .json> <giudizi .json> <uscita .xlsx>

La proposta in chat resta di 3-5 case. Il file elenca ogni casa che `unisci` ha trovato, con l'esito: così l'agente
ha già il resto se il cliente vuole altro, senza rifare la ricerca. Le case che Claude non ha giudicato restano
«non valutata»: rispettano i filtri passati ai portali, ma nessuno le ha lette una per una.

giudizi.json, scritto da Claude: le chiavi sono il link di un annuncio qualsiasi della casa.
    {"richiesta": "trilocale a Trieste, max 250.000 €, ascensore",
     "case": {"<link>": {"esito": "proposta 1" | "scartata" | "copia di <link>" | "tenuta",
                         "motivo": "...", "da_verificare": "..."}}}
"""
import json
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

COLONNE = ["Esito", "Motivo", "Da verificare", "Titolo", "Indirizzo", "Zona", "Prezzo €", "Mq", "Locali", "Bagni",
           "Piano", "Ascensore", "Condizione", "Agenzia", "Portali", "Link 1", "Link 2", "Link 3", "Link 4"]
COLORI = {"proposta": "E2EFDA", "tenuta": "FFF2CC", "copia": "EDEDED", "scartata": "FCE4D6"}


def primo(annunci: list[dict], campo: str):
    """Il primo valore presente fra gli annunci della stessa casa (i portali danno dati diversi)."""
    return next((a.get(campo) for a in annunci if a.get(campo) not in (None, "", [])), None)


def ordine(esito: str) -> tuple:
    if esito.startswith("proposta"):
        cifre = "".join(c for c in esito if c.isdigit())
        return (0, int(cifre or 99))
    return ({"tenuta": 1, "non valutata": 2, "scartata": 4}.get(esito, 3), 0)


def main(unione: str, giudizi: str, uscita: str) -> None:
    gruppi = json.loads(Path(unione).read_text(encoding="utf-8"))["gruppi"]
    g = json.loads(Path(giudizi).read_text(encoding="utf-8-sig"))
    case = g.get("case", {})
    righe, usati = [], set()
    for gruppo in gruppi:
        link = [x["url"] if isinstance(x, dict) else x for x in gruppo["link"]]
        chiave = next((l for l in link if l in case), None)
        giudizio = case.get(chiave, {}) if chiave else {}
        if chiave:
            usati.add(chiave)
        ann = gruppo["annunci"]
        prezzo = primo(ann, "prezzo")
        righe.append([giudizio.get("esito", "non valutata"), giudizio.get("motivo", ""), giudizio.get("da_verificare", ""),
                      gruppo["etichetta"], primo(ann, "indirizzo"), primo(ann, "zona"), prezzo, primo(ann, "mq"),
                      primo(ann, "locali"), primo(ann, "bagni"), primo(ann, "piano"), primo(ann, "ascensore"),
                      primo(ann, "condizione"), primo(ann, "agenzia"), ", ".join(gruppo["portali"])] + link[:4])
    ignoti = sorted(set(case) - usati)
    righe.sort(key=lambda r: (ordine(r[0]), r[6] if isinstance(r[6], (int, float)) else 10**9))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Case"
    ws.append([f"Ricerca: {g.get('richiesta', '')}"])
    ws["A1"].font = Font(bold=True, size=13)
    conteggio = {e: sum(1 for r in righe if r[0].startswith(e)) for e in ("proposta", "tenuta", "non valutata", "copia", "scartata")}
    ws.append([f"{len(righe)} case trovate: " + ", ".join(f"{n} {e}" for e, n in conteggio.items() if n)
               + ". «Non valutata» = rispetta i filtri dei portali, ma non è stata letta una per una."])
    ws.append(COLONNE)
    for c in ws[3]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for r in righe:
        ws.append([v if not isinstance(v, (list, dict)) else json.dumps(v, ensure_ascii=False) for v in r])
        riga = ws.max_row
        colore = next((c for e, c in COLORI.items() if r[0].startswith(e)), None)
        if colore:
            for col in range(1, len(COLONNE) + 1):
                ws.cell(riga, col).fill = PatternFill("solid", fgColor=colore)
        for col in range(16, 20):
            cella = ws.cell(riga, col)
            if cella.value:
                cella.hyperlink = cella.value
                cella.font = Font(color="0563C1", underline="single")
    for i, w in enumerate([14, 40, 30, 36, 26, 18, 10, 6, 7, 6, 8, 9, 14, 22, 18, 30, 30, 30, 30], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for riga in ws.iter_rows(min_row=4):
        for c in riga[:3]:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B4"
    ws.auto_filter.ref = f"A3:{get_column_letter(len(COLONNE))}{ws.max_row}"
    wb.save(uscita)
    print(json.dumps({"file": uscita, "case": len(righe), **conteggio, "giudizi_senza_casa": ignoti}, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:4])
