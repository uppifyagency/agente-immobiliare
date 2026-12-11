"""Separa compravendite e successioni dal testo OCR delle Domande del Tavolare (intavolazioni di proprietà).

    python classifica_domande.py <ocr.json di ocr_windows.ps1> <uscita.json>   (sul PC dell'agenzia)

Il titolo dell'atto sta dopo «sulla base» o «in base» nella Domanda: si cercano lì le parole chiave, e solo se lì non
ci sono nel resto del testo. Quello che resta «da leggere» va guardato a vista. Scrive {"<GN>": {"titolo", "dove"}}
e stampa i conteggi.
"""
import json
import re
import sys
from collections import Counter

# Decide la parola che compare per prima: dopo «sulla base» il notaio nomina il titolo, e solo dopo, a volte, la
# provenienza (un contratto di compravendita cita spesso l'eredità da cui il venditore aveva l'immobile).
TITOLI = [
    ("successione", r"eredit|successio|testament"),
    ("asta o trasferimento giudiziale", r"decreto di trasferimento|\basta\b"),
    ("compravendita", r"compravendit|\bvendit|\bvende\b|\bacquist"),
    ("donazione", r"donazion"),
    ("divisione", r"\bdivision"),
    ("permuta", r"\bpermut"),
]
PASSO_DEL_TITOLO = re.compile(r"(sulla base|in base|in forza|in esecuzione)(.{0,500})", re.S)


def titolo(testo: str) -> tuple[str, str]:
    """(titolo, dove l'ha trovato): «passo del titolo», «resto del testo» o «nessuna parola chiave»."""
    t = re.sub(r"\s+", " ", testo.lower())
    passi = " ".join(m.group(2) for m in PASSO_DEL_TITOLO.finditer(t))
    for zona, nome_zona in ((passi, "passo del titolo"), (t, "resto del testo")):
        trovati = [(m.start(), nome) for nome, parole in TITOLI if (m := re.search(parole, zona))]
        if trovati:
            return min(trovati)[1], nome_zona
    return "da leggere", "nessuna parola chiave"


def per_gn(ocr: dict) -> dict:
    """Le pagine di uno stesso GN unite nell'ordine: `<numero>-<anno>-Domanda-p<n>.png`."""
    testi = {}
    for nome in sorted(ocr, key=lambda n: (n.split("-Domanda")[0], n)):
        gn = nome.split("-Domanda")[0]
        testi[gn] = testi.get(gn, "") + "\n" + ocr[nome]
    return testi


if __name__ == "__main__":
    esiti = {gn: dict(zip(("titolo", "dove"), titolo(t))) for gn, t in per_gn(json.load(open(sys.argv[1], encoding="utf-8-sig"))).items()}  # BOM di PowerShell
    json.dump(esiti, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(Counter(e["titolo"] for e in esiti.values()).most_common())
    print(Counter(e["dove"] for e in esiti.values()).most_common())
