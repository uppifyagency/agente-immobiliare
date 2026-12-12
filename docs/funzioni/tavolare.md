# Tavolare e foglio dei pignoramenti

<img src="../img/tavolare.svg" alt="Login SPID di una persona, token cifrato sul computer, pratiche dal Giornale tavolare, foglio Excel con priorità" width="720">

Per le agenzie del Friuli Venezia Giulia, dove i registri immobiliari sono il Tavolare. L'agente legge il Giornale
per atti tavolari e riscrive il foglio Excel dei pignoramenti dell'ufficio dell'agenzia. Le istruzioni sono nella
skill `tavolare`.

## Cosa chiedere

- «Aggiorna i pignoramenti.»
- «Cosa c'è di nuovo al Tavolare questa settimana?»
- «Quando scade l'accesso al Tavolare?»
- «Quante pratiche di pignoramento ci sono a Gorizia dal 1° gennaio?»

## L'accesso

Il login SPID lo fa una persona, mai l'agente.

1. La persona di `[tavolare] persona_spid` fa il login sul sito del Tavolare, nel Chrome del computer dell'agenzia.
2. L'agente legge il token di sessione dal Chrome e lo salva cifrato: Portachiavi su macOS, DPAPI su Windows.
3. Il token vale 7 giorni dal login. Quando sta per scadere, l'agente lo ricorda alla persona.

```sh
python3 -m motore.portali.tavolare stato
```

Il comando dice fino a quando vale il token. `dimentica` lo cancella.

## Il foglio

1. `python3 -m motore.portali.giornale raccogli` legge le pratiche dell'ufficio dal 1° gennaio: dettaglio e PDF del
   Titolo, cioè l'atto di pignoramento. Aspetta 3 secondi tra una pratica e l'altra.
2. L'agente legge gli importi dalle pagine del Titolo. Una seconda sessione di Claude ricontrolla le letture sulle
   immagini.
3. `python3 -m motore.portali.giornale foglio` scrive il foglio, una riga per pratica, con priorità ALTA, MEDIA o
   BASSA secondo lo stato.

Il foglio nuovo riprende dal foglio precedente quello che scrivono le persone: telefoni, esiti, strategie di
contatto. Dove lo stato di una pratica è cambiato, la strategia si apre con «⚠ stato cambiato da …: rivedere».

## Regole

- Solo lettura: sul Tavolare non si compila e non si invia niente.
- I dati restano sul computer e, a fine giro, nella cartella Google Drive dell'agenzia. Non vanno in Delera.
- Un errore ferma il giro. L'agente dice cosa è successo e cosa deve fare una persona.

## Limiti

- Mq e rendita vengono dal catasto, non dal Tavolare.
- Uffici: Trieste, Gorizia, Monfalcone, Gradisca d'Isonzo, Cervignano del Friuli, Pontebba.

## Stato

Righe 3 e 4 di [FUNZIONI.md](../../FUNZIONI.md). In produzione presso l'agenzia pilota, il 10/12/2026 sul PC Windows:
login SPID di una persona dell'agenzia, token cifrato con DPAPI e riletto dal disco, raccolta vera dal Giornale
tavolare, foglio consegnato nel Drive dell'agenzia. Nel core: il token nel Portachiavi del Mac e il foglio da una
pratica inventata. Non provati: un riavvio vero di Chrome e il rinnovo dopo la scadenza del token.
