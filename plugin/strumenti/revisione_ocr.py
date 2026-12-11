"""Revisione avversaria di un'estrazione da documenti scansionati, fatta da agenti separati del Claude Code di questo computer.

    python revisione_ocr.py domande <cartella> <file esiti .json> [per strato=15]
    python revisione_ocr.py titoli  <cartella> <titoli-letti.json> [quanti=20]

Regola: ogni estrazione con l'OCR la verifica un agente separato che cerca di dimostrarla
sbagliata. Lo script sceglie un campione a caso (seme fisso), lo divide in gruppi da 15 e per ogni gruppo lancia una
sessione nuova di `claude -p` che guarda le immagini e giudica ogni voce: «confermato», «sbagliato» (con il valore
giusto e le parole dell'atto) o «non verificabile». Scrive `revisione-<nome del file esiti>` nella cartella e stampa
quanti errori trova per strato.

- `domande`: esiti di classifica_domande.py, {"<GN>": {"titolo", "dove"}}; strati = valori di «dove» (OCR dal passo
  del titolo, OCR dal resto del testo, letto a vista).
- `titoli`: letture dei Titoli dei pignoramenti, {"<n>/<anno>": {"importo_precetto_totale", "immobili", …}}; si
  verificano credito per cui si procede, indirizzo e piano del primo immobile.
"""
import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

SEME = 10122026
GRUPPO = 15
REGOLE = """Sei un revisore avversario. Un altro agente ha estratto i dati qui sotto da documenti scansionati del Tavolare
(con l'OCR o leggendoli). Il tuo compito è trovare i suoi errori: parti dall'idea che possa sbagliare, non fidarti
dei valori dati e controlla ogni voce sulle immagini. Solo lettura, dati riservati: non copiarli altrove e non aprire
altri file oltre a quelli indicati.

Per ogni voce rispondi con un verdetto:
- "confermato" se le immagini dicono quello che c'è scritto;
- "sbagliato" se dicono altro: scrivi il valore giusto;
- "non verificabile" se le immagini non bastano (pagina illeggibile o dato assente).
Riporta sempre, al massimo in 20 parole, le parole dell'atto su cui basi il verdetto.

Scrivi il risultato nel file {uscita} come oggetto JSON {{"<chiave>": {{"verdetto": "...", "valore_giusto": "...",
"parole": "..."}}}} e rispondi solo "fatto, N verificati".
"""


def campione_domande(esiti: dict, per_strato: int) -> dict:
    r = random.Random(SEME)
    strati = defaultdict(list)
    for gn, v in sorted(esiti.items()):
        strati[v["dove"]].append(gn)
    scelti = {}
    for strato, gns in sorted(strati.items()):
        for gn in r.sample(gns, min(per_strato, len(gns))):
            scelti[gn] = strato
    return scelti


def richiesta_domande(cartella: Path, esiti: dict, gns: list[str], uscita: Path) -> str:
    voci = "\n".join(f'- {gn}: titolo dichiarato «{esiti[gn]["titolo"]}». Immagini: {cartella}\\{gn}-Domanda-p1.png '
                     f'e, se esiste, {cartella}\\{gn}-Domanda-p2.png' for gn in gns)
    return (REGOLE.format(uscita=uscita) + "\nOgni voce è una Domanda di intavolazione della proprietà. Il dato da "
            "verificare è il titolo per cui si chiede l'intavolazione (di solito dopo «sulla base» o «in base»): "
            "compravendita, successione, donazione, divisione, permuta, asta, altro.\n\n" + voci)


def richiesta_titoli(cartella: Path, letti: dict, chiavi: list[str], uscita: Path) -> str:
    righe = []
    for k in chiavi:
        t = letti[k]
        primo = (t.get("immobili") or [{}])[0]
        gn = k.replace("/", "-")
        righe.append(f'- {k}: credito per cui si procede {t.get("importo_precetto_totale")} €, indirizzo '
                     f'«{primo.get("via")} {primo.get("civico")}», piano «{primo.get("piano")}». Immagini: '
                     f'{cartella}\\{gn}-Titolo-p1.png, -p2.png, -p3.png')
    return (REGOLE.format(uscita=uscita) + "\nOgni voce è un atto di pignoramento. Verifica tre dati: il credito "
            "per cui si procede (totale del precetto o somma per cui si pignora, non l'ipoteca né il mutuo "
            "originario), l'indirizzo e il piano del primo immobile. Un verdetto unico per voce: «sbagliato» se "
            "anche uno dei tre lo è, e in valore_giusto scrivi quali.\n\n" + "\n".join(righe))


def main() -> None:
    tipo, cartella, file_esiti = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    esiti = json.loads(file_esiti.read_text(encoding="utf-8-sig"))
    if tipo == "domande":
        scelti = campione_domande(esiti, int(sys.argv[4]) if len(sys.argv) > 4 else 15)
    else:
        con_png = [k for k in sorted(esiti) if (cartella / f"{k.replace('/', '-')}-Titolo-p1.png").exists()]
        scelti = {k: "Titolo letto" for k in random.Random(SEME).sample(con_png, min(int(sys.argv[4]) if len(sys.argv) > 4 else 20, len(con_png)))}
    chiavi = list(scelti)
    verdetti = {}
    for i in range(0, len(chiavi), GRUPPO):
        uscita = cartella / f"revisione-{file_esiti.stem}-{i // GRUPPO + 1}.json"
        if not uscita.exists():
            gruppo = chiavi[i:i + GRUPPO]
            testo = (richiesta_domande if tipo == "domande" else richiesta_titoli)(cartella, esiti, gruppo, uscita)
            # Su Windows `claude` è uno script .cmd: lo trova solo la shell. Su macOS la lista va passata senza shell.
            r = subprocess.run(["claude", "-p", "--allowedTools", "Read,Write"], input=testo, text=True,
                               encoding="utf-8", capture_output=True, cwd=str(cartella),
                               shell=sys.platform == "win32")
            print(f"gruppo {i // GRUPPO + 1}: {r.stdout.strip()[:200]}")
        if uscita.exists():
            verdetti.update(json.loads(uscita.read_text(encoding="utf-8-sig")))

    conteggi = defaultdict(Counter)
    for k, strato in scelti.items():
        conteggi[strato][(verdetti.get(k) or {}).get("verdetto", "mancante")] += 1
    for strato, c in conteggi.items():
        print(f"{strato}: " + ", ".join(f"{v} {n}" for v, n in c.most_common()))
    sbagliati = {k: v for k, v in verdetti.items() if v.get("verdetto") == "sbagliato"}
    for k, v in sbagliati.items():
        dichiarato = esiti[k].get("titolo") if tipo == "domande" else esiti[k].get("importo_precetto_totale")
        print(f"SBAGLIATO {k} ({scelti.get(k)}): dichiarato {dichiarato} · giusto {v.get('valore_giusto')}")
    (cartella / f"revisione-{file_esiti.stem}.json").write_text(json.dumps(
        {"campione": scelti, "verdetti": verdetti}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
