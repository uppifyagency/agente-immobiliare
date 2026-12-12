---
name: benvenuto
description: Controlla che questo computer sia pronto per l'agente immobiliare dell'agenzia, dice cosa manca e cosa si può chiedere. Usala alla prima apertura, dopo un aggiornamento, o quando l'utente chiede "è tutto pronto?", "cosa manca?", "controlla l'installazione", "cosa sai fare?".
---

# Benvenuto

Prova davvero ogni voce: non fidarti di quello che ricordi. Due prove, entrambe in sola lettura:

1. Dalla cartella del plugin (due livelli sopra questa skill): `python -m motore.configura --controlla --json`.
   Restituisce le voci Configurazione, Cartella di lavoro, Cartella consegne, Delera, Oggetto Immobile, Portali degli
   annunci, Ponte con Chrome, Tavolare e le voci del bot Telegram (Bot Telegram; se l'agenzia lo usa anche Bot: regole
   e guardia, Bot: programmi, Bot: avvio automatico, Bot: login di Claude), ognuna con `pronta`, `dettaglio` e
   `cosa_fare`. Non chiede nulla e non scrive.
2. Lo strumento `elenco_portali` del server MCP `agente-immobiliare`: risponde, e nessun portale ha un errore.
   Questa è la voce "Ricerca sui portali".

Queste prove non aprono nessun portale. Non lanciare una ricerca per provare.

Se per una voce non hai lo strumento, la voce è "manca". Non installare nulla da solo e non chiedere password, PIT o
token nella chat: si scrivono solo nella configurazione guidata, nel terminale.

Rispondi con una tabella di tre colonne: voce, esito (pronta o manca), cosa fare. Per ogni voce che manca scrivi una
sola azione, in parole semplici, che una persona non tecnica può eseguire. Per Configurazione, Cartelle, Delera,
Oggetto Immobile, Portali degli annunci e le voci del bot l'azione è sempre: «lancia la configurazione guidata (skill `configura`)»,
più il `cosa_fare` della voce. Per il Ponte con Chrome è il `cosa_fare` della voce, che dice già cosa aprire o
accendere. Chiudi con una riga: "Tutto pronto" oppure "Mancano N voci".

## Cosa si può chiedere

Dopo la tabella, una riga per voce, con il nome dell'agenzia e le sue zone da `dettaglio` della voce Configurazione,
il numero di portali che `elenco_portali` ha restituito e i portali degli annunci dell'agenzia. Proponi solo le
funzioni le cui voci sono pronte; per le altre di' cosa manca.

- **Trovare case per un cliente** (Ricerca sui portali, Ponte con Chrome). L'agente descrive cosa cerca il cliente
  (comune, budget, locali, desideri) e riceve una selezione con i link, dai portali di annunci e, se serve, dalle aste
  giudiziarie. Skill `cerca-casa`. Esempio da proporre, con una zona dell'agenzia: "Il cliente cerca un trilocale a
  <zona> fino a 250.000 euro, con ascensore".
- **Lavorare sul CRM Delera** (Delera). Contatti, note, attività, opportunità e fasi, Immobili, appuntamenti,
  conversazioni. Skill `delera`. Esempio: "Aggiungi una nota al cliente Rossi: richiamare lunedì".
- **Preparare un annuncio** (Oggetto Immobile, Ponte con Chrome, Portali degli annunci). Dalla scheda Immobile di
  Delera compila il modulo di Getrix o idealista senza salvare, lo fa controllare da un revisore separato e lascia la
  tab aperta per prezzo, foto e clic finale; su subito lavora nelle aree riservate senza pubblicare. Skill `annunci`.
  Esempio: "Prepara l'annuncio di Via Roma 5 su idealista".
- **Aggiornare il foglio dei pignoramenti dal Tavolare** (Tavolare, solo se l'agenzia ha un ufficio tavolare). Nuove
  pratiche, stati cambiati, importi e indirizzi. Skill `tavolare`; serve un login SPID a settimana della persona
  indicata nella configurazione. Esempio: "Aggiorna i pignoramenti".

- **Scrivere all'agente da Telegram** (le voci del bot; solo se l'agenzia ha il bot). Le persone in elenco (i nomi
  sono nel `dettaglio` della voce Bot Telegram, con lo username del bot) scrivono al bot dal telefono e fanno tutto
  quello che sopra si fa al computer: cercare case, lavorare su Delera, preparare annunci, ricevere file (allegati,
  link di Drive). Eliminare chiede ✅ sul telefono. Esempio: "Cerca un bilocale a <zona> fino a 180.000 euro e mandami i link".

Se la voce "Ricerca sui portali" manca, di' che la ricerca non è disponibile finché non è sistemata.
