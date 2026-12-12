"""Le aree riservate che l'agente apre nel Chrome dell'agenzia, con il login fatto da una persona.

Back-office degli annunci e Tavolare: qui l'agente legge e compila, il clic che salva o pubblica resta umano. La
guardia (GUARDIA_INVIO) lo fa rispettare nella pagina: blocca i clic dati da uno script su Salva, Pubblica, Procedi,
Conferma, Invia e ogni invio di modulo che non viene da un gesto vero della persona nella tab.

    python -m motore.portali.riservate aree
    python -m motore.portali.riservate apri <area> [--percorso /pagina]   apre una tab che resta aperta, dice il numero
    python -m motore.portali.riservate esegui <tab> <js | @file.js>       JavaScript nella tab, con la guardia
    python -m motore.portali.riservate istantanea <tab> <uscita.html>     la pagina com'è, con i valori dei campi
    python -m motore.portali.riservate chiudi <tab>

Si lancia dalla cartella del plugin. Il ponte tocca solo le tab che apre lui (ponte.js), e qui solo quelle su un
indirizzo delle AREE: i domini sono gli stessi dei permessi dell'estensione (manifest.json).
"""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

from .browser import ErroreBrowser, _chiama, _collega

AREE = {
    "immobiliare": "https://gestionale.immobiliare.it/",
    "idealista": "https://www.idealista.it/tools/listadostarter",
    "subito": "https://areariservata.subito.it/",
    "subito-inserimento": "https://inserimento.subito.it/",
    "subito-impresapiu": "https://impresapiu.subito.it/",
    "subito-aziende": "https://aziende.subito.it/",
    "subito-modifica-vecchi": "https://www2.subito.it/",
    "tavolare": "https://tavolare.regione.fvg.it/interrogazioni/jsp/login.jsp",
}
DOMINI = {urlsplit(u).netloc for u in AREE.values()}

# Gira nel mondo della pagina prima di ogni script dell'agente. navigator.userActivation.isActive è vero solo per
# pochi secondi dopo un clic o un tasto veri della persona: un invio senza gesto vero viene da uno script.
GUARDIA_INVIO = r"""(() => {
  if (window.__guardiaInvio) return 'guardia già attiva';
  const PAROLE = /^\s*(salva|pubblica|procedi|conferma|invia|inserisci|aggiorna annuncio|completa)/i;
  const g = window.__guardiaInvio = { bloccati: [] };
  const umano = () => !!(navigator.userActivation && navigator.userActivation.isActive);
  const blocca = (e, perche) => { e.preventDefault(); e.stopImmediatePropagation(); g.bloccati.push(perche); };
  window.addEventListener('click', e => {
    if (e.isTrusted) return;
    const b = e.target && e.target.closest && e.target.closest('button, [role=button], input[type=submit], a');
    const testo = b ? (b.innerText || b.value || b.getAttribute('aria-label') || '').trim() : '';
    if (b && PAROLE.test(testo)) blocca(e, 'clic su «' + testo.slice(0, 40) + '»');
  }, true);
  window.addEventListener('submit', e => { if (!umano()) blocca(e, 'invio del modulo'); }, true);
  for (const nome of ['submit', 'requestSubmit']) {
    const originale = HTMLFormElement.prototype[nome];
    HTMLFormElement.prototype[nome] = function (...a) {
      if (!umano()) { g.bloccati.push(nome + '() del modulo'); return; }
      return originale.apply(this, a);
    };
  }
  return 'guardia attiva';
})()"""

ISTANTANEA = r"""(() => {
  const vivi = [...document.querySelectorAll('input, textarea, select')];
  const d = document.documentElement.cloneNode(true);
  [...d.querySelectorAll('input, textarea, select')].forEach((e, i) => {
    const v = vivi[i];
    if (!v) return;
    if (e.tagName === 'TEXTAREA') e.textContent = v.value;
    else if (e.tagName === 'SELECT') [...e.options].forEach((o, j) => v.options[j] && v.options[j].selected ? o.setAttribute('selected', '') : o.removeAttribute('selected'));
    else if (v.type === 'checkbox' || v.type === 'radio') v.checked ? e.setAttribute('checked', '') : e.removeAttribute('checked');
    else e.setAttribute('value', v.value);
  });
  d.querySelectorAll('script, noscript, iframe').forEach(x => x.remove());
  const regole = [...document.styleSheets].map(s => { try { return [...s.cssRules].map(r => r.cssText).join('\n'); } catch (e) { return ''; } }).join('\n');
  d.querySelectorAll('style').forEach(x => x.remove());
  const testa = d.querySelector('head');
  const stile = document.createElement('style'); stile.textContent = regole; testa.append(stile);
  const base = document.createElement('base'); base.href = location.href; testa.prepend(base);
  return '<!doctype html>\n' + d.outerHTML;
})()"""
"""Il DOM di adesso con valori, spunte e scelte delle tendine messi negli attributi, senza script, con le regole CSS
lette dalla pagina e un <base> verso il portale: la prova visiva di un modulo compilato. Lavora su una copia."""

