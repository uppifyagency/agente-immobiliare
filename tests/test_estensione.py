"""Il manifesto dell'estensione rispetto al motore: stesso ID dell'host e permessi solo sui portali Chrome e sulle aree riservate."""
import base64
import hashlib
import json
import re
from fnmatch import fnmatch
from pathlib import Path
from urllib.parse import urlsplit

from motore.clienti import PORTALI
from motore.portali import browser, host, riservate

ESTENSIONE = Path(__file__).resolve().parents[1] / "plugin" / "estensione"
MANIFESTO = json.loads((ESTENSIONE / "manifest.json").read_text(encoding="utf-8"))
PONTE = (ESTENSIONE / "ponte.js").read_text(encoding="utf-8")


def costante_ms(nome: str) -> int:
    return int(re.search(rf"^const {nome} = (\d+);", PONTE, re.M).group(1))


def test_ogni_anello_aspetta_piu_di_quello_che_chiama():
    """Una pagina lenta arriva al motore come l'errore dell'estensione, non come il timeout di un anello sopra."""
    pagina = (costante_ms("ATTESA_MASSIMA_MS") + costante_ms("ASSESTAMENTO_MS")) / 1000
    assert pagina < host.ATTESA_ESTENSIONE_SECONDI < browser.ATTESA_RISPOSTA_SECONDI


def test_la_chiave_del_manifesto_da_l_id_che_l_host_ammette():
    impronta = hashlib.sha256(base64.b64decode(MANIFESTO["key"])).hexdigest()[:32]
    assert "".join(chr(ord("a") + int(c, 16)) for c in impronta) == host.ID_ESTENSIONE


def test_i_permessi_sono_esattamente_le_origini_dei_portali_chrome_e_delle_aree_riservate():
    origini = {client.ORIGINE for client in PORTALI.values() if client.TRASPORTO == "chrome"}
    origini |= {"{0.scheme}://{0.netloc}".format(urlsplit(u)) for u in riservate.AREE.values()}
    permessi = MANIFESTO["host_permissions"]
    coperte = {o for o in origini if any(fnmatch(o + "/", p) for p in permessi)}
    assert coperte == origini
    usati = {p for p in permessi if any(fnmatch(o + "/", p) for o in origini)}
    assert usati == set(permessi)
    assert all(urlsplit(o).scheme == "https" for o in origini)
