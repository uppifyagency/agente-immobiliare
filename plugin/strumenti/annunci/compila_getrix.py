"""Compila il modulo «Aggiungi immobile» di Getrix (passo 2) da una scheda Immobile di Delera, senza salvare.

Si lancia da annuncio.py, che dopo la compilazione fa sempre la revisione avversaria.

Sul computer dell'agenzia, con il login di Getrix già fatto nel Chrome. Apre in una tab nuova il passo 2 di un
annuncio residenziale in vendita (GET, nessuna scrittura su Getrix), mette la guardia che blocca i clic di script su
Salva, Procedi e Pubblica, riempie i campi che la scheda Immobile di Delera ha e rilegge il modulo. La tab resta
aperta perché una persona controlli e decida. I campi della scheda sono quelli di motore.delera.CAMPI_IMMOBILE.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # la cartella del plugin, per motore.portali
from motore.delera import numero  # noqa: E402
from motore.portali.browser import Scheda  # noqa: E402
from motore.portali.riservate import GUARDIA_INVIO, ISTANTANEA  # noqa: E402

URL_NUOVO = "https://gestionale.immobiliare.it/inserimento_annuncio.php?step=2&callback=refresh&categoria=1&tipo=1"
TIPOLOGIA = {"appartamento": "Appartamento", "attico": "Attico", "villa_o_villetta": "Villa", "terratetto": "Terratetto",
             "rustico_o_casale": "Rustico", "loft_o_open_space": "Loft"}
STATO = {"nuovo_o_in_costruzione": "Nuovo / In costruzione", "ottimo_o_ristrutturato": "Ottimo / Ristrutturato",
         "buono_o_abitabile": "Buono / Abitabile", "da_ristrutturare": "Da ristrutturare"}
LOCALI = {1: "Monolocale", 2: "Bilocale", 3: "Trilocale", 4: "Quadrilocale"}

# Funzioni nella pagina: scelgono un'opzione per testo o scrivono un valore, e lanciano gli eventi che l'app ascolta.
AIUTI = r"""
window.__compila = {
  el(chiave) {
    if (chiave.startsWith('etichetta:')) {
      const t = chiave.slice(10).toLowerCase();
      const riga = [...document.querySelectorAll('.row')].find(r => {
        const l = r.querySelector(':scope > .gtx-field-label, :scope > [class*=field-label]');
        return l && l.innerText.trim().toLowerCase().startsWith(t);
      });
      return riga && riga.querySelector('select, input:not([type=hidden]):not([type=radio]):not([type=checkbox])');
    }
    // la superficie ha anche una riga modello nascosta con gli stessi campi: si scrive in quella che si vede
    const tutti = [...document.querySelectorAll(`[data-component="${chiave}"]`)];
    return tutti.find(e => e.offsetParent !== null) || tutti[0];
  },
  metti(chiave, valore) {
    const e = this.el(chiave);
    if (!e) return chiave + ': campo non trovato';
    if (e.tagName === 'SELECT') {
      const v = String(valore).toLowerCase();
      const o = [...e.options].find(o => o.text.trim().toLowerCase() === v) || [...e.options].find(o => o.text.trim().toLowerCase().startsWith(v));
      if (!o) return chiave + ': opzione «' + valore + '» assente (' + [...e.options].slice(0, 12).map(o => o.text.trim()).join(', ') + ')';
      e.value = o.value;
    } else {
      e.value = valore;
      e.dispatchEvent(new Event('input', {bubbles: true}));
      e.dispatchEvent(new KeyboardEvent('keyup', {bubbles: true}));  // il contatore della descrizione ascolta keyup
    }
    e.dispatchEvent(new Event('change', {bubbles: true}));
    if (window.jQuery) window.jQuery(e).trigger('change');
    return chiave + ': ok';
  },
  leggi(chiave) {
    const e = this.el(chiave);
    if (!e) return null;
    return e.tagName === 'SELECT' ? (e.value ? e.options[e.selectedIndex].text.trim() : '') : e.value.slice(0, 60);
  },
};
'pronto'
"""


def passi(p: dict) -> list[tuple[str, object]]:
    """(campo di Getrix, valore) nell'ordine giusto: la tipologia si carica dopo il gruppo, la consistenza dopo la tipologia."""
    t = TIPOLOGIA.get(p.get("tipologia"), "")
    elenco = [("gruppo", t), ("tipologia", t), ("tipoProprieta", "intera proprietà"),
              ("sup_consistenza", "Abitazione"), ("sup_superficie", numero(p.get("superficie_mq"))),
              ("sup_percent", "100"), ("etichetta:totale locali", LOCALI.get(int(float(p.get("locali") or 0)), "")),
              ("bagni", numero(p.get("bagni")) if float(p.get("bagni") or 0) <= 3 else ">3"), ("piano", p.get("piano") or ""),
              ("stato", STATO.get(p.get("stato_immobile"), "")),
              ("classe_energetica", (p.get("classe_energetica") or "").upper()),
              ("descrizione", p.get("descrizione_annuncio") or ""), ("codice", p.get("indirizzo") or "")]
    return [(k, v) for k, v in elenco if v]


def compila(p: dict, file_istantanea: Path) -> dict:
    """`p`: le proprietà della scheda Immobile (motore.delera.scheda_immobile)."""
    esito = {"messi": [], "riletti": {}, "senza_dato_in_delera": ["prezzo (sta sull'opportunità)", "agente"]}
    s = Scheda(nuova_finestra=True)
    s.__enter__()
    s.vai(URL_NUOVO)
    time.sleep(8)
    s.esegui(GUARDIA_INVIO)
    s.esegui(AIUTI)
    for chiave, valore in passi(p):
        esito["messi"].append(s.esegui(f"window.__compila.metti({json.dumps(chiave)}, {json.dumps(valore)})"))
        time.sleep(2)  # le tendine dipendenti (tipologia, consistenza) si caricano dopo il cambio
    for chiave, _ in passi(p):
        esito["riletti"][chiave] = s.esegui(f"JSON.stringify(window.__compila.leggi({json.dumps(chiave)}))")
    esito["bloccati_dalla_guardia"] = json.loads(s.esegui("JSON.stringify(window.__guardiaInvio.bloccati)"))
    file_istantanea.write_text(s.esegui(ISTANTANEA), encoding="utf-8")  # quello che la pagina mostra, per la revisione
    esito["url"] = s.esegui("location.href")
    esito["sfida_captcha"] = s.esegui("!!document.querySelector('iframe[src*=\"captcha\"]')") == "true"
    esito["tab"] = s._tab  # per richiuderla dopo il controllo
    # Nessun clic su Procedi, Salva o Pubblica. La scheda resta aperta per la persona che controlla: niente __exit__.
    s._conn.close()
    return esito
