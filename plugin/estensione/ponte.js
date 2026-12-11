// Esegue nel Chrome vero i comandi del motore dei portali (apri, vai, esegui, chiudi, stato, ricarica), senza CDP.
// Chrome lancia l'host nativo quando chiamiamo connectNative; la porta aperta tiene vivi il service worker e l'host.

const HOST = "it.uppify.agente_immobiliare";
const ATTESA_MASSIMA_MS = 45000;
const ASSESTAMENTO_MS = 1500;
// Un host che cade subito (non installato, o già servito da un altro profilo di Chrome) si ritenta sempre più di
// rado; uno rimasto su almeno un minuto riparte dal primo intervallo.
const RICOLLEGA_PRIMO_MS = 10000;
const RICOLLEGA_MASSIMO_MS = 5 * 60 * 1000;
const COLLEGAMENTO_SANO_MS = 60000;
// Chrome chiude la porta su un messaggio oltre 64 MiB verso l'host; il margine copre la sua serializzazione.
const MASSIMO_VERSO_HOST = 64 * 1024 * 1024 - 64 * 1024;

const dormi = (ms) => new Promise((r) => setTimeout(r, ms));

async function scriptUtenteAccesi() {
  try { await chrome.userScripts.getScripts(); return true; } catch { return false; }
}

function attendiCaricamento(tabId) {
  // Si registra prima di cambiare URL: aspetta un "loading" e poi il "complete" che lo segue.
  return new Promise((risolvi, rifiuta) => {
    let partita = false;
    const timer = setTimeout(() => { fine(); rifiuta(new Error(`pagina non caricata entro ${ATTESA_MASSIMA_MS / 1000} secondi`)); }, ATTESA_MASSIMA_MS);
    const aggiornata = (id, info) => {
      if (id !== tabId) return;
      if (info.status === "loading") partita = true;
      if (info.status === "complete" && partita) { fine(); risolvi(); }
    };
    const chiusa = (id) => { if (id === tabId) { fine(); rifiuta(new Error("tab chiusa durante il caricamento")); } };
    function fine() { clearTimeout(timer); chrome.tabs.onUpdated.removeListener(aggiornata); chrome.tabs.onRemoved.removeListener(chiusa); }
    chrome.tabs.onUpdated.addListener(aggiornata);
    chrome.tabs.onRemoved.addListener(chiusa);
  });
}

// Le tab aperte da apri: vai, esegui e chiudi toccano solo queste, mai le altre tab dell'utente. Stanno in
// storage.session perché sopravvivano al riavvio del service worker.
const nostre = chrome.storage.session.get("tab").then(({ tab }) => new Set(tab || []));
async function ricorda(cambia) {
  const tab = await nostre;
  cambia(tab);
  await chrome.storage.session.set({ tab: [...tab] });
}
chrome.tabs.onRemoved.addListener((id) => { ricorda((tab) => tab.delete(id)); });

async function soloNostra(tab) {
  if (!(await nostre).has(tab)) throw new Error(`la tab ${tab} non l'ha aperta il motore: il ponte tocca solo le tab che apre lui`);
}

function comeTesto(v) {
  if (v === undefined || v === null) return "";
  return typeof v === "string" ? v : JSON.stringify(v);
}

const OPERAZIONI = {
  async apri({ nuovaFinestra = false } = {}) {
    const w = nuovaFinestra ? null : await chrome.windows.getLastFocused({ windowTypes: ["normal"] }).catch(() => null);
    const tab = w
      ? (await chrome.tabs.create({ windowId: w.id, url: "about:blank", active: true })).id
      : (await chrome.windows.create({ url: "about:blank", focused: nuovaFinestra })).tabs[0].id;
    await ricorda((nostreTab) => nostreTab.add(tab));
    return tab;
  },
  async vai({ tab, url }) {
    await soloNostra(tab);
    const caricata = attendiCaricamento(tab);
    await chrome.tabs.update(tab, { url });
    await caricata;
    await dormi(ASSESTAMENTO_MS);
    return "";
  },
  async esegui({ tab, js }) {
    await soloNostra(tab);
    if (!(await scriptUtenteAccesi())) throw new Error("script utente spenti: in chrome://extensions apri Dettagli di agente-immobiliare e accendi Consenti script utente");
    let r;
    try {
      [r] = await chrome.userScripts.execute({ target: { tabId: tab }, js: [{ code: js }], world: "MAIN", injectImmediately: true });
    } catch (e) {
      const { url } = await chrome.tabs.get(tab).catch(() => ({ url: "?" }));
      throw new Error(`${e.message} (tab su ${url})`);
    }
    if (!r) throw new Error("nessun risultato dalla tab");
    if (r.error) throw new Error(r.error);
    return comeTesto(r.result);
  },
  async chiudi({ tab }) {
    await soloNostra(tab);
    await chrome.tabs.remove(tab);
    return "";
  },
  async stato() {
    return { userScripts: await scriptUtenteAccesi(), chrome: navigator.userAgent };
  },
  async ricarica() {
    // Rilegge i file dell'estensione dopo un aggiornamento; aspetta che la risposta sia partita.
    setTimeout(() => chrome.runtime.reload(), 500);
    return "";
  },
};

async function rispondi(m) {
  try {
    const op = OPERAZIONI[m.op];
    if (!op) throw new Error(`operazione sconosciuta: ${m.op}`);
    const risposta = { id: m.id, ok: true, risultato: await op(m.args || {}) };
    const testo = JSON.stringify(risposta);
    // Un carattere UTF-16 diventa al massimo 3 byte UTF-8: si codifica solo quando può servire.
    if (testo.length * 3 > MASSIMO_VERSO_HOST && new TextEncoder().encode(testo).length > MASSIMO_VERSO_HOST) {
      throw new Error(`risultato di ${testo.length} caratteri: Chrome passa all'host al massimo 64 MiB`);
    }
    return risposta;
  } catch (e) {
    return { id: m.id, ok: false, errore: String((e && e.message) || e) };
  }
}

let porta = null;
function collega() {
  if (porta) return;
  chrome.alarms.clear("ricollega");
  const collegataDa = Date.now();
  porta = chrome.runtime.connectNative(HOST);
  porta.onMessage.addListener(async (m) => {
    const r = await rispondi(m);
    if (porta) porta.postMessage(r);
  });
  porta.onDisconnect.addListener(async () => {
    console.warn("host nativo scollegato:", chrome.runtime.lastError && chrome.runtime.lastError.message);
    porta = null;
    const { ritardo = 0 } = await chrome.storage.session.get("ritardo");
    const prossimo = Date.now() - collegataDa >= COLLEGAMENTO_SANO_MS
      ? RICOLLEGA_PRIMO_MS
      : Math.min(Math.max(2 * ritardo, RICOLLEGA_PRIMO_MS), RICOLLEGA_MASSIMO_MS);
    await chrome.storage.session.set({ ritardo: prossimo });
    // Un allarme e non setTimeout: senza porta aperta Chrome spegne il service worker, l'allarme lo risveglia.
    chrome.alarms.create("ricollega", { when: Date.now() + prossimo });
  });
}

chrome.alarms.onAlarm.addListener((allarme) => { if (allarme.name === "ricollega") collega(); });
chrome.runtime.onStartup.addListener(collega);
chrome.runtime.onInstalled.addListener(collega);
// Il service worker si risveglia anche per altri eventi: con un tentativo in programma, aspetta il suo allarme.
chrome.alarms.get("ricollega").then((allarme) => { if (!allarme) collega(); });
