"""Confronto facoltativo delle copertine pubbliche. In memoria restano solo le impronte."""
import re
from collections import Counter
from functools import lru_cache
from http.client import HTTPException, HTTPSConnection
from io import BytesIO
from itertools import combinations
from math import sqrt
from time import monotonic
from urllib.parse import urlsplit

from ..trasporto import _contesto_tls
from .unione import chiave, incompatibili, testo_prezzo

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None

# Solo percorsi di immagini dei CDN osservati, senza autenticazione o redirect.
CDN = {
    "immobiliare": r"https://pwm\.im-cdn\.it/image/\d+/[a-z0-9]+\.jpg",
    "casait": r"https://images-\d+\.casa\.it/\d+x\d+/listing/[a-f0-9/]+\.jpg",
    "idealista": r"https://img\d+\.idealista\.it/blur/\w+/\d+/id\.pro\.it\.image\.master/[a-f0-9/]+\.jpg",
}
MAX_BYTE = 5 * 1024 * 1024
MAX_FOTO = 30
MAX_SECONDI = 25


@lru_cache(maxsize=1)
def _tls_foto():
    """Una sola lettura delle radici di sistema anche se ci sono molte copertine."""
    return _contesto_tls()


def scarica(url):
    parti = urlsplit(url)
    conn = HTTPSConnection(parti.hostname, timeout=4, context=_tls_foto())
    try:
        conn.request("GET", parti.path)
        with conn.getresponse() as risposta:
            if risposta.status != 200 or risposta.headers.get_content_maintype() != "image":
                return None
            dati = risposta.read(MAX_BYTE + 1)
            return dati if len(dati) <= MAX_BYTE else None
    finally:
        conn.close()


def impronta(dati):
    # Il formato 4:3 riproduce il ritaglio centrale delle anteprime idealista.
    with Image.open(BytesIO(dati), formats=["JPEG", "PNG", "WEBP"]) as im:
        if min(im.size) < 96 or im.width * im.height > 12_000_000:
            return None
        im.draft("RGB", (340, 255))
        grigi = ImageOps.exif_transpose(im).convert("L")
        pixel = ImageOps.fit(grigi, (340, 255)).resize((17, 16)).tobytes()
    media = sum(pixel) / len(pixel)
    norma = sqrt(sum((x - media) ** 2 for x in pixel))
    if norma < 12 * sqrt(len(pixel)):
        return None  # immagini quasi uniformi
    differenze = sum((x > pixel[i + 1]) << i for i, x in enumerate(pixel) if i % 17 != 16)
    return tuple((x - media) / norma for x in pixel), differenze


@lru_cache(maxsize=256)
def leggi(url):
    dati = scarica(url)
    if not dati:
        return None
    try:
        return impronta(dati)
    except (OSError, ValueError, SyntaxError, KeyError, Image.DecompressionBombError):
        return None


def simili(a, b):
    # Due verifiche indipendenti dalla risoluzione e poco sensibili alle filigrane.
    return ((a[1] ^ b[1]).bit_count() <= 20 and
            sum(x * y for x, y in zip(a[0], b[0])) >= 0.97)


def confronta(annunci):
    """Limita la rete alle coppie plausibili. Una foto riusata sullo stesso portale non identifica una casa."""
    esito = dict(stato="attivo", lette=0, non_disponibili=0, errori=0, limite=0,
                 confronti=0, riutilizzate=0, simili=[], escluse=[])
    if Image is None:
        esito["stato"] = "Pillow non disponibile"
        return set(), esito
    ordinati = sorted(annunci, key=chiave)
    candidati = set()
    for a, b in combinations(ordinati, 2):
        if testo_prezzo(a, b, 0) and not incompatibili(a, b):
            candidati.update((chiave(a), chiave(b)))
    esito["candidati"] = len(candidati)
    usi = Counter((a.portale, a.foto) for a in ordinati if a.foto)
    impronte = {}
    scadenza = monotonic() + MAX_SECONDI
    for a in ordinati:
        if chiave(a) not in candidati:
            continue
        if a.portale not in CDN or not re.fullmatch(CDN[a.portale], a.foto or ""):
            motivo = ("foto assente" if not a.foto else "segnaposto" if "placeholder" in a.foto.lower()
                      else "URL non supportato")
            esito["escluse"].append({"annuncio": chiave(a), "motivo": motivo})
            esito["non_disponibili"] += 1
            continue
        if esito["lette"] + esito["errori"] >= MAX_FOTO or monotonic() >= scadenza:
            esito["limite"] += 1
            continue
        try:
            firma = leggi(a.foto)
        except (HTTPException, OSError):
            firma = None
        if firma is None:
            esito["escluse"].append({"annuncio": chiave(a), "motivo": "download o immagine non valida"})
            esito["errori"] += 1
        else:
            impronte[chiave(a)] = firma
            esito["lette"] += 1

    letti = [a for a in ordinati if chiave(a) in impronte]
    riusate = {chiave(a) for a in letti if usi[a.portale, a.foto] > 1}
    corrispondenze = []
    for a, b in combinations(letti, 2):
        esito["confronti"] += 1
        if simili(impronte[chiave(a)], impronte[chiave(b)]):
            if a.portale == b.portale:
                riusate.update((chiave(a), chiave(b)))
            elif testo_prezzo(a, b, 0) and not incompatibili(a, b):
                corrispondenze.append((a, b))
    esito["riutilizzate"] = len(riusate)
    coppie = set()
    for a, b in corrispondenze:
        coppia = frozenset((chiave(a), chiave(b)))
        if not coppia & riusate:
            coppie.add(coppia)
            esito["simili"].append([chiave(a), chiave(b)])
    return coppie, esito