LOGIN = r"""JSON.stringify({url: location.href, titolo: document.title,
  login: !!document.querySelector('input[type=password]') || /login|accedi|signin|auth/i.test(location.pathname)})"""


def url_area(area: str, percorso: str = "") -> str:
    if area not in AREE:
        raise ErroreBrowser(f"area {area!r} sconosciuta; le aree sono {', '.join(AREE)}")
    if not percorso:
        return AREE[area]
    parti = urlsplit(AREE[area])
    return f"{parti.scheme}://{parti.netloc}/{percorso.lstrip('/')}"


def nell_area(url: str) -> bool:
    return urlsplit(url).netloc in DOMINI


def _controlla_tab(conn, tab: int) -> str:
    url = _chiama(conn, "esegui", tab=tab, js="location.href")
    if not nell_area(url):
        raise ErroreBrowser(f"la tab {tab} è su {url}, fuori dalle aree riservate ({', '.join(sorted(DOMINI))})")
    return url


def apri(area: str, percorso: str = "") -> dict:
    """Apre l'area in una finestra nuova e mette la guardia. La tab resta aperta: il login e il clic finale sono umani."""
    with _collega() as conn:
        tab = _chiama(conn, "apri", nuovaFinestra=True)
        _chiama(conn, "vai", tab=tab, url=url_area(area, percorso))
        _chiama(conn, "esegui", tab=tab, js=GUARDIA_INVIO)
        stato = json.loads(_chiama(conn, "esegui", tab=tab, js=LOGIN))
    if stato["login"]:
        stato["da_fare"] = "serve il login di una persona in questa tab; poi rilancia il lavoro"
    return {"tab": tab, **stato}


def esegui(tab: int, js: str) -> str:
    with _collega() as conn:
        _controlla_tab(conn, tab)
        _chiama(conn, "esegui", tab=tab, js=GUARDIA_INVIO)
        return _chiama(conn, "esegui", tab=tab, js=js)


def istantanea(tab: int) -> str:
    with _collega() as conn:
        _controlla_tab(conn, tab)
        return _chiama(conn, "esegui", tab=tab, js=ISTANTANEA)


def chiudi(tab: int) -> None:
    with _collega() as conn:
        _chiama(conn, "chiudi", tab=tab)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m motore.portali.riservate", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sotto = p.add_subparsers(dest="comando", required=True)
    sotto.add_parser("aree")
    a = sotto.add_parser("apri")
    a.add_argument("area", choices=list(AREE))
    a.add_argument("--percorso", default="")
    e = sotto.add_parser("esegui")
    e.add_argument("tab", type=int)
    e.add_argument("js", help="JavaScript, oppure @file.js")
    i = sotto.add_parser("istantanea")
    i.add_argument("tab", type=int)
    i.add_argument("uscita")
    sotto.add_parser("chiudi").add_argument("tab", type=int)
    args = p.parse_args(argv)
    try:
        if args.comando == "aree":
            print(json.dumps(AREE, ensure_ascii=False, indent=1))
        elif args.comando == "apri":
            print(json.dumps(apri(args.area, args.percorso), ensure_ascii=False, indent=1))
        elif args.comando == "esegui":
            js = Path(args.js[1:]).read_text(encoding="utf-8-sig") if args.js.startswith("@") else args.js
            print(esegui(args.tab, js))
        elif args.comando == "istantanea":
            html = istantanea(args.tab)
            Path(args.uscita).write_text(html, encoding="utf-8")
            print(f"{len(html)} caratteri in {args.uscita}")
        else:
            chiudi(args.tab)
            print(f"tab {args.tab} chiusa")
    except ErroreBrowser as errore:
        print(f"Fermato: {errore}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
