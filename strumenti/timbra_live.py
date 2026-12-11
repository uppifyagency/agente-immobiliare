#!/usr/bin/env python3
"""Unico punto che scrive `verifica: live`. Idempotente.

Una voce di plugin/motore/filtri/<portale>.json è live solo se l'ultima riga di prove/prova_mappa/<portale>.tsv per
ognuna delle sue prove dice APPLICATO. Una prova vale solo se la sua impronta di comportamento attuale (strumenti/impronta.py)
è quella registrata in prove/prova_mappa/impronte.json e la riga è più recente del momento in cui è stata registrata.
Una voce live che non lo è più torna "har".
Uso: timbra_live.py [portale ...]
"""
import csv, json, pathlib, sys

RADICE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "strumenti"))
from impronta import attuali as impronte_attuali  # noqa: E402
from prova_mappa import id_da_riga, id_prova, impronte, prove_di, tsv  # noqa: E402

ETICHETTA = "[prova_mappa "


def ultime(portale: str) -> dict:
    f = tsv(portale)
    if not f.exists():
        return {}
    attuali, registrate = impronte_attuali(portale), impronte().get(portale, {})
    out = {}
    for r in csv.DictReader(f.open(encoding="utf-8"), delimiter="\t"):
        registrata = registrate.get(i := id_da_riga(r))
        if registrata is None or registrata["impronta"] != attuali.get(i):
            r = {**r, "esito": f"VECCHIA ({r['esito']} su un client diverso: impronta attuale non registrata in impronte.json)"}
        elif r["ora"] < registrata["dal"]:
            r = {**r, "esito": f"VECCHIA ({r['esito']} prima della modifica del client {registrata['dal']})"}
        out[i] = r
    return out


def esito_voce(voce: dict, righe: dict) -> tuple[bool, list[dict]]:
    trovate = [righe.get(id_prova(voce["chiave"], voce["parametro"], p)) for p in prove_di(voce)]
    return bool(trovate) and all(r and r["esito"] == "APPLICATO" for r in trovate), trovate


def timbra(portale: str) -> tuple[int, int]:
    p = RADICE / "plugin" / "motore" / "filtri" / f"{portale}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    righe = ultime(portale)
    su = giu = 0
    for voce in d["filtri"]:
        ok, trovate = esito_voce(voce, righe)
        ev = voce["evidenza"].split(ETICHETTA)[0].rstrip()
        if ok:
            prove = "; ".join(f"{r['valore']} {r['comune']} {r['contratto']}: {r['base']}->{r['con_filtro']} ({r['ora']})"
                              for r in trovate)
            voce["evidenza"] = f"{ev} {ETICHETTA}{prove}]"
            su += voce["verifica"] != "live"
            voce["verifica"] = "live"
        elif voce["verifica"] == "live":
            voce["verifica"], voce["evidenza"] = "har", ev
            giu += 1
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return su, giu


if __name__ == "__main__":
    nomi = sys.argv[1:] or sorted(x.stem for x in (RADICE / "plugin" / "motore" / "filtri").glob("*.json"))
    for n in nomi:
        su, giu = timbra(n)
        print(f"{n:14} promosse={su} declassate={giu}")
