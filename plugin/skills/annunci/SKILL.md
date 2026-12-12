---
name: annunci
description: Prepara l'annuncio di un immobile su Getrix (immobiliare.it) e idealista partendo dalla scheda Immobile di Delera, compila i moduli senza salvare e li fa controllare da un revisore separato; lavora nelle aree riservate di subito (inserimento, Impresa+, aziende, modifica degli annunci vecchi) senza pubblicare. Usala quando qualcuno chiede "prepara l'annuncio di …", "metti … su immobiliare / idealista / subito", "compila Getrix per …", "carica l'immobile sui portali", "aggiorna l'annuncio vecchio su subito".
---

# Annunci: dalla scheda Delera ai moduli dei portali

Prendi i dati dalla scheda Immobile di Delera, compila il modulo «nuovo annuncio» del portale nel Chrome di questo
computer e lascia la tab aperta. Una persona controlla, aggiunge prezzo e foto e decide se salvare.

## Regole

- **Si compila, non si salva e non si pubblica.** Nessun clic su Procedi, Salva, «Salva e pubblica annuncio». Il clic
  finale resta a una persona. La guardia nella pagina blocca comunque i clic di uno script su quei pulsanti e ogni
  invio del modulo senza un gesto vero della persona: se il riepilogo mostra `bloccati_dalla_guardia` non vuoto,
  qualcosa ha provato a salvare. Dillo.
- **Al primo CAPTCHA ti fermi.** Lo risolve una persona nella tab; niente nuovi tentativi da solo.
- **Ogni compilazione ha una revisione avversaria**: una sessione separata di Claude guarda la pagina compilata e
  cerca gli errori. `annuncio.py` la fa sempre: non dichiarare un modulo pronto senza il suo verdetto. La rilettura
  dello script non basta: su Getrix ha dato «tutto giusto» scrivendo la superficie in una riga nascosta.
- **Il Chrome di questo computer lo usa un lavoro alla volta.** Non lanciare due compilazioni insieme.
- **Solo i portali dell'agenzia**: quelli di `[annunci] portali` in `agenzia.toml`. Per aggiungerne uno, skill
  `configura`.

Tutti i comandi si lanciano dalla cartella del plugin, due livelli sopra la cartella di questa skill. Il login sul
portale lo fa una persona nel Chrome, una volta.

## 1. Trovare la scheda

`python strumenti/delera.py immobile cerca "<parola dell'indirizzo>"` e annota l'id. Servono almeno tipologia, m²,
locali, bagni, piano, stato, classe energetica e descrizione: se mancano, dillo e chiedi se compilare lo stesso. Se
l'oggetto Immobile manca in Delera, `python strumenti/delera.py immobile prepara` lo crea (solo la struttura).

## 2. Compilare e far rivedere (Getrix, idealista)

Un portale alla volta:

`python strumenti/annunci/annuncio.py getrix <id scheda>`
`python strumenti/annunci/annuncio.py idealista <id scheda>`

I file vanno in `<cartella di lavoro>/annunci/<id scheda>/` (un terzo argomento ne sceglie un'altra). Ogni comando
impiega circa 3 minuti: 1 per compilare, 2 per la revisione. Stampa un riepilogo: numero della tab, campi verificati,
sbagliati, non verificabili, obbligatori rimasti vuoti, se risulta salvato, cosa ha bloccato la guardia. Se c'è
`stop: CAPTCHA`, fermati e chiama una persona.

I campi si scrivono come una persona: valore nel campo, poi gli eventi `input`, `change`, `blur` (idealista) e `keyup`
(Getrix, il contatore della descrizione) che le pagine ascoltano.

## 3. subito

subito non ha un modulo da compilare dalla scheda: si lavora nelle sue aree riservate con il ponte, sempre con la
guardia attiva.

| Area | Cosa c'è |
|---|---|
| `subito` | area riservata: i propri annunci |
| `subito-inserimento` | inserimento di un annuncio nuovo |
| `subito-impresapiu` | Impresa+, il pannello delle agenzie |
| `subito-aziende` | aziende.subito.it |
| `subito-modifica-vecchi` | www2.subito.it, dove si modificano gli annunci vecchi |

```
python -m motore.portali.riservate apri subito-inserimento        # dice il numero della tab e se serve il login
python -m motore.portali.riservate esegui <tab> @lettura.js         # legge o compila; JavaScript nel mondo della pagina
python -m motore.portali.riservate istantanea <tab> <file.html>     # la prova di cosa c'è nella pagina
python -m motore.portali.riservate chiudi <tab>                     # solo quando la persona ha finito
```

Prima di scrivere in un campo leggi la pagina (etichette, `name`, valori) e scrivi in chat cosa metterai. Per
scrivere usa il setter nativo del valore e lancia `input`, `change`, `blur`, come `compila_idealista.py`. La tab
resta aperta per la persona.

## 4. Riferire

Per ogni portale, in poche righe: campi messi e confermati dal revisore, campi sbagliati (con cosa mostra la pagina),
obbligatori vuoti (di solito prezzo e agente, che la scheda Immobile non ha), e che la tab è aperta in attesa di una
persona. Le incoerenze nel testo della descrizione (per esempio un piano diverso da quello della scheda) segnalale.
`<portale>-istantanea.html` si apre in un browser e mostra la pagina come l'ha lasciata lo script.

## Cosa non fa

Prezzo e agente (stanno sull'opportunità in Delera), foto e planimetrie, il passo 1 di Getrix (comune e indirizzo li
sceglie una persona), «Convalida la posizione» su idealista, il clic che salva o pubblica.
