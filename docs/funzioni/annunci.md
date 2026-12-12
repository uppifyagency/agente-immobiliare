# Annunci con revisore

<img src="../img/annunci.svg" alt="La scheda Immobile riempie i moduli di Getrix e idealista; un revisore separato controlla; il clic su Salva resta a una persona" width="720">

L'agente prende i dati dalla scheda Immobile di Delera e compila il modulo «nuovo annuncio» del portale nel Chrome
dell'agenzia. Poi lascia la tab aperta. Una persona controlla, aggiunge prezzo e foto e decide se salvare. Le
istruzioni sono nella skill `annunci`.

## Cosa chiedere

- «Prepara l'annuncio di via Roma 12 su Getrix.»
- «Metti il trilocale di via Roma 12 su idealista.»
- «Apri l'inserimento di un annuncio nuovo su subito.»
- «Aggiorna l'annuncio vecchio di via Verdi su subito.»

L'agente lavora solo sui portali di `[annunci] portali` in `agenzia.toml`.

## Come lavora

1. Trova la scheda Immobile in Delera. Servono almeno tipologia, m², locali, bagni, piano, stato, classe energetica
   e descrizione. Se uno manca, lo dice e chiede se compilare lo stesso.
2. Compila il modulo con `plugin/strumenti/annunci/annuncio.py getrix <id scheda>` o `idealista <id scheda>`. I
   campi ricevono gli eventi che la pagina ascolta. Vedi [Chrome guidato dall'agente](chrome.md).
3. Lancia la revisione. Una sessione separata di Claude guarda la pagina compilata, non lo script, e cerca gli
   errori campo per campo.
4. Riferisce: campi confermati dal revisore, campi sbagliati, obbligatori rimasti vuoti, tab aperta.

Ogni compilazione impiega circa 3 minuti: 1 per compilare, 2 per la revisione.

Su subito non c'è un modulo da compilare dalla scheda. L'agente lavora nelle aree riservate: area personale,
inserimento, Impresa+, aziende e modifica degli annunci vecchi. Prima di scrivere in un campo dice in chat cosa
metterà.

## Perché c'è un revisore

Lo script che compila può sbagliare senza accorgersene. Su Getrix lo script ha detto «tutto giusto» dopo aver
scritto la superficie in una riga nascosta del modulo. Il revisore guarda la pagina come la vede una persona, quindi vede anche
un valore finito nel campo sbagliato.

## Cosa non fa

- Non salva e non pubblica. Una guardia nella pagina blocca i clic di script su Salva e gli invii del modulo.
- Non mette prezzo e agente: stanno sull'opportunità in Delera, non sulla scheda Immobile.
- Non carica foto e planimetrie.
- Su Getrix non sceglie comune e indirizzo del passo 1. Su idealista non preme «Convalida la posizione».
- Al primo CAPTCHA si ferma e chiama una persona.

## Stato

Riga 7 di [FUNZIONI.md](../../FUNZIONI.md), parziale. Provati: la compilazione su due moduli finti in Chrome headless,
la guardia, le aree di subito nell'estensione. Non provati: la compilazione su Getrix e idealista veri, il ponte su
subito dal vivo e la revisione con `claude -p`. Nessun annuncio è stato salvato o pubblicato.
