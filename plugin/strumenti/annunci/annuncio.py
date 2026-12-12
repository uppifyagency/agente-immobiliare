"""Compila il modulo di un portale da una scheda Immobile di Delera, senza salvare, e lo fa rivedere da un altro agente.

    python strumenti/annunci/annuncio.py <getrix|idealista> <id della scheda Immobile in Delera> [cartella di lavoro]

Dalla cartella del plugin, con il ponte Chrome acceso e il login del portale fatto. Il portale deve essere fra quelli
dell'agenzia (`[annunci] portali` in agenzia.toml). Senza cartella usa <cartella di lavoro>/annunci/<id scheda>. Scrive:
- <portale>-compilato.json: cosa ha messo lo script e il numero della tab (per richiuderla dopo il controllo);
- <portale>-istantanea.html: la pagina compilata com'è, con i valori nei campi (si apre in un browser);
- <portale>-revisione.json: il verdetto della revisione avversaria, campo per campo.

La revisione non si salta: la rilettura dello script ha già dato «tutto giusto» su una riga nascosta di Getrix.
Nessun clic su Salva, Procedi o Pubblica, e la guardia nella pagina blocca quelli di uno script; il clic finale resta
a una persona. Stampa solo il riepilogo.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # la cartella del plugin, per motore
sys.path.insert(0, str(Path(__file__).parent))
import compila_getrix  # noqa: E402
import compila_idealista  # noqa: E402
from motore import agenzia, delera  # noqa: E402
from motore.portali.browser import ErroreBrowser  # noqa: E402
from revisione_modulo import rivedi  # noqa: E402

PORTALI = {"getrix": ("Getrix", compila_getrix.compila), "idealista": ("idealista", compila_idealista.compila)}
# subito non ha un modulo da compilare dalla scheda: si lavora con il ponte sulle sue aree (skill annunci, sezione subito).


def riepilogo(compilato: dict, revisione: dict) -> dict:
    """Le cose da guardare: i campi che il revisore non conferma, gli obbligatori vuoti, se risulta salvato."""
    campi = revisione.get("campi") or {}
    return {
        "tab": compilato.get("tab"),
        "sfida_captcha": compilato.get("sfida_captcha"),
        "bloccati_dalla_guardia": compilato.get("bloccati_dalla_guardia"),
        "campi_verificati": len(campi),
        "sbagliati": {k: v for k, v in campi.items() if v.get("verdetto") == "sbagliato"},
        "non_verificabili": sorted(k for k, v in campi.items() if v.get("verdetto") == "non verificabile"),
        "obbligatori_vuoti": revisione.get("obbligatori_vuoti"),
        "salvato": revisione.get("salvato"),
        "errore_revisione": revisione.get("errore"),
    }


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) not in (2, 3) or argv[0] not in PORTALI:
        print(__doc__, file=sys.stderr)
        return 2
    portale, id_scheda = argv[0], argv[1]
    try:
        a = agenzia.carica()
        if portale not in a.portali_annunci:
            raise agenzia.ErroreConfigurazione(
                f"{portale} non è fra i portali dell'agenzia ({', '.join(a.portali_annunci) or 'nessuno'}): "
                f"aggiungilo con `{agenzia.COMANDO_CONFIGURA}`")
        cartella = Path(argv[2]) if len(argv) == 3 else a.cartella("annunci") / id_scheda
        scheda = delera.scheda_immobile(delera.Delera.da_configurazione(), id_scheda)
    except (agenzia.ErroreConfigurazione, delera.ErroreDelera) as errore:
        print(f"Fermato: {errore}", file=sys.stderr)
        return 2
    nome, compila = PORTALI[portale]
    cartella.mkdir(parents=True, exist_ok=True)
    html = cartella / f"{portale}-istantanea.html"
    try:
        compilato = compila(scheda, html)
    except ErroreBrowser as errore:
        print(f"Fermato: {errore}", file=sys.stderr)
        return 2
    compilato["scheda_delera"] = id_scheda
    (cartella / f"{portale}-compilato.json").write_text(json.dumps(compilato, ensure_ascii=False, indent=1), encoding="utf-8")
    if compilato.get("sfida_captcha"):
        print(json.dumps({"tab": compilato.get("tab"), "stop": "CAPTCHA: lo risolve una persona nella tab"}, ensure_ascii=False))
        return 1
    revisione = rivedi(scheda, id_scheda, html, nome, cartella / f"{portale}-revisione.json")
    print(json.dumps(riepilogo(compilato, revisione), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
