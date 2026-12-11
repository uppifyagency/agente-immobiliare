"""Revisione avversaria dell'OCR: il campione prende ogni strato, con un seme fisso."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("revisione", Path(__file__).parents[1] / "plugin/strumenti/revisione_ocr.py")
revisione = importlib.util.module_from_spec(spec)
spec.loader.exec_module(revisione)


def test_il_campione_copre_ogni_strato_ed_e_ripetibile():
    esiti = {f"{n}-2021": {"titolo": "compravendita", "dove": "passo del titolo"} for n in range(100)}
    esiti |= {f"{n}-2021": {"titolo": "successione", "dove": "resto del testo"} for n in range(100, 110)}
    esiti |= {"999-2021": {"titolo": "altro", "dove": "letto a vista"}}
    scelti = revisione.campione_domande(esiti, 15)
    assert sorted(__import__("collections").Counter(scelti.values()).values()) == [1, 10, 15]
    assert scelti == revisione.campione_domande(esiti, 15)
