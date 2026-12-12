# Test Maya RDNA 4 sui benchmark originali

**Configurazione stabile attuale:** tre draft e soglia cumulativa 0,35,
confermati dal successivo confronto ABBA e accettati dall'utente. Vedi
[configurazione stabile](STABLE-CONFIGURATION.md). Le misure sotto restano
il resoconto della ricerca iniziale.

**Stato successivo:** l'utente ha accettato il guadagno del 4,49% e richiesto
l'applicazione della variante. Vedi la [promozione a tre draft](DRAFT3-PROMOTION.md).
I risultati e la decisione iniziale riportati sotto restano il resoconto della calibrazione.

La variante più veloce nel decode caldo è `MAYA_DS4_DSPARK_CUM=0.35` con
`DS4_DSPARK_MAX=3`: 31,4 token/s contro 30,05 della baseline (+4,49%).
Il prefill resta quasi invariato. Il guadagno non supera la soglia del 5% fissata
prima della ricerca, quindi la configurazione originale viene mantenuta.
Non è stata effettuata la conferma in ordine inverso: nessuna variante ha superato
la selezione iniziale. Il piccolo vantaggio dei tre draft richiederebbe tale conferma
prima di considerarlo stabile; non viene presentato come un guadagno generale.

## Misure separate e confrontabili

Decode: richieste originali da 1024 token, temperatura 0, thinking disabilitato.
È riportata la mediana delle due ripetizioni calde; il primo passaggio è conservato
come diagnostica. Prefill: richiesta originale da 9559 token, zero token di KV riusati.
La prova lunga separata usa 9644 token di registro e coding, con 1024 token di output;
il tempo totale comprende lettura del prompt, eventuale assestamento e generazione.

| Configurazione | Decode token/s | Delta decode | Prefill token/s | Totale prova lunga, s |
| --- | ---: | ---: | ---: | ---: |
| Configurazione attuale | 30.05 | +0.00% | 778.9 | 51.31 |
| Indexer RDNA 4 | 28.80 | -4.16% | 788.2 | 51.46 |
| Prefill INT8 fused | 29.05 | -3.33% | 778.4 | 51.70 |
| Cumulativa DSpark 0,35 | 28.85 | -3.99% | 765.7 | 52.73 |
| Assestamento 100 ms | 28.90 | -3.83% | 760.7 | 57.89 |
| Assestamento 200 ms | 29.35 | -2.33% | 761.6 | 57.75 |
| Cumulativa 0,35 + tre draft | 31.40 | +4.49% | 778.2 | 50.11 |

L'indexer ha guadagnato solo l'1,19% in prefill su questo prompt. Il log conferma
l'uso del kernel WMMA su gfx1201: la variabile non è stata ignorata. Il prefill fused
è stato attivato esplicitamente nel processo, senza un miglioramento misurabile qui.
L'assestamento della cache ha peggiorato il tempo totale della prova lunga di circa
il 12,6–12,8%; il suo costo non è stato escluso dal confronto.

## Versioni e protocollo

- Maya 1.2.12, commit `c3aeeefda94ff1d4ec260a31fb99093417494b83`.
- Immagine già pubblicata da GitHub Actions e Docker Hub:
  `moophlo/strata-rocm-r9700@sha256:c6d777f5aee217b2fed186ff7619ca7708f2549423ed316ea852cff983b2e40d`.
- AtomicChat DeepSeek-V4.1-Flash-1017-Uncensored-GSQ-RCO-GGUF,
  revisione `4f1d2f730cff977961db81789e81bfc0d3e6dd2e`, IQ2_XXS mixed.
- R9700, gfx1201, PCI `0000:03:00.0`; risorsa `amd.com/gpu-ai-pro-r9700`.
- Context 524288, parallel 4, EXPERTS 5, CPU 24 worker/quota 32, RAM limite 54 GiB,
  store RAM 44 GB, reserve 900 MiB, STREAM 1, vision on: invariati. Turbo spento.
- Ogni avvio usa una copia privata dello stesso profilo, lane-times e lt-picks.
  Profilo in sola lettura e salvataggio delle sessioni diagnostiche disabilitato.
  La copia originale e i pesi restano conservati.
