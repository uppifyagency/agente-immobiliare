#!/usr/bin/env python3
"""Controlla README e docs/ prima di una modifica alla vetrina: il README è la pagina del repository su GitHub.

1. Ogni SVG di docs/img/ e docs/img/tema/ è XML valido, sotto i 30 KB, senza <script> né attributi on…, e ha la
   regola prefers-reduced-motion se è animato. Le varianti di docs/img/tema/ sono quelle che scrive
   strumenti/varianti_svg.py dagli SVG di oggi.
2. Ogni link relativo (Markdown, href, src) porta a un file che esiste; un'ancora #… porta a un titolo o a un id
   che esiste.
3. Nessun nome vietato (agenzie e persone reali), nessuna email e nessun numero di cellulare. I nomi vietati sono
   scritti come impronte sha256 troncate, così il controllo non li pubblica.

Uso: controlla_vetrina.py   (esce 1 e stampa gli errori se qualcosa non va)
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

RADICE = pathlib.Path(__file__).resolve().parent.parent
LIMITE_SVG = 30 * 1024
VIETATI = {"7ec3997adb00bfdd", "8cd64aee3376732b", "0bcf62b62f026b79", "fe301eaaac49b465"}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
EMAIL_AMMESSE = re.compile(r"@(?:example\.(?:com|org|it)|anthropic\.com)$")
CELLULARE = re.compile(r"(?<!\w)(?:\+39[\s.]?)?3\d{2}[\s.]?\d{3}[\s.]?\d{3,4}(?!\w)")
LINK_MD = re.compile(r"\]\(([^)\s]+)\)")
LINK_HTML = re.compile(r"""(?:href|src|srcset)=["']([^"']+)["']""")
TITOLO = re.compile(r"^#{1,6}\s+(.*?)\s*$", re.M)
ID_HTML = re.compile(r"""\sid=["']([^"']+)["']""")


def pagine() -> list[pathlib.Path]:
    return [RADICE / "README.md", *sorted((RADICE / "docs").rglob("*.md"))]


def svg() -> list[pathlib.Path]:
    return sorted((RADICE / "docs" / "img").glob("*.svg"))


def varianti() -> list[pathlib.Path]:
    return sorted((RADICE / "docs" / "img" / "tema").glob("*.svg"))


def errori_varianti() -> list[str]:
    import varianti_svg  # stessa cartella di questo file
    attese = varianti_svg.varianti()
    e = [f"{p.relative_to(RADICE)}: manca o è vecchia: lancia strumenti/varianti_svg.py"
         for p, testo in attese.items() if not p.exists() or p.read_text(encoding="utf-8") != testo]
    e += [f"{p.relative_to(RADICE)}: non viene da nessun SVG: lancia strumenti/varianti_svg.py"
          for p in set(varianti()) - set(attese)]
    return e


def ancora(titolo: str) -> str:
    """L'ancora che GitHub dà a un titolo Markdown."""
    titolo = re.sub(r"`|\*\*|\[|\]\([^)]*\)", "", titolo).lower()
    return re.sub(r"[^\w\- ]", "", titolo).replace(" ", "-")


def ancore(file: pathlib.Path) -> set[str]:
    testo = file.read_text(encoding="utf-8")
    if file.suffix == ".html":
        return set(ID_HTML.findall(testo))
    return {ancora(t) for t in TITOLO.findall(re.sub(r"```.*?```", "", testo, flags=re.S))}


def errori_svg(file: pathlib.Path) -> list[str]:
    nome = file.relative_to(RADICE)
    dati = file.read_bytes()
    e = []
    if len(dati) > LIMITE_SVG:
        e.append(f"{nome}: {len(dati)} byte, oltre {LIMITE_SVG}")
    try:
        radice = ET.fromstring(dati)
    except ET.ParseError as errore:
        return e + [f"{nome}: XML non valido: {errore}"]
    for nodo in radice.iter():
        if nodo.tag.rsplit("}", 1)[-1] in ("script", "foreignObject"):
            e.append(f"{nome}: contiene <{nodo.tag.rsplit('}', 1)[-1]}>")
        if any(a.lower().startswith("on") for a in nodo.attrib):
            e.append(f"{nome}: attributo di evento su <{nodo.tag.rsplit('}', 1)[-1]}>")
        if nodo.tag.endswith("image") and any(v.startswith("http") for v in nodo.attrib.values()):
            e.append(f"{nome}: immagine esterna")
    testo = dati.decode("utf-8")
    if "@keyframes" in testo and "prefers-reduced-motion" not in testo:
        e.append(f"{nome}: animato senza la regola prefers-reduced-motion")
    if file.parent.name != "tema" and "prefers-color-scheme:dark" not in testo.replace(" ", ""):
        e.append(f"{nome}: manca il tema scuro (prefers-color-scheme: dark)")
    return e


def errori_link(file: pathlib.Path) -> list[str]:
    testo = file.read_text(encoding="utf-8")
    senza_codice = re.sub(r"```.*?```", "", testo, flags=re.S)
    e = []
    for link in LINK_MD.findall(senza_codice) + LINK_HTML.findall(senza_codice):
        if re.match(r"[a-z][a-z0-9+.-]*:", link):
            continue
        percorso, _, frammento = link.partition("#")
        destinazione = (file.parent / percorso).resolve() if percorso else file
        if not destinazione.exists():
            e.append(f"{file.relative_to(RADICE)}: link a {link}: il file non esiste")
        elif frammento and destinazione.suffix in (".md", ".html") and frammento not in ancore(destinazione):
            e.append(f"{file.relative_to(RADICE)}: link a {link}: l'ancora #{frammento} non esiste")
    return e


def errori_nomi(file: pathlib.Path) -> list[str]:
    testo = file.read_text(encoding="utf-8")
    if file.suffix == ".svg":  # solo il testo che si legge: le coordinate dei disegni sembrano numeri di telefono
        testo = " ".join(ET.fromstring(testo).itertext())
    e = []
    for parola in set(re.findall(r"\w+", testo.lower())):
        if hashlib.sha256(parola.encode()).hexdigest()[:16] in VIETATI:
            e.append(f"{file.relative_to(RADICE)}: nome vietato ({parola[:2]}…): usa un nome inventato")
    for email in EMAIL.findall(testo):
        if not EMAIL_AMMESSE.search(email):
            e.append(f"{file.relative_to(RADICE)}: email {email}: usa un indirizzo @example.com")
    for numero in CELLULARE.findall(testo):
        e.append(f"{file.relative_to(RADICE)}: numero di cellulare {numero}: togli il numero")
    return e


def tutti_gli_errori() -> list[str]:
    e = errori_varianti()
    for file in svg() + varianti():
        e += errori_svg(file) + errori_nomi(file)
    for file in pagine():
        e += errori_link(file) + errori_nomi(file)
    return e


def main() -> int:
    e = tutti_gli_errori()
    for riga in e:
        print(riga)
    print(f"{len(svg()) + len(varianti())} SVG e {len(pagine())} pagine controllati: " + ("tutto a posto" if not e else f"{len(e)} errori"))
    return 1 if e else 0


if __name__ == "__main__":
    sys.exit(main())
