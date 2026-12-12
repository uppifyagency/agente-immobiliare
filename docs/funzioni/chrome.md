# Chrome guidato dall'agente

<img src="../img/chrome.svg" alt="Claude Code, ponte e estensione; i campi del modulo ricevono gli eventi input, change, blur e keyup; la guardia blocca il clic su Salva" width="720">

Molti portali mostrano gli annunci solo a un browser vero. Per questo l'agente usa il Chrome dell'agenzia, con le
sue finestre e i suoi login. Lo fa attraverso due pezzi:

- **Il ponte** (`plugin/motore/portali/host.py`). È un host di native messaging: un programma che Chrome avvia e con
  cui l'estensione parla. Il nome dell'host è `it.uppify.agente_immobiliare`.
- **L'estensione** `agente-immobiliare` (`plugin/estensione/`). Apre le tab ed esegue gli script nella pagina con
  l'API userScripts di Chrome.

`python3 plugin/installa_ponte.py` installa il ponte. L'estensione si carica a mano una volta: vedi il passo 4 di
[Installazione](../installazione.md).

## Cosa chiedere

Non serve chiedere niente di specifico. Ricerca, annunci e Tavolare usano il ponte da soli. Per controllarlo:

- «Il ponte con Chrome funziona?»
- «È tutto pronto?» (la skill `benvenuto`)

## Come scrive nei moduli

Una pagina moderna non si accorge di un valore scritto da uno script se non riceve gli eventi giusti. L'agente
scrive come la tastiera:

1. Usa il setter nativo del valore, così anche le pagine fatte con React vedono il cambio.
2. Manda `input` e `change`.
3. Manda `blur` (idealista) o `keyup` (Getrix, dove il contatore della descrizione ascolta `keyup`).

## La guardia sugli invii

Quando l'agente apre un modulo di un portale degli annunci, mette nella pagina una guardia. La guardia blocca:

- un clic di script su Salva, Procedi o Pubblica;
- `requestSubmit()` e `submit()` del modulo.

Un clic vero di una persona passa. Il riepilogo dell'agente dice cosa ha bloccato la guardia, se ha bloccato
qualcosa.

## Limiti

- Chrome è uno solo: un lavoro alla volta.
- L'estensione si carica in Modalità sviluppatore, con **Consenti script utente** acceso.
- Il ponte non aggira CAPTCHA o blocchi: si ferma e chiama una persona.

## Stato

Riga 2 di [FUNZIONI.md](../../FUNZIONI.md). In produzione presso l'agenzia pilota, sul PC Windows: il ponte risponde,
le ricerche Chrome passano dal ponte (20/11/2026) e i moduli veri di Getrix e idealista ricevono gli eventi, con il
contatore della descrizione di Getrix che si aggiorna (10/12/2026). Nel core: ponte, estensione, eventi e guardia
provati su due moduli finti in Chrome 158 headless, 3 invii bloccati su 3.
