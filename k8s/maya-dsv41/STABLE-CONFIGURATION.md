# Configurazione stabile Maya HIP sulla R9700

Il deployment usa DSpark con una finestra adattiva fino a quattro draft. I tre
blocchi del drafter tengono in VRAM rispettivamente i 104, 79 e 51 expert più
usati dal profilo. Questo libera circa 2,82 GB per gli expert del modello
principale. Maya continua a poter eseguire gli altri expert del drafter sulla CPU.

```yaml
- name: MAYA_DS4_DRAFT_VRAM
  value: '104,79,51'
- name: DS4_DSPARK_MAX
  value: '4'
- name: MAYA_DS4_DRAFT_COST
  value: '1'
```

Le soglie configurate sono `DSPARK_CONF=0.65` e `MAYA_DS4_DSPARK_CUM=0.35`.
Il motore adatta la finestra ai tempi osservati durante la verifica.
Sul banco prova HIP, con una richiesta di codice da 1.024 token e una sola
richiesta attiva, le due ripetizioni calde hanno raggiunto 35,90 e 35,03
token/s. La media di 35,47 si confronta con 31,23 e 30,61 token/s nei due
avvii di controllo della precedente configurazione (+13,6–15,9%).

Maya 1.2.12, sorgente `c3aeeefda94ff1d4ec260a31fb99093417494b83`, immagine
pubblicata via GitHub Actions e Docker Hub e fissata al digest
`sha256:c6d777f5aee217b2fed186ff7619ca7708f2549423ed316ea852cff983b2e40d`.
Pesi AtomicChat 1017 uncensored GSQ-RCO IQ2_XXS mixed invariati.

R9700 PCI `0000:03:00.0`, context 524288, parallel 4, EXPERTS 5, CPU 24 worker
e quota 32, RAM limite 54 GiB, store 44 GB, reserve 900 MiB, STREAM 1 e Turbo
disattivato. LiteLLM mantiene l'alias pubblico `coding`. ComfyUI mantiene
la RX7900XT. `PROFILE_READONLY=0`: il normale apprendimento del profilo resta attivo.

## Verifica in produzione

Con il deployment alla revisione 28, LiteLLM `coding` ha servito tre generazioni
da 1.024 token sullo stesso prompt di codice. Il log nativo del nuovo processo
HIP ha misurato 28,80 token/s al primo passaggio dopo il rollout e
34,90 e 33,38 nelle due ripetizioni, per una media a caldo
di **34,14 token/s**. In tutti e tre i passaggi Maya
ha riusato 71 dei 72 token del prompt. Le ripetizioni hanno bypassato la cache
delle risposte di LiteLLM. L'immagine HIP è quella indicata sopra.

## Confronto storico fra due e tre draft

A: due draft, soglia cumulativa non impostata. B: tre draft, cumulativa 0,35.
Confidence del singolo draft 0,65 in entrambe le configurazioni.

Quattro avvii nuovi in ordine A1 → B1 → B2 → A2, sulla stessa immagine,
Deployment, GPU e risorse. Ogni avvio usa una copia privata con hash iniziali
identici dello stesso pack/profilo/tokenizer e metadati prestazionali; le
conversazioni salvate sono inizialmente vuote in tutte le fasi. Le impostazioni
di produzione, compreso il profilo scrivibile, sono conservate. La cache del
filesystem del nodo non viene svuotata.

Diretto: HTTP sul loopback del Pod. Pubblico: `https://llm.mufloland.it`, verso
lo stesso processo. A1/B1 misurano prima il diretto e poi il pubblico; B2/A2
invertono anche tale ordine. Stesso codice della sonda e payload originale
normalizzato SHA256 `42c6b1c0dd6a7ed762f7636a7bb49fea60dcf2af88eccf334723a2e9e5b21291`.

Per configurazione e percorso: sei ripetizioni calde misurate, 1024 token di
output ciascuna, temperatura 0, thinking disabilitato e 71 token KV riusati.
Il passaggio di assestamento di ogni fase/percorso è conservato separatamente.
Concorrenza: quattro batch per configurazione, quattro richieste attive osservate,
384 token prodotti da ogni richiesta, stessi prompt e seed, zero KV riusata.
Prefill: due letture per configurazione da 9559 token nuovi, codice di verifica
corretto. Nessuna richiesta aggiuntiva rilevata nei contatori.

Mediane; token/s del motore per singola e prefill. C4 è il totale dei token
diviso per il tempo necessario al completamento dell'intero batch, incluso
il prefill, e non il rate di ogni singola richiesta.

