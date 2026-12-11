#!/usr/bin/env python3
"""Fa girare ogni client generato sul suo trasporto vero: Bologna, vendita, prezzo max 300000, pagina 1. Esito in TSV.

Uso: banco_live.py portale [portale ...] [--senza-prezzo]
"""
import datetime, pathlib, sys, time, traceback

RADICE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "plugin"))
from motore.clienti import PORTALI  # noqa: E402
from motore.trasporto import Bloccato, apri  # noqa: E402

SENZA_PREZZO = "--senza-prezzo" in sys.argv
TSV = RADICE / "prove" / "banco_live.tsv"


def prova(nome):
    Client = PORTALI[nome]
    t0 = time.time()
    try:
        with apri(Client) as t:
            p = Client(t).cerca("Bologna", "vendita", **({} if SENZA_PREZZO else {"prezzo_max": 300000}))
        n = len(p.annunci)
        pieni = sum(1 for a in p.annunci if a.id and a.url and a.prezzo)
        primo = p.annunci[0] if p.annunci else None
        esito = "PASSA" if n and pieni / n >= 0.8 else "SCARSO"
        nota = f"{primo.titolo or ''} | {primo.prezzo} | {primo.url}" if primo else ""
        return esito, Client.TRASPORTO, p.totale, n, pieni, time.time() - t0, nota
    except Bloccato as e:
        return "BLOCCO", Client.TRASPORTO, None, 0, 0, time.time() - t0, str(e)
    except Exception as e:
        traceback.print_exc()
        return "ERRORE", Client.TRASPORTO, None, 0, 0, time.time() - t0, f"{type(e).__name__}: {e}"[:200]


if __name__ == "__main__":
    nuovo = not TSV.exists()
    with TSV.open("a", encoding="utf-8") as f:
        if nuovo:
            f.write("ora\tportale\tesito\ttrasporto\ttotale\tannunci\tcon_id_url_prezzo\tsecondi\tprimo\n")
        for i, nome in enumerate(a for a in sys.argv[1:] if not a.startswith("--")):
            if i:
                time.sleep(20)
            r = prova(nome)
            riga = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}\t{nome}\t" + "\t".join(
                f"{x:.1f}" if isinstance(x, float) else str(x) for x in r)
            print(riga, flush=True)
            f.write(riga + "\n")
