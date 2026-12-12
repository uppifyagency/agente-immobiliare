"""Compila «Nuovo immobile» di idealista (/tools/propiedad/nuevo) da una scheda Immobile di Delera, senza pubblicare.

Si lancia da annuncio.py, che dopo la compilazione fa sempre la revisione avversaria.

Sul computer dell'agenzia, con il login di idealista già fatto nel Chrome. idealista non ha le bozze: l'unico pulsante finale è «Salva e pubblica annuncio», che non si
tocca, e la guardia (motore.portali.riservate.GUARDIA_INVIO) blocca ogni clic di script su di lui. I campi sono componenti React con id generati a ogni caricamento: si trovano per etichetta e si scrivono con il
setter nativo più l'evento `input`, come fa una persona. La scheda resta aperta perché una persona controlli.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # la cartella del plugin, per motore.portali
from motore.delera import numero  # noqa: E402
from motore.portali.browser import Scheda  # noqa: E402
from motore.portali.riservate import GUARDIA_INVIO, ISTANTANEA  # noqa: E402

URL = "https://www.idealista.it/tools/propiedad/nuevo"
TIPO = {"appartamento": "Appartamento", "attico": "Appartamento", "loft_o_open_space": "Appartamento",
        "villa_o_villetta": "Casa / Villa", "terratetto": "Casa / Villa", "rustico_o_casale": "Rustico"}
STATO = {"nuovo_o_in_costruzione": "Nuove costruzioni", "ottimo_o_ristrutturato": "Buono stato",
         "buono_o_abitabile": "Buono stato", "da_ristrutturare": "Da ristrutturare"}

AIUTI = r"""
window.__id = {
  testo(e) { return (e.innerText || '').trim().replace(/\s+/g, ' '); },
  scrivi(input, valore) {
    const proto = input.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(input, String(valore));
    input.dispatchEvent(new Event('input', {bubbles: true}));
    input.dispatchEvent(new Event('change', {bubbles: true}));
    input.dispatchEvent(new Event('blur', {bubbles: true}));
  },
  // il campo di testo che segue un'etichetta (testo esatto) nel documento
  dopo(etichetta) {
    const nodi = [...document.querySelectorAll('label, span, p, div, h3')].filter(n => n.children.length <= 1 && this.testo(n) === etichetta);
    for (const n of nodi) {
      const tutti = [...document.querySelectorAll('input[type=text], input:not([type]), textarea, input[inputmode=numeric]')];
      const i = tutti.find(x => n.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING);
      if (i) return i;
    }
    return null;
  },
  testoCampo(etichetta, valore) {
    const i = this.dopo(etichetta);
    if (!i) return etichetta + ': campo non trovato';
    this.scrivi(i, valore); return etichetta + ': ' + i.value.slice(0, 40);
  },
  spunta(etichetta) {
    const l = [...document.querySelectorAll('label')].find(l => this.testo(l).startsWith(etichetta));
    if (!l) return etichetta + ': casella non trovata';
    const c = l.querySelector('input') || document.getElementById(l.htmlFor);
    if (c && !c.checked) l.click();
    return etichetta + ': ' + (c ? c.checked : 'cliccata');
  },
  scegli(idContenitore, opzione) {
    const box = document.querySelector(idContenitore + ' [role=combobox]');
    if (!box) return idContenitore + ': tendina non trovata';
    box.click();
    const o = [...box.querySelectorAll('li label, li')].find(x => this.testo(x) === opzione);
    if (!o) return idContenitore + ': opzione «' + opzione + '» assente';
    o.click(); return idContenitore + ': ' + opzione;
  },
  tendinaDopo(etichetta, opzione) {
    const n = [...document.querySelectorAll('label, span, p')].find(n => this.testo(n) === etichetta);
    if (!n) return etichetta + ': etichetta non trovata';
    const box = [...document.querySelectorAll('[role=combobox]')].find(b => n.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    if (!box) return etichetta + ': tendina non trovata';
    box.click();
    const o = [...box.querySelectorAll('li label, li')].find(x => this.testo(x) === opzione);
    if (!o) return etichetta + ': opzione «' + opzione + '» assente (' + [...box.querySelectorAll('li')].slice(0, 15).map(x => this.testo(x)).join(', ') + ')';
    o.click(); return etichetta + ': ' + opzione;
  },
};
'pronto'
"""


def passi(p: dict) -> list[tuple[str, str, str | None]]:
    """(funzione di window.__id, primo argomento, secondo argomento) nell'ordine giusto: il tipo apre le altre sezioni."""
    via, _, civico = (p.get("indirizzo") or "").rpartition(" ")
    elenco = [
        ("scegli", "#typology", TIPO.get(p.get("tipologia"), "Appartamento")),
        ("testoCampo", "Comune", p.get("citta") or ""),
        ("testoCampo", "Nome della via", via),
        ("testoCampo", "Numero", civico),
        ("tendinaDopo", "Piano", p.get("piano") or ""),
        ("spunta", "Vendita", None),
        ("testoCampo", "m² commerciali", numero(p.get("superficie_mq"))),
        ("testoCampo", "Numero di locali", numero(p.get("locali"))),
        ("testoCampo", "Numero di bagni", numero(p.get("bagni"))),
        ("spunta", STATO.get(p.get("stato_immobile"), ""), None),
        ("tendinaDopo", "Classe di consumo energetico", (p.get("classe_energetica") or "").upper()),
        ("testoCampo", "Italiano", p.get("descrizione_annuncio") or ""),
        ("testoCampo", "Riferimento interno", p.get("indirizzo") or ""),
    ]
    return [(f, a, b) for f, a, b in elenco if a and (b is None or b)]


def compila(p: dict, file_istantanea: Path) -> dict:
    """`p`: le proprietà della scheda Immobile (motore.delera.scheda_immobile)."""
    esito = {"passi": [], "senza_dato_in_delera": ["prezzo (sta sull'opportunità)", "agente"]}
    s = Scheda(nuova_finestra=True)
    s.__enter__()
    s.vai(URL)
    time.sleep(8)
    s.esegui(GUARDIA_INVIO)
    s.esegui(AIUTI)
    for funzione, a, b in passi(p):
        argomenti = json.dumps(a) + ("" if b is None else ", " + json.dumps(b))
        esito["passi"].append(s.esegui(f"window.__id.{funzione}({argomenti})"))
        time.sleep(2)  # dopo il tipo compaiono le altre sezioni
    time.sleep(5)  # React può scartare un valore al ridisegno: si rilegge quello che è rimasto
    esito["riletti"] = json.loads(s.esegui(r"""JSON.stringify({
      testi: Object.fromEntries(['Comune', 'Nome della via', 'Numero', 'm² commerciali', 'Numero di locali', 'Numero di bagni',
        'Riferimento interno'].map(e => [e, (window.__id.dopo(e) || {}).value || null])),
      descrizione: ((window.__id.dopo('Italiano') || {}).value || '').slice(0, 40),
      spuntate: [...document.querySelectorAll('input[type=checkbox]:checked, input[type=radio]:checked')].map(c => window.__id.testo(c.closest('label') || c.parentElement)).slice(0, 15),
      tendine: [...document.querySelectorAll('[role=combobox]')].map(b => window.__id.testo(b.querySelector('a > span') || b).slice(0, 40)),
      suggerimenti_comune: [...document.querySelectorAll('[role=listbox] [role=option], .autocomplete li')].filter(x => x.offsetWidth).map(x => window.__id.testo(x)).slice(0, 5),
    })"""))
    esito["bloccati_dalla_guardia"] = json.loads(s.esegui("JSON.stringify(window.__guardiaInvio.bloccati)"))
    file_istantanea.write_text(s.esegui(ISTANTANEA), encoding="utf-8")  # quello che la pagina mostra, per la revisione
    esito["tab"] = s._tab  # per richiuderla dopo il controllo
    # esegui torna testo: "false" sarebbe vero in Python, quindi si confronta con "true"
    esito["sfida_captcha"] = s.esegui("!![...document.querySelectorAll('iframe[src*=\"recaptcha/api2/bframe\"]')].find(f => f.offsetWidth)") == "true"
    # Nessun clic su «Salva e pubblica annuncio». La scheda resta aperta per la persona che controlla.
    s._conn.close()
    return esito
