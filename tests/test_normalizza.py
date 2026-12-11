"""I valori vengono dai file veri di prove/giro-2026-11-16 e fixtures/output-*-2026-10-28.json."""
from dataclasses import replace

import pytest

from motore.normalizza import nel_comune, normalizza, stesso_comune
from motore.portali.modello import Annuncio

BASE = Annuncio(portale="finto", id="1", url="https://finto.example/1", titolo=None, prezzo=None, mq=None,
                locali=None, bagni=None, piano=None, ascensore=None, indirizzo=None, zona=None, lat=None,
                lon=None, descrizione=None, foto=None, agenzia=None, condizione=None, caratteristiche=[],
                ribasso_pct=None, letto_il="2026-11-16T10:00:00Z")


def annuncio(**campi) -> Annuncio:
    return replace(BASE, **campi)


@pytest.mark.parametrize("portale, piano, breve", [
    ("immobiliare", "3°, con ascensore", "3"),
    ("immobiliare", "5° piano, con ascensore", "5"),
    ("immobiliare", "Piano terra, con ascensore", "T"),
    ("immobiliare", "1°", "1"),
    ("immobiliare", "2 piani: da 2° a 3°, con ascensore", "2 - 3"),
    ("idealista", "2º piano", "2"),
    ("idealista", "Piano terra", "T"),
    ("idealista", "Piano rialzato", "R"),
    ("idealista", "Seminterrato", "S"),
    ("casait", "1° piano", "1"),
    ("casadaprivato", "Quarto piano", "4"),
    ("casadaprivato", "Primo piano", "1"),
    ("subito", "0", "T"),
    ("subito", "Rialzato", "R"),
    ("subito", "7", "7"),
    ("immobiliare", "T, 4", "T, 4"),
    ("immobiliare", "S2, T, 4", "S2, T, 4"),
    ("immobiliare", "4 - 5", "4 - 5"),
    ("casadaprivato", "Piano su più livelli", "Piano su più livelli"),
])
def test_piano_in_forma_breve(portale, piano, breve):
    assert normalizza(annuncio(portale=portale, piano=piano)).piano == breve


@pytest.mark.parametrize("piano, caratteristiche, ascensore", [
    ("3°, con ascensore", [], True),
    ("2º piano senza ascensore", [], False),
    (None, ["Climatizzazione", "Ascensore"], True),
    (None, ["No Ascensore"], False),
    ("1°", ["Cantina"], None),
])
def test_ascensore_da_piano_e_caratteristiche(piano, caratteristiche, ascensore):
    assert normalizza(annuncio(piano=piano, caratteristiche=caratteristiche)).ascensore is ascensore


def test_ascensore_mai_dalla_descrizione():
    assert normalizza(annuncio(descrizione="Palazzo signorile con ascensore")).ascensore is None


def test_ascensore_del_client_non_si_tocca():
    # idealista: "Piano terra" con ascensore False dal client; una caratteristica contraria non lo cambia.
    assert normalizza(annuncio(piano="Piano terra", ascensore=False, caratteristiche=["Ascensore"])).ascensore is False


@pytest.mark.parametrize("portale, caratteristiche, vista", [
    ("idealista", ["Vista mare", "Ristrutturato"], ["mare"]),
    ("idealista", ["Vista mare", "Vista mare"], ["mare"]),
    ("casait", ["libero", "VISTA PANORAMICA"], ["panoramica"]),
    ("subito", ["Balcone", "Ultimo piano"], []),
])
def test_vista_dalle_caratteristiche(portale, caratteristiche, vista):
    risultato = normalizza(annuncio(portale=portale, caratteristiche=caratteristiche))
    assert risultato.vista == vista
    assert risultato.caratteristiche == caratteristiche


def test_vista_del_client_non_si_tocca():
    dato = ["mare", "panoramica", "verde"]
    assert normalizza(annuncio(vista=dato, caratteristiche=["Vista monti"])).vista == dato


def test_idempotente():
    pieno = annuncio(piano="Piano terra, con ascensore", caratteristiche=["Vista mare"])
    una = normalizza(pieno)
    assert (una.piano, una.ascensore, una.vista) == ("T", True, ["mare"])
    assert normalizza(una) == una


def test_lascia_gli_altri_campi():
    originale = annuncio(titolo="Trilocale via della Tesa 61", prezzo=215000, mq=82, locali="3",
                         indirizzo="Via della Tesa", condizione="Buono / Abitabile")
    assert normalizza(originale) == originale


@pytest.mark.parametrize("dichiarato, chiesto, stesso", [
    ("Trieste", "trieste", True),
    ("Duino Aurisina-devin Nabrežina", "Duino-Aurisina", True),
    ("Duino Aurisina-devin Nabrežina", "Duino Aurisina - Devin Nabrezina", True),
    ("San Dorligo della Valle-dolina", "San Dorligo della Valle", True),
    ("Mazzè", "mazze", True),
    ("Moncalieri", "Torino", False),
    ("Torrita Di Siena", "Siena", False),
    ("Muggia", "Trieste", False),
])
def test_stesso_comune(dichiarato, chiesto, stesso):
    assert stesso_comune(dichiarato, chiesto) is stesso


DUINO = "Duino Aurisina-devin Nabrežina"


@pytest.mark.parametrize("zona, comune, chiesto, dentro", [
    # le località di tuttocasa nel file di prove/giro7/duino-spazio, e Opicina nella stessa forma
    ("Sistiana, Duino Aurisina-devin Nabrežina (TS)", DUINO, "Sistiana", True),
    ("Sistiana, Duino Aurisina-devin Nabrežina (TS)", DUINO, "Duino Aurisina", True),
    ("Malchina, Duino Aurisina-devin Nabrežina (TS)", DUINO, "Sistiana", False),
    ("Duino Aurisina-devin Nabrežina (TS)", DUINO, "Sistiana", False),
    ("Opicina, Trieste (TS)", "Trieste", "Opicina", True),
    ("Opicina, Trieste (TS)", "Trieste", "Trieste", True),
    ("Moncalieri (TO)", "Moncalieri", "Torino", False),
    ("Moncalieri (TO)", "Moncalieri", "Provincia di Torino", True),
    ("Moncalieri (TO)", "Moncalieri", "Regione Piemonte", True),
    ("Centro", None, "Trieste", True),
])
def test_nel_comune(zona, comune, chiesto, dentro):
    assert nel_comune(annuncio(zona=zona, comune=comune), chiesto) is dentro