| Misura | A, due draft | B, tre draft | Delta B/A |
| --- | ---: | ---: | ---: |
| Decode diretto al Pod, token/s | 28,70 | 30,45 | +6,10% |
| Decode pubblico, token/s | 28,30 | 30,15 | +6,54% |
| Quattro simultanee, token/s totali | 21,9951 | 22,2808 | +1,30% |
| Prefill pubblico senza KV cache, token/s | 773,90 | 773,00 | -0,12% |
| Tempo totale singola pubblica, s | 37,4064 | 35,3292 | -5,55% |
| Primo token singola pubblica, s | 1,1944 | 1,1896 | -0,40% |
| Primo token prompt lungo pubblico, s | 13,5864 | 13,7005 | +0,84% |

Il vantaggio sul singolo si ripete in entrambi gli ordini. C4 ha un guadagno
piccolo rispetto alla dispersione dei batch; prefill e primo token restano
sostanzialmente simili.

| Misura | B1/A1 | B2/A2 | Intervallo A | Intervallo B |
| --- | ---: | ---: | ---: | ---: |
| Decode diretto | +6,23% | +5,26% | 28,10–29,80 | 29,50–31,50 |
| Decode pubblico | +6,34% | +7,89% | 27,80–28,70 | 29,60–31,00 |
| C4 totale | +1,13% | +2,47% | 21,31–22,52 | 21,48–23,36 |
| Prefill | +0,17% | -0,40% | 772,00–775,80 | 772,70–773,30 |

Le ripetizioni interne a una fase condividono stato; sono due avvii per
configurazione su un nodo condiviso. Il test diretto usa le impostazioni di
produzione e non replica il precedente banco diagnostico in sola lettura.
Nessuna significatività statistica, prestazione universale o nuova valutazione
generale della qualità del codice viene dichiarata.

Il controller ha ripristinato il template iniziale e il volume di stato originale,
lasciando B attiva. Readiness, processo nativo, Turbo e Service verificati;
nuova inferenza con marker verificata tramite LiteLLM `coding`. Il profilo
originale degli esperti e il tokenizer hanno gli stessi hash iniziali;
`lane-times.txt` e `vram-late.txt` sono stati aggiornati normalmente all'avvio.

Evidenze complete, comprese sonde, input, output, metriche e controlli:

`/home/muflo/.local/state/strata-tests/maya-controlled-abba-20261212`

## Quale calibrazione offre Maya

Riferimenti alla stessa revisione installata:

- [`maya.sh --calibrate`](https://github.com/mw00/project-maya/blob/c3aeeefda94ff1d4ec260a31fb99093417494b83/tools/calibrate_ds4_tp.py):
  ricerca di tensor parallel e thread CPU. Su una sola GPU non c'è una ricerca
  utile dei gruppi GPU; il tool può invece provare meno thread CPU. Con 24 worker
  i candidati ordinari sono 18 e 12, provati in sequenza mentre migliorano.
  Il tool standard promuove oltre il 5% e può fermarsi al primo candidato che
  non supera quella soglia: per valutare anche piccoli vantaggi occorre
  conservare i valori grezzi e confrontare esplicitamente le configurazioni.
- [`maya.sh --speed-calibration`](https://github.com/mw00/project-maya/blob/c3aeeefda94ff1d4ec260a31fb99093417494b83/docs/SETTINGS.md#the-speed-calibration):
  confronta DSpark acceso e spento su chat, codice e tool. Non è una ricerca
  automatica di tutte le flag o delle soglie DSpark.
- [Profilo degli esperti](https://github.com/mw00/project-maya/blob/c3aeeefda94ff1d4ec260a31fb99093417494b83/docs/SETTINGS.md#deepseek-the-starting-expert-profile):
  i conteggi si aggiornano dopo le risposte; il profilo guida il posizionamento
  iniziale degli esperti. Nel deployment è già scrivibile e continua a imparare.
  Le scelte hipBLASLt per le forme GEMM AMD sono misurate al primo uso e
  conservate nel pack (`lt-picks.txt`).

Il nostro entrypoint avvia direttamente `serve.server`; non passa dal setup
interattivo o da `maya.sh`, quindi una calibrazione completa del wrapper non
parte automaticamente a ogni riavvio. I meccanismi interni del motore restano attivi.

I tre draft non rendono obbligatorio ricreare il profilo o cancellare le cache.
La successiva [calibrazione CPU ufficiale](OFFICIAL-CPU-CALIBRATION.md), con
MAX 3 e CUM 0,35 fissi, conferma 24 worker. Il tool ha misurato 24 e 18 thread;
12 thread e una nuova baseline a 24 sono stati verificati separatamente con
le stesse funzioni ufficiali. Sul banco del tool, 18 thread perdono il 2,07%
di decode e guadagnano lo 0,26% di prefill; 12 thread perdono il 6,77% di decode.
I token/s di quel banco da 128 token restano distinti dal benchmark pubblico
da 1024 token. Dopo il ripristino, quest'ultimo ha dato 30,5 / 30,0 token/s
nelle due ripetizioni calde. Quella calibrazione ha confermato i 24 worker.
