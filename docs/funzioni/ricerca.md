# Ricerca su 13 portali

<img src="../img/ricerca.svg" alt="Una richiesta diventa filtri per ogni portale; due annunci della stessa casa diventano una scheda con due link" width="720">

L'agente cerca le case adatte a un cliente sui portali immobiliari e propone poche case scelte, ognuna con i suoi
link. Le istruzioni che segue sono nella skill `cerca-casa`.

## Cosa chiedere

Dai almeno il comune, il contratto (vendita o affitto) e il budget. Se uno manca, l'agente lo chiede.

- «Il cliente cerca un trilocale a Bologna, massimo 250.000 euro, con ascensore.»
- «Cosa c'è in affitto a Cervia sotto i 900 euro al mese?»
- «Ci sono aste a Bologna per appartamenti sotto i 120.000 euro?»
- «Cerca un bilocale da privato a Imola, il cliente vuole trattare senza agenzia.»
- «Un cliente tedesco cerca una casa con vista mare a Sanremo, budget 400.000 euro.»

Separa i vincoli dalle preferenze. «Massimo 250.000» è un vincolo e diventa un filtro. «Mi piacerebbe la vista mare»
è una preferenza: l'agente la controlla leggendo gli annunci.

## Cosa ricevi

1. La richiesta come l'agente l'ha capita, in una riga.
2. Da 3 a 5 case in ordine. Per ognuna: tipo, zona, piano, prezzo, m², i link di tutti i portali che la pubblicano,
   perché risponde alla richiesta e cosa resta da verificare.
3. Le aste, in una sezione a parte, con data, prezzo base, offerta minima e tribunale.
4. Le case scartate più vicine, con il motivo.
5. Come ha cercato: annunci per portale, case diverse, portali che si sono fermati.

L'agente non scrive mai un dato che l'annuncio non dà. Un dato assente si dice: «spese condominiali non indicate».

## I portali

| Portale | Come si legge | Dettaglio dell'annuncio |
|---|---|---|
| immobiliare | Chrome | sì |
| idealista | Chrome | sì |
| casa.it | Chrome | sì |
| wikicasa | Chrome | sì |
| subito | Chrome | no |
| bakeca | Chrome | sì |
| properstar | Chrome | no |
| gate-away | Chrome | no |
| astalegale | Chrome | no |
| cercacasa | HTTP | sì |
| casadaprivato | HTTP | sì |
| tuttocasa | HTTP | sì |
| astegiudiziarie | HTTP | sì |

«Chrome» vuol dire che il portale si legge solo da un browser vero: l'agente usa il Chrome dell'agenzia attraverso il
[ponte](chrome.md), una ricerca alla volta. «HTTP» vuol dire che il portale risponde anche senza browser. Ogni
portale ha una mappa dei filtri in `plugin/motore/filtri/<portale>.json`. Lo strumento `elenco_filtri` la mostra.

## Come si uniscono i doppioni

Lo strumento `unisci` riconosce la stessa casa su portali diversi in due modi.

- **Per via**, quando entrambi gli annunci danno la via: stesso tipo e nome di strada, stesso civico o civico
  assente su uno dei due, prezzo entro il 2%, m² entro il 10%.
- **Per descrizione**, quando almeno uno non dà la via: almeno il 70% delle sequenze di tre parole in comune, stesso prezzo, m² entro
  il 10%, stesso piano. Un testo modello, copiato su molti annunci dello stesso portale, non conta.

Due annunci dello stesso portale non si uniscono mai. Le regole complete sono in
`plugin/motore/portali/unione.py`.

## Limiti

- **Blocchi antibot.** Dopo un CAPTCHA o un blocco l'agente si ferma su quel portale e lo dice. Non riprova e non
  aggira il controllo. Una persona risolve il controllo nella tab di Chrome rimasta aperta.
- **Nessun login sui portali.** L'agente cerca senza account. Un account dell'agenzia segnato come automatico
  farebbe perdere il canale con cui l'agenzia pubblica.
- **Una ricerca Chrome alla volta.** I portali HTTP possono andare in parallelo.
- **Due pagine per portale**, salvo richiesta.

## Stato

Riga 1 di [FUNZIONI.md](../../FUNZIONI.md). In produzione, il 20/11/2026 sul PC Windows dell'agenzia pilota, 12
portali su 13 rispondono dal vivo, casa.it compreso. gate-away è provato dal vivo solo dal Mac, il 16/11/2026: la rete
della pilota non lo raggiunge. Nel core, 11 portali su 13 sono provati dal vivo il 12/12/2026 e tutti e 13 offline.
