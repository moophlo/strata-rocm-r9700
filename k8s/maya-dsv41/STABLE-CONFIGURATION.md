# Configurazione stabile Maya HIP sulla R9700

Il deployment seleziona HIP e assegna alla cache RAM degli expert lo stesso
budget di 44 GB. La cache compatta raggruppa gli slot secondo le dimensioni
delle tre matrici di ciascun layer e contiene 5.108 expert.

```yaml
- name: MAYA_DS4_ROUTED_VULKAN
  value: '0'
- name: MAYA_DS4_STORE_COMPACT
  value: '1'
- name: MAYA_DS4_STORE_SIDECAR
  value: /sidecars/1214-experts.bin
- name: MAYA_DS4_STORE_SIDECAR_TAIL
  value: /tails/1214-experts.tail.bin
- name: SSD_CACHE_GB
  value: '44'
```

La pipeline ha pubblicato l’immagine Docker Hub al digest
`sha256:f02cd74e267653d3422bbe96c99d17f6bc6f9cdc6c7bbc19774629bb5db55b6c`.
Il deployment usa i pesi AtomicChat DeepSeek V4.1 Flash 1214 Uncensored.
Gli shard 1, 2, 4, 5, 6 e 7 provengono dalla variante GSQ-RCO IQ2_XXS.
Lo shard 3 della variante IQ2_XS contiene le due tabelle Engram IQ4_NL.
DSpark e il proiettore visivo appartengono alla stessa revisione.
[Checkpoint AtomicChat](https://huggingface.co/AtomicChat/DeepSeek-V4.1-Flash-1214-Uncensored-GSQ-RCO-GGUF/tree/4f0023f5b4b80535cbcd73b75e12c07b648fca89)

Sul primo NVMe, nella directory `strata-cache/maya-1214-atomicchat-4f0023f5`,
`stable/pack` è la copia di produzione del pack 1214 validato in `trial/pack`.
Al primo avvio è stato copiato solo il pack, con profilo e tokenizer. Maya
conserva gli slot delle nuove conversazioni e i log in `stable/`. I pesi
e lo stato della 1017 sono conservati separatamente sul nodo. Il ripristino
della 1017 richiede una decisione esplicita dell'operatore.

[Commit della cache](https://github.com/moophlo/project-maya/commit/36c4c60fdfaab6efdfb3bb9d8854558edb83cb62) · [Lettore del sidecar](https://github.com/moophlo/project-maya/commit/dd150d1f2c136c61dfe8b252c21eb9c3ed531aee) · [Lettura su due SSD](https://github.com/moophlo/project-maya/commit/c944aadacca88e2e5f90a80b27682d201c20d00e) · [Build su GitHub Actions](https://github.com/moophlo/strata-rocm-r9700/actions/runs/49341861490)

La R9700 è su PCI `0000:03:00.0`. Maya usa contesto 524288, quattro slot,
cinque expert per token, 24 worker CPU, quota CPU 32, limite RAM 54 GiB,
riserva VRAM 900 MiB e `DS4_STREAM=1`. I blocchi DSpark tengono in VRAM
rispettivamente 104, 79 e 51 expert. La finestra adattiva usa
`DS4_DSPARK_MAX=4`, `MAYA_DS4_DRAFT_COST=1`, `DSPARK_CONF=0.65` e
`MAYA_DS4_DSPARK_CUM=0.35`. Il profilo è scrivibile (`PROFILE_READONLY=0`).

## Letture su due Samsung 980 PRO

Quando un expert manca in cache, Maya legge in parallelo la prima metà dal disco
che contiene il sidecar completo e la seconda dal file sparso sull'altro NVMe.
La lettura aggregata ricostruisce i byte originali. Gli shard GGUF della 1214 sono distribuiti sui due NVMe. Le tabelle Engram risiedono sul primo disco.

| File sul nodo | Percorso nel container | Controllo eseguito dal costruttore |
| --- | --- | --- |
| `/media/muflo/2TBfast1/strata-cache/maya-1214-atomicchat-4f0023f5/sidecars/1214-experts.bin` | `/sidecars/1214-experts.bin` | SHA-256 del file completo · `e15b8bbe3200e113411e80e1a985b7a3e685d7794454cd0e7d094c73dea60277` |
| `/media/muflo/2TBfast2/strata-cache/maya-1214-atomicchat-4f0023f5/sidecars/1214-experts.tail.bin` | `/tails/1214-experts.tail.bin` | SHA-256 di intestazione e seconde metà dei 15.360 expert · `718f28b4e39e40c2bee21367390bf0b00f414b9c26b4af3623666b3db8edad32` |

Sul nodo DiapoLinux, copiare le due [unità systemd](node/) in
`/etc/systemd/system/`, eseguire `systemctl daemon-reload` e
`systemctl enable --now media-muflo-2TBfast2.automount`. Il mount usa l'UUID
`704c1ff8-df13-47f8-a53c-253e66734941`. Prima del primo avvio, verificare
con `findmnt -T` il filesystem di destinazione e creare la directory del secondo
file. Per rigenerarlo, eseguire il
[costruttore della stessa revisione](https://github.com/moophlo/project-maya/blob/c944aadacca88e2e5f90a80b27682d201c20d00e/tools/ds4/expert_sidecar_tail.py)
passandogli in ordine i due percorsi sul nodo della tabella. Occorrono circa
66,1 GB liberi, più i metadati del filesystem. Il costruttore verifica i byte in
rilettura prima di pubblicare il file. Il deployment monta il file in sola lettura
con `hostPath.type: File`. All'avvio, cercare nel log del motore
`expert sidecar second SSD active: two concurrent O_DIRECT reads per expert`.

## Verifica in produzione della 1214, revisione 32

Il processo Maya ha aperto tutti e nove i file referenziati dal pack 1214.
Entrambi i file degli expert erano aperti con `O_DIRECT`, su dispositivi
distinti, in sola lettura. Il motore ha precaricato 5.108 expert nella cache RAM.
Una richiesta nuova tramite LiteLLM `coding` ha restituito HTTP 200 e il
risultato atteso (23 × 17 = 391). Il log del nuovo pod ha registrato 36 token
di prompt, tutti letti, e due token generati. Dashboard e metriche hanno
risposto con HTTP 200.

## Misure precedenti sul modello 1017

Il confronto fra uno e due SSD sulla 1017 usava la stessa immagine, lo stesso profilo iniziale, 44 GB di cache, otto lettori e un massimo di quattro draft.

| Carico | Un SSD | Due SSD | Variazione |
| --- | ---: | ---: | ---: |
| Python a caldo, 1.024 token, finestra adattiva | 39,05 tok/s | 42,30 tok/s | +8,3% |
| Python a caldo, 1.024 token, soglie fisse 0,50 e 0,20 | 38,89 tok/s | 44,96 tok/s | +15,6% |
| Quattro richieste numeriche, politica adattiva, throughput aggregato | 33,14 tok/s | 35,93 tok/s | +8,4% |

In produzione DSpark propone fino a quattro token. La politica adattiva sceglie
quanti verificarne insieme in base alla confidenza e al costo di verifica misurato.
Nel test a soglie fisse, per ogni richiesta `spec_min_p=0.50` richiedeva una
confidenza di almeno 0,50 per token e `spec_cum=0.20` un prodotto delle
confidenze di almeno 0,20 sul prefisso. In entrambi i casi DeepSeek verifica le
proposte. Le prove a soglie fisse seguivano quelle adattive a cache più calda.
Ogni percentuale confronta i dischi all'interno della stessa riga.

## Verifica storica della 1017 in produzione, revisione 31

Il processo Maya sulla R9700 ha aperto in lettura diretta entrambi i file,
su due dispositivi distinti montati in sola lettura. Tre richieste in streaming
all'alias LiteLLM `coding` hanno generato 1.024 token ciascuna. Le velocità di
decode provengono dal log del motore. I byte letti sono i contatori dei due
dispositivi sull'intero nodo durante ciascuna richiesta.

| Passaggio | Decode, tok/s | Durata lato client, s | GB letti sul primo SSD | GB letti sul secondo SSD |
| --- | ---: | ---: | ---: | ---: |
| Primo | 37,07 | 29,14 | 44,28 | 43,42 |
| Caldo 1 | 43,55 | 24,57 | 31,98 | 31,63 |
| Caldo 2 | 45,00 | 23,67 | 31,36 | 31,11 |

Le due ripetizioni hanno riusato 71 token del prompt su 72. Media di decode a
caldo **44,27 tok/s**. In una verifica separata, quattro richieste dirette
simultanee al pod hanno restituito i quattro array di 100 interi attesi, a
35,62 tok/s aggregati. Entrambe le prove usano la politica adattiva.

## Riferimento storico della revisione 30 con un solo SSD

Su HIP lo stesso binario e lo stesso profilo iniziale sono stati confrontati
in ordine GGUF, sidecar, sidecar, GGUF. Le medie sul modulo Python a caldo
comprendono due risposte da 1.024 token per ciascun avvio, con 71 token del
prompt riutilizzati su 72.

| Prova | GGUF | Sidecar |
| --- | ---: | ---: |
| Python a caldo, tok/s | 36,38 | 39,22 |
| JSON ripetuto a caldo, tok/s | 60,12 | 58,54 |
| Quattro richieste numeriche, tok/s aggregati | 56,58 | 56,80 |
| Attesa dello store sul test Python, ms/token inoltrato | 6,45 | 5,18 |

Il deployment di produzione in revisione 30 ha aperto il sidecar in sola
lettura con `O_DIRECT` e ha precaricato 5.108 esperti. Tre richieste in streaming
all’alias LiteLLM `coding` hanno generato 1.024 token ciascuna. Il motore ha
misurato 31,45 tok/s al primo passaggio e
39,14 e 35,06 tok/s alle due ripetizioni,
con media a caldo di **37,10 tok/s**.

## Riferimento storico della revisione 29 sul modulo Python da 1.024 token

Nel confronto isolato, stessa immagine e stesso profilo iniziale, una sola
richiesta attiva, temperatura zero, 71 token del prompt riusati su 72. Le
letture sono byte fisici addebitati da Linux al processo Maya, mediati sulle
due risposte a caldo.

| HIP | Slot RAM | Decode caldo 1, tok/s | Decode caldo 2, tok/s | Media, tok/s | Letture, GB/risposta |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cache uniforme | 4.293 | 34,42 | 32,66 | 33,54 | 82,6 |
| Cache compatta | 5.108 | 36,63 | 35,18 | 35,91 | 62,7 |

La revisione 29 ha caricato 5.108 expert. Attraverso LiteLLM `coding` tre
richieste in streaming hanno raggiunto il limite di 1.024 token ciascuna.
Il log del motore ha registrato **30,61 tok/s** al primo passaggio dopo il
rollout, poi **35,61 e 37,60 tok/s**, media a caldo **36,61 tok/s**.
La precedente revisione 28 aveva registrato 34,14 tok/s a caldo in una
sessione distinta. Per valutare l’effetto della cache si usano le due righe
del confronto isolato sopra.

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
