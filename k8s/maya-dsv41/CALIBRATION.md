# Calibrazione Maya: baseline mantenuta

Le prove aggiuntive non hanno raggiunto la soglia del 5% per cambiare il default.
La configurazione del deployment rimane quella pubblicata dalla pipeline GitHub Actions:
DSpark acceso, massimo 2 draft, confidence 0.65, cache LRU e 24 worker CPU.

## Confronto di generazione

Token/s di decode; media armonica delle tre categorie, ciascuna con lo stesso peso.
Questa metrica campionata non va confrontata direttamente con il precedente test
greedy di codice da 1024 token, che usava prompt e sampling diversi.

| Configurazione | Chat | Codice | Tool | Combinato | Delta |
| --- | ---: | ---: | ---: | ---: | ---: |
| Attuale: DSpark 2, LRU, 24 core | 19.46 | 19.01 | 21.67 | 19.98 | +0.00% |
| DSpark disabilitato | 19.45 | 16.89 | 19.02 | 18.38 | -8.01% |
| Quantizzazione parallela | 19.27 | 18.79 | 21.48 | 19.78 | -1.00% |
| Scheduling per costo dei draft | 18.68 | 18.08 | 21.84 | 19.40 | -2.90% |
| Tre draft | 18.94 | 19.55 | 22.89 | 20.32 | +1.70% |
| Cache LFU | 17.10 | 12.85 | 16.71 | 15.29 | -23.47% |
| CPU automatica (sceglie 24 core) | 19.68 | 19.21 | 22.14 | 20.27 | +1.45% |

DSpark è già acceso nel deployment. Su questo banco migliora la velocità dell'8.71%
rispetto alla modalità senza drafter neurale. Il prompt lookup rimane attivo
anche in quest'ultima: non è un confronto con qualsiasi forma di speculation disabilitata.
Tre draft migliorano il totale solo dell'1.70% e peggiorano la chat; non sono stati promossi.
La selezione CPU interna misura 0.81 ms con 24 core e 1.28 ms con i soli P-core.
Ha scelto la stessa modalità fisica da 24 core già usata dal deployment.

## Protocollo ed evidenze

- Maya 1.2.12, sorgente `c3aeeefda94ff1d4ec260a31fb99093417494b83`.
- Immagine `moophlo/strata-rocm-r9700@sha256:c6d777f5aee217b2fed186ff7619ca7708f2549423ed316ea852cff983b2e40d`.
- Pesi AtomicChat DeepSeek-V4.1-Flash-1017-Uncensored-GSQ-RCO-GGUF,
  revisione `4f1d2f730cff977961db81789e81bfc0d3e6dd2e`, IQ2_XXS mixed.
- R9700 gfx1201 su `0000:03:00.0`; Turbo disabilitato.
- Context configurato 524288, parallel 4, EXPERTS 5, CPU quota 32, RAM limite 54 GiB,
  RAM store esperti 44 GB, reserve 900 MiB, STREAM 1: identici fra i confronti.
- Funzioni del tool ufficiale `tools/calibrate_ds4.py` incluso nell'immagine:
  `requests`, `measure`, `profile_copy`; 4 prompt chat, 4 codice, 4 tool per variante.
- Sampling temperature 1, top_p 0.95, massimo 192 token per risposta; thinking high per
  chat, off per codice/tool. Warmup escluso. Profilo copiato e congelato per ogni prova.
- 7 varianti distinte; nessuna combinazione perché nessuna modifica isolata supera la soglia.
  Nessuna conferma inversa di un candidato è stata necessaria per lo stesso motivo.
- Promozione prevista: guadagno almeno 5%, nessuna categoria oltre il 5% più lenta,
  conferma con ordine invertito, check funzionali e regressione C4 massima 5%.

