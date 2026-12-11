#!/usr/bin/env python3
"""Prova end to end ogni voce di plugin/motore/filtri/<portale>.json attraverso il client vero, sul trasporto vero.

Per ogni voce legge `prova` (oggetto o lista di oggetti):
  {"valore": ..., "attesa": "meno|diverso|ordine_asc|ordine_desc|ordine_diverso|pagina",
   "comune": "Trieste", "contratto": "vendita", "base_filtri": {...}, "base_contratto": "affitto", "origine": "https://..."}
e confronta Client.cerca(comune, contratto, **{**base_filtri, chiave: valore}) con la base Client.cerca(comune, contratto,
**base_filtri). `base_contratto` è il contratto di confronto per la chiave contratto; `origine` apre la tab su un'altra
origine dello stesso portale (es. un sottodominio di città).
Una riga per prova in prove/prova_mappa/<portale>.tsv. Solo strumenti/timbra_live.py porta una voce a "live".
Ogni prova vale per la sua impronta di comportamento (strumenti/impronta.py: le richieste che il client manda per quella
prova e la lettura delle risposte salvate dei test), registrata in prove/prova_mappa/impronte.json. Prima di provare dal
vivo si registra la nuova impronta delle prove che l'hanno cambiata, e le loro righe scritte prima tornano vecchie.

Uso: prova_mappa.py <portale> [--chiave=a,b] [--solo-mancanti] [--a-secco]
"""
from __future__ import annotations

import csv
import datetime
import json
import pathlib
import re
import sys
import time
from dataclasses import dataclass, field, replace

RADICE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "plugin"))
from motore.clienti import PORTALI  # noqa: E402
from motore.trasporto import Bloccato, apri  # noqa: E402

PAUSA = {"chrome": 15, "http": 8}
POSIZIONALI = {"comune", "contratto", "pagina"}
LIMITI = {  # chiave -> (campo di Annuncio, confronto)
    "prezzo_min": ("prezzo", lambda v, x: v >= x), "prezzo_max": ("prezzo", lambda v, x: v <= x),
    "mq_min": ("mq", lambda v, x: v >= x), "mq_max": ("mq", lambda v, x: v <= x),
    "locali_min": ("locali", lambda v, x: v >= x), "locali_max": ("locali", lambda v, x: v <= x),
    "bagni_min": ("bagni", lambda v, x: v >= x), "bagni_max": ("bagni", lambda v, x: v <= x),
}
COLONNE = ["ora", "portale", "chiave", "parametro", "valore", "comune", "contratto", "attesa",
           "base", "con_filtro", "esito", "nota", "contesto"]
CONTESTO = ("base_filtri", "base_contratto", "origine")


def contesto(prova: dict) -> str:
    c = {k: prova[k] for k in CONTESTO if k in prova}
    return json.dumps(c, ensure_ascii=False, sort_keys=True) if c else ""


def prove_di(voce: dict) -> list[dict]:
    p = voce.get("prova")
    return [] if p is None else p if isinstance(p, list) else [p]


def numero(v) -> int | None:
    if v is None:
        return None
    m = re.match(r"\d+", str(v))
    return int(m.group()) if m else None


def tsv(portale: str) -> pathlib.Path:
    return RADICE / "prove" / "prova_mappa" / f"{portale}.tsv"


IMPRONTE = RADICE / "prove" / "prova_mappa" / "impronte.json"


def id_prova(chiave, parametro, prova) -> str:
    return json.dumps([chiave, parametro, json.dumps(prova["valore"], ensure_ascii=False), prova.get("comune", "Trieste"),
                       prova.get("contratto", "vendita"), prova["attesa"], contesto(prova)], ensure_ascii=False)


def id_da_riga(riga: dict) -> str:
    """L'id_prova della prova di una riga di <portale>.tsv letta con csv.DictReader."""
    # Le righe scritte prima che l'intestazione avesse la colonna contesto lo portano in un campo senza nome.
    ctx = riga.get("contesto") or (riga.get(None) or [""])[0]
    return json.dumps([riga["chiave"], riga["parametro"], riga["valore"], riga["comune"], riga["contratto"],
                       riga["attesa"], ctx], ensure_ascii=False)


