# agente-immobiliare

Agente immobiliare per le agenzie partner Delera, come plugin di Claude Code. Cerca le case su 13 portali,
legge il Tavolare e prepara il foglio dei pignoramenti. Lo stato di ogni funzione e la sua prova sono in
[FUNZIONI.md](FUNZIONI.md).

## Requisiti

- Python 3.10 o più recente: `pip install -e .` (aggiungi `.[dev]` per i test).
- Google Chrome, per i portali che si leggono dal browser.
- macOS o Windows. Il token del Tavolare va nel Portachiavi su macOS e in DPAPI su Windows.

## Installazione

1. Installa il ponte tra Chrome e il motore: `python plugin/installa_ponte.py`.
2. Il comando ti dice cosa fare in Chrome, una volta sola: carica l'estensione `agente-immobiliare` da
   `chrome://extensions` e accendi "Consenti script utente".
3. Rilancia `python plugin/installa_ponte.py` e controlla che dica che il ponte funziona.
4. Aggiungi la cartella `plugin/` a Claude Code come plugin. Il server MCP si chiama `agente-immobiliare`.

## Configurazione

| Variabile | A cosa serve |
|---|---|
| `AGENTE_IMMOBILIARE_CARTELLA` | Dove salvare i risultati delle ricerche (predefinita `~/agente-immobiliare/ricerche`). |
| `AGENTE_IMMOBILIARE_TAVOLARE` | Dove salvare dettagli, titoli e fogli del Tavolare (predefinita `~/agente-immobiliare/tavolare`). |
| `AGENTE_IMMOBILIARE_UFFICIO_TAVOLARE` | L'ufficio tavolare dell'agenzia, per esempio `Gorizia`. |
| `AGENTE_IMMOBILIARE_TAVOLARE_SPID` | Chi entra nel Tavolare con il suo SPID. Il nome compare nel messaggio di accesso. |
| `AGENTE_IMMOBILIARE_PYTHON` | L'interprete Python del server MCP (predefinito `python`). |

La configurazione guidata arriva con una PR successiva. Fino ad allora queste variabili sostituiscono le sue domande.

## Test

```sh
python -m pytest -q
```

Le prove offline rileggono risposte dei portali registrate e ridotte in `tests/fixtures/`, senza dati personali.
Trieste compare solo lì e nelle voci `prova` delle mappe dei filtri: è la città su cui le risposte sono state
registrate.

## Licenza

Proprietaria, tutti i diritti riservati a Uppify Agency. Vedi [LICENSE](LICENSE).
