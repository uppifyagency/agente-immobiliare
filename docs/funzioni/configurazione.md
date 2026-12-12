# Configurazione guidata

<img src="../img/configura.svg" alt="Il terminale della configurazione guidata: domande, prove voce per voce, tabella finale" width="720">

Un comando nel terminale fa le domande, prova ogni voce e scrive `agenzia.toml`. Le domande le fa a una persona
dell'agenzia. In Claude Code la skill `configura` spiega cosa preparare e accompagna la persona.

```sh
cd plugin
python3 -m motore.configura
```

Su Windows: `py -m motore.configura`.

## Cosa chiedere in Claude Code

- «Configura l'agente.»
- «Ho un PIT nuovo di Delera.»
- «Aggiungi idealista ai portali degli annunci.»
- «Cambia l'ufficio tavolare.»
- «Aggiungi Luca al bot Telegram.»
- «È tutto pronto?» (la skill `benvenuto`)

## Cosa prova

| Voce | Prova | Se non va |
|---|---|---|
| Cartelle di lavoro e consegne | crea e scrive un file di prova | chiede un'altra cartella |
| Delera | legge la location con il PIT | richiede il PIT, 3 tentativi, poi si ferma |
| Mappa del CRM | legge utenti, pipeline, calendari, campi | la scrive in `delera-mappa.json` |
| Oggetto Immobile | campi degli annunci e collegamenti | chiede se crearli, solo la struttura |
| Ponte con Chrome | installa il ponte e lo interroga | dice cosa fare in `chrome://extensions` |
| Tavolare | token salvato e valido | dice chi deve fare il login SPID |
| Bot Telegram | Telegram riconosce il token | richiede il token, 3 tentativi, poi si ferma |
| Bot: regole e guardia | cartella del bot ed elenco degli ammessi | dice cosa aggiornare |
| Bot: programmi | Claude Code, Bun, plugin Telegram | installa il plugin, dice come installare il resto |
| Bot: avvio automatico | LaunchAgent su macOS, attività pianificata su Windows | lo installa se rispondi sì |
| Bot: login di Claude | login normale di claude.ai | dice di rifare `claude auth login` |

Alla fine stampa una tabella: voce, esito, cosa fare.

## I segreti

Il PIT di Delera e il token del bot si scrivono senza che compaiano sullo schermo. La configurazione li salva cifrati
per l'utente del computer: Portachiavi su macOS, DPAPI su Windows. Non li scrive in `agenzia.toml`. Vedi
[Sicurezza e dati](../sicurezza.md).

## Rilanciarla

La configurazione si può rilanciare quante volte serve. Ogni domanda propone il valore di prima: **Invio** lo tiene.

Quando la rilanci:

- tiene il PIT e il token che funzionano;
- non ricrea l'oggetto Immobile;
- non riscrive il ponte e i file del bot uguali;
- non reinstalla plugin e avvio automatico già a posto.

Per cambiare una voce sola, rilanciala e premi Invio su tutte le altre. Per controllare senza cambiare nulla:

```sh
python3 -m motore.configura --controlla
```

## Stato

Riga 5 di [FUNZIONI.md](../../FUNZIONI.md), parziale. In produzione presso l'agenzia pilota c'è solo il controllo
dell'installazione, provato sul PC Windows il 20/11/2026; la configurazione guidata nella pilota non c'era. Nel core,
solo Mac: 32 test su schema, errori, scrittura, rilancio e
valori sbagliati. Dal vivo su Mac: domande, PIT nel Portachiavi, mappa di Delera, oggetto Immobile, `agenzia.toml`
identico byte per byte al rilancio. Non provati: Windows e il passo Telegram dal vivo.