La prima serie è stata invalidata e conservata: il ciclo adattivo ufficiale cambia
il seed dei prompt successivi quando una risposta termina prima e viene inserito un
prompt aggiuntivo. Lo stesso prompt di codice aveva seed 4 in un braccio e 5 nell'altro.
Il protocollo v2 usa l'intero banco finito e un seed fisso derivato dai primi 32 bit
di SHA256 dei token del prompt. Entrambi i lati sono stati rimisurati; i risultati
della prima serie non entrano nella tabella. Non è cambiato il motore d'inferenza.

Le misure controllate di decode sono un indicatore per l'esperienza utente: non dimostrano
un guadagno universale su qualsiasi conversazione o su un contesto pieno da 524288 token.

## Verifica finale

- 84 risposte misurate (12 per ciascuna delle 7 varianti), tutte con prompt e seed
  corrispondenti al banco congelato; nessun errore del motore nel protocollo v2.
- Due programmi LRU completi, uno iniziale e uno finale: entrambi 6/6 test funzionali
  nel sandbox senza rete, home o GPU, incluso confronto casuale con un riferimento indipendente.
- Chiamata forzata a funzione, argomenti JSON e successiva risposta al risultato del tool: passati.
- Recupero di entrambi i codici da un prompt di 5477 token: passato in entrambe le fasi.
  Questo controlla la semantica del prompt, non satura né certifica il massimo context da 524288.
- Quattro richieste simultanee, due batch da 4 x 384 token per fase:
  iniziali 21.85 / 24.17 token/s aggregati, finali 21.98 / 24.90.
  Mediane 23.01 e 23.44 token/s aggregati (+1.88% con la stessa configurazione).
  Questi valori sono la somma del throughput delle richieste, non il rate di ogni singola richiesta.
- Pod diagnostico eliminato e deployment iniziale ripristinato 1/1 Ready, zero restart.
  Specifiche del Deployment e dei due Service legacy identiche al backup iniziale.
- Controlli del quantizzatore GPU passati; binari, checksum e build verificati
  nel Pod riavviato. Motore effettivo `/opt/maya/bin/maya-ds4`.
- Inferenza, function call e tool result verificati sia su `llm.mufloland.it` sia
  su LiteLLM `ai.mufloland.it`, alias `coding`; risposte successive alla creazione del nuovo Pod.
- Context effettivo 524288, CPU 24 e speculation DSpark + Lookup nelle metriche live.
  Turbo ancora disabilitato; ComfyUI sempre sulla RX7900XT da 20 GB.
- SHA256 del profilo originale invariato durante tutte le prove; pesi precedenti conservati.

La decisione finale è **mantenere la baseline**. Nessuna nuova immagine, nessuna flag
sperimentale e nessuna modifica al manifest runtime sono state necessarie.
La serie valida, inclusi i controlli HTTP finali, è durata circa 28 minuti.
Le prove sono state condotte su un nodo condiviso e su un banco finito: non costituiscono
una ricerca esaustiva delle configurazioni o una misura generale della qualità del modello.

## Riproduzione e ripristino

Durante una finestra di calibrazione autorizzata, dalla root del repository:

```bash
python3 scripts/maya-calibration/prepare.py
python3 -u scripts/maya-calibration/run.py
```

Il controller scala temporaneamente Maya a zero e usa la stessa immagine pubblicata
in un Pod diagnostico con copia privata del profilo. Le cartelle dei pesi restano
in sola lettura. Non compila codice o immagini localmente; eventuali modifiche native
devono passare dalla pipeline GitHub Actions e Docker Hub esistente. ComfyUI non viene modificato.

Il manifest iniziale viene ripristinato dal controller anche in caso di errore.
La directory privata con backup, prompt, output, log, tempi grezzi, hash, controlli
e decisione è:

`/home/muflo/.local/state/strata-tests/maya-tuning-20261212-043144`

Il percorso del report più recente è in
`~/.local/state/strata-tests/latest-maya-tuning-path`.
Il [driver e il runbook](../../scripts/maya-calibration/README.md) sono versionati.
