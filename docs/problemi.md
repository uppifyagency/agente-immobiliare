# Risoluzione dei problemi

Prima di tutto lancia il controllo. Dice cosa manca e cosa fare, voce per voce.

```sh
cd plugin
python3 -m motore.configura --controlla
```

In Claude Code puoi scrivere «è tutto pronto?»: la skill `benvenuto` fa lo stesso controllo.

## Configurazione

### «agenzia.toml: …»

Il messaggio nomina la voce sbagliata. Rilancia la configurazione guidata e correggi quella voce. Le altre si
tengono con **Invio**. Il formato delle voci è nel [riferimento di agenzia.toml](agenzia-toml.md).

### «manca il PIT di Delera su questo computer»

Il PIT non è nella cassaforte di questo utente. Succede la prima volta, con un altro utente del computer o dopo un
cambio di computer. Rilancia `python3 -m motore.configura` e scrivi il PIT quando lo chiede.

### Delera rifiuta il PIT

Il PIT è scaduto, è stato rigenerato o non ha gli accessi giusti. Crea un PIT nuovo in Delera con gli accessi
elencati in [Installazione](installazione.md#prima-di-iniziare) e rilancia la configurazione.

## Chrome e ponte

### «il ponte con Chrome non è installato su questo computer»

Dalla cartella `plugin/` lancia `python3 installa_ponte.py`.

### «Chrome non risponde»

1. Apri Google Chrome.
2. In `chrome://extensions` controlla che l'estensione `agente-immobiliare` sia accesa.
3. In **Dettagli** dell'estensione controlla che **Consenti script utente** sia acceso.
4. Rilancia `python3 installa_ponte.py`. Deve rispondere «Chrome risponde: tutto pronto.».

### «il ponte con Chrome ha un segreto diverso»

Chiudi e riapri Google Chrome.

## Portali

### CAPTCHA o «verifica antibot»

L'agente si ferma su quel portale e lascia la tab aperta. Risolvi il controllo nella tab, poi di' all'agente di
riprovare. L'agente non riprova da solo.

### Un portale risponde 403

Il portale ha cambiato la protezione. Se il portale è HTTP, può servire passarlo a Chrome: vedi
[Contribuire](contribuire.md#aggiungere-o-correggere-un-portale). Intanto l'agente cerca sugli altri portali.

### Zero risultati

Zero risultati è un risultato. L'agente propone quale vincolo allentare. Controlla che il comune abbia anche la
provincia: alcuni portali non trovano un comune che non è capoluogo senza provincia.

## Tavolare

### «nessun token salvato» o token scaduto

La persona di `[tavolare] persona_spid` deve rifare il login SPID sul sito del Tavolare, nel Chrome del computer
dell'agenzia. Il token vale 7 giorni. `python3 -m motore.portali.tavolare stato` dice fino a quando vale.

## Bot Telegram

### Il bot non risponde

1. Controlla la voce «Bot: login di Claude» con `python3 -m motore.configura --controlla`. Se dice di rifare il
   login, lancia `claude auth login` sul computer del bot.
2. Riavvia il bot. Su macOS: `launchctl kickstart -k gui/$(id -u)/it.uppify.agente-immobiliare.bot`. Su Windows:
   `Start-ScheduledTask AgenteImmobiliare-BotTelegram`.
3. Su macOS leggi `avvii.log` nella cartella del bot.

### Il bot risponde due volte

Due sessioni usano lo stesso token. Succede se qualcuno lancia `claude` dalla cartella del bot o se il plugin
Telegram è acceso per tutte le sessioni. Chiudi le sessioni in più e rilancia la configurazione: la voce «Bot:
programmi» controlla il plugin.

### «Vietato dal bot Telegram: …»

È la guardia. L'azione va fatta dal computer, dalla persona `responsabile` di `[telegram]`.

## Test

### I test degli annunci risultano saltati

Rigiocano i moduli finti in Chrome headless e si saltano se Chrome non c'è. Installa Google Chrome.
