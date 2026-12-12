---
name: configura
description: Configura l'agente per l'agenzia la prima volta, o corregge una voce: nome e zone, cartelle, accesso a Delera (PIT e location), oggetto Immobile, portali degli annunci, Tavolare, ponte con Chrome. Usala quando qualcuno chiede "configura l'agente", "installa", "prima configurazione", "cambia la location di Delera", "ho un PIT nuovo", "aggiungi idealista ai portali", "cambia l'ufficio tavolare", o quando la skill benvenuto dice di rilanciarla.
---

# Configurazione guidata

La configurazione la fa una persona dell'agenzia nel terminale: le domande sono sue, le risposte anche. Tu la
accompagni e spieghi cosa preparare. **Il PIT di Delera non passa mai dalla chat**: se qualcuno lo incolla in chat,
digli di non farlo, di revocarlo in Delera e di crearne uno nuovo.

## 1. Cosa preparare prima

- **Id della location Delera**: in Delera, Impostazioni > Profilo dell'attività > Location ID.
- **PIT (Private Integration Token)**: in Delera, Impostazioni > Integrazioni private > Crea. Accessi da dare:
  contatti, conversazioni e messaggi, opportunità, calendari ed eventi, utenti, location e campi personalizzati,
  oggetti personalizzati (schema e record), collegamenti, workflow (lettura). Il PIT si vede una volta sola.
- **Ufficio tavolare** e nome di chi fa il login SPID, se l'agenzia usa il Tavolare (Friuli Venezia Giulia).
- **Portali degli annunci** usati: getrix, idealista, subito.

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

Alla fine stampa una tabella: voce, esito, cosa fare.

## 3. Rilanciarla

È fatta per essere rilanciata: tiene il PIT che funziona, non ricrea l'oggetto Immobile, non riscrive il ponte.
Per cambiare una voce sola, rilanciala e premi Invio su tutte le altre. Per controllare senza cambiare nulla:
`python -m motore.configura --controlla` (lo usa la skill `benvenuto`).

## Il file

`~/agente-immobiliare/agenzia.toml` (un altro percorso con la variabile `AGENTE_IMMOBILIARE_AGENZIA`). Lo schema
commentato è `agenzia.esempio.toml` nella radice del repo. Se l'agente si ferma con «agenzia.toml: …», il messaggio
dice quale voce correggere: correggila rilanciando la configurazione, non a mano.
