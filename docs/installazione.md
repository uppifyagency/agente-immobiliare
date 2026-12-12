# Installare l'agente sul computer dell'agenzia

Questa guida porta da un computer vuoto a un agente pronto, con il CRM Delera collegato e Chrome guidato
dall'agente. Servono circa 30 minuti. Il bot Telegram è facoltativo e aggiunge 15 minuti.

Alla fine scrivi «è tutto pronto?» in Claude Code e l'agente risponde con una tabella di voci pronte.

## Prima di iniziare

Prepara queste cose. La configurazione guidata le chiede una alla volta.

| Cosa | Dove si trova |
|---|---|
| Id della location Delera | Delera > Impostazioni > Profilo dell'attività > Location ID |
| PIT di Delera (Private Integration Token) | Delera > Impostazioni > Integrazioni private > Crea. Il PIT si vede una volta sola. |
| Le zone di lavoro | le città o le zone dell'agenzia, per esempio Bologna e Imola |
| I portali degli annunci | quelli che l'agenzia usa tra getrix, idealista e subito |
| Ufficio tavolare e persona SPID | solo per le agenzie del Friuli Venezia Giulia che usano il Tavolare |
| Token del bot e numeri Telegram | solo per il bot: vedi [Bot Telegram](funzioni/bot-telegram.md) |

Accessi da dare al PIT: contatti, conversazioni e messaggi, opportunità, calendari ed eventi, utenti, location e
campi personalizzati, oggetti personalizzati (schema e record), collegamenti, workflow in lettura.

Non incollare mai il PIT o un token in una chat. Se succede, rigeneralo.

## 1. Installa i programmi

1. Installa [Google Chrome](https://www.google.com/chrome/).
2. Installa Python 3.10 o più recente da [python.org](https://www.python.org/downloads/). Su Windows spunta
   **Add python.exe to PATH**.
3. Installa [Claude Code](https://claude.com/claude-code) e fai il login con `claude auth login`.
4. Controlla le versioni nel terminale:

   ```sh
   python3 --version
   claude --version
   ```

   Su Windows scrivi `py --version` al posto di `python3 --version`.

## 2. Scarica il plugin

```sh
git clone https://github.com/uppifyagency/agente-immobiliare.git
cd agente-immobiliare
python3 -m pip install -e .
```

Il secondo comando installa le librerie che servono: openpyxl, Pillow, pymupdf e, su Python 3.10, tomli.

Su Windows usa `py -m pip install -e .`. In tutta la guida, su Windows, `python3` diventa `py`.

## 3. Lancia la configurazione guidata

Dalla cartella `plugin/`:

```sh
cd plugin
python3 -m motore.configura
```

La configurazione fa le domande, prova ogni voce e scrive `~/agente-immobiliare/agenzia.toml`. Il PIT si scrive
senza che compaia sullo schermo e va cifrato sul computer. Alla fine stampa una tabella con tre colonne: voce, esito,
cosa fare.

Cosa vedi la prima volta:

- **Delera**: «pronta», con il nome della location letto da Delera.
- **Oggetto Immobile**: se manca, la configurazione chiede se crearlo. Rispondi sì: crea solo la struttura, nessun
  dato.
- **Ponte con Chrome**: di solito «manca» la prima volta. Il passo 4 lo sistema.
- **Tavolare**: «manca» finché la persona SPID non fa il login. Vedi [Tavolare](funzioni/tavolare.md).

Ogni voce si spiega nella pagina [Configurazione guidata](funzioni/configurazione.md).

## 4. Carica l'estensione in Chrome

Il ponte è già installato dal passo 3. L'estensione si carica a mano una volta sola.

1. In Chrome apri `chrome://extensions`.
2. Accendi **Modalità sviluppatore**, in alto a destra.
3. Fai clic su **Carica estensione non pacchettizzata**.
4. Scegli la cartella che la configurazione ha stampato:
   - macOS: `~/Library/Application Support/agente-immobiliare-ponte/estensione`
   - Windows: `%LOCALAPPDATA%\agente-immobiliare-ponte\estensione`
5. Apri **Dettagli** dell'estensione `agente-immobiliare` e accendi **Consenti script utente**.
6. Controlla dalla cartella `plugin/`:

   ```sh
   python3 installa_ponte.py
   ```

   Il comando risponde «Chrome risponde: tutto pronto.».

## 5. Apri Claude Code con il plugin

Dalla cartella `plugin/`:

```sh
claude --plugin-dir .
```

Il plugin porta le skill e il server MCP `agente-immobiliare`. Se il server MCP deve usare un Python diverso da
`python`, imposta la variabile `AGENTE_IMMOBILIARE_PYTHON` con il percorso dell'interprete.

## 6. Controlla che sia tutto pronto

In Claude Code scrivi:

> È tutto pronto?

La skill `benvenuto` controlla ogni voce in sola lettura e risponde con una tabella. Per ogni voce che manca dice
una sola azione. Puoi lanciare lo stesso controllo dal terminale:

```sh
python3 -m motore.configura --controlla
```

## Aggiornare

```sh
git pull
python3 -m pip install -e .
cd plugin
python3 installa_ponte.py --ricarica
python3 -m motore.configura --controlla
```

`--ricarica` copia i file nuovi dell'estensione e Chrome li rilegge senza clic.

## Se qualcosa non va

Vedi [Risoluzione dei problemi](problemi.md).
