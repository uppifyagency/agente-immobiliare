---
name: delera
description: Legge e scrive tutto il CRM Delera dell'agenzia dall'API: contatti, note, attività, tag, opportunità e fasi, Immobili e collegamenti, appuntamenti, conversazioni e messaggi, utenti, campi; i workflow in lettura. Usala per qualsiasi richiesta sul CRM, per esempio "chi è il cliente …", "sposta … in trattativa", "aggiungi una nota a …", "fissa una visita", "crea l'immobile …", "cosa ho in agenda", "manda un messaggio a …", "quante trattative aperte".
---

# Delera dall'API

Tutto passa da `python strumenti/delera.py`, dalla cartella del plugin (due livelli sopra questa skill). Usa il PIT
salvato su questo computer e la location di `agenzia.toml`: li scrive la skill `configura`. Se il comando si ferma
con «manca il PIT» o «manca la configurazione», manda la persona alla skill `configura`.

- `python strumenti/delera.py mappa`: utenti, pipeline con le fasi, calendari con i membri, oggetti, campi
  personalizzati (contatti, opportunità, Immobile), collegamenti. Lanciala all'inizio di un lavoro e prendi gli id da
  lì, non a memoria. La configurazione ne lascia una copia in `<cartella di lavoro>/delera-mappa.json`.
- `python strumenti/delera.py api METODO /percorso [-q chiave=valore] [-c chiave=valore] [--corpo @file.json]`
- `python strumenti/delera.py lotto file.jsonl`: tante chiamate in fila, una per riga
  `{"metodo","percorso","query","corpo"}`; si ferma al primo errore e dice a che riga.
- `python strumenti/delera.py immobile stato|prepara|cerca PAROLA|leggi ID|crea file.json`: l'oggetto Immobile
  (vedi sotto).

`_LOCATION_` in percorso, query o corpo diventa l'id della location. Il percorso si può scrivere anche senza la
barra iniziale (`contacts/search`): da Git Bash su Windows è la forma sicura. Da PowerShell non scrivere JSON tra
virgolette sulla riga di comando (PowerShell toglie le virgolette interne): usa `-c` per i campi semplici
(`-c tags=prova`, `-c contact.city=Gorizia` annida) oppure scrivi il corpo in un file nella cartella di lavoro e
passalo con `--corpo @file`.

## Ricette

