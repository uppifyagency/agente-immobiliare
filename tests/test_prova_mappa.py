"""La riga che prova_mappa scrive per una prova si ritrova con l'id della prova: è così che timbra_live la legge."""
import csv
import io
import json
import pathlib
import sys

import pytest

from motore.clienti import PORTALI

RADICE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "strumenti"))
from prova_mappa import COLONNE, id_da_riga, id_prova, prova_origine, prove_di  # noqa: E402


class BancoRifiuta:
    def leggi(self, ricerca):
        raise ValueError("nessuna rete nei test")


@pytest.mark.parametrize("portale", sorted(PORTALI))
def test_la_riga_scritta_ha_l_id_della_sua_prova(portale):
    mappa = json.loads((RADICE / "plugin" / "motore" / "filtri" / f"{portale}.json").read_text(encoding="utf-8"))
    predefinita = PORTALI[portale].ORIGINE
    tsv = io.StringIO()
    tsv.write("\t".join(COLONNE) + "\n")
    scrittore = csv.writer(tsv, delimiter="\t", lineterminator="\n")
    for origine in {p.get("origine", predefinita) for v in mappa["filtri"] for p in prove_di(v)}:
        prova_origine(BancoRifiuta(), mappa["filtri"], origine, predefinita, portale, scrittore, tsv)
    tsv.seek(0)

    dalle_righe = [id_da_riga(r) for r in csv.DictReader(tsv, delimiter="\t")]

    attesi = [id_prova(v["chiave"], v["parametro"], p) for v in mappa["filtri"] for p in prove_di(v)]
    assert dalle_righe and sorted(dalle_righe) == sorted(attesi)
