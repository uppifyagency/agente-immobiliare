#!/usr/bin/env python3
"""Il predicato di "fatto" per portale. VERDE solo se:
1. la mappa passa valida_filtri;
2. ogni voce ha una prova e l'ultima esecuzione di ogni prova è APPLICATO (prove/prova_mappa/<portale>.tsv) con
   l'impronta di comportamento della prova registrata in prove/prova_mappa/impronte.json (strumenti/impronta.py);
3. Client.FILTRI coincide con le chiavi della mappa (tolte comune, contratto, pagina);
4. ogni chiave canonica che manca dalla mappa sta in `assenti` con la sua evidenza;
5. tests/clienti/test_<portale>.py passa offline.
Uso: cancello.py [portale ...]   (esce 1 se un portale non è verde)
"""
import json, pathlib, subprocess, sys

RADICE = pathlib.Path(__file__).resolve().parent.parent
FILTRI = RADICE / "plugin" / "motore" / "filtri"
sys.path[:0] = [str(RADICE / "strumenti"), str(RADICE / "plugin")]
from valida_filtri import CANONICHE, errori  # noqa: E402
from timbra_live import esito_voce, ultime  # noqa: E402
from prova_mappa import POSIZIONALI  # noqa: E402
from motore.clienti import PORTALI  # noqa: E402


def controlla(portale: str) -> list[str]:
    d = json.loads((FILTRI / f"{portale}.json").read_text(encoding="utf-8"))
    rossi = [f"schema: {e}" for e in errori(d)]
    righe = ultime(portale)
    for v in d["filtri"]:
        ok, trovate = esito_voce(v, righe)
        if not ok:
            stato = ",".join(r["esito"] if r else "mai provata" for r in trovate) or "senza prova"
            rossi.append(f"voce {v['chiave']} ({v['parametro']}): {stato}")
        elif v["verifica"] != "live":
            rossi.append(f"voce {v['chiave']}: prova passata ma non timbrata (lancia timbra_live.py)")
    chiavi = {v["chiave"] for v in d["filtri"]}
    try:
        filtri_client = set(PORTALI[portale].FILTRI)
        attese = chiavi - POSIZIONALI
        if filtri_client != attese:
            rossi.append(f"client: manca {sorted(attese - filtri_client)}, in più {sorted(filtri_client - attese)}")
    except AttributeError:
        rossi.append("client: nessun attributo FILTRI")
    assenti = {a["chiave"] for a in d.get("assenti", []) if a.get("evidenza")}
    scoperte = sorted(set(CANONICHE) - chiavi - assenti)
    if scoperte:
        rossi.append(f"canoniche né mappate né assenti con evidenza: {scoperte}")
    test = RADICE / "tests" / "clienti" / f"test_{portale}.py"
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", str(test)], cwd=RADICE, capture_output=True,
                       text=True, encoding="utf-8")
    if r.returncode:
        rossi.append(f"test: {(r.stdout + r.stderr).strip().splitlines()[-1:]}")
    return rossi


if __name__ == "__main__":
    nomi = sys.argv[1:] or sorted(x.stem for x in FILTRI.glob("*.json"))
    tutti = True
    for n in nomi:
        rossi = controlla(n)
        tutti &= not rossi
        print(f"{'VERDE' if not rossi else 'ROSSO'} {n} ({len(rossi)})")
        for x in rossi[:40]:
            print("   ", x)
    sys.exit(0 if tutti else 1)
