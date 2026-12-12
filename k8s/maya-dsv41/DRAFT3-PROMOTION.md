# Promozione Maya: tre draft e soglia cumulativa 0,35

**Stato attuale:** l'utente ha confermato questa variante come configurazione
stabile dopo il successivo [confronto controllato ABBA](STABLE-CONFIGURATION.md).
Le misure e i limiti riportati sotto descrivono la promozione iniziale, non
il confronto conclusivo nelle stesse condizioni.

L'utente ha esplicitamente accettato il guadagno misurato del 4,49% e richiesto
l'applicazione della variante. L'utente ha scelto di applicarla anche se il guadagno era sotto il 5% della
selezione iniziale. Restano i controlli funzionali e il limite di regressione
del 5% sulla concorrenza.

## Configurazione applicata

```yaml
- name: DS4_DSPARK_MAX
  value: '3'
- name: MAYA_DS4_DSPARK_CUM
  value: '0.35'
```

La confidence del singolo draft (`DSPARK_CONF=0.65`) resta distinta dalla soglia
cumulativa. Pesi AtomicChat 1017 uncensored IQ2_XXS mixed, context 524288,
parallel 4, EXPERTS 5, CPU 24 worker/quota 32, RAM limite 54 GiB e store 44 GB
restano gli stessi. Turbo CPU spento; ComfyUI sulla RX7900XT.

Non serve una nuova immagine: viene usata quella già compilata e pubblicata
tramite GitHub Actions e Docker Hub:
`moophlo/strata-rocm-r9700@sha256:c6d777f5aee217b2fed186ff7619ca7708f2549423ed316ea852cff983b2e40d`.
Maya 1.2.12, commit `c3aeeefda94ff1d4ec260a31fb99093417494b83`.

## Validazione del rollout

- Manifest validato sul server Kubernetes prima dell'applicazione.
- Rollout Recreate completato; Pod pronto, GPU guard R9700 PCI 0000:03:00.0.
- Binari e checksum verificati; entrambe le variabili presenti nel processo nativo,
  oltre alla verifica degli argomenti context/parallel/EXPERTS/CPU.
- Codice LRU completo generato con sfondo lungo: 6/6 test indipendenti in bubblewrap,
  senza rete, home o GPU e con limiti di risorse.
- Tool calling, argomenti JSON, gestione del risultato e recupero dei codici di
  contesto superati.
- Due batch da quattro richieste: 22.63 token/s aggregati come mediana,
  contro 23.24 del controllo precedente (-2.63%).
  La regressione misurata resta entro il margine del 5%; non è una misura del rate
  di ciascuna singola richiesta. Il controllo precedente era nel Pod isolato:
  cache/stato e percorso HTTP possono contribuire alle differenze.
- Inferenza e ciclo completo dei tool verificati sull'endpoint pubblico diretto
  e tramite LiteLLM `coding`, con un marker nuovo per questa promozione.

La verifica sulla produzione, con lo stesso payload originale e 1024 token di
output, ha dato 27,8 token/s al primo passaggio e **29,6 / 28,4 token/s** nelle
ripetizioni calde: mediana **29,0**, contro **29,3** del controllo pubblico
precedente. I payload sono identici (SHA
`42c6b1c0dd6a7ed762f7636a7bb49fea60dcf2af88eccf334723a2e9e5b21291`),
con reasoning disabilitato e una sola richiesta attiva rilevata.

Il **+4,49% del confronto isolato non è stato riprodotto da questa breve verifica
in produzione**. Non viene promesso come guadagno stabile: le ripetizioni sono
poche e lo stato delle cache/profilo differisce dal banco congelato. La variante
è applicata su esplicita richiesta dell'utente dopo l'accettazione del risultato
precedente, con i controlli operativi superati. Non è stato applicato alcun
nuovo parametro di prefill o cambiato il modello.

Il manifest versionato coincide con l'ambiente live. Service/Ingress invariati;
Pod 1/1 Ready, zero restart. I risultati grezzi della verifica sono nella
sottocartella `deployed-benchmark` del report.

## Evidenze e ripristino

Report privato con backup iniziale, manifest candidato, piano, output, test e log:

`/home/muflo/.local/state/strata-tests/maya-draft3-promotion-20261212-060120`

Il [controller di promozione](../../scripts/maya-rdna4-calibration/promote.py)
ha un ripristino automatico se i controlli falliscono. La sua accettazione è
registrata in `promotion-accepted.json`. Chiavi solo in memoria e riferimenti
ai Secret nei manifest; nessuna modifica a Service/Ingress o all'immagine.

Per tornare alle due proposte e alla soglia cumulativa predefinita:

```bash
kubectl -n vllm set env deploy/maya-dsv41 DS4_DSPARK_MAX=2 MAYA_DS4_DSPARK_CUM-
kubectl -n vllm rollout status deploy/maya-dsv41 --timeout=1200s
```

Aggiornare anche `deployment.yaml` per rendere permanente il ripristino. Il backup
completo `deployment-before.json` è conservato nel report. I pesi precedenti non
vengono cancellati o convertiti.
