---
name: configura
description: Configura l'agente per l'agenzia la prima volta, o corregge una voce: nome e zone, cartelle, accesso a Delera (PIT e location), oggetto Immobile, portali degli annunci, Tavolare, bot Telegram, ponte con Chrome. Usala quando qualcuno chiede "configura l'agente", "installa", "prima configurazione", "cambia la location di Delera", "ho un PIT nuovo", "aggiungi idealista ai portali", "cambia l'ufficio tavolare", "attiva il bot Telegram", "aggiungi una persona al bot", "ho un token nuovo del bot", o quando la skill benvenuto dice di rilanciarla.
---

# Configurazione guidata

La configurazione la fa una persona dell'agenzia nel terminale: le domande sono sue, le risposte anche. Tu la
accompagni e spieghi cosa preparare. **Il PIT di Delera e il token del bot Telegram non passano mai dalla chat**: se
qualcuno li incolla in chat, digli di non farlo e di rigenerarli (il PIT in Delera, il token con @BotFather > /mybots >
API Token > Revoke).

## 1. Cosa preparare prima

- **Id della location Delera**: in Delera, Impostazioni > Profilo dell'attività > Location ID.
- **PIT (Private Integration Token)**: in Delera, Impostazioni > Integrazioni private > Crea. Accessi da dare:
  contatti, conversazioni e messaggi, opportunità, calendari ed eventi, utenti, location e campi personalizzati,
  oggetti personalizzati (schema e record), collegamenti, workflow (lettura). Il PIT si vede una volta sola.
- **Ufficio tavolare** e nome di chi fa il login SPID, se l'agenzia usa il Tavolare (Friuli Venezia Giulia).
- **Portali degli annunci** usati: getrix, idealista, subito.
- **Bot Telegram**, se l'agenzia lo vuole: il token del bot (in Telegram, @BotFather > `/newbot`, scegli nome e
  username) e il numero Telegram di ogni persona che potrà scrivergli (ognuno scrive a @userinfobot e legge `Id`).
  Sul computer servono anche Claude Code con il login normale (`claude auth login`, non `claude setup-token`) e Bun.

## 2. Lanciarla

Dalla cartella del plugin, nel terminale del computer dell'agenzia (macOS o Windows):

```
python -m motore.configura
```

Su Windows, se `python` non c'è, `py -m motore.configura`. Ogni domanda propone il valore di prima: Invio lo tiene.
Il PIT si scrive senza che compaia sullo schermo e va cifrato su questo computer (Portachiavi su macOS, DPAPI su
Windows), mai in `agenzia.toml`.

Cosa prova, voce per voce:

| Voce | Prova | Se non va |
|---|---|---|
| Cartelle di lavoro e consegne | crea e scrive un file di prova | chiede un'altra cartella |
| Delera | legge la location con il PIT | richiede il PIT (3 tentativi), poi si ferma |
| Mappa del CRM | legge utenti, pipeline, calendari, campi | la scrive in `<cartella di lavoro>/delera-mappa.json`, gli utenti in `agenzia.toml` |
| Oggetto Immobile | campi degli annunci e collegamenti con i contatti | chiede se crearli (solo struttura, nessun dato) |
| Ponte con Chrome | installa il ponte e lo interroga | dice cosa fare in `chrome://extensions` |
| Tavolare | token salvato e valido | dice chi deve fare il login SPID |
| Bot Telegram | Telegram riconosce il token (getMe, nessun polling) | richiede il token (3 tentativi), poi si ferma |
| Bot: regole e guardia | scrive la cartella del bot e l'elenco degli ammessi | dice cosa è da aggiornare |
| Bot: programmi | Claude Code, Bun, plugin Telegram nella cartella del bot | installa il plugin, dice come installare il resto |
| Bot: avvio automatico | LaunchAgent (macOS) o attività pianificata (Windows) | lo installa se rispondi sì |
| Bot: login di Claude | login normale di claude.ai | dice di rifare `claude auth login` |

