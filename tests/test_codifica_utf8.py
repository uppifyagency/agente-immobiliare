"""Ogni testo letto o scritto dichiara UTF-8: sul PC Windows la codifica di sistema è cp1252."""
import ast
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
# prove/ resta fuori: sono ricevute di sessioni chiuse, non codice che gira.
MODULI_NON_FILE = {"os", "gzip", "bz2", "lzma", "webbrowser", "tarfile", "zipfile", "io", "pymupdf", "Image"}  # pymupdf: PDF; Image: PIL
CARATTERI_DI_MODO = set("rwaxt+")


def _testo_senza_codifica(chiamata: ast.Call) -> bool:
    if any(k.arg in ("encoding", None) for k in chiamata.keywords):  # None: **kwargs, non si sa
        return False
    funzione = chiamata.func
    if isinstance(funzione, ast.Attribute):
        if isinstance(funzione.value, ast.Name) and funzione.value.id in MODULI_NON_FILE:
            return False
        nome, builtin = funzione.attr, False
    else:
        nome, builtin = getattr(funzione, "id", None), True
    if nome == "read_text":
        return not chiamata.args
    if nome == "write_text":
        return len(chiamata.args) < 2
    if nome != "open" or len(chiamata.args) > (3 if builtin else 2):
        return False
    posizione = 1 if builtin else 0
    modo = chiamata.args[posizione] if len(chiamata.args) > posizione else next(
        (k.value for k in chiamata.keywords if k.arg == "mode"), None)
    if modo is None:
        return True
    if not (isinstance(modo, ast.Constant) and isinstance(modo.value, str)):
        return True
    return set(modo.value) <= CARATTERI_DI_MODO and "b" not in modo.value


def _senza_codifica(sorgente: str) -> list[int]:
    return [n.lineno for n in ast.walk(ast.parse(sorgente)) if isinstance(n, ast.Call) and _testo_senza_codifica(n)]


def test_nessuna_lettura_o_scrittura_di_testo_senza_encoding():
    mancanti = [f"{p.relative_to(RADICE)}:{riga}" for p in sorted(RADICE.rglob("*.py"))
                if not any(parte.startswith(".") or parte == "prove" for parte in p.relative_to(RADICE).parts)
                for riga in _senza_codifica(p.read_text(encoding="utf-8"))]
    assert not mancanti, "aggiungi encoding=\"utf-8\": " + ", ".join(mancanti)


def test_riconosce_solo_i_file_di_testo():
    sorgente = ('p.read_text()\n'
                'open(f, "a", newline="")\n'
                'p.open("rb")\n'
                'p.read_text(encoding="latin-1")\n'
                'os.open(p, os.O_RDONLY)\n'
                'webbrowser.open(url)\n'
                'gzip.open(p)\n'
                'open(p, **opzioni)\n')
    assert _senza_codifica(sorgente) == [1, 2]
