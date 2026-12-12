# Contribuire

Ogni modifica arriva con la sua prova. Una funzione si spunta in [FUNZIONI.md](../FUNZIONI.md) solo quando la prova
è stata eseguita e la riga dice il comando e il risultato. Quello che non è provato si scrive come non provato.

## Preparare l'ambiente

```sh
git clone https://github.com/uppifyagency/agente-immobiliare.git
cd agente-immobiliare
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```

I test girano offline. Rileggono risposte dei portali registrate in `tests/fixtures/`, usano un Delera finto in
locale (`tests/delera_finto.py`) e un'estensione finta. I test degli annunci usano Chrome headless e si saltano se
Chrome non c'è.

Le risposte registrate non contengono dati personali. Trieste compare in `tests/fixtures/` e nelle voci `prova` delle
mappe dei filtri: è la città su cui le risposte sono state registrate.

## Regole del codice

- Python 3.10 o più recente. Il plugin gira dalla cartella `plugin/`, non da un pacchetto installato.
- Nomi, messaggi e commenti in italiano. Un messaggio d'errore dice cosa fare.
- Un client di portale non fa HTTP da solo: chiama `trasporto.get(...)`. Così il test lo fa girare su risposte
  registrate.
- Dopo un blocco antibot il client si ferma. Nessun nuovo tentativo, nessun modo per aggirare il blocco.
- Nessun segreto nel codice, nei test o in `agenzia.toml`. I segreti passano da `plugin/motore/portali/segreti.py`.

## Aggiungere o correggere un portale

Un portale ha quattro pezzi:

| Pezzo | Percorso |
|---|---|
| Client di ricerca | `plugin/motore/clienti/<portale>.py`, con la classe `Client` |
| Mappa dei filtri | `plugin/motore/filtri/<portale>.json`, nella forma di `plugin/motore/filtri/SCHEMA.md` |
| Dettaglio dell'annuncio, facoltativo | `plugin/motore/dettaglio/<portale>.py` |
| Test offline | `tests/clienti/test_<portale>.py` e `tests/fixtures/har/<portale>.har` |

Il nome del file è il nome del portale. Il registro `plugin/motore/clienti/__init__.py` trova il client da solo.

1. Registra un HAR in Chrome: apri DevTools, scheda **Network**, fai una ricerca sul portale e applica ogni filtro.
   Salva con **Save all as HAR**.
2. Scrivi il client. Imposta `TRASPORTO = "http"` se il portale risponde senza browser, `TRASPORTO = "chrome"` se
   ha una protezione antibot. Elenca le chiavi accettate in `FILTRI`.
3. Scrivi la mappa dei filtri. Usa le chiavi canoniche di `SCHEMA.md` quando il significato coincide.
4. Controlla la mappa:

   ```sh
   python3 strumenti/valida_filtri.py
   ```

5. Scrivi il test offline sull'HAR. Il trasporto finto del test serve le risposte registrate.
6. Riduci l'HAR alle sole voci che il test usa:

   ```sh
   python3 strumenti/riduci_har.py <portale>
   ```

7. Prova il client dal vivo, sul trasporto vero:

   ```sh
   python3 strumenti/banco_live.py <portale>
   ```

8. Prova ogni filtro dal vivo con `python3 strumenti/prova_mappa.py <portale>`, poi segna le voci provate con
   `python3 strumenti/timbra_live.py <portale>`.
9. Controlla che il portale sia completo:

   ```sh
   python3 strumenti/cancello.py <portale>
   ```

   `cancello.py` esce con 0 solo se la mappa è valida, ogni filtro ha una prova dal vivo riuscita, `FILTRI` coincide
   con la mappa e il test offline passa.

10. Aggiungi il dominio del portale a `host_permissions` di `plugin/estensione/manifest.json` se il trasporto è
    `chrome`.

## Documentazione e vetrina

Il README è la pagina di presentazione del repository. README e `docs/` usano gli SVG di `docs/img/`. Il README li mostra con
`<picture>` in due varianti a tema fisso, in `docs/img/tema/`, così seguono il tema scelto su GitHub. Le varianti
non si scrivono a mano. Dopo una modifica a uno SVG:

```sh
python3 strumenti/varianti_svg.py
python3 strumenti/controlla_vetrina.py
```

Il controllo verifica che le varianti siano aggiornate e che ogni SVG sia XML valido, sotto i 30 KB, senza `<script>` e con la regola
`prefers-reduced-motion`. Verifica anche che ogni link relativo di README e `docs/` porti a un file che
esiste, e che non ci siano nomi di agenzie o persone reali. Gira anche dentro `python3 -m pytest -q`.

Scrivi in italiano semplice, frasi brevi, una istruzione per frase. Esempi solo inventati: «Immobiliare Esempio»,
«Anna Esempio», indirizzi e numeri di fantasia.

## Mandare una modifica

1. Crea un ramo da `main`.
2. Fai girare `python3 -m pytest -q`.
3. Aggiorna la riga di [FUNZIONI.md](../FUNZIONI.md): la prova nel core con comando e risultato, e la prova in produzione con data e fonte, se c'è.
4. Apri una pull request che dice cosa cambia, come l'hai provato e cosa resta da provare.
