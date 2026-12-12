"""Revisione avversaria di un modulo di portale compilato da una scheda Delera, fatta da un agente separato.

Si lancia da annuncio.py, subito dopo la compilazione. Regola: ogni azione che scrive o compila qualcosa per conto
dell'agenzia la verifica un agente che non l'ha fatta e che cerca di dimostrarla sbagliata. La rilettura dello script
non basta: su Getrix rileggeva una riga modello nascosta e dava «13 su 13» con la superficie vuota.

Lo script disegna l'istantanea con Chrome in modalità headless (profilo a parte), la taglia in immagini leggibili,
scrive la scheda Delera in un file e lancia una sessione nuova di `claude -p` che confronta, campo per campo, quello
che la PAGINA mostra con quello che c'è in Delera. Il verdetto finisce in <uscita.json>.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ALTEZZA_PARTE = 1400
CHROME = {
    "win32": [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"],
    "darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"],
}

REGOLE = """Sei un revisore avversario. Un altro agente ha compilato il modulo «nuovo annuncio» di {portale} partendo da
una scheda Immobile di Delera, senza salvare. Il tuo compito è trovare i suoi errori: non fidarti di quello che dice
di aver fatto, guarda la pagina. Solo lettura, dati riservati: non aprire altri file oltre a quelli indicati.

- Scheda Delera (la fonte): {scheda}
- La pagina compilata, disegnata in immagini dall'alto in basso: {immagini}
- Lo stesso DOM in HTML, per cercare un valore preciso con Grep: {html}. Attenzione: il DOM può contenere righe
  modello nascoste con gli stessi nomi dei campi; vale solo quello che si vede nelle immagini.

Per ogni dato della scheda Delera che ha un campo nel modulo (tipologia, indirizzo, piano, contratto, superficie,
locali, bagni, stato, classe energetica, descrizione, riferimento) dai un verdetto:
- "confermato" se la pagina mostra lo stesso valore (o l'equivalente nella lista del portale);
- "sbagliato" se mostra altro o niente: scrivi cosa mostra;
- "non verificabile" se le immagini non bastano.
Poi elenca i campi obbligatori del modulo rimasti vuoti, e dì se c'è un segno che l'annuncio sia stato salvato o
pubblicato (messaggio di conferma, numero di annuncio, pagina diversa dal modulo).

Scrivi il risultato nel file {uscita} come JSON {{"campi": {{"<dato>": {{"verdetto": "...", "pagina": "...",
"delera": "..."}}}}, "obbligatori_vuoti": [...], "salvato": "sì|no|non so", "note": "..."}} e rispondi solo
"fatto, N campi verificati, M sbagliati".
"""


def chrome() -> str:
    for candidato in CHROME.get(sys.platform, []):
        if Path(candidato).exists():
            return candidato
    trovato = shutil.which("google-chrome") or shutil.which("chrome")
    if not trovato:
        raise FileNotFoundError("Google Chrome non trovato: serve per disegnare l'istantanea della revisione")
    return trovato


def immagini(html: Path, cartella: Path) -> list[Path]:
    """Disegna l'istantanea con Chrome headless e la taglia in parti alte ALTEZZA_PARTE, senza il fondo vuoto."""
    lunga = (cartella / f"{html.stem}-lunga.png").resolve()
    # profilo a parte: con quello di default Chrome passerebbe la richiesta al Chrome aperto dell'agenzia
    with tempfile.TemporaryDirectory(prefix="chrome-istantanee-") as profilo:
        subprocess.run([chrome(), "--headless=new", f"--user-data-dir={profilo}", "--disable-gpu", "--hide-scrollbars",
                        "--window-size=1100,10000", "--virtual-time-budget=8000", f"--screenshot={lunga}",
                        html.resolve().as_uri()], capture_output=True, timeout=120)
    im = Image.open(lunga).convert("RGB")
    fondo = im.height
    while fondo > 1 and len({im.getpixel((x, fondo - 1)) for x in range(0, im.width, 25)}) == 1:
        fondo -= 1
    parti = []
    for i, alto in enumerate(range(0, fondo, ALTEZZA_PARTE), 1):
        p = cartella / f"{html.stem}-parte{i}.png"
        im.crop((0, alto, im.width, min(fondo, alto + ALTEZZA_PARTE))).save(p)
        parti.append(p)
    return parti


def rivedi(scheda: dict, id_scheda: str, html: Path, portale: str, uscita: Path) -> dict:
    """Il verdetto dell'agente avversario, già scritto in `uscita`; {"errore": ...} se non l'ha scritto."""
    cartella = html.resolve().parent
    file_scheda = cartella / f"scheda-{id_scheda}.json"
    file_scheda.write_text(json.dumps(scheda, ensure_ascii=False, indent=1), encoding="utf-8")
    parti = immagini(html, cartella)
    testo = REGOLE.format(portale=portale, scheda=file_scheda, immagini=", ".join(map(str, parti)), html=html,
                          uscita=uscita.resolve())
    uscita.unlink(missing_ok=True)
    # Su Windows `claude` è un .cmd: lo trova solo la shell.
    try:
        r = subprocess.run(["claude", "-p", "--allowedTools", "Read,Grep,Write"], input=testo, text=True,
                           encoding="utf-8", capture_output=True, cwd=str(cartella), shell=sys.platform == "win32")
    except FileNotFoundError:
        return {"errore": "il comando `claude` non c'è su questo computer: la revisione non è partita, il modulo non è "
                          "da considerare controllato"}
    if not uscita.exists():
        return {"errore": (r.stdout.strip() or r.stderr.strip())[:300]}
    return json.loads(uscita.read_text(encoding="utf-8-sig"))
