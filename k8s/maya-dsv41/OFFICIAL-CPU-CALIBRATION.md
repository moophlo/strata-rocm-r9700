# Calibrazione CPU ufficiale Maya con tre draft

**Verdetto ufficiale: mantenere 24 thread CPU.** La configurazione stabile resta MAX 3, cumulativa 0,35, confidence 0,65.

## Metodo

Eseguita la routine installata e non modificata `tools/calibrate_ds4_tp.py:run()` di Maya 1.2.12, revisione `c3aeeefda94ff1d4ec260a31fb99093417494b83`, con i valori standard del tool. La factory del processo nativo usa la stessa costruzione ufficiale (`StrataEngine`, `child_env`, `engine_args`) e registra soltanto gli input, gli output e i tempi.

Il tool usa due gruppi di tre richieste misurate, al massimo 128 token ciascuna, dopo sei richieste di warm-up escluse. La velocità è la mediana delle due mediane dei gruppi; il prompt lungo separato contiene 16.067 token, sempre letti con zero KV riusata. Questo banco è diverso dal precedente benchmark pubblico da 1.024 token: i rispettivi token/s non sono direttamente confrontabili.

La routine ufficiale ha misurato 24 e 18 thread, quindi ha mantenuto 24 e si è fermata secondo la propria soglia del 5%. La prova a 12 thread e la nuova baseline finale a 24 sono controlli aggiuntivi, eseguiti con le stesse funzioni ufficiali `start_measure`, `prompt_ids`, `profile_copy` e `Session`; il verdetto originale non viene modificato.

## Risultati sul banco ufficiale

Valori ricalcolati dai tempi grezzi. I delta sono rispetto alla prima partenza a 24 thread.

| Fase | Thread effettivi | Decode token/s | Delta decode | Prefill token/s | Delta prefill |
|---|---:|---:|---:|---:|---:|
| Ufficiale | 24 | 20,294 | +0,00% | 837,99 | +0,00% |
| Ufficiale | 18 | 19,874 | -2,07% | 840,15 | +0,26% |
| Aggiuntiva | 12 | 18,921 | -6,77% | 833,64 | -0,52% |
| Baseline finale | 24 | 20,157 | -0,68% | 835,34 | -0,32% |

Il prefill a 18 thread guadagna circa lo 0,26%, mentre il decode perde il 2,07%; rispetto alla baseline finale il decode resta inferiore dell’1,40%. A 12 thread il decode perde il 6,77% rispetto alla baseline iniziale e il 6,13% rispetto a quella finale. La baseline a 24 varia dello 0,68% tra inizio e fine. Non è emerso un guadagno di decode da promuovere; il piccolo scarto del prefill non dimostra un vantaggio stabile.

## Controlli e ripristino

- Stessa immagine pubblicata via GitHub Actions e Docker Hub, digest `sha256:c6d777f5aee217b2fed186ff7619ca7708f2549423ed316ea852cff983b2e40d`. Nessuna compilazione o modifica al codice nativo.
- Stessi pesi AtomicChat 1017 uncensored IQ2_XXS mixed in sola lettura; R9700 PCI `0000:03:00.0`, quota CPU 32, RAM limite 54 GiB/store 44 GB, context 524288, parallel 4, EXPERTS 5, STREAM 1. Turbo disattivato prima e dopo, ComfyUI invariato.
- La routine ufficiale aggiunge il proprio valore predefinito `--tp 2`, ma rileva un solo gruppo effettivo di ampiezza 1: non viene usata una seconda GPU.
- Ogni avvio legge una copia nuova dello stesso profilo iniziale degli esperti; hash verificato identico. Stessi 13 input, ordine, limiti di generazione e sampling in ogni avvio. Il profilo originale è escluso dalle prove. I metadati temporali del pack privato restano scrivibili secondo il comportamento ufficiale.
- 52 chiamate native osservate in quattro avvii: per avvio sei warm-up, sei misure e una lettura lunga. Nessun errore del tool o del motore.
- Pod diagnostico eliminato, Deployment stabile ripristinato a una replica Ready. Template, Service e impostazioni stabili identici al backup. Nessuna nuova configurazione CPU applicata.

## Verifica pubblica dopo il ripristino

Richiesta originale invariata, SHA256 `42c6b1c0dd6a7ed762f7636a7bb49fea60dcf2af88eccf334723a2e9e5b21291`, temperatura 0, thinking disabilitato, esattamente 1.024 token prodotti e nessuna richiesta aggiuntiva rilevata.

| Passaggio | Decode token/s | Token KV riusati |
|---|---:|---:|
| pass-1 | 28,2 | 71 |
| warm-1 | 30,5 | 71 |
| warm-2 | 30,0 | 71 |

Mediana delle due ripetizioni calde: **30,25 token/s**. È una verifica operativa separata, non un nuovo confronto tra thread.

Nuova inferenza con marker verificata anche tramite LiteLLM `coding`.

## Limiti ed evidenze

Il banco è finito, le misure di ogni avvio condividono stato e il nodo ospita altri servizi. Due gruppi non dimostrano una prestazione universale o significatività statistica. Non è stata ripetuta C4 con un candidato: nessuna riduzione dei thread ha migliorato il decode del banco, quindi la produzione conserva la configurazione già validata.

[Routine ufficiale](https://github.com/mw00/project-maya/blob/c3aeeefda94ff1d4ec260a31fb99093417494b83/tools/calibrate_ds4_tp.py)

Evidenze complete:

/home/muflo/.local/state/strata-tests/maya-official-cpu-calibration-20261212-115905

`results/official-result.json` conserva il verdetto upstream; `results/engines.json` gli input/output e i tempi grezzi; `results/provenance.json` gli hash dei moduli ufficiali e le costanti; `results/supplemental-results.json` e `results/baseline-final.json` i controlli aggiuntivi; `summary.json` i calcoli; `restored.json` il ripristino; `public-*.json` e `litellm-restored-smoke.json` i controlli HTTP.
