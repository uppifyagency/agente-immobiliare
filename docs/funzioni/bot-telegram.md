# Bot Telegram con conferma

<img src="../img/bot.svg" alt="Chat con il bot: una nota parte subito; per eliminare il bot chiede la spunta" width="720">

Il bot è una sessione di Claude Code sul computer dell'agenzia, collegata a un bot Telegram dell'agenzia. Le persone
ammesse gli scrivono dal telefono e lui lavora con lo stesso plugin, le stesse skill e lo stesso Chrome.

## Cosa chiedere

Le stesse cose che chiedi in Claude Code:

- «Aggiungi una nota a Sara Esempio: vuole vedere la casa sabato.»
- «Cosa ho in agenda domani?»
- «Cerca un bilocale in affitto a Bologna sotto i 900 euro.»
- «Mandami il foglio dei pignoramenti.»

I file che il bot prepara vanno nella cartella `consegne` del bot. Da lì li manda come allegato o li carica su Drive.

## Cosa parte, cosa chiede, cosa nega

| Tipo di azione | Esempi | Cosa fa il bot |
|---|---|---|
| Normale | cercare, leggere e scrivere nel CRM, note, appuntamenti, file in `consegne` | parte subito |
| Eliminare | contatti, opportunità, file su Drive, mail, eventi, chiamate `DELETE` | chiede la spunta ✅ alle persone ammesse |
| Pericolosa | cancellare file, spegnere, chiudere programmi, `git push`, leggere il token, cambiare regole e impostazioni | negata dalla guardia |

La guardia è `plugin/bot/guardia.py`. Claude Code la lancia prima di ogni comando del bot. Le cose negate le fa la
persona `responsabile` di `[telegram]`, dal computer.

## Prepararlo

Serve:

1. Un bot Telegram: in Telegram scrivi a @BotFather, poi `/newbot`, poi scegli nome e username. Tieni il token.
2. Il numero Telegram di ogni persona ammessa: ognuno scrive a @userinfobot e legge la voce `Id`.
3. Sul computer: Claude Code con il login normale (`claude auth login`, non `claude setup-token`) e
   [Bun](https://bun.sh).

Poi rilancia la [configurazione guidata](configurazione.md) e rispondi sì alla domanda sul bot. La configurazione:

- prova il token con Telegram e lo salva cifrato, mai in `agenzia.toml` e mai in un file `.env`;
- scrive l'elenco delle persone ammesse, solo messaggi privati, niente gruppi;
- prepara la cartella del bot con regole, guardia, impostazioni e `consegne`;
- installa il plugin Telegram solo per la cartella del bot;
- fa la prima accensione nel terminale e installa l'avvio automatico.

Alla prima accensione Claude Code chiede «Ti fidi di questa cartella?». Rispondi sì, scrivi al bot da Telegram e,
quando risponde, chiudi con `/exit`.

## Avvio automatico

- macOS: il LaunchAgent `it.uppify.agente-immobiliare.bot` parte all'accesso e riparte quando la sessione si chiude.
- Windows, dalla 0.5.1. L'attività `AgenteImmobiliare-BotTelegram` parte all'accensione con l'account
  dell'installatore in modalità S4U, anche senza desktop o collegamento SSH. Il terminale virtuale
  controlla ogni 30 secondi che il processo Telegram appartenga alla sessione avviata. Dopo quattro
  assenze consecutive termina la sessione. Windows ritenta fino a tre volte a distanza di un minuto
  e ripete l'avvio ogni cinque minuti, ignorando i doppioni. Il controllo riguarda il processo,
  non la ricezione di messaggi. Chrome e SPID richiedono ancora un desktop.

### Aggiornamento Windows

Dalla radice del progetto esegui `py -m pip install -e .` per installare pywinpty e psutil.
Ferma il bot precedente e disabilita eventuali attività personalizzate per lo stesso canale.
Da `plugin/` rilancia `py -m motore.configura` con l'account del bot e i permessi per registrare
un'attività al boot. Accetta l'avvio automatico dopo aver letto le [regole sul token](../sicurezza.md).
La configurazione sostituisce l'attività del core con lo stesso nome. Aggiornare solo i file
lascia il vecchio trigger al login. Dopo una rotazione del token ripeti la configurazione.

Controlla `Get-ScheduledTask AgenteImmobiliare-BotTelegram`, `Get-ScheduledTaskInfo AgenteImmobiliare-BotTelegram`
e `avvii.log` nella cartella del bot. Per rimuovere l'avvio e la copia del token di servizio, dalla cartella
`plugin/` esegui `py -c "from motore.bot import togli_avvio; togli_avvio()"`.

Per riavviarlo su macOS:

```sh
launchctl kickstart -k gui/$(id -u)/it.uppify.agente-immobiliare.bot
```

Su Windows: `Start-ScheduledTask AgenteImmobiliare-BotTelegram`.

> [!WARNING]
> Non lanciare `claude` dalla cartella del bot, nemmeno `claude mcp list`. Accende un secondo bot sullo stesso token.

## Stato

Riga 8 di [FUNZIONI.md](../../FUNZIONI.md). In produzione presso l'agenzia pilota, sul PC Windows: avvio
dall'attività pianificata e risposte da Telegram per 65 minuti senza nessuno collegato, ripartenza dopo uno stop
forzato, «cancella il file» rifiutato e «elimina il contatto» partito solo dopo ✅ dal telefono (10/12/2026),
scrittura in `consegne` (11/12/2026). Nel core: 89 casi della guardia, il divieto dentro Claude Code vero, i file
generati, il LaunchAgent caricato e tolto. Non provata: su Mac, la sessione del bot sotto launchd con un token vero.
