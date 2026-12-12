# agente-immobiliare

Agente immobiliare per le agenzie partner Delera, come plugin di Claude Code. Cerca le case su 13 portali,
lavora sul CRM Delera, prepara gli annunci su Getrix e idealista e lavora nelle aree riservate di subito senza
pubblicare, legge il Tavolare e prepara il foglio dei pignoramenti. Con il bot Telegram dell'agenzia le stesse cose
si chiedono dal telefono. Lo stato di ogni funzione e la sua prova sono in
[FUNZIONI.md](FUNZIONI.md).

## Requisiti

- Python 3.10 o più recente: `pip install -e .` (aggiungi `.[dev]` per i test).
- Google Chrome, per i portali che si leggono dal browser.
- macOS o Windows. Il token del Tavolare va nel Portachiavi su macOS e in DPAPI su Windows.
- Per il bot Telegram: Claude Code con il login normale (`claude auth login`) e [Bun](https://bun.sh).

## Installazione

1. `pip install -e .` dalla radice del repo.
2. Dalla cartella `plugin/`, la configurazione guidata: `python -m motore.configura`. Chiede i dati dell'agenzia, il
   PIT di Delera (senza mostrarlo, cifrato nel Portachiavi su macOS o con DPAPI su Windows), prova ogni voce,
   installa il ponte con Chrome e scrive `~/agente-immobiliare/agenzia.toml`. Se l'agenzia vuole il bot Telegram,
   chiede il token di @BotFather (cifrato come il PIT) e chi può scrivergli, prepara la cartella del bot e installa
   l'avvio automatico (LaunchAgent su macOS, attività pianificata su Windows). Rilanciarla corregge senza rifare.
3. Se dice che il ponte con Chrome manca, una volta sola: in `chrome://extensions` accendi Modalità sviluppatore,
   carica l'estensione `agente-immobiliare` dalla cartella che indica e accendi "Consenti script utente".
4. Aggiungi la cartella `plugin/` a Claude Code come plugin. Il server MCP si chiama `agente-immobiliare`; la skill
   `benvenuto` controlla l'installazione.

## Configurazione

Tutta in `agenzia.toml`, letto e controllato da `plugin/motore/agenzia.py`. Lo schema commentato è
[agenzia.esempio.toml](agenzia.esempio.toml). I segreti (PIT di Delera, token del Tavolare e del bot Telegram) non
stanno nel file.

| Variabile d'ambiente | A cosa serve |
|---|---|
| `AGENTE_IMMOBILIARE_AGENZIA` | Un altro percorso per `agenzia.toml` (predefinito `~/agente-immobiliare/agenzia.toml`). |
| `AGENTE_IMMOBILIARE_PYTHON` | L'interprete Python del server MCP (predefinito `python`). |

## Test

```sh
python -m pytest -q
```

I test di Delera girano su un CRM finto in locale (`tests/delera_finto.py`); quelli degli annunci rigiocano la
compilazione su moduli finti in Chrome headless (`tests/fixtures/moduli/`) e si saltano se Chrome non c'è. La prova dal
vivo delle ricette di Delera, su una location di prova: `python strumenti/prova_delera.py`.

Le prove offline rileggono risposte dei portali registrate e ridotte in `tests/fixtures/`, senza dati personali.
Trieste compare solo lì e nelle voci `prova` delle mappe dei filtri: è la città su cui le risposte sono state
registrate.

## Licenza

Proprietaria, tutti i diritti riservati a Uppify Agency. Vedi [LICENSE](LICENSE).
