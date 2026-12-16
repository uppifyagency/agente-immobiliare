<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/hero-scuro.svg">
    <img src="docs/img/tema/hero-chiaro.svg" alt="agente-immobiliare: una richiesta in italiano entra nell'agente, che cerca su 13 portali, tiene il CRM Delera, prepara gli annunci, legge il Tavolare e risponde da Telegram; l'ultimo clic resta a una persona" width="100%">
  </picture>
</p>

<h3 align="center">Un collaboratore in più per l'agenzia immobiliare: cerca case su 13 portali, tiene il CRM Delera, prepara gli annunci, legge il Tavolare e risponde da Telegram.</h3>

<p align="center">
  <a href="#installa-in-cinque-passi"><b>Installa</b></a> ·
  <a href="#funzioni"><b>Funzioni</b></a> ·
  <a href="docs/README.md"><b>Documentazione</b></a> ·
  <a href="FUNZIONI.md"><b>Cosa è provato</b></a> ·
  <a href="docs/sicurezza.md"><b>Sicurezza</b></a>
</p>

<p align="center">
  <img alt="Plugin di Claude Code" src="https://img.shields.io/badge/plugin-Claude%20Code-c4572e">
  <img alt="Python 3.10 o più recente" src="https://img.shields.io/badge/python-3.10%2B-1f7a6d">
  <img alt="macOS e Windows" src="https://img.shields.io/badge/sistema-macOS%20%C2%B7%20Windows-5f6b78">
  <img alt="Lingua italiana" src="https://img.shields.io/badge/lingua-italiano-a86a12">
</p>

