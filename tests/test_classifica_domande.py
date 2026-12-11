"""Compravendite e successioni dal testo OCR della Domanda: il titolo dopo «sulla base» decide."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("classifica", Path(__file__).parents[1] / "plugin/strumenti/classifica_domande.py")
classifica = importlib.util.module_from_spec(spec)
spec.loader.exec_module(classifica)


def test_il_passo_del_titolo_decide_anche_se_il_resto_cita_altro():
    vendita = "Allegato il contratto.\nsulla base del contratto di compravendita dd. 3 novembre 2021, il venditore " \
              "che aveva l'immobile per eredità del padre"
    assert classifica.titolo(vendita) == ("compravendita", "passo del titolo")
    eredita = "sulla base: del Ricorso per il rilascio del certificato di eredità in morte del signor X"
    assert classifica.titolo(eredita) == ("successione", "passo del titolo")


def test_senza_passo_del_titolo_si_cerca_nel_resto_e_allegato_non_e_un_legato():
    assert classifica.titolo("atto di donazione dd. 2 novembre") == ("donazione", "resto del testo")
    assert classifica.titolo("documenti allegati; certificato di stato civile; basta così") == (
        "da leggere", "nessuna parola chiave")


def test_le_pagine_dello_stesso_gn_si_uniscono():
    testi = classifica.per_gn({"7-2021-Domanda-p2.png": "due", "7-2021-Domanda-p1.png": "uno", "8-2021-Domanda-p1.png": "x"})
    assert testi == {"7-2021": "\nuno\ndue", "8-2021": "\nx"}