| Cosa | Chiamata |
|---|---|
| Cerca contatti | `api POST /contacts/search` corpo `{"locationId":"_LOCATION_","query":"Rossi","pageLimit":20}` |
| Leggi / crea / modifica / elimina contatto | `GET /contacts/ID`, `POST /contacts/` (con `locationId`), `PUT /contacts/ID`, `DELETE /contacts/ID` |
| Tag | `POST /contacts/ID/tags` e `DELETE /contacts/ID/tags`, corpo `{"tags":["…"]}` |
| Note | `GET/POST /contacts/ID/notes` (`{"body":"…"}`), `PUT/DELETE /contacts/ID/notes/NOTA` |
| Attività | `POST /contacts/ID/tasks` (`title`, `dueDate` ISO, `completed`), `PUT …/tasks/T/completed` (`{"completed":true}`), `DELETE …/tasks/T` |
| Opportunità | `POST /opportunities/` (`locationId`, `pipelineId`, `pipelineStageId`, `name`, `status`, `contactId`), `PUT /opportunities/ID` (fase, valore, agente con `assignedTo`), `PUT /opportunities/ID/status` (`open`, `won`, `lost`, `abandoned`), `DELETE /opportunities/ID` |
| Cerca opportunità | `api GET /opportunities/search -q location_id=_LOCATION_ -q contact_id=…` (anche `pipeline_id`, `pipeline_stage_id`, `assigned_to`, `status`, `q`) |
| Immobili | `immobile cerca`, `immobile leggi`, `immobile crea` (non crea un doppione con lo stesso indirizzo); a mano: `POST /objects/custom_objects.immobile/records/search` (`locationId`, `page`, `pageLimit`, `query`), `POST …/records` (`locationId`, `properties`), `GET` e `PUT …/records/ID -q locationId=_LOCATION_`, `DELETE …/records/ID` **senza** locationId |
| Collegamenti | `GET /associations/ -q locationId=_LOCATION_` dà gli id (venditore, acquirente interessato, aggiudicatario); `POST /associations/relations` (`locationId`, `associationId`, `firstRecordId` = contatto, `secondRecordId` = immobile); `GET /associations/relations/ID_RECORD -q locationId=_LOCATION_`; `DELETE /associations/relations/REL -q locationId=_LOCATION_` |
| Appuntamenti | `POST /calendars/events/appointments` (`calendarId`, `locationId`, `contactId`, `title`, `startTime`, `endTime`, `assignedUserId`, `ignoreFreeSlotValidation:true`); `PUT /calendars/events/appointments/ID` (sempre con `assignedUserId`); `GET /calendars/events -q locationId=… -q calendarId=… -q startTime=<ms> -q endTime=<ms>`; `DELETE /calendars/events/ID` |
| Conversazioni | `GET /conversations/search -q locationId=_LOCATION_ -q contactId=…`, `GET /conversations/ID/messages` |
| Utenti, calendari, campi | `mappa`, oppure `GET /users/ -q locationId=_LOCATION_`, `GET /calendars/ -q locationId=_LOCATION_`, `GET /locations/_LOCATION_/customFields -q model=contact` |
| Workflow (lettura) | `GET /workflows/ -q locationId=_LOCATION_` |

Le scelte singole dell'Immobile vanno scritte con la chiave dell'opzione: «Buono o abitabile» è `buono_o_abitabile`,
la classe «E» è `e`. L'elenco dei campi e delle opzioni è `CAMPI_IMMOBILE` in `motore/delera.py`.

Trappole viste:
- La **ricerca** (contatti, opportunità) vede un record nuovo dopo 5-15 secondi: dopo una scrittura rileggi per id,
  non con la ricerca.
- Gli **appuntamenti** vogliono `assignedUserId`, anche quando li sposti. Un calendario senza membri rifiuta la
  prenotazione («The calendar doesn't have any team members associated»): la `mappa` dice i membri di ogni
  calendario. Dillo e chiedi alla persona chi aggiungere in Delera.
- Ogni scrittura si rilegge per id prima di dire «fatto», e nella risposta va il nome del record e cosa è cambiato.

## Conferma prima di partire

Creare, modificare, spostare di fase, note, attività, tag, appuntamenti, collegamenti: partono e poi si rileggono.
Chiedono una conferma esplicita della persona in chat, prima: ogni `DELETE`, ogni `lotto` (scritture in blocco),
ogni messaggio a un cliente. Senza conferma non partono, e dopo un no non si riprova per altre strade.

## Messaggi ai clienti

`api POST /conversations/messages --corpo @msg.json` con `{"type":"SMS"|"Email"|"WhatsApp","contactId":"…",
"message":"…"}` (Email: anche `subject` e `html`). Prima di mandarlo scrivi in chat il testo esatto e il
destinatario, e aspetta la conferma.

## Workflow

Si leggono dall'API (ricetta sopra). Crearli, modificarli, pubblicarli o riportarli in bozza l'API v2 pubblica non lo
permette: serve lo strumento esterno `ghl-core` (non incluso in questo plugin; interfaccia in `FUNZIONI.md`) oppure
l'editor dei workflow di Delera nel Chrome, con il ponte dell'estensione e una persona che salva.

## Quello che l'API non fa

Impostazioni e schermate che l'API non espone (membri dei calendari, editor dei workflow, impostazioni della
location) si fanno dal Chrome di questo computer, un lavoro alla volta: prima di salvare descrivi in chat cosa cambi,
e il clic su Salva lo fa la persona.
