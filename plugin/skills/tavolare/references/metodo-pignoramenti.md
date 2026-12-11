# Metodo del foglio dei pignoramenti

Le regole che `motore/portali/foglio_pignoramenti.py` e `motore/portali/giornale.py` applicano. Se una regola cambia,
cambia prima il codice e il suo test (`tests/test_giornale.py`), poi questa pagina.

## Priorità dallo stato della domanda

| Stato al Tavolare | Priorità |
|---|---|
| decretata, notificata | 🔴 ALTA |
| in istruttoria | 🟡 MEDIA |
| ritirata | ⚫ BASSA |
| eseguita | 🔵 ASTA |

Le pratiche ritirate o eseguite sono chiuse e non si rileggono; le altre si rileggono a ogni giro, perché lo stato
cambia (istruttoria, poi decretata, poi eseguita).

## Importo

- Il foglio usa il **credito per cui si procede**: il totale del precetto (`importo_precetto_totale`).
- Senza precetto, il **capitale del titolo** (`importo_capitale`), e la colonna Note Importo lo dice.
- Senza nessuno dei due: «importo non nelle prime pagine». Titolo assente o riservato: lo dice la nota.
- Se l'importo letto non torna con quello del foglio precedente, la nota aggiunge «nel foglio precedente …».

## Righe

- **Una riga per pratica (GN)**: la proposta di vendita riguarda tutti i comproprietari. «Debitore» è la prima
  persona fisica, gli altri in «Altri debitori» con «N. debitori». Lo stesso per i creditori, con «Tipo creditore»
  (condominio, ente, banca o società, privato).
- Il foglio **«Persone»** ha una riga per debitore e pratica, con età e «Anche nei GN» quando la stessa persona compare
  in altre pratiche.

## Cosa resta delle persone

Telefono e Strategia di Contatto nel foglio principale, Telefono, Fonte telefono, Esito contatto e Note nel foglio
«Persone» li scrivono le persone dell'agenzia: il foglio nuovo li riprende dal modello (il foglio precedente). Dove lo
stato è cambiato, la strategia si apre con «⚠ stato cambiato da …: rivedere».

## Il primo foglio

Un'agenzia senza foglio precedente parte da `modello_vuoto`: titolo, legenda, le 19 colonne e la guida con la colonna
della strategia di contatto vuota, da scrivere dall'agenzia.
