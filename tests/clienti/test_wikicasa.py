"""Replay offline del HAR: un trasporto finto serve le risposte registrate per percorso, nessuna rete."""
from __future__ import annotations

import json
import pathlib
from urllib.parse import urlencode, urlsplit


from motore.clienti.wikicasa import Client, Pagina
from motore.trasporto import Risposta, _controlla

RADICE = pathlib.Path(__file__).resolve().parents[2]
HAR = RADICE / "tests" / "fixtures" / "har" / "wikicasa.har"
MAPPA = RADICE / "plugin" / "motore" / "filtri" / "wikicasa.json"


class TrasportoHar:
    def __init__(self, har: pathlib.Path):
        self.risposte: dict[str, Risposta] = {}
        for e in json.loads(har.read_text(encoding="utf-8"))["log"]["entries"]:
            if e["request"]["method"] != "GET":
                continue
            u = urlsplit(e["request"]["url"])
            chiave = u.path + ("?" + u.query if u.query else "")
            self.risposte[chiave] = Risposta(e["response"]["status"], e["response"]["content"].get("text") or "",
                                             e["request"]["url"])
        self.chiamate: list[str] = []

    def get(self, percorso, params=None, intestazioni=None):
        chiave = percorso + ("?" + urlencode(params) if params else "")
        self.chiamate.append(chiave)
        if chiave not in self.risposte:
            raise AssertionError(f"{chiave} non è nel HAR")
        return _controlla(self.risposte[chiave])


def main() -> None:
    t = TrasportoHar(HAR)
    c = Client(t)
    p = c.cerca("Trieste")
    assert isinstance(p, Pagina)
    assert t.chiamate == ["/vendita-case/trieste/"], t.chiamate

    # zone lette dai link della pagina del comune (la stessa della ricerca, una richiesta per comune)
    zone = c.zone("Trieste")
    assert len(zone) == 10 and "zona-gretta-barcola-roiano" in zone, zone
    assert c.zone("TRIESTE") == zone and t.chiamate == ["/vendita-case/trieste/"] * 2, t.chiamate
    try:
        c.cerca("Trieste", zona="zona-inesistente")
    except ValueError as e:
        assert "zona-gretta-barcola-roiano" in str(e), e
    else:
        raise AssertionError("zona inesistente doveva sollevare ValueError")
    t.chiamate.clear()

    n = len(p.annunci)
    assert n == 25, n
    assert p.totale == 326, p.totale
    assert p.pagine == 14, p.pagine
    for campo in ("id", "url", "prezzo"):
        pieni = sum(1 for a in p.annunci if getattr(a, campo))
        assert pieni >= 0.8 * n, f"{campo}: {pieni}/{n}"
    assert len({a.id for a in p.annunci}) == n
    assert all(a.portale == "wikicasa" and a.url.startswith("https://www.wikicasa.it/annuncio/") for a in p.annunci)

    a = next(a for a in p.annunci if a.id == "31052967")
    assert (a.prezzo, a.mq, a.locali, a.bagni) == (297000, 108, "3", "2"), a
    assert a.indirizzo == "Via Conti 9/1" and a.zona == "San Giacomo, Ippodromo, Fiera"
    assert a.foto and a.foto.startswith("https://images.wk-cdn.it/")

    # filtri: forma dell'URL vista al clic nel pannello il 03/11 (risultati/scoperta/wikicasa/clic.tsv)
    R = Client.richiesta
    assert R("Trieste", pagina=3) == ("/vendita-case/trieste/", {"p": "3"})
    assert R("Trieste", prezzo_min=100000, prezzo_max=300000, ascensore=True, classe_energetica="1", piano="1",
             con_video=True) == ("/vendita-case/trieste/", {"PrezzoMinimo": "100000", "PrezzoMassimo": "300000",
                                                            "Ascensore": "true", "ClasseEnergetica": "1", "Piano": "1",
                                                            "Media": "VIDEO"})
    assert R("Trieste", "affitto")[0] == "/affitto-case/trieste/"
    assert R("Trieste", "asta", tipologia="appartamenti")[0] == "/asta-appartamenti/trieste/"
    assert R("Trieste", zona="zona-gretta-barcola-roiano") == ("/vendita-case/trieste/zona-gretta-barcola-roiano/", {})
    assert R("Trieste", ordinamento="0") == ("/vendita-case/trieste/", {})
    assert R("Trieste", ordinamento="2") == ("/vendita-case/trieste/economiche/", {})
    pol = "13.75,45.66;13.78,45.66;13.78,45.64;13.75,45.64;13.75,45.66"
    assert R("Trieste", mappa_area=pol) == ("/vendita-case/ricerca/", {"Poligono": pol})
    for kw in ({"contratto": "affitto-breve"}, {"pippo": 1}, {"prezzo_min": "100k"}, {"ascensore": False},
               {"tipologia": "castelli"}, {"zona": "Gretta"}, {"ordinamento": "9"},
               {"con_video": True, "tour_matterport": True}, {"mappa_area": "13,45;14,45"}, {"pagina": 0}):
        try:
            R("Trieste", **kw)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{kw} doveva sollevare ValueError")

    # ogni chiave di FILTRI, con il valore della sua prova nella mappa, cambia la richiesta costruita
    mappa = json.loads(MAPPA.read_text(encoding="utf-8"))
    assert {v["chiave"] for v in mappa["filtri"]} - {"comune", "contratto", "pagina"} == Client.FILTRI
    for v in mappa["filtri"]:
        if v["chiave"] not in Client.FILTRI:
            continue
        for prova in v["prova"] if isinstance(v["prova"], list) else [v["prova"]]:
            comune, contratto = prova.get("comune", "Trieste"), prova.get("contratto", "vendita")
            t.chiamate.clear()
            for filtri in ({}, {v["chiave"]: prova["valore"]}):
                try:
                    c.cerca(comune, contratto, **filtri)
                except AssertionError:
                    pass  # percorso fuori dal HAR: conta solo la richiesta catturata
            senza, con = t.chiamate
            assert con != senza, f"{v['chiave']}={prova['valore']!r} non cambia la richiesta: {con}"

    print(f"OK: {n} annunci, totale={p.totale}, pagine={p.pagine}")
    for x in p.annunci[:3]:
        print(" ", x.id, x.prezzo, x.mq, x.locali, x.zona, x.agenzia, x.ribasso_pct, x.url)


def test_wikicasa() -> None:
    main()
