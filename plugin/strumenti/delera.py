"""Il CRM Delera dell'agenzia dall'API v2, dalla riga di comando. Lo usa la skill `delera`.

  python strumenti/delera.py mappa                         utenti, pipeline e fasi, calendari, campi, oggetti, collegamenti
  python strumenti/delera.py api GET /contacts/ID
  python strumenti/delera.py api POST /contacts/ -c locationId=_LOCATION_ -c firstName=Mario -c lastName=Rossi
  python strumenti/delera.py api PUT /opportunities/ID --corpo @percorso/corpo.json
  python strumenti/delera.py lotto chiamate.jsonl          una chiamata per riga: {"metodo","percorso","query","corpo"}
  python strumenti/delera.py immobile stato                cosa manca dell'oggetto Immobile (solo lettura)
  python strumenti/delera.py immobile prepara              crea oggetto, campi e collegamenti che mancano
  python strumenti/delera.py immobile cerca "via roma"     schede Immobile per parola dell'indirizzo
  python strumenti/delera.py immobile leggi ID             le proprietà di una scheda
  python strumenti/delera.py immobile crea immobile.json   crea la scheda, o ritrova quella con lo stesso indirizzo

`_LOCATION_` nel percorso, nella query e nel corpo diventa l'id della location. `-q chiave=valore` aggiunge alla query.
`-c chiave=valore` costruisce il corpo (il valore è letto come JSON se lo è, altrimenti come testo; `a.b=x` annida).
Accesso: il PIT salvato dalla configurazione guidata e la location di agenzia.toml.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # la cartella del plugin, per motore

from motore import agenzia, delera  # noqa: E402


def coppie(voci: list[str]) -> dict:
    risultato: dict = {}
    for voce in voci:
        chiave, _, testo = voce.partition("=")
        try:
            valore = json.loads(testo)
        except json.JSONDecodeError:
            valore = testo
        nodo = risultato
        *genitori, ultima = chiave.split(".")
        for g in genitori:
            nodo = nodo.setdefault(g, {})
        nodo[ultima] = valore
    return risultato


def leggi_corpo(testo: str | None, campi: list[str]):
    if testo is None:
        return coppie(campi) if campi else None
    if testo == "-":
        grezzo = sys.stdin.read()
    elif testo.startswith("@"):
        grezzo = Path(testo[1:]).read_text(encoding="utf-8-sig")
    else:
        grezzo = testo
    corpo = json.loads(grezzo)
    if campi:
        corpo.update(coppie(campi))
    return corpo


def stampa(dati) -> None:
    print(json.dumps(dati, ensure_ascii=False, indent=1))


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="delera.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    comandi = p.add_subparsers(dest="comando", required=True)
    comandi.add_parser("mappa")
    api = comandi.add_parser("api")
    api.add_argument("metodo", type=str.upper, choices=["GET", "POST", "PUT", "PATCH", "DELETE"])
    api.add_argument("percorso")
    api.add_argument("-q", action="append", default=[], metavar="chiave=valore")
    api.add_argument("-c", action="append", default=[], metavar="chiave=valore")
    api.add_argument("--corpo", help="JSON, @file.json oppure - per lo standard input")
    lotto = comandi.add_parser("lotto")
    lotto.add_argument("file", help='una chiamata per riga: {"metodo", "percorso", "query", "corpo"}')
    immobile = comandi.add_parser("immobile")
    azione = immobile.add_subparsers(dest="azione", required=True)
    azione.add_parser("stato")
    azione.add_parser("prepara")
    azione.add_parser("cerca").add_argument("parola")
    azione.add_parser("leggi").add_argument("id")
    azione.add_parser("crea").add_argument("file", help="JSON con le chiavi dei campi senza prefisso (indirizzo, citta, …)")
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    a = parser().parse_args(argv)
    try:
        d = delera.Delera.da_configurazione()
        return esegui(d, a)
    except (delera.ErroreDelera, agenzia.ErroreConfigurazione) as errore:
        print(f"Fermato: {errore}", file=sys.stderr)
        return 2


def esegui(d: delera.Delera, a: argparse.Namespace) -> int:
    if a.comando == "mappa":
        stampa(delera.mappa(d))
        return 0
    if a.comando == "api":
        query = {k: v for k, _, v in (q.partition("=") for q in a.q)}
        stato, dati = d.chiama(a.metodo, a.percorso, query, leggi_corpo(a.corpo, a.c))
        stampa({"stato": stato, "risposta": dati})
        return 0 if stato < 400 else 1
    if a.comando == "lotto":
        righe = [json.loads(r) for r in Path(a.file).read_text(encoding="utf-8-sig").splitlines() if r.strip()]
        for numero, riga in enumerate(righe, 1):
            stato, dati = d.chiama(riga["metodo"], riga["percorso"], riga.get("query"), riga.get("corpo"))
            stampa({"riga": numero, "di": len(righe), "stato": stato, "risposta": dati})
            if stato >= 400:
                print(f"Fermato alla riga {numero} di {len(righe)}: le righe successive non sono partite.", file=sys.stderr)
                return 1
        return 0
    if a.azione == "stato":
        stampa(delera.stato_immobile(d))
    elif a.azione == "prepara":
        fatto = delera.prepara_immobile(d)
        stampa({"creati": fatto, "stato": delera.stato_immobile(d)})
    elif a.azione == "cerca":
        stampa(delera.cerca_immobili(d, a.parola))
    elif a.azione == "leggi":
        stampa(delera.scheda_immobile(d, a.id))
    else:
        id_record, creato = delera.crea_immobile(d, json.loads(Path(a.file).read_text(encoding="utf-8-sig")))
        stampa({"id": id_record, "creato": creato, "riletto": delera.scheda_immobile(d, id_record)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
