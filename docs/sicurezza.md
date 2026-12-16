# Sicurezza e dati

Questa pagina spiega dove stanno i segreti, dove vanno i dati e quali azioni l'agente non fa da solo.

## Dove gira

Tutto gira sul computer dell'agenzia: Claude Code, il plugin, il server MCP, il ponte e Chrome. Il plugin non ha un
server suo. Il plugin parla con:

- i portali immobiliari, in lettura;
- l'API di Delera, con il PIT della location;
- il Tavolare, in lettura, con il token della persona SPID;
- Telegram, solo se l'agenzia usa il bot;
- Claude, attraverso Claude Code, come ogni sessione di Claude Code.

## Foto degli annunci

Con `confronta_foto` attivo il plugin scarica fino a 30 copertine pubbliche per chiamata dai server
di immagini di Immobiliare.it, idealista e Casa.it. Usa HTTPS senza cookie, credenziali o reindirizzamenti.
Il confronto avviene sul computer dell’agenzia. Il modulo conserva in memoria le impronte delle immagini
e restituisce gli identificativi delle coppie simili. Non salva le immagini su disco.
Per usare solo i dati dei file di ricerca, passa `confronta_foto: false` a `unisci`.

## I segreti

Tre segreti, tutti cifrati per l'utente del computer:

| Segreto | Chi lo dà | Dove sta |
|---|---|---|
| PIT di Delera | la configurazione guidata, con input nascosto | cassaforte del computer |
| Token del Tavolare | letto dal Chrome dopo il login SPID di una persona | cassaforte del computer |
| Token del bot Telegram | la configurazione guidata, con input nascosto | cassaforte del computer |

La cassaforte è `plugin/motore/portali/segreti.py`:

- **macOS**: il Portachiavi di login, voce «password generica» con servizio `agente-immobiliare`. Il valore passa al
  comando `security` dallo standard input, mai negli argomenti, così non compare nell'elenco dei processi.
- **Windows**: DPAPI. Il file cifrato sta in `%LOCALAPPDATA%\agente-immobiliare-ponte`. Solo l'utente Windows che lo
  ha scritto può rileggerlo. Per l'avvio automatico senza desktop, la procedura chiede prima conferma e
  crea anche `telegram-autonomo.bin` per il solo token Telegram. Questa copia usa DPAPI macchina e
  un elenco di permessi esplicito per l'utente che installa. Chi ottiene il file può decifrarlo sullo
  stesso PC. Non copiarlo nelle consegne o nei backup condivisi. La sostituzione o cancellazione del
  token invalida la copia locale. Riconfigura l'avvio dopo aver cambiato il token.

I segreti non stanno in `agenzia.toml`, né in un file `.env`, né nella chat. Il token del bot passa solo
nell'ambiente della sessione del bot, all'accensione. Se qualcuno incolla un PIT o un token in una chat, va
rigenerato: il PIT in Delera, il token con @BotFather > `/mybots` > **API Token** > **Revoke**.

## I dati

| Dato | Dove resta |
|---|---|
| Risultati delle ricerche | `<cartella di lavoro>/ricerche/` |
| Dettagli e PDF del Tavolare, foglio dei pignoramenti | `<cartella di lavoro>/tavolare/` e, a fine giro, la cartella Drive dell'agenzia |
| Annunci compilati e istantanee per il revisore | `<cartella di lavoro>/annunci/` |
| Mappa del CRM | `<cartella di lavoro>/delera-mappa.json` |
| File del bot | `<cartella del bot>/consegne/` |

I dati del Tavolare non vanno in Delera. In chat l'agente riporta solo i numeri delle pratiche.

## Azioni che restano a una persona

- **Salvare o pubblicare un annuncio.** Una guardia nella pagina blocca i clic di script su Salva e gli invii del
  modulo. Vedi [Chrome guidato dall'agente](funzioni/chrome.md).
- **Login sui portali e login SPID.** L'agente non chiede credenziali e non entra con un account dell'agenzia.
- **CAPTCHA.** L'agente si ferma, non usa servizi di risoluzione e non cambia rete.
- **Eliminare, mandare messaggi ai clienti, scritture in blocco nel CRM.** L'agente chiede conferma in chat.
- **Dal bot Telegram.** Per eliminare chiede la spunta. La guardia nega i comandi pericolosi. Vedi
  [Bot Telegram](funzioni/bot-telegram.md).

## Il bot e la guardia

La guardia `plugin/bot/guardia.py` legge ogni comando della sessione del bot prima che parta. Nega:

- cancellare file, spegnere, riavviare, chiudere programmi;
- `git push`;
- leggere il token o le variabili d'ambiente (`printenv`, `env`, `Get-ChildItem env:`, Portachiavi);
- cambiare impostazioni, regole, `agenzia.toml` e l'avvio automatico;
- lanciare `claude`, che accenderebbe un secondo bot sullo stesso token.

Per le eliminazioni chiede la spunta alle persone ammesse. Solo le persone di `[[ammessi]]` possono scrivere al bot,
solo in privato.

## Segnalare un problema di sicurezza

Scrivi ai manutentori del repository in privato, non in una issue pubblica. Descrivi cosa succede e come
ripeterlo.
