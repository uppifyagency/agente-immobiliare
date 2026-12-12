# Documentazione di agente-immobiliare

## Per iniziare

- [Installazione](installazione.md): da un computer vuoto a un agente pronto, passo per passo.
- [Riferimento di agenzia.toml](agenzia-toml.md): ogni sezione e ogni chiave della configurazione.

## Le funzioni

Ogni pagina dice cosa fa la funzione, cosa chiedere all'agente, i limiti e lo stato delle prove.

| Funzione | Skill |
|---|---|
| [Ricerca su 13 portali](funzioni/ricerca.md) | `cerca-casa` |
| [Chrome guidato dall'agente](funzioni/chrome.md) | usato da ricerca, annunci e Tavolare |
| [CRM Delera](funzioni/delera.md) | `delera` |
| [Annunci con revisore](funzioni/annunci.md) | `annunci` |
| [Tavolare e foglio dei pignoramenti](funzioni/tavolare.md) | `tavolare` |
| [Configurazione guidata](funzioni/configurazione.md) | `configura`, `benvenuto` |
| [Bot Telegram con conferma](funzioni/bot-telegram.md) | la sessione del bot |

## Per chi gestisce l'installazione

- [Sicurezza e dati](sicurezza.md): dove stanno i segreti, dove vanno i dati, cosa resta a una persona.
- [Risoluzione dei problemi](problemi.md): i messaggi d'errore e cosa fare.
- [Contribuire](contribuire.md): ambiente di sviluppo, come aggiungere un portale, come mandare una modifica.

## Cosa è provato

[FUNZIONI.md](../FUNZIONI.md) ha una riga per funzione, con il comando di prova e il risultato. Quello che non è
provato è scritto come non provato.