agente-immobiliare è un plugin di [Claude Code](https://claude.com/claude-code) per le agenzie partner del CRM
Delera. Gira sul computer dell'agenzia, con il Chrome dell'agenzia. Una persona scrive in italiano cosa le serve.
L'agente usa i portali, il CRM e il Tavolare come un collaboratore attento.

Le azioni che non si possono annullare restano a una persona. L'agente non salva gli annunci, non pubblica e dal
telefono non elimina nulla senza una conferma.

## Funzioni

### Cerca case su 13 portali e unisce i doppioni

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/ricerca-scuro.svg">
  <img src="docs/img/tema/ricerca-chiaro.svg" alt="Una richiesta diventa filtri per ogni portale; due annunci della stessa casa diventano una scheda con due link" width="720">
</picture>

L'agente sceglie i portali, scrive i filtri che ognuno accetta e legge gli annunci. La stessa casa pubblicata su più
portali può essere riconosciuta dall’indirizzo, dal testo e dal riferimento dell’agenzia. Su Immobiliare.it,
idealista e Casa.it l’agente confronta anche le foto di copertina. Conserva tutti i link e segnala i casi
dubbi. Le aste stanno in una sezione a parte.

> «Il cliente cerca un trilocale a Bologna, massimo 250.000 euro, con ascensore.»

immobiliare, idealista, casa.it, wikicasa, subito, bakeca, cercacasa, casadaprivato, tuttocasa, gate-away,
properstar, astalegale, astegiudiziarie. [Come si usa](docs/funzioni/ricerca.md)

### Usa Chrome come una persona

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/chrome-scuro.svg">
  <img src="docs/img/tema/chrome-chiaro.svg" alt="Claude Code, ponte e estensione; i campi del modulo ricevono gli eventi input, change, blur e keyup; la guardia blocca il clic su Salva" width="720">
</picture>

Un ponte (native messaging) collega Claude Code a un'estensione di Chrome che lavora nella pagina con userScripts.
Quando scrive in un modulo, l'agente manda gli eventi che la pagina ascolta: `input`, `change`, `blur`, `keyup`.

> «Il ponte con Chrome funziona?»

[Come funziona](docs/funzioni/chrome.md)

### Tiene il CRM Delera

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/delera-scuro.svg">
  <img src="docs/img/tema/delera-chiaro.svg" alt="Una frase sposta un'opportunità da Visita a Trattativa e crea una nota e un appuntamento" width="720">
</picture>

Contatti, note, attività, tag, opportunità e fasi, appuntamenti, conversazioni e schede Immobile, dall'API di
Delera. Ogni scrittura si rilegge. Eliminazioni e messaggi ai clienti chiedono conferma.

> «Sposta Giulia Esempio in trattativa e fissa la seconda visita giovedì alle 17.»

[Come si usa](docs/funzioni/delera.md)

### Prepara gli annunci, con un revisore

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/annunci-scuro.svg">
  <img src="docs/img/tema/annunci-chiaro.svg" alt="La scheda Immobile riempie i moduli di Getrix e idealista; un revisore separato controlla; il clic su Salva resta a una persona" width="720">
</picture>

Dalla scheda Immobile di Delera l'agente compila i moduli di Getrix e idealista. Una seconda sessione di Claude
controlla la pagina compilata, campo per campo. Su subito lavora nelle aree riservate. Il clic che salva è di una
persona.

> «Prepara l'annuncio di via Roma 12 su Getrix.»

[Come si usa](docs/funzioni/annunci.md)

### Legge il Tavolare e aggiorna il foglio dei pignoramenti

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/tavolare-scuro.svg">
  <img src="docs/img/tema/tavolare-chiaro.svg" alt="Login SPID di una persona, token cifrato sul computer, pratiche dal Giornale tavolare, foglio Excel con priorità" width="720">
</picture>

Per il Friuli Venezia Giulia. Una persona fa il login SPID e il token resta cifrato sul computer per 7 giorni.
L'agente legge le pratiche e riscrive il foglio Excel dei pignoramenti, tenendo le note delle persone.

> «Aggiorna i pignoramenti e dimmi quali pratiche sono diventate ad alta priorità.»

Con il [giro settimanale](plugin/skills/tavolare/references/giro.md) puoi riunire più uffici, seguire successioni
e compravendite di cinque anni prima e incrociare i dati in un registro unico. La mappatura delle proprietà
permette anche di preparare un foglio separato per la nuda proprietà.

[Come si usa](docs/funzioni/tavolare.md)

### Si configura con una guida

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/configura-scuro.svg">
  <img src="docs/img/tema/configura-chiaro.svg" alt="Il terminale della configurazione guidata: domande, prove voce per voce, tabella finale" width="720">
</picture>

Un comando fa le domande, prova ogni voce e scrive `agenzia.toml`. PIT e token non compaiono sullo schermo e non
finiscono nel file. Rilanciarla corregge una voce senza rifare il resto.

> «È tutto pronto?»

[Come si usa](docs/funzioni/configurazione.md)

### Risponde da Telegram, con conferma

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/bot-scuro.svg">
  <img src="docs/img/tema/bot-chiaro.svg" alt="Chat con il bot: una nota parte subito; per eliminare il bot chiede la spunta" width="720">
</picture>

Le persone ammesse scrivono al bot dell'agenzia dal telefono. Le richieste normali partono subito. Per eliminare il
bot chiede una spunta. Una guardia nega i comandi pericolosi.

> «Aggiungi una nota a Sara Esempio: vuole vedere la casa sabato.»

[Come si usa](docs/funzioni/bot-telegram.md)

## Installa in cinque passi

Servono macOS o Windows, [Claude Code](https://claude.com/claude-code), Google Chrome e Python 3.10 o più recente.
Circa 30 minuti.

1. Prepara l'id della location Delera e un PIT con gli accessi elencati nella [guida](docs/installazione.md#prima-di-iniziare).
2. Scarica il plugin e installa le librerie.
3. Lancia la configurazione guidata dalla cartella `plugin/`.
4. Carica l'estensione in `chrome://extensions`, una volta sola.
5. Apri Claude Code con il plugin e chiedi «è tutto pronto?».

```sh
git clone https://github.com/uppifyagency/agente-immobiliare.git
cd agente-immobiliare
python3 -m pip install -e .
cd plugin
python3 -m motore.configura
claude --plugin-dir .
```

Su Windows scrivi `py` al posto di `python3`. La guida completa, con il passo dell'estensione e l'aggiornamento, è
in [docs/installazione.md](docs/installazione.md).

<details>
<summary><b>Requisiti nel dettaglio</b></summary>

| Cosa | Versione | A cosa serve |
|---|---|---|
| macOS o Windows | Windows in produzione presso l'agenzia pilota; macOS provato nel core | il computer dell'agenzia |
| Claude Code | con il login normale (`claude auth login`) | l'agente |
| Google Chrome | recente; le prove usano Chrome 158 | portali, annunci, Tavolare |
| Python | 3.10 o più recente | il plugin e il server MCP |
| [Bun](https://bun.sh) | solo per il bot Telegram | il plugin Telegram di Claude Code |
| Delera | una location e un PIT | il CRM |

</details>

## Come è fatto

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tema/architettura-scuro.svg">
  <img src="docs/img/tema/architettura-chiaro.svg" alt="Chi chiede (Claude Code, Telegram), il plugin (skill, server MCP, strumenti Python), cosa usa (portali, Chrome, API di Delera, cassaforte del computer)" width="720">
</picture>

Tutto gira sul computer dell'agenzia. Il plugin non ha un server suo.

<details>
<summary><b>Le parti del plugin</b></summary>

- **Skill** in `plugin/skills/`. Dicono all'agente come lavorare: `cerca-casa`, `delera`, `annunci`, `tavolare`,
  `configura`, `benvenuto`.
- **Server MCP** in `plugin/server/server.py`. Dà gli strumenti di ricerca: `elenco_portali`, `elenco_filtri`,
  `cerca`, `unisci`, `dettagli`.
- **Motore e strumenti Python** in `plugin/motore/` e `plugin/strumenti/`. Un client per portale, l'unione dei
  doppioni, Delera, Tavolare, annunci, configurazione, bot.
- **Ponte ed estensione** in `plugin/motore/portali/host.py` e `plugin/estensione/`. Collegano l'agente al Chrome
  dell'agenzia.
- **Guardia del bot** in `plugin/bot/guardia.py`. Legge ogni comando della sessione del bot prima che parta.

La configurazione sta in [`agenzia.toml`](docs/agenzia-toml.md), i segreti nella cassaforte del sistema operativo.

</details>

## Sicurezza

| Regola | Come la fa rispettare il codice |
|---|---|
| I segreti non stanno in chiaro | PIT di Delera, token del Tavolare e token del bot sono cifrati per l'utente del computer: Portachiavi su macOS, DPAPI su Windows. Mai in `agenzia.toml`, in un file `.env` o in chat. |
| Gli annunci non si salvano da soli | Una guardia nella pagina blocca i clic di script su Salva e gli invii del modulo. Il clic finale è di una persona. |
| Il bot chiede prima di eliminare | La guardia nega i comandi pericolosi e per le eliminazioni chiede la spunta alle persone ammesse. |
| I portali si leggono senza account | L'agente non chiede credenziali, non aggira CAPTCHA e si ferma al primo blocco. |

Dove vanno i dati e cosa resta a una persona: [docs/sicurezza.md](docs/sicurezza.md).

## Cosa è provato e cosa no

Il codice viene da un'agenzia pilota, dove l'agente lavora sul PC Windows dell'agenzia con il suo CRM e i suoi
portali. Qui è stato portato e reso configurabile con `agenzia.toml`, con la suite di test che lo copre.
[FUNZIONI.md](FUNZIONI.md) ha per ogni funzione due prove, con data e fonte: in produzione presso la pilota e nel core
di questo repository. Quello che nessuna delle due copre si dice.

| Funzione | Stato | Cosa non è provato |
|---|---|---|
| Ricerca su 13 portali | ✅ in produzione | gate-away provato dal vivo solo dal Mac: la rete della pilota non lo raggiunge |
| Chrome con ponte ed eventi | ✅ in produzione | |
| Tavolare, login SPID e token cifrato | ✅ in produzione | un riavvio vero di Chrome e il rinnovo dopo la scadenza |
| Foglio dei pignoramenti | ✅ in produzione | |
| CRM Delera | ✅ in produzione | i messaggi ai clienti |
| Annunci su Getrix e idealista, con revisore | ✅ in produzione | subito: provate solo la lettura delle aree riservate e i permessi |
| Bot Telegram con conferma | ✅ in produzione | su Mac, la sessione del bot sotto launchd con un token vero |
| Benvenuto e controllo dell'installazione | ✅ in produzione | |
| Configurazione guidata | 🟡 provata su Mac | Windows e il passo Telegram dal vivo |

## Documentazione

| Pagina | Per chi |
|---|---|
| [Installazione](docs/installazione.md) | chi installa, passo per passo |
| [Riferimento di agenzia.toml](docs/agenzia-toml.md) | chi configura |
| [Le funzioni](docs/README.md#le-funzioni) | chi usa l'agente: cosa chiedere, limiti |
| [Sicurezza e dati](docs/sicurezza.md) | chi risponde dei dati dell'agenzia |
| [Risoluzione dei problemi](docs/problemi.md) | chi assiste l'agenzia |
| [Contribuire](docs/contribuire.md) | chi aggiunge un portale o corregge il codice |

## Test

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```

I test non toccano i portali veri, né Delera. Rileggono risposte registrate in `tests/fixtures/` e usano un CRM
finto in locale. I test degli annunci usano Chrome headless e si saltano se Chrome non c'è.

## Licenza

MIT, Copyright (c) 2026 Uppify Agency. Vedi [LICENSE](LICENSE).
