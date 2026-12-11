#!/usr/bin/env python3
"""Impronta di comportamento di ogni prova di plugin/motore/filtri/<portale>.json: ciò che la prova dal vivo ha verificato.

L'impronta di una prova copre:
1. le richieste che il client manda per la ricerca base e per quella con il filtro, quelle di prova_mappa.ricerche():
   metodo, percorso, parametri, corpo e intestazioni di ogni chiamata, più il tipo dell'eccezione con cui
   la ricerca finisce. Il trasporto risponde con le risposte salvate dei test offline (SALVATE) e la ricerca si ferma
   alla prima chiamata a cui non sa rispondere. Ogni ricerca usa un client nuovo, così l'ordine delle prove non conta;
2. la lettura delle risposte salvate: totale, pagine e per annuncio id, prezzo, mq, locali, bagni.
Una prova le cui richieste base e con filtro coincidono non vede il filtro: tiene l'impronta del sorgente del client.

Uso: impronta.py <portale>   stampa {id della prova: impronta} in JSON
"""
from __future__ import annotations

import hashlib
import importlib
import json
import pathlib
import sys
from unittest import mock

RADICE = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE), str(RADICE / "plugin"), str(RADICE / "strumenti")]
from motore.trasporto import Risposta  # noqa: E402
from prova_mappa import Ricerca, id_prova, prove_di, ricerche  # noqa: E402

# portale -> (trasporto dei test per la lettura, ricerca letta, trasporto dei test per le richieste se diverso)
SALVATE = {
    "astalegale": (lambda m, C: m.Salvata(), ("Trieste", "vendita", {}), None),
    "astegiudiziarie": (lambda m, C: m.Api(), ("Trieste", "vendita", {}), None),
    "bakeca": (lambda m, C: m.TrasportoHar(C.ORIGINE), ("*", "vendita", {}), None),
    "casadaprivato": (lambda m, C: m.TrasportoHar(C.ORIGINE), ("Trieste", "vendita", {}), None),
    # la pagina SEO dei comuni diversi da Trieste non è nell'HAR: la serve il trasporto finto del test
    "casait": (lambda m, C: m.TrasportoHar(C.ORIGINE), ("Trieste", "vendita", {"prezzo_max": 300000}),
               lambda m, C: m.TrasportoFinto(C.ORIGINE)),
    "cercacasa": (lambda m, C: m.TrasportoHar(C.ORIGINE), ("Provincia di Trieste", "vendita", {}), None),
    "gateaway": (lambda m, C: m.TrasportoHar(C.ORIGINE), ("Trieste", "vendita", {}), None),
    "idealista": (lambda m, C: m.TrasportoHar(m.HAR), ("Trieste", "vendita", {"prezzo_max": 300000}), None),
    "immobiliare": (lambda m, C: m.TrasportoHar(m.HAR), ("Trieste", "vendita", {"prezzo_max": 300000, "locali_min": 3}),
                    None),
    "properstar": (lambda m, C: m.TrasportoHar(C.ORIGINE), ("Provincia di Trieste", "vendita", {}),
                   lambda m, C: TokenFinto(m.TrasportoHar(C.ORIGINE))),
    "subito": (lambda m, C: m.TrasportoHar(m.HAR), ("trieste", "vendita", {}), None),
    "tuttocasa": (lambda m, C: m.TrasportoHar(m.HAR), ("trieste", "vendita", {}), None),
    "wikicasa": (lambda m, C: m.TrasportoHar(m.HAR), ("Trieste", "vendita", {}), None),
}


def _sha(testo: str | bytes) -> str:
    return hashlib.sha256(testo.encode() if isinstance(testo, str) else testo).hexdigest()


def _json(x) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True, default=str)


class TokenFinto:
    """properstar: mappa_area chiede un token a POST /auth/token prima della POST a search-api che porta l'area."""

    def __init__(self, har):
        self.get = har.get

    def post(self, percorso, corpo, intestazioni=None):
        if percorso != "/auth/token":
            raise KeyError(percorso)
        return Risposta(200, json.dumps({"token": "finto"}), percorso)


class Fermo(Exception):
    """Il trasporto non ha una risposta salvata per questa chiamata."""


class Registro:
    def __init__(self, risposte):
        self.risposte, self.chiamate = risposte, []

    def get(self, percorso, params=None, intestazioni=None):
        return self._chiama("get", percorso, params=params, intestazioni=intestazioni)

    def post(self, percorso, corpo, intestazioni=None):
        return self._chiama("post", percorso, corpo=corpo, intestazioni=intestazioni)

    def _chiama(self, metodo, percorso, **argomenti):
        self.chiamate.append(_json([metodo, percorso, argomenti]))
        try:
            return getattr(self.risposte, metodo)(percorso, **argomenti)
        except Exception as e:
            raise Fermo from e


def richieste(Client, risposte, ricerca: Ricerca) -> tuple[list[str], str | None]:
    """Le chiamate di una ricerca, con un client nuovo, e il tipo dell'eccezione con cui finisce."""
    t = Registro(risposte)
    try:
        Client(t).cerca(ricerca.comune, ricerca.contratto, pagina=ricerca.pagina, **ricerca.filtri)
        return t.chiamate, None
    except Exception as e:
        return t.chiamate, type(e).__name__


def lettura(Client, risposte, ricerca) -> list:
    comune, contratto, filtri = ricerca
    try:
        p = Client(risposte).cerca(comune, contratto, **filtri)
    except Exception as e:
        return [f"{type(e).__name__}: {e}"]
    return [p.totale, p.pagine, [[a.id, a.prezzo, a.mq, a.locali, a.bagni] for a in p.annunci]]


def comportamento(portale: str, Client, mappa: dict) -> dict[str, str]:
    """id della prova -> "comportamento:<sha256>", o "sorgente:<sha256 del modulo del client>" se non vede il filtro."""
    modulo = importlib.import_module(f"tests.clienti.test_{portale}")
    fabbrica, ricerca, per_richieste = SALVATE[portale]
    sorgente = "sorgente:" + _sha(pathlib.Path(sys.modules[Client.__module__].__file__).read_bytes())
    out = {}
    # Le risposte sono salvate: la pausa di un client tra due chiamate (casait dopo la pagina SEO) non serve.
    with mock.patch("time.sleep"):
        letta = lettura(Client, fabbrica(modulo, Client), ricerca)
        risposte = (per_richieste or fabbrica)(modulo, Client)
        for voce in mappa["filtri"]:
            for prova in prove_di(voce):
                (base, fine_base), (con, fine_con) = (richieste(Client, risposte, r)
                                                      for r in ricerche(voce["chiave"], prova))
                out[id_prova(voce["chiave"], voce["parametro"], prova)] = (
                    sorgente if base == con else "comportamento:" + _sha(_json([base, fine_base, con, fine_con, letta])))
    return out


def attuali(portale: str) -> dict[str, str]:
    from motore.clienti import PORTALI
    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / f"{portale}.json").read_text(encoding="utf-8"))
    return comportamento(portale, PORTALI[portale], mappa)


if __name__ == "__main__":
    print(json.dumps(attuali(sys.argv[1]), ensure_ascii=False))