- SHA delle due richieste principali identici al confronto precedente:
  decode `42c6b1c0dd6a7ed762f7636a7bb49fea60dcf2af88eccf334723a2e9e5b21291`,
  prefill `7e282518f6a612d80aa625c4f8a98dc6dc4d3b6342921834aa4decd88a7ca0da`.
- Protocollo `original-HTTP-v1c`, sette configurazioni distinte. Nessuna combinazione
  aggiuntiva: nessuna modifica isolata ha superato la soglia. Nessun errore del
  motore nella serie valida; risposte incomplete e fallimenti restano nei file grezzi.
- Criterio: almeno 5% di miglioramento di velocità in uno degli obiettivi, senza
  regressione superiore al 5% negli altri e nel tempo al primo token della richiesta
  lunga originale; successivamente conferma inversa e controlli funzionali/C4.
  I tempi della prova lunga sono confrontati anche come reciproco del tempo totale.
- I due benchmark originali rimangono le misure principali: nessun punteggio misto
  o media di chat/codice/tool viene presentato come loro sostituto.

## Verifica e ripristino

- 35 misure della serie valida: cinque richieste per ciascuna delle sette configurazioni.
  SHA delle richieste verificati, 1024 token su ogni prova di codice, 9559 token nuovi
  su ogni misura principale di prefill e codice di verifica recuperato correttamente.
- Due programmi completi generati con sfondo lungo, sulla baseline iniziale e finale:
  entrambi 6/6 test indipendenti in bubblewrap, incluso confronto casuale con riferimento.
- Chiamata a funzione, argomenti JSON, risultato del tool e due codici di contesto:
  controlli superati sulla configurazione conservata. Le varianti non qualificate
  non sono state presentate come equivalenti in accuratezza generale.
- Quattro richieste simultanee, due batch per fase: iniziali 21,99 / 24,50 token/s
  complessivi, finali 22,18 / 24,42; mediana finale entro lo 0,23% di quella iniziale.
- Pod diagnostico eliminato; Maya ripristinato 1/1 Ready, zero riavvii. Specifiche
  del Deployment e dei due Service identiche al backup iniziale, stessa immagine.
- Verificati binari/checksum/build, R9700 corretta, Turbo ancora spento,
  ComfyUI sulla RX7900XT e profilo originale invariato durante tutte le prove.
- API pubblica e LiteLLM `coding`: inferenza e ciclo completo dei tool superati,
  con risposte successive alla creazione del Pod ripristinato.
- Sul servizio pubblico ripristinato, payload originale da 1024 token:
  primo passaggio 25,4 token/s e ripetizioni 29,2 / 29,4, mediana 29,3.
  La richiesta originale di contesto ha restituito il codice corretto ma riusato
  9558/9559 token: non viene usata come misura di prefill senza cache. Il confronto
  di prefill delle flag usa esclusivamente le letture isolate da 9559 token nuovi.
- La serie valida con i controlli HTTP è durata circa 31 minuti; nessuna immagine
  o codice nativo è stato compilato localmente e nessuna flag è stata promossa.

## Limiti e riproduzione

Le misure sono poche, su un nodo condiviso e su questi payload. Non dimostrano che
le stesse flag siano inutili su altri contesti o hardware. Il prefill fused cambia
leggermente i calcoli; il mancato vantaggio di velocità ha impedito la promozione,
senza sostenere che la sua accuratezza generale sia equivalente.

La prima prova si è fermata sulla richiesta supplementare, che terminava prima di
1024 token; è stata conservata e il servizio ripristinato. La richiesta aggiuntiva
è stata corretta e verificata prima della serie valida; i due payload originali
non sono stati modificati. I dettagli sono in `prior-attempt.json`.

```bash
python3 scripts/maya-rdna4-calibration/prepare.py
python3 -u scripts/maya-rdna4-calibration/run.py
```

Il [driver e il protocollo](../../scripts/maya-rdna4-calibration/README.md) sono
versionati. Non vengono compilati codice nativo o immagini in locale.

Report completo privato:

`/home/muflo/.local/state/strata-tests/maya-rdna4-tuning-20261212-091139`

Backup iniziale, configurazioni, richieste, output, tempi nativi, campionamenti delle
metriche, test dei kernel e decisione sono conservati insieme. Il controller ripristina
automaticamente il deployment salvato in caso di errore o assenza di un candidato.
