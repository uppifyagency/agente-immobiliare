"""Confronto reale di pixel in memoria, senza richieste ai portali."""
import json
from dataclasses import replace
from io import BytesIO

import pytest

from motore.portali import foto
from tests.conftest import annuncio_sintetico
from motore.portali.unione import da_verificare, raggruppa
from motore.unisci import unisci_output

Image = pytest.importorskip("PIL.Image")
ImageOps = pytest.importorskip("PIL.ImageOps")


def jpeg(im):
    stream = BytesIO()
    im.save(stream, format="JPEG", quality=83)
    return stream.getvalue()


@pytest.fixture
def coppia(monkeypatch):
    foto.leggi.cache_clear()
    a = replace(annuncio_sintetico(), portale="immobiliare", indirizzo="Via Roma 11", piano="1",
                prezzo=600, mq=47, descrizione=None, dettaglio=None, agenzia=None,
                foto="https://pwm.im-cdn.it/image/123/xxl.jpg")
    b = replace(a, portale="idealista", mq=None, url="https://example.org/b",
                foto="https://img4.idealista.it/blur/480_360_mq/0/id.pro.it.image.master/fa/12/123.jpg")
    originale = Image.linear_gradient("L").resize((600, 800))
    originale.paste(210, (35, 185, 265, 530))
    originale.paste(10, (300, 240, 460, 690))
    ridotta = ImageOps.fit(originale, (480, 360))
    ridotta.paste(170, (80, 100, 145, 110))
    dati = {a.foto: jpeg(originale), b.foto: jpeg(ridotta)}
    monkeypatch.setattr(foto, "scarica", dati.get)
    yield a, b, dati
    foto.leggi.cache_clear()


def test_ritaglio_filigrana_e_cache(coppia, tmp_path):
    from dataclasses import asdict
    a, b, dati = coppia
    file = [tmp_path / "a.json", tmp_path / "b.json"]
    for path, annuncio in zip(file, (a, b)):
        path.write_text(json.dumps({"annunci": [asdict(annuncio)]}), encoding="utf-8")
    uscita = tmp_path / "gruppi.json"
    assert unisci_output(file, uscita)["immobili"] == 2
    assert foto.leggi.cache_info().misses == 0
    esito = unisci_output(file, uscita, confronta_foto=True)
    assert esito["immobili"] == 1 and esito["foto"]["lette"] == 2
    assert "foto di copertina" in esito["gruppi"][0]["motivo"]
    assert set(esito["gruppi"][0]["link"]) == {a.url, b.url}
    dati.clear()
    assert foto.confronta([a, b])[0]
    assert foto.leggi.cache_info().hits == 2


def test_foto_diversa_o_uniforme(coppia):
    a, b, dati = coppia
    dati[b.foto] = jpeg(Image.linear_gradient("L").resize((480, 360)).rotate(90))
    coppie, rapporto = foto.confronta([a, b])
    assert not coppie and rapporto["confronti"] == 1
    assert foto.impronta(jpeg(Image.new("L", (200, 200)))) is None


def test_riuso_e_conflitti(coppia):
    a, b, dati = coppia
    simili, _ = foto.confronta([a, b])
    assert simili
    for cambio in (dict(piano="2"), dict(indirizzo="Via Roma 12"), dict(mq=90), dict(prezzo=700)):
        assert len(raggruppa([a, replace(b, **cambio)], simili)) == 2
    gruppi = raggruppa([a, replace(b, indirizzo=None)], simili)
    assert len(gruppi) == 2 and "copertine simili" in da_verificare(gruppi, simili)[0]["motivo"]
    altra = replace(a, id="altra", foto=a.foto.replace("123", "124"))
    dati[altra.foto] = dati[a.foto]
    coppie, rapporto = foto.confronta([a, b, altra])
    assert not coppie and rapporto["riutilizzate"] == 2


def test_download_limitati_e_facoltativi(coppia, monkeypatch):
    a, b, dati = coppia
    for url in ("file:///foto.jpg", "https://img4.idealista.it.example.org/a.jpg", "https://localhost/a.jpg", None):
        assert foto.confronta([a, replace(b, foto=url)])[1]["non_disponibili"] == 1
    segnaposto = replace(b, foto="https://images-1.casa.it/800x600/mobileplaceholder.jpg")
    assert foto.confronta([a, segnaposto])[1]["escluse"] == [
        {"annuncio": foto.chiave(b), "motivo": "segnaposto"}]
    dati[b.foto] = b"file non valido"
    assert foto.confronta([a, b])[1]["errori"] == 1
    foto.leggi.cache_clear()

    def offline(url):
        raise TimeoutError()

    monkeypatch.setattr(foto, "scarica", offline)
    monkeypatch.setattr(foto, "MAX_FOTO", 1)
    coppie, rapporto = foto.confronta([a, b])
    assert not coppie and rapporto["limite"] == rapporto["errori"] == 1
    monkeypatch.setattr(foto, "Image", None)
    assert not foto.confronta([a, b])[0]


def test_motivo_foto_nella_verifica_del_terzo_portale(coppia):
    a, b, _ = coppia
    testo = "Appartamento al primo piano con due camere da letto cucina abitabile bagno e cantina"
    b = replace(b, descrizione=testo)
    c = replace(a, portale="casait", descrizione=testo)
    coppie, _ = foto.confronta([a, b])
    gruppo, = raggruppa([a, b, c], coppie)
    assert "descrizione" in gruppo.motivo and "foto di copertina" in gruppo.motivo


def test_scarica_con_tls_del_trasporto(monkeypatch):
    from unittest.mock import MagicMock

    foto._tls_foto.cache_clear()
    tls = MagicMock()
    connessione = MagicMock()
    risposta = connessione.return_value.getresponse.return_value.__enter__.return_value
    risposta.status = 302
    monkeypatch.setattr(foto, "_contesto_tls", tls)
    monkeypatch.setattr(foto, "HTTPSConnection", connessione)
    try:
        for _ in range(2):
            assert foto.scarica("https://pwm.im-cdn.it/image/123/xxl.jpg") is None
        tls.assert_called_once_with()
        connessione.assert_called_with("pwm.im-cdn.it", timeout=4, context=tls.return_value)
        risposta.read.assert_not_called()
        assert connessione.return_value.close.call_count == 2
    finally:
        foto._tls_foto.cache_clear()