Alla fine stampa una tabella: voce, esito, cosa fare.

## Il passo Telegram

Dopo il Tavolare la configurazione chiede se l'agenzia usa il bot. Se sì:

1. **Token**: si scrive senza che compaia, si prova con Telegram e va cifrato come il PIT (Portachiavi o DPAPI). Mai
   in `agenzia.toml`, mai in un file `.env`: all'accensione passa solo nell'ambiente della sessione del bot.
2. **Chi può scrivere**: `nome=numero` separati da virgola, per esempio `Anna Rossi=123456789, Luca Bianchi=987654321`.
   Va in `agenzia.toml` (`[[ammessi]]`) e nell'elenco del plugin Telegram (solo messaggi privati, niente gruppi, niente
   abbinamento con codice). Rilanciare la configurazione con un elenco nuovo vale subito, senza riavviare il bot.
3. **Chi fa dal computer quello che il bot non fa** (cancellare file, impostazioni): il bot lo nomina in chat.
4. **Cartella del bot** (`<cartella di lavoro>/bot`): regole (`CLAUDE.md`, scritto dai dati dell'agenzia), guardia,
   impostazioni, lanciatore e la cartella `consegne`, l'unica in cui il bot scrive e da cui carica su Drive.
5. **Plugin Telegram** installato solo per la cartella del bot (se fosse acceso per tutte le sessioni, ogni sessione di
   Claude del computer accenderebbe un secondo bot).
6. **Prima accensione** nel terminale, una volta sola: Claude Code chiede «Ti fidi di questa cartella?»; rispondi sì,
   scrivi al bot da Telegram, e quando risponde chiudi con `/exit`.
7. **Avvio automatico**: su macOS un LaunchAgent (`it.uppify.agente-immobiliare.bot`) che parte all'accesso e riparte
   quando la sessione si chiude; su Windows l'attività `AgenteImmobiliare-BotTelegram`, al boot senza desktop e ogni
   5 minuti, con una sola istanza. Richiede pywinpty e psutil. Spiega prima che la copia di servizio del token
   Telegram usa DPAPI macchina con accesso al file riservato all'utente. Non installare due attività per lo stesso bot.

Cosa fa il bot da solo e cosa chiede: tutto parte subito tranne eliminare (contatti, opportunità, file su Drive, mail,
eventi, chiamate DELETE), che chiede ✅ ai telefoni delle persone ammesse. Cancellare file, spegnere, chiudere
programmi, pubblicare con git, leggere il token e cambiare impostazioni o regole sono negati dalla guardia.

Per riavviarlo: su macOS `launchctl kickstart -k gui/$(id -u)/it.uppify.agente-immobiliare.bot`; su Windows
`Start-ScheduledTask AgenteImmobiliare-BotTelegram` (il lanciatore chiude prima il bot vecchio). **Mai lanciare
`claude` dalla cartella del bot**, nemmeno `claude mcp list`: accende un secondo bot sullo stesso token. Il login
normale di Claude scade: quando la voce «Bot: login di Claude» lo dice, `claude auth login` sul computer del bot.

## 3. Rilanciarla

È fatta per essere rilanciata: tiene il PIT e il token del bot che funzionano, non ricrea l'oggetto Immobile, non
riscrive il ponte, non riscrive i file del bot uguali e non reinstalla plugin e avvio automatico già a posto.
Per cambiare una voce sola, rilanciala e premi Invio su tutte le altre. Per controllare senza cambiare nulla:
`python -m motore.configura --controlla` (lo usa la skill `benvenuto`).

## Il file

`~/agente-immobiliare/agenzia.toml` (un altro percorso con la variabile `AGENTE_IMMOBILIARE_AGENZIA`). Lo schema
commentato è `agenzia.esempio.toml` nella radice del repo. Se l'agente si ferma con «agenzia.toml: …», il messaggio
dice quale voce correggere: correggila rilanciando la configurazione, non a mano.
