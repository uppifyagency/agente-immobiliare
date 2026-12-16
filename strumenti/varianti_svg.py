#!/usr/bin/env python3
"""Scrive docs/img/tema/<nome>-chiaro.svg e <nome>-scuro.svg da ogni docs/img/<nome>.svg.

Gli SVG di docs/img/ seguono il tema del sistema con @media (prefers-color-scheme: dark). Il README li mostra con
<picture>, che su github.com segue il tema scelto su GitHub: per questo servono due varianti a tema fisso.
- chiaro: senza la regola del tema scuro;
- scuro: la regola del tema scuro vale sempre.

Uso: varianti_svg.py   (rilanciato senza cambi agli SVG non riscrive nulla)
"""
from __future__ import annotations

import pathlib
import re
import runpy
import sys

RADICE = pathlib.Path(__file__).resolve().parent.parent
IMG = RADICE / "docs" / "img"
TEMA = IMG / "tema"
SCURO = re.compile(r"@media \(prefers-color-scheme:dark\)\{(svg\{[^{}]*\})\}\n?")


def varianti() -> dict[pathlib.Path, str]:
    # La copertina ha un generatore proprio e non parte da un SVG adattivo.
    hero = runpy.run_path(str(TEMA / "hero.py"))
    file = {TEMA / f"hero-{tema}.svg": hero["svg"](tema) for tema in hero["TEMI"]}
    for svg in sorted(IMG.glob("*.svg")):
        testo = svg.read_text(encoding="utf-8")
        if not SCURO.search(testo):
            raise SystemExit(f"{svg.name}: manca la regola @media (prefers-color-scheme:dark){{svg{{…}}}}")
        file[TEMA / f"{svg.stem}-chiaro.svg"] = SCURO.sub("", testo)
        file[TEMA / f"{svg.stem}-scuro.svg"] = SCURO.sub(lambda m: m.group(1) + "\n", testo)
    return file


def main() -> int:
    TEMA.mkdir(exist_ok=True)
    attese = varianti()
    for percorso, testo in attese.items():
        if not percorso.exists() or percorso.read_text(encoding="utf-8") != testo:
            percorso.write_text(testo, encoding="utf-8")
            print("scritto", percorso.relative_to(RADICE))
    for vecchio in set(TEMA.glob("*.svg")) - set(attese):
        vecchio.unlink()
        print("tolto", vecchio.relative_to(RADICE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
