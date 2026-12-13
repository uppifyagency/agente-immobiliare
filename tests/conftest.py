import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "plugin"))

import pytest  # noqa: E402

from motore import agenzia  # noqa: E402


@pytest.fixture(autouse=True)
def nessuna_agenzia_vera(monkeypatch, tmp_path_factory):
    """Nessun test legge l'agenzia.toml vero del computer: di base la configurazione manca."""
    monkeypatch.setenv(agenzia.VARIABILE, str(tmp_path_factory.mktemp("senza-agenzia") / "agenzia.toml"))


def usa_agenzia(monkeypatch, lavoro: pathlib.Path, **sezioni) -> pathlib.Path:
    """Scrive un agenzia.toml sintetico fuori da `lavoro`, con `lavoro` come cartella di lavoro, e lo rende attivo."""
    dati = {"agenzia": {"nome": "Agenzia di Prova", "zone": ["Gorizia"]},
            "cartelle": {"lavoro": str(lavoro), "consegne": str(lavoro / "consegne")},
            "delera": {"location_id": "locprova123"}, "annunci": {"portali": ["getrix", "idealista"]}, **sezioni}
    file = lavoro.parent / f"{lavoro.name}-agenzia.toml"
    monkeypatch.setenv(agenzia.VARIABILE, str(file))
    agenzia.scrivi(dati, file)
    return file


def annuncio_sintetico():
    from motore.portali.modello import Annuncio

    return Annuncio(portale="esempio", id="1", url="https://example.org/a", titolo="Bilocale",
                    prezzo=600, mq=50, locali="2", bagni=None, piano="1", ascensore=None,
                    indirizzo="Via Roma 11", zona=None, lat=None, lon=None, descrizione=None,
                    foto=None, agenzia=None, condizione=None, caratteristiche=[], ribasso_pct=None,
                    letto_il="2026-12-13T10:00:00Z")