def impronte() -> dict:
    """portale -> id della prova -> {"impronta": registrata, "dal": ora da cui le righe valgono per quell'impronta}."""
    return json.loads(IMPRONTE.read_text(encoding="utf-8")) if IMPRONTE.exists() else {}


def registra_impronta(portale: str, nuove: dict[str, str], dal: str) -> None:
    tutte = impronte()
    prove = {**tutte.get(portale, {}), **{i: {"impronta": x, "dal": dal} for i, x in nuove.items()}}
    tutte[portale] = dict(sorted(prove.items()))
    IMPRONTE.write_text(json.dumps(dict(sorted(tutte.items())), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class Ricerca:
    comune: str
    contratto: str
    pagina: int = 1
    filtri: dict = field(default_factory=dict)
    riusabile: bool = False  # una base: nello stesso giro si legge una volta sola


def ricerche(chiave: str, prova: dict) -> tuple[Ricerca, Ricerca]:
    """Le due ricerche che una prova confronta: la base e quella con il filtro."""
    comune, contratto = prova.get("comune", "Trieste"), prova.get("contratto", "vendita")
    v, bf = prova["valore"], prova.get("base_filtri", {})
    if chiave == "comune":
        return (Ricerca(comune if comune != v else "Trieste", contratto, filtri=bf, riusabile=True),
                Ricerca(v, contratto, filtri=bf, riusabile=True))
    if chiave == "contratto":
        return (Ricerca(comune, prova.get("base_contratto", "vendita"), filtri=bf, riusabile=True),
                Ricerca(comune, v, filtri=bf, riusabile=True))
    if chiave == "pagina":
        return Ricerca(comune, contratto, filtri=bf, riusabile=True), Ricerca(comune, contratto, pagina=v, filtri=bf)
    base = Ricerca(comune, contratto, filtri=bf, riusabile=not prova["attesa"].startswith("ordine"))
    return base, Ricerca(comune, contratto, filtri={**bf, chiave: v})


class Banco:
    def __init__(self, client, tipo: str):
        self.c, self.pausa, self._base = client, PAUSA[tipo], {}

    def leggi(self, r: Ricerca):
        if not r.riusabile:
            time.sleep(self.pausa)
            return self.c.cerca(r.comune, r.contratto, pagina=r.pagina, **r.filtri)
        k = (r.comune, r.contratto, json.dumps(r.filtri, sort_keys=True))
        if k not in self._base:
            self._base[k] = self.leggi(replace(r, riusabile=False))
        return self._base[k]


def giudica(banco: Banco, chiave: str, prova: dict) -> tuple[str, str, object, object]:
    """-> (esito, nota, base, con_filtro)."""
    v, attesa = prova["valore"], prova["attesa"]
    b, p = (banco.leggi(r) for r in ricerche(chiave, prova))
    ib, ip = [a.id for a in b.annunci], [a.id for a in p.annunci]
    if not ip:
        return "ZERO", "nessun annuncio: prova inconcludente, scegli un valore o un comune con risultati", b.totale, p.totale
    if chiave in LIMITI:
        campo, ok = LIMITI[chiave]
        fuori = [x for a in p.annunci if (x := numero(getattr(a, campo))) is not None and not ok(x, numero(v))]
        if fuori:
            return "SBAGLIATO", f"{len(fuori)} annunci fuori limite, es. {campo}={fuori[0]}", b.totale, p.totale
    if attesa == "pagina":
        comuni = set(ib) & set(ip)
        return ("APPLICATO" if not comuni else "SBAGLIATO"), f"{len(comuni)} id in comune con pagina 1", b.totale, p.totale
    if attesa in ("ordine_asc", "ordine_desc"):
        prezzi = [a.prezzo for a in p.annunci if a.prezzo]
        atteso = sorted(prezzi, reverse=attesa == "ordine_desc")
        if len(prezzi) < 3:
            return "NON_CONCLUSO", "meno di 3 prezzi letti", b.totale, p.totale
        return ("APPLICATO" if prezzi == atteso else "SBAGLIATO"), f"prezzi {prezzi[:4]}", b.totale, p.totale
    if attesa == "ordine_diverso":
        stabile = b.totale is not None and p.totale is not None and abs(b.totale - p.totale) <= b.totale // 1000
        if ip != ib and stabile:
            return "APPLICATO", "stesso totale (entro lo 0,1% di annunci nuovi tra le due letture), ordine diverso", b.totale, p.totale
        return "IGNORATO?", "stesso ordine" if ip == ib else "totale cambiato", b.totale, p.totale
    if b.totale is None or p.totale is None:
        diversi = set(ip) != set(ib)
        return ("APPLICATO" if diversi else "IGNORATO?"), "senza totale: confronto gli id di pagina 1", b.totale, p.totale
    if attesa == "meno":
        if p.totale < b.totale:
            return "APPLICATO", "", b.totale, p.totale
        return ("IGNORATO?" if p.totale == b.totale else "SBAGLIATO"), "totale non sceso", b.totale, p.totale
    if attesa == "diverso":
        return ("APPLICATO" if p.totale != b.totale or set(ip) != set(ib) else "IGNORATO?"), "", b.totale, p.totale
    raise ValueError(f"attesa sconosciuta {attesa!r}")


def main():
    portale = sys.argv[1]
    solo = {c for a in sys.argv if a.startswith("--chiave=") for c in a.split("=", 1)[1].split(",")}
    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / f"{portale}.json").read_text(encoding="utf-8"))
    voci = [v for v in mappa["filtri"] if not solo or v["chiave"] in solo]
    if "--solo-mancanti" in sys.argv:
        voci = [v for v in voci if v["verifica"] != "live"]
    senza = [v["chiave"] for v in voci if not prove_di(v)]
    if senza:
        sys.exit(f"voci senza 'prova': {senza}")
    if "--a-secco" in sys.argv:
        for v in voci:
            print(v["chiave"], v["parametro"], prove_di(v))
        return
    Client = PORTALI[portale]
    f = tsv(portale)
    f.parent.mkdir(parents=True, exist_ok=True)
    nuovo = not f.exists()
    from impronta import attuali as impronte_attuali  # impronta importa questo modulo
    attuali, registrate = impronte_attuali(portale), impronte().get(portale, {})
    cambiate = {i: attuali[i] for v in voci for p in prove_di(v)
                if registrate.get(i := id_prova(v["chiave"], v["parametro"], p), {}).get("impronta") != attuali[i]}
    if cambiate:
        registra_impronta(portale, cambiate, f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    origini = sorted({p.get("origine", Client.ORIGINE) for v in voci for p in prove_di(v)}, key=lambda o: o != Client.ORIGINE)
    with f.open("a", newline="", encoding="utf-8") as out:
        w = csv.writer(out, delimiter="\t", lineterminator="\n")
        if nuovo:
            w.writerow(COLONNE)
        for origine in origini:
            with apri(Client, origine) as t:
                banco = Banco(Client(t), Client.TRASPORTO)
                prova_origine(banco, voci, origine, Client.ORIGINE, portale, w, out)


def prova_origine(banco, voci, origine, predefinita, portale, w, out):
        for voce in voci:
            for prova in [p for p in prove_di(voce) if p.get("origine", predefinita) == origine]:
                try:
                    esito, nota, b, p = giudica(banco, voce["chiave"], prova)
                except ValueError as e:
                    esito, nota, b, p = "NON_SUPPORTATO", str(e)[:400], None, None
                except Bloccato as e:
                    esito, nota, b, p = "BLOCCO", str(e)[:400], None, None
                except Exception as e:
                    esito, nota, b, p = "ERRORE", f"{type(e).__name__}: {str(e)[:400]}", None, None
                riga = [f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}", portale, voce["chiave"], voce["parametro"],
                        json.dumps(prova["valore"], ensure_ascii=False), prova.get("comune", "Trieste"),
                        prova.get("contratto", "vendita"), prova["attesa"], b, p, esito, nota, contesto(prova)]
                w.writerow(riga)
                out.flush()
                print("\t".join(map(str, riga)), flush=True)
                if esito == "BLOCCO":
                    sys.exit("blocco antibot: mi fermo, la tab resta da guardare a mano")


if __name__ == "__main__":
    main()
