#!/usr/bin/env python3
"""Valida plugin/motore/filtri/<portale>.json contro SCHEMA.md della stessa cartella e stampa la matrice chiave canonica x portale."""
import json, pathlib, re, sys

CARTELLA = pathlib.Path(__file__).resolve().parent.parent / "plugin" / "motore" / "filtri"
CANONICHE = re.findall(r"[a-z_]+", (CARTELLA / "SCHEMA.md").read_text(encoding="utf-8").split("Usa una chiave canonica quando il significato coincide:")[1].split("Un filtro che")[0])
POSIZIONI = {"query", "percorso", "corpo"}
TIPI = {"intero", "decimale", "booleano", "enum", "multiplo", "testo", "intervallo"}
VERIFICHE = {"live", "har", "dedotto"}
ATTESE = {"meno", "diverso", "ordine_asc", "ordine_desc", "ordine_diverso", "pagina"}


def errori(d: dict) -> list[str]:
    e = []
    for k in ("portale", "url_base_ricerca", "come_si_applicano", "fonte_catalogo", "filtri", "non_trovati", "note"):
        if k not in d:
            e.append(f"manca {k}")
    if "descrizione" in d and not (isinstance(d["descrizione"], str) and d["descrizione"].strip()):
        e.append(f"descrizione {d['descrizione']!r}: atteso un testo non vuoto")
    viste = set()
    for i, f in enumerate(d.get("filtri", [])):
        dove = f"filtri[{i}] {f.get('chiave')}"
        for k in ("chiave", "etichetta", "gruppo", "parametro", "posizione", "tipo", "valori", "esempio", "evidenza", "verifica"):
            if k not in f:
                e.append(f"{dove}: manca {k}")
        if f.get("posizione") not in POSIZIONI: e.append(f"{dove}: posizione {f.get('posizione')!r}")
        if f.get("tipo") not in TIPI: e.append(f"{dove}: tipo {f.get('tipo')!r}")
        if f.get("verifica") not in VERIFICHE: e.append(f"{dove}: verifica {f.get('verifica')!r}")
        if f.get("tipo") in ("enum", "multiplo") and not f.get("valori"): e.append(f"{dove}: {f['tipo']} senza valori")
        if not re.fullmatch(r"[a-z0-9_]+", f.get("chiave", "")): e.append(f"{dove}: chiave non snake_case")
        if (f.get("chiave"), f.get("parametro")) in viste: e.append(f"{dove}: doppione")
        viste.add((f.get("chiave"), f.get("parametro")))
        for pr in ([] if f.get("prova") is None else f["prova"] if isinstance(f["prova"], list) else [f["prova"]]):
            if "valore" not in pr or pr.get("attesa") not in ATTESE: e.append(f"{dove}: prova malformata {pr}")
    chiavi = {f.get("chiave") for f in d.get("filtri", [])}
    for a in d.get("assenti", []):
        if a.get("chiave") not in CANONICHE or a["chiave"] in chiavi or not a.get("evidenza"):
            e.append(f"assenti: voce non valida {a}")
    return e


if __name__ == "__main__":
    mappe = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(CARTELLA.glob("*.json"))}
    tot = 0
    for nome, d in mappe.items():
        e = errori(d)
        tot += len(e)
        n = d.get("filtri", [])
        conta = {v: sum(f.get("verifica") == v for f in n) for v in VERIFICHE}
        print(f"{'OK ' if not e else 'KO '} {nome:14} filtri={len(n):3} live={conta['live']} har={conta['har']} dedotto={conta['dedotto']}")
        for x in e[:15]:
            print("     ", x)
    if "--matrice" in sys.argv:
        print("\nchiave".ljust(22) + "".join(n[:10].ljust(11) for n in mappe))
        for c in CANONICHE:
            riga = [next((f["verifica"][0].upper() for f in d.get("filtri", []) if f.get("chiave") == c), ".") for d in mappe.values()]
            print(c.ljust(21) + "".join(x.ljust(11) for x in riga))
    sys.exit(1 if tot else 0)
