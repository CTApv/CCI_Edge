# PV Guardian Edge e Control Room · decisioni prima della Milestone 2

## Decisione concordata per il CCI · 13 dicembre 2026

**La Control Room legge esclusivamente `cci_monitor` da `GET /api/system/health` per conoscere lo stato del monitoraggio CCI.** La consultazione delle misure, le condizioni diagnostiche, i dettagli degli allarmi, lo storico, la configurazione e i test restano sull’Edge. Il controllo CCI esistente rimane indipendente.

Per questo caso d'uso non occorrono endpoint aggiuntivi, manifest di funzionalità, interrogazioni a `/api/cci/*`, sincronizzazione dei campioni o replica degli eventi. Nessun fallback verso test attivi. Le alternative esaminate nell’analisi originale qui sotto sono archiviate e non costituiscono requisiti o prerequisiti della Milestone 2.

### Contratto di compatibilità per le release successive

Conservare il percorso, la chiave JSON di primo livello `cci_monitor` e la forma dell’oggetto restituito da alpha.3, anche quando il monitoraggio è spento. Preservare nomi, tipi, valori nulli ammessi e significato dei campi. Eventuali estensioni devono essere additive e facoltative per il lettore. Non includere misure, liste di allarmi o credenziali.

| Campo | Tipo e interpretazione |
|---|---|
| `state` | Stringa. `unconfigured` senza IP salvato, `disabled` configurato e spento, `pending` in attesa, `online` comunicazione attiva, `stale` dati non aggiornati, `offline` dopo la tolleranza. |
| `quality` | Stringa fra `good`, `partial`, `stale`, `missing`. Una comunicazione online può avere dati parziali. |
| `enabled`, `running` | Booleani. Abilitazione e thread in esecuzione sono distinti dalla connessione. |
| `valid_at`, `latency_ms` | Ultimo successo UTC in formato ISO 8601 e durata numerica del ciclo in millisecondi, entrambi nullable. |
| `errors`, `error`, `storage_error` | Conteggio intero dei cicli falliti dall’ultimo reset e due stringhe nullable. Il conteggio storico non indica un guasto attivo. I testi non sono codici stabili. |
| `device_id`, `name`, `profile` | Stringhe mantenute per compatibilità. L’impronta locale non identifica univocamente l’apparato nella flotta. |

**Compatibilità in lettura.** Campo assente, nullo o stato sconosciuto indicano stato non disponibile. Un timeout HTTP riguarda la visibilità dell’Edge. Nessuno di questi casi dimostra che il CCI sia offline. Lo stato `online` riguarda la comunicazione del monitor, indipendentemente da segnalazioni locali o dalla connessione inversa al server Guardian.

**Verifica di release.** Il test `backend/tests/test_cci_health_contract.py` controlla la rotta, l’oggetto serializzato nei sei stati e l’esclusione di misure e allarmi. Non richiede connessioni a un CCI.

---

## Archivio · valutazione precedente alla decisione

Base verificata [v1.7.0-alpha.3, 5353076](https://github.com/CTApv/CCI_Edge/tree/5353076b99e07c6c259b7fc2ad52601d9ba6cbc1). Le proposte ricevute si riferiscono ad alpha.1. La verifica riguarda il codice Edge e le risposte già osservate, non l'implementazione interna della Control Room. Le sezioni da 3 in poi descrivono un contratto **proposto**, salvo dove si indica esplicitamente lo stato attuale. Nessuna modifica applicativa, migrazione o intervento sugli impianti.

**Raccomandazione iniziale superata per il CCI.** Concordare prima le chiavi di identità e le regole di continuità, la qualità per segnale e il ciclo di vita di un episodio. Aggiungere poi un contratto passivo di flotta riusando la cache esistente. La sincronizzazione completa dei campioni può procedere separatamente. La notifica di un rientro richiede un episodio persistito e una lettura valida che lo chiude.

### Sintesi per la riunione

| Decisione | Proposta da approvare |
|---|---|
| Come interrogare una flotta mista? | Manifest additivo su health, snapshot di sola cache per il ciclo periodico e fallback senza sonde attive per gli Edge precedenti. |
| Come riconoscere una serie? | Installazione, CCI logico, generazione e sequenza. L'impronta di rete resta solo per compatibilità. |
| Come evitare falsi rientri o doppie email? | Condizioni validate per sito, episodio persistente, transizione idempotente e un titolare di consegna per categoria. |
| Cosa rimandare? | Ottimizzazioni di sincronizzazione, osservazione del peer e Knowledge Base. Nessuna dipendenza dal commissioning automatico. |

## 1. Verifica delle proposte

| Ambito | Evidenza attuale | Valutazione e priorità |
|---|---|---|
| Versione e supporto | `/api/system/health` espone identità e build. Le `capabilities` di `/api/catalog/models` descrivono i comandi dei modelli. | **Parziale.** Manca la versione del contratto Edge. Concordare il formato ora, implementarlo prima del consumo misto in flotta. |
| Identità | Identità di sistema, etichetta impianto revisionabile, UUID inverter, impronta di connessione CCI. | **Parziale.** Prima degli episodi servono confini fra installazione, apparato e flusso. |
| Monitoraggio | Client FC04/FC02 indipendente, test esplicito, configurazione, cache, diagnostica e storico. | **Presente.** Conservare il driver e il polling. Il test non certifica l'apparato. |
| Qualità | Ultimo successo, stato, qualità globale, indicatori di polling inverter e confronto in dashboard. | **Parziale.** Formalizzare tempi, semantica e copertura prima di generare condizioni notificabili. |
| Vista flotta | Dati distribuiti fra health, dashboard, controllo e monitoraggio. | **Mancante** la proiezione compatta. Raccomandata per l'integrazione, separabile dal motore locale. |
| Sincronizzazione | Finestra locale CCI e ID SQLite interno. | **Parziale.** Fissare subito la chiave, rinviabile la paginazione se la Control Room legge soltanto lo stato corrente. |
| Eventi | Timeline persistente e ultime condizioni CCI. | **Parziale.** Mancano transizioni durevoli correlate a episodi. Indispensabili prima di qualsiasi consegna affidabile. |
| Notifiche | La campanella di alpha.3 conta le segnalazioni correnti. | **Mancanti** motore, delega, coda e SMTP. Decidere la responsabilità ora. Sviluppo successivo. |
| Commissioning | Rete, ruoli, modelli, trasporti e attività del server. | **Parziale.** Rinviare osservazione peer e suggerimenti. Nessun nuovo accesso di rete richiesto. |

**Da escludere.** Un polling duplicato per la flotta, il download ciclico dello storico, un registro eventi derivato dalla sola fotografia corrente, la deduzione di supporto dal tag software, il riconoscimento automatico del CCI da un IP e la replica dei segreti SMTP. Non occorre riscrivere il server Guardian né cambiare regolazione, riferimenti, distribuzione comandi, HSM o rete.

## 2. Contratto effettivo e limiti osservati

Tutti i percorsi sono relativi all'Edge. Le risposte seguenti sono **attuali**, distinte dagli esempi di progetto successivi. I valori operativi provengono da verifiche precedenti, in istanti distinti. Non sono misure simultanee.

**GET /api/health** · risposta completa da `backend/app/main.py`. Indica raggiungibilità del processo HTTP.

```json
{"status":"ok"}
```

**GET /api/cci/config** · risposta completa osservata prima della configurazione. Il valore suggerito dal modulo di alpha.3, `10.56.69.1`, viene inserito soltanto nel form se manca un IP salvato. Un suggerimento non prova la presenza di un CCI.

```json
{"enabled":false,"name":"CCI","ip":null,"port":502,"unit":1,"profile":"CCI-1","order":"CDAB","discrete_start":1,"interval":10,"timeout":2.0,"attempts":1,"tolerance":30}
```

**GET /api/cci/status** · estratto effettivo dello stesso stato iniziale. La risposta completa include anche metadati, catalogo dei registri e ingressi.

```json
{"state":"unconfigured","valid_at":null,"error":null,"values":{}}
```

**POST /api/cci/test** · estratto di una precedente prova in sola lettura. Il test apre una connessione anche se il monitoraggio è spento. Non aggiorna la cache del monitor né salva la configurazione.

```json
{"values":{"r1":55.96875,"r27":49.99300003051758,"r33":100.0,"r35":1353.4000244140625,"d2":false,"d6":true},"error":null,"attempts":1,"latency_ms":438.0}
```

**GET /api/dashboard/summary** · risposta completa osservata. Il totale è una somma di misure filtrate. In assenza di contributi la somma può partire da zero. L'assenza del timestamp di copertura completa impedisce di dedurre la completezza dal totale.

```json
{"physical_measurements_available":true,"oldest_power_at":"2026-12-13T13:44:20.279814+00:00","total_devices":5,"online_devices":5,"offline_devices":0,"active_alarms":0,"total_power_kw":41.9,"nominal_power_kw":0.0,"nominal_power_device_count":0,"power_utilization_percent":null,"daily_energy_kwh":0.0,"total_energy_kwh":15519091.1}
```

### Punti di riuso verificati nel codice

Percorsi sotto `backend/app/`. La lettura va riferita al commit indicato in apertura.

- `api/routes_cci.py`, `services/cci_profile.py` e `services/cci_monitor.py`. Profilo CCI-1, FC04 da 0 per 41 registri, FC02 da 1 o 0 per 19 bit. Watchdog uint16 fra 0 e 100, float32 con ordine configurabile, valori non finiti a null. Riservati d8 e d9 esclusi. Le condizioni d2–d6 sono derivate dal falso dei segnali OK. Nessuna severità certificata. La lista `alarms` può includere rientri, quindi va filtrata per `active`.
- `services/system_health_service.py` e `schemas/system_schemas.py`. Health include `cci_monitor` senza valori né allarmi, più identità, conteggi, cache, endpoint e SLO. La diagnostica estesa non è un buon payload periodico di flotta.
- `api/routes_fleet_control.py` espone `GET /api/fleet-control/status` con `modbus_tcp_slave.cci_enabled`, `cci_connection`, sorgente, dispatch, allineamento e 18 eventi recenti. Il client CCI che interroga Guardian e il client di monitoraggio Guardian che interroga il CCI sono indipendenti. Nessuna delle due connessioni prova che la regolazione sia attiva.
- `services/live_cache.py`, `device_service.py`, `dashboard_service.py`. Sono disponibili stato runtime, tentativi e successi anche distinti per polling completo. `oldest_power_at` è valorizzato solo con timestamp per tutti i dispositivi contati. Il frontend limita il confronto a 30 s, d4 vero, dati online e valori disponibili. Questa regola locale non valida la convenzione di segno.
- `services/power_history_service.py`. Tabella `cci_samples(id INTEGER PRIMARY KEY, at, payload)` nel DB storico, distinta da `power_history_samples`. `GET /api/cci/history?limit=120` restituisce un array in ordine ID decrescente con `at` e payload, senza ID. Default 180, intervallo 1–1440. Il limite si applica prima del filtro per sorgente effettuato dal browser. Il nome di un parametro ignoto potrebbe essere ignorato da un Edge precedente.
- `services/runtime_event_service.py`. La tabella `runtime_event_log` conserva 400 righe con identificativo intero autoincrementale. La deduplicazione recente è in RAM. La timeline è utile agli operatori, ma non offre garanzie di ripresa o di conservazione per episodio.

## 3. Identità e continuità proposte

| Chiave | Significato, autorità e durata |
|---|---|
| `edge_id` | Riutilizzare `SystemIdentityService`. Priorità a override di ambiente, poi MAC, identificatori host e fallback. Identifica il nodo dichiarato. Può cambiare o essere clonato, quindi verificare a parte l'identità autenticata. |
| `installation_id` | UUID assegnato nell'arruolamento della singola istanza. Persiste fra riavvii e aggiornamenti. Nuovo su reinstallazione o sostituzione del gateway salvo continuità esplicitamente autorizzata. |
| `plant_id` | ID opaco assegnato dalla Control Room, nullable prima dell'associazione. Un impianto può avere più installazioni. Il nome è modificabile e non è una chiave. |
| `device_id` | UUID persistente della configurazione inverter già generato da `DeviceService`. L'update lo conserva. Servono un nuovo ID o una nuova identità fisica approvata quando si rimpiazza l'apparato. La cancellazione può eliminare lo storico locale inverter. |
| `cci_id` | UUID persistente del CCI associato all'installazione, indipendente dall'endpoint. Per gli eventi CCI usare il suo valore in `device_id` con `device_kind=cci`. Non sovrascrivere il campo legacy nelle API esistenti. |
| `profile_id`, `profile_revision` | Identità di mappa e revisione immutabile della decodifica, distinte dalla versione software. Per CCI-1 fissare la corrispondenza con gli indirizzi, formato, unità e ordine documentati. Una modifica di significato richiede una nuova revisione. |
| `config_revision` | Contatore monotono per risorsa nell'installazione, incrementato nello stesso commit di una modifica effettiva. Un salvataggio identico non lo incrementa. Le revisioni di impianto, inventario e CCI hanno ambiti separati. |
| `stream_generation` | UUID persistente della continuità dello storico della sorgente. Non è il numero di avvii. Il registro eventi ha una propria `event_generation` per installazione. Le generazioni interne del dispatch e delle finestre di lettura non sono cursori. |

Oggi `Monitor.reset` calcola `device_id` con i primi 16 caratteri esadecimali dello SHA-256 di IP, porta, unità, profilo, ordine e offset. Due impianti con gli stessi parametri ottengono la stessa impronta. Un rimpiazzo allo stesso indirizzo passa inosservato. Due configurazioni A → B → A possono ricongiungere storici diversi. Conservare il valore come `legacy_source_key` a fini di compatibilità, senza usarlo per associare asset fra impianti.

`PlantIdentityService` salva `plant_identity.json` associato a `edge_id`. `PUT /api/system/plant-identity` controlla il destinatario e può rifiutare revisioni superate. La revisione è facoltativa e riguarda l'etichetta. Riusare il principio del controllo di concorrenza. `cci_config` contiene invece un solo documento senza revisione. Il salvataggio di qualsiasi differenza oggi azzera anche cache e condizioni in memoria.

### Regole da concordare

| Operazione | Trattamento |
|---|---|
| Restart, aggiornamento in continuità | Conservare chiavi, contatori, episodi aperti e cursori. Ultima misura non fresca fino alla nuova acquisizione. |
| Rinomina, timeout, intervallo, disabilitazione | Cambia la revisione, resta la serie. Annotare la sospensione. Non dedurre rientri. Mantenere lo stato persistito degli episodi indipendente dalla cache. |
| Cambio IP, porta o Unit ID | Sospendere l'associazione automatica. Se è confermato lo stesso CCI, mantenere `cci_id` e aprire una generazione tracciabile. In caso dubbio, dati separati in attesa di verifica. |
| Sostituzione CCI anche a IP invariato | Nuovo `cci_id` e nuova generazione. Contrassegnare gli episodi precedenti come interrotti per sostituzione, senza rientro tecnico. |
| Profilo, ordine float, segno o offset modificati | Nuova generazione, invalidazione delle sole validazioni coinvolte. Non reinterpretare retroattivamente le righe. |
| Reinstallazione, clone o restore | Confrontare associazione registrata, identità del nodo e ultimo avanzamento noto alla Control Room. Nuova installazione per un clone. Dopo restore conservare la relazione all'impianto solo se confermata e ruotare le generazioni dei registri ripristinati. Segnalare l'eventuale intervallo perso. |

Il solo backup SQLite può ripristinare insieme identificatore e contatore. Un ripristino silenzioso già avanzato oltre il vecchio cursore non è sempre rilevabile. Serve un segnale esterno al backup, per esempio una procedura di restore che dichiari una nuova epoca e la riconcili con la Control Room. Se manca, classificare la continuità come incerta e bloccare l'unione automatica. Le righe pregresse restano leggibili in modalità legacy. Nessuna attribuzione retroattiva senza evidenza.

## 4. Qualità, tempi e significato

Adottare assi indipendenti. Un valore può essere recente e decodificato correttamente ma avere semantica da verificare.

| Asse | Vocabolario proposto |
|---|---|
| Disponibilità software | Flag di supporto. Su build senza dichiarazione il supporto è ignoto. |
| Configurazione e servizio | `configured`, `enabled`, `running`, distinti dai permessi. Stati esistenti `unconfigured`, `disabled`, `pending`, `online`, `stale`, `offline`. |
| Qualità di dato | `good` valido, `partial` insieme incompleto, `stale` ultimo valore noto, `missing` nessuna misura utilizzabile, `unsupported` punto non previsto. Conservare i quattro valori legacy nelle API attuali. |
| Semantica per segnale | `unverified`, `validated`, `rejected` con profilo, revisione, provenienza, data e responsabile della verifica. Dato non validato escluso dalle notifiche automatiche. |
| Errore | Codice stabile e fase, per esempio `tcp_closed`, `timeout`, `modbus_exception`, `invalid_payload`, `storage_unavailable`. Tenere separati trasporto e persistenza. Non esportare eccezioni grezze. |

Oggi `valid_at` è il tempo Edge del ciclo riuscito. Al primo errore lo stato diventa stale, poi offline dopo la tolleranza dal primo fallimento. Senza valori la qualità è missing, altrimenti stale. Anche un successo più vecchio del doppio dell'intervallo risulta stale. L'attesa viene dopo il ciclo, quindi il periodo reale include ritardi e tentativi. `errors` conta cicli falliti dall'ultimo reset, non allarmi attivi. `latency_ms` comprende i tentativi.

- Separare `last_attempt_at` (inizio ultimo ciclo), `last_success_at` (fine ultimo ciclo decodificato), `acquired_at` (campione raccolto dall'Edge), `measured_at` (tempo della sorgente, null se assente) e `recorded_at` (registrazione). Tempi UTC RFC 3339. Durate locali da orologio monotono, ordinamento durevole per sequenza. Non inventare un tempo CCI.
- Esporre `expected_interval_s`, soglie e `age_ms`. Una risposta riuscita con float non finito conserva gli altri punti e dichiara il singolo valore mancante. Watchdog in range, risposta FC02 valida e confronto visivo occasionale non provano polarità, direzione energetica o corrispondenza del peer. Documentare unità, tipo, fattore, segno e base di riferimento in un dizionario versionato, fuori dalla risposta periodica. Per r1 il foglio indica kW con fattore 1, verso da confermare. Non assumere che la base percentuale CCI coincida con quella degli inverter.
- Distinguere inventario, raggiungibili, dispositivi con potenza attesa e contributori freschi. Fra questi ultimi calcolare i due estremi temporali. Nessun contributo implica potenza null e qualità missing. Copertura parziale implica somma dei soli contributi validi con qualità partial. Zero resta una misura possibile. Il timestamp del contatto non garantisce l'aggiornamento della potenza. Escludere i punti non misurabili dal denominatore e dichiarare le esclusioni.
- Confrontare solo con copertura, direzione, unità e tempi compatibili, altrimenti `not_comparable` con motivo. Non classificare automaticamente lo scarto come guasto. Le condizioni d2–d6 devono restare diagnostiche fino alla validazione per singolo impianto. Una comunicazione fallita non attesta il ritorno alla normalità.

## 5. Contratto passivo di flotta proposto

### Negoziazione

Aggiungere `capabilities` al modello di risposta di **GET /api/system/health** riusando `identity.app_version` e `identity.build_commit`. Il manifest deriva dal software e ha lo stesso formato nello snapshot. Nessuna modifica a `/api/health`, usato per la vitalità. Proposta di estratto per un Edge che supporti il primo contratto completo, con identificatori sintetici.

```json
{
  "identity":{"edge_id":"PV-DEMO","app_version":"build-demo","build_commit":"demo"},
  "capabilities":{
    "schema_version":1,
    "contracts":{"fleet_snapshot":1,"cci":1,"cci_history_delta":1},
    "features":{
      "cci_monitor":true,"cci_history":true,"cci_history_incremental":true,
      "cci_test":true,"cci_config":true,"notification_center":false,
      "smtp":false,"events":false,"reports":false,"passive_peer":false
    }
  }
}
```

La versione software nell'esempio è illustrativa. **Alpha.3 non pubblica questo manifest**. La versione del contratto è indipendente dal tag. Il flag di configurazione indica la presenza dell'API. Per l'abilitazione leggere lo stato e per i permessi il contesto autenticato. Un permesso sconosciuto non abilita operazioni. Non inserire autorizzazioni per utente in cache condivise.

La Control Room legge health all'arruolamento, al cambio build e dopo scadenza della cache di negoziazione. Se il manifest manca, usare soltanto le API legacy note per quella build e marcare il resto come sconosciuto. Niente tentativi ciclici su URL ipotetici. Un 401 o 403 non equivale a funzionalità assente. Su 404 inatteso invalidare il manifest una volta e tornare al percorso compatibile. Ignorare campi aggiuntivi, rifiutare contratti maggiori non concordati. Prima di dichiarare un flag vero verificarne la rotta e il formato.

### GET /api/fleet/snapshot

**Scelta consigliata.** Un solo endpoint compatto. Aggiungere tutto a health obbligherebbe i client a trasferire anche hotspot, gruppi e runtime. Comporre le risposte HTTP esistenti richiederebbe più chiamate e istanti diversi. Riusare invece i produttori dei dati. Esempio futuro con monitoraggio online, una condizione non validata e controllo separato. Gli ID sono abbreviati per la lettura.

```json
{
  "schema_version":1,
  "generated_at":"2026-12-13T13:45:00Z",
  "identity":{"edge_id":"PV-DEMO","installation_id":"inst-A","plant_id":"plant-7","app_version":"build-demo","build_commit":"demo"},
  "capabilities":{
    "schema_version":1,
    "contracts":{"fleet_snapshot":1,"cci":1,"cci_history_delta":1},
    "features":{"cci_monitor":true,"cci_history":true,"cci_history_incremental":true,"cci_test":true,"cci_config":true,"notification_center":false,"smtp":false,"events":false,"reports":false,"passive_peer":false}
  },
  "health":{"polling_running":true,"history_available":true,"clock_quality":"unknown"},
  "control":{"server_running":true,"cci_enabled":true,"client_state":"online","last_activity_at":"2026-12-13T13:44:59Z"},
  "cci":{
    "cci_id":"cci-A","profile_id":"CCI-1","profile_revision":1,"config_revision":7,
    "configured":true,"enabled":true,"running":true,"state":"online",
    "quality":"good","error_code":null,"expected_interval_s":10,"age_ms":2000,
    "measured_at":null,"last_attempt_at":"2026-12-13T13:44:57.900Z","last_success_at":"2026-12-13T13:44:58Z",
    "power_kw":53,"sign_convention":"unverified","p_regulation":false,"q_regulation":false,
    "conditions":[{"alarm_id":"cci.dso.communication","signal":"d2","active":true,"semantic_status":"unverified","notifiable":false}],
    "history":{"stream_generation":"g-A","last_sample_id":"g-A:105"}
  },
  "inverters":{"configured":5,"reachable":5,"power_expected":5,"power_fresh":4,"power_kw":41.9,"quality":"partial","oldest_power_at":"2026-12-13T13:44:52Z","newest_power_at":"2026-12-13T13:44:59Z"},
  "event_head":null
}
```

- Pubblicare una proiezione immutabile aggiornata dai cicli già presenti. Riutilizzare `monitor.snapshot()`, stato slave già in memoria, aggregazione Dashboard e LiveCache. Precaricare identità e nome all'avvio e aggiornarli al cambio configurazione. Oggi `SystemIdentityService.get_snapshot()` rilegge l'etichetta e health richiede statistiche disco. Non invocare questi percorsi completi a ogni richiesta.
- Per gli inverter aggiornare il riepilogo al termine del ciclo esistente o su invalidazione, con scadenza dei contributi anche se il poller si ferma. Copiare i dati sotto lock brevi, calcolare età e serializzare fuori dai lock. Non trattenere lock del polling durante I/O. Ogni sorgente mantiene il proprio tempo. `generated_at` non data le misure.
- Nessun accesso Modbus, file, SQLite, discovery, query di rete industriale o test dal gestore snapshot. Aggiornare le posizioni in cache solo dopo commit. Su cache fredda rispondere con stato pending e dati null. Se è indisponibile l'intera proiezione usare 503 e retry con attesa crescente. Non trasformare il fallimento di un sottosistema in indisponibilità degli altri.
- `history.last_sample_id` identifica l'ultima **riga persistita**, anche se il live è più recente. `event_head` diventerà una coppia generazione e ultima sequenza confermata. La lista delle condizioni è sintetica, limitata a quelle correnti, senza log, topologia, credenziali o eccezioni interne.

## 6. Storico incrementale proposto

Lasciare intatto `GET /api/cci/history?limit=N`. Introdurre **GET /api/cci/history/delta** solo dietro capability, per evitare di cambiare l'array esistente in un oggetto e per impedire che un client scambi una finestra legacy per una pagina. Esempio abbreviato di pagina, con due punti del payload a scopo illustrativo.

```json
{
  "schema_version":1,"installation_id":"inst-A","cci_id":"cci-A","stream_generation":"g-A",
  "first_available":100,"high_watermark":105,"has_more":true,"next_cursor":"opaque-demo-102","gap":null,
  "items":[
    {"sample_id":"g-A:101","sequence":101,"config_revision":7,"profile_revision":1,"recorded_at":"2026-12-13T13:41:58Z","acquired_at":"2026-12-13T13:41:58Z","measured_at":null,"quality":"good","values":{"r1":52.5,"d2":false}},
    {"sample_id":"g-A:102","sequence":102,"config_revision":7,"profile_revision":1,"recorded_at":"2026-12-13T13:42:58Z","acquired_at":"2026-12-13T13:42:58Z","measured_at":null,"quality":"good","values":{"r1":53,"d2":false}}
  ]
}
```

1. Prima richiesta con `cci_id`, `limit` predefinito 100, ammesso 1–500, senza cursore. Partire dalla prima riga conservata. Rendere esplicita l'eventuale perdita del prefisso, anche al primo import. Letture successive con `cursor` opaco versionato, associato a installazione, sorgente, generazione, ultima posizione esclusa e massimo del lotto. Validarlo indipendentemente dall'autorizzazione.
2. Leggere in una transazione breve la prima posizione, il massimo e al più N+1 righe con sequenza maggiore dell'ultima acquisita e minore o uguale al massimo fissato per il lotto. Ordine crescente, senza OFFSET. Il cursore di fine lotto consente di aprirne uno nuovo al poll successivo. Pagina vuota normale con `items=[]`, `has_more=false` e posizione invariata. Prima posizione null se il flusso non ha ancora righe.
3. Riutilizzare l'ID SQLite per ordinamento fisico. Per identificare lacune fra sorgenti intercalate serve una sequenza logica contigua per generazione, assegnata atomicamente al salvataggio, con vincolo univoco e indice per lettura. Non dedurre perdite dagli intervalli fra ID globali. Conservare l'ultima sequenza assegnata anche a tabella svuotata o ruotare generazione. Sequenza univoca solo nel proprio ambito.
4. La Control Room registra righe e checkpoint nella stessa transazione con chiave univoca `(installation_id, cci_id, stream_generation, sequence)`. Ripetere una pagina è innocuo. Il tempo non fa da cursore. Un cambio di generazione chiude il precedente lotto e richiede riconciliazione esplicita. Mantenere interrogabili le generazioni precedenti finché hanno righe conservate.
5. Cursore malformato → 400. Sorgente o generazione incompatibile, cursore oltre l'ultima sequenza assegnata o restore sospetto → 409, senza avanzare. Posizione espulsa → 410 se la prossima sequenza necessaria è precedente alla prima disponibile. Segnalare anche eventuali buchi interni. Registrare la lacuna in Control Room prima della ripresa esplicita dalla prima posizione utile. Distinguerla da assenza di acquisizioni e da errori di scrittura mai committati, da segnalare separatamente come salute dello storage.

**Esempio proposto di 410** per un consumatore fermo alla posizione 87.

```json
{"code":"cursor_expired","stream_generation":"g-A","first_available":100,"high_watermark":105,"gap":{"from":88,"through":99,"reason":"retention"},"resume_cursor":"opaque-demo-before-100"}
```

Non aumentare la frequenza delle scritture. Oggi viene salvato il primo ciclo, un cambio di stato, qualità o bit, oppure il primo ciclo dopo almeno 60 s. Il campione storico può rappresentare uno stato di errore con valori dell'ultimo successo. Non attribuirgli una nuova misura. Con questa politica non si ricostruiscono tutte le variazioni analogiche o di setpoint fra due righe. Le transizioni da conservare integralmente appartengono al registro eventi.

## 7. Eventi ed episodi da definire prima della Milestone 2

**Separare tre concetti.** `alarm_id` è il codice stabile di una condizione, condiviso dal dizionario. `episode_id` è l'UUID di una singola attivazione fino al rientro. `event_id` è l'UUID immutabile di una sola transizione. Chiave della condizione aperta per installazione, apparato e codice, con eventuale sottoelemento come fase o ingresso. Un nuovo guasto dopo il rientro apre un altro episodio.

Nel database principale si propone un registro di transizioni append-only con retention esplicita e una tabella di stato per le condizioni. Un solo episodio aperto per chiave, unicità di event_id e di (installation_id, event_generation, sequence). Riusare il servizio e l'accesso SQLite della timeline per pubblicare un riepilogo operatore. Evitare due sorgenti autorevoli. L'attuale cancellazione a 400 record, la deduplicazione temporale e gli ID della timeline impediscono di trattarla direttamente come giornale affidabile. Una proiezione della timeline può essere ricostruita.

**GET /api/events/delta** futuro, paginato come lo storico e ordinato per sequenza di installazione. Esempio sintetico con una condizione di comunicazione del monitor, rilevata e rientrata fra due richieste della Control Room. Non usa ingressi discreti non validati.

```json
{
  "schema_version":1,"event_generation":"ev-A","first_available":1,"high_watermark":42,"has_more":false,"next_cursor":"opaque-demo-42",
  "items":[
    {"schema_version":1,"event_id":"evt-41","episode_id":"ep-9","alarm_id":"cci.transport.offline","edge_id":"PV-DEMO","installation_id":"inst-A","device_kind":"cci","device_id":"cci-A","sequence":41,"event_generation":"ev-A","source_generation":"g-A","origin":"cci_monitor","transition":"activated","occurred_at":"2026-12-13T13:40:00Z","recorded_at":"2026-12-13T13:40:01Z","quality":"missing","config_revision":7},
    {"schema_version":1,"event_id":"evt-42","episode_id":"ep-9","alarm_id":"cci.transport.offline","edge_id":"PV-DEMO","installation_id":"inst-A","device_kind":"cci","device_id":"cci-A","sequence":42,"event_generation":"ev-A","source_generation":"g-A","origin":"cci_monitor","transition":"cleared","occurred_at":"2026-12-13T13:40:25Z","recorded_at":"2026-12-13T13:40:26Z","quality":"good","config_revision":7}
  ]
}
```

- L'Edge confronta la condizione con lo stato persistito. Nella stessa transazione aggiorna episodio e ultimo stato, assegna sequenza e registra l'evento. Una ripetizione del medesimo stato è idempotente. Il riavvio ricarica gli episodi aperti prima di accettare nuove transizioni. Un cambio di processo non crea una nuova generazione.
- L'assenza di dati conserva l'episodio di processo come sconosciuto. La perdita del collegamento può aprire un episodio distinto di trasporto dopo la tolleranza. Il suo rientro non chiude gli altri. Chiudere una condizione di processo solo su osservazione valida, semanticamente ammessa e coerente con la sorgente. Interruzione amministrativa e sostituzione non sono rientri.
- `occurred_at` è l'istante di rilevamento qualificato dall'Edge se non è disponibile il tempo dell'apparato. `recorded_at` è il tempo di registrazione. Conservare l'origine temporale e, se presente, il riferimento al campione. Non forzare un campione storico per ogni evento. Un crash prima del commit può far perdere una transizione fisica mai registrata. Non promettere il recupero di eventi non osservati.
- Gli episodi aperti sopravvivono alla rotazione del registro. Per il recupero concordare una finestra di indisponibilità e un volume di picco. Oltre retention, dichiarare la lacuna e riconciliare gli aperti con una fotografia coerente alla stessa posizione. Una fotografia da sola non recupera episodi già conclusi. La lettura non cancella eventi e il cursore è per consumatore.

## 8. Responsabilità e consegna futura

| Categoria | Titolare predefinito | Vincolo |
|---|---|---|
| CCI, inverter, impianto e diagnostica locale | Edge | Opera anche se la Control Room è irraggiungibile. |
| Edge non visibile, incidenti condivisi, escalation e report centralizzati | Control Room | Perdita di visibilità distinta da CCI offline. Correlare eventi di origine senza replicarne l'invio locale. |
| Categoria delegata | Un solo titolare per ambito e periodo | Politica esplicita versionata, applicazione confermata, punto di passaggio concordato. Nessuna delega implicita durante partizioni. |

La delega richiede un accordo sul confine di sequenza e sugli episodi già aperti. Proposta iniziale, mantenere il titolare dell'attivazione fino al rientro. Una decisione durevole per `event_id + policy_id + canale + destinatario logico + scopo`. Salvare `decision_id`, titolare e revisione della regola al primo calcolo. I retry conservano tale identità e hanno un `attempt_id` distinto. Imporre unicità applicativa e, in futuro, scrivere l'intenzione di consegna nella transazione di decisione. Un esito SMTP incerto può lasciare un duplicato esterno, quindi distinguere confermato, fallito e indeterminato. Non promettere consegna esattamente una volta.

Le credenziali locali restano in un deposito protetto sul dispositivo, con accesso minimo, rotazione e backup separato dai dati esportabili. Niente segreti restituiti alla UI o alla Control Room. In futuro esporre soltanto stato, ultimo tentativo, ultimo successo, esito, errore codificato e profondità coda. Nessun indirizzo di destinatario, corpo, token, password o eccezione completa. In alpha.3 il servizio non esiste. Non introdurre ora endpoint fittizi, code, SMTP o scheduler.

## 9. Predisposizione passiva al commissioning

| Evidenza già disponibile | Limite e possibile uso futuro |
|---|---|
| `GET /api/system/network-interfaces`, `GET /api/system/network-config` | Ethernet, indirizzamento, gateway e ruoli `unassigned`, `cci`, `internet_inverter`. Una subnet o un ruolo suggerisce un collegamento. Non dimostra la topologia industriale. Evitare di interrogare il gestore di rete nel percorso snapshot. |
| `GET /api/devices`, `GET /api/catalog/models`, resolver profili e runtime health | Marca, modello, protocollo, trasporto, unità, gateway, gruppi e linee seriali, inclusi RTU su TCP. Raggruppare apparati dietro lo stesso endpoint. Evidenze da configurazione distinte da risposte effettive e dalla validazione sul sito. |
| Stato del bridge, configurazione CCI, letture e test esistenti | Il successo del test è una prova temporanea di comunicazione. Oggi non esiste una catena persistita di approvazione e validazione del sito. Non riutilizzare i dettagli di connessione come chiavi fisiche. |
| Server Modbus Guardian | `get_cci_connection_snapshot()` offre numero connessioni e ultimi tempi di connessione, distacco e attività aggregati. Nessun IP associato a una richiesta. |

**Fattibilità del peer.** In `services/modbus_tcp_slave_service.py` i callback correnti ricevono un booleano di connessione oppure direzione e byte del pacchetto. Non consentono di ricostruire il peer per sessione. In futuro, solo previa autorizzazione, un osservatore passivo esterno al server nel corretto namespace di rete potrebbe campionare connessioni già stabilite sulla porta configurata. Non occorrono nuove connessioni né ispezione dei contenuti. La presenza di un socket prova al massimo un collegamento TCP. Per attribuire un'interrogazione Modbus a una sessione serve un'evidenza applicativa correlata oggi assente. **In questa fase nessuna modifica al server, nessuna osservazione aggiuntiva.**

Per ogni osservazione futura conservare tipo, indirizzo visibile, porta locale, interfaccia se nota, `observed_at`, `last_seen_at`, provenienza, scadenza, confidenza e stato della conferma. NAT, proxy, container, più client e sessioni brevi limitano l'affidabilità. Non fondere un timestamp aggregato con un solo IP, non presumere simmetria fra client e server, non attivare test o scritture da un indizio. Esposizione della topologia limitata ai ruoli autorizzati.

Percorso futuro esplicito, con possibilità di rifiuto e ritorno alla fase precedente.

1. **Osservato** tramite evidenza datata.
2. **Riconosciuto** con identificazione corroborata.
3. **Profilo candidato** con versione e motivazione.
4. **Profilo validato** con verifica di unità, offset, ordine, segno e condizioni per sito.
5. **Configurazione suggerita** con differenze rispetto alla revisione corrente.
6. **Approvata** da un soggetto autorizzato per il destinatario esatto.
7. **Applicata** con revisione risultante, audit e rollback.
8. **Commissioning completato** dopo riscontro operativo.

La futura Plant Knowledge Base centrale può ricevere solo evidenze approvate, versione di profilo, caratteristiche tecniche minimizzate, esiti e contesto di validità. Non trasformare un successo su un sito in una conferma universale. Nessuna scansione, discovery o automazione di configurazione in questa proposta.

## 10. Confini di sicurezza

| Classe | Esempi | Regole proposte |
|---|---|---|
| Consultazione passiva | Snapshot, stato, storico, eventi | Identità di servizio verificata e permesso di lettura per installazione. Rate limit, campi minimi, divieto di I/O industriale. Lettura configurazione completa separata perché rivela la rete. |
| Test attivo in lettura | `POST /api/cci/test` | Richiesta esplicita, permesso tecnico distinto, destinazione consentita, timeout e tentativi limitati, audit. Il lock esistente serializza i test fra loro. Non usare il test come healthcheck. |
| Configurazione | `PUT /api/cci/config`, futura delega | Autenticazione, autorizzazione granulare, associazione `edge_id + installation_id + plant_id`, revisione attesa, chiave di idempotenza, audit e rollback verificabile. Nessuna scrittura Modbus CCI. |
| Controllo e rete | Server, setpoint, inverter, HSM, modifiche Ethernet | Esclusi dal contratto di supervisione e dal token di sola lettura. |

L'attuale router CCI non verifica ruoli, destinatario o revisione. Il test accetta un IP e una porta configurabili. Non considerare CORS, rete privata o flag di supporto come autorizzazione. Prima di abilitare test o modifiche dalla Control Room concordare autenticazione del canale, limitazione delle destinazioni e tracciabilità. Nessun segreto nel frontend. Conservare attore, request ID, oggetto, esito e revisioni con differenze sanitizzate. Respinta su destinatario errato, permesso assente o revisione non corrente prima di ogni effetto. Per una futura scrittura condizionale usare `If-Match` e 412 in caso di conflitto, 428 se manca la precondizione. Non rendere improvvisamente obbligatori nuovi header sulla PUT legacy. Isolare la futura rotta amministrativa e impedirne l'aggiramento tramite la rotta locale.

## 11. IOT2050, costi e rischi

| Aspetto | Stima o dato | Misura di contenimento |
|---|---|---|
| Rete | Obiettivo preliminare 4 KiB per snapshot. A 15 s, 5.760 risposte al giorno, circa 22,5 MiB per Edge al giorno e 2,2 GiB per 100 Edge, esclusi protocolli e storico. | Misurare il payload reale. Distribuire i poll nel tempo, limitare concorrenza e applicare backoff. Dizionari e configurazione fuori dal percorso ricorrente. |
| CPU e RAM | L'aggregazione inverter è lineare nel numero di dispositivi. Una pagina da 500 campioni può essere molto più pesante di una fotografia. | Proiezione precalcolata, pagine piccole e limite in byte da misurare. Nessuna copia dell'intera finestra. Verificare CPU, RSS, p95 API e ritardi di polling sul modello 2 GB. |
| Storico | 10.080 righe globali CCI. A una riga al minuto circa sette giorni. Nel caso limite di una variazione ogni 2 s circa 5 h 36 min, trascurando i tempi di acquisizione. Il test locale precedente ha misurato circa 41 MB con payload di prova. | Nessun aumento automatico di retention. La finestra temporale effettiva dipende da frequenza ed eventi. Segnalare le lacune e monitorare la prima posizione. |
| SQLite e memoria flash | Lo storico CCI condivide il file con la potenza. `_prune_to_size_locked` considera l'occupazione del file e cancella righe da `power_history_samples`. Un aumento dei payload CCI può ridurre lo spazio per le misure inverter. | Misurare separatamente dati, indici, WAL e spazio libero. Transazioni brevi. Non salvare gli accessi allo snapshot o un heartbeat per ogni ciclo. Conservare gli episodi aperti nel DB principale. |
| Continuità | Backup non coordinati dei due database, rigenerazione del DB storico, orologio errato, assenza prolungata della Control Room, disco pieno. | Riconciliare generazioni e posizioni confermate, registrare incertezza, verificare backup e recupero. Non confermare una posizione oltre l'ultimo commit. Un errore di persistenza non deve fermare il controllo. |

Le stime sono obiettivi di progetto o risultati storici documentati, non benchmark della futura implementazione. Dimensionare il registro eventi dopo aver concordato indisponibilità massima, picco di transizioni e budget disco. A titolo di criterio, capacità minima in eventi pari a tasso di picco sostenibile per finestra di recupero, più margine. Un registro finito non offre recupero illimitato.

## 12. Piano minimo e decisioni da approvare

| Ordine | Risultato da concordare o realizzare successivamente | Criterio di accettazione |
|---|---|---|
| 0 · adesso | Edge e Control Room approvano terminologia, chiavi, schema, errori, sicurezza e responsabilità. | Esempi condivisi, regole di fallback e casi di restore concordati. Solo documentazione. |
| 1 · dopo accordo | Formalizzare identità, revisioni, generazioni, tempi e validazione per segnale. Progettare migrazione additiva, backup e ritorno alla versione precedente. | Test di cambio endpoint, profilo, apparato a IP invariato, clone, reinstallazione, riavvio e restore. Nessuna fusione implicita di serie. |
| 2 · integrazione passiva | Manifest su health, snapshot compatto dalla cache e cursore storico quando richiesto. Attivare ciascun flag solo alla disponibilità reale. | Edge legacy gestito senza sonde ripetute. Zero nuove letture industriali e zero scritture per snapshot. Stessa lettura paginata ripetibile, test di retention durante la scansione, 409 e 410. |
| 3 · prima delle notifiche | Stato durevole degli episodi, transizioni e responsabilità di consegna. L'API eventi può essere introdotta per consumo centrale in un secondo passo. | Episodio completo tra due poll recuperato una sola volta, restart con episodio aperto, interruzione senza falso rientro, nessuna decisione per bit non validati. |
| 4 · Milestone 2 distinta | Solo con nuovo mandato, motore locale e consegna, controllo delle deleghe e diagnostica sanitizzata. | Prove offline, duplicati, cambi di titolare, esiti incerti e assenza di credenziali esposte. |

**Punti aperti per la sessione congiunta**

1. Chi assegna `plant_id` e `installation_id` quando il primo avvio è isolato, e quale prova di continuità autorizza la riassociazione dopo restore?
2. Quale revisione del dizionario CCI adottare, chi valida i singoli segnali e quali soglie definiscono una misura inverter fresca e confrontabile?
3. Quali frequenze, volumi, finestra di recupero e risorse concordare per snapshot, campioni ed eventi?
4. Quale identità di servizio e quale perimetro di autorizzazione applicare alle API passive, ai test e alle eventuali modifiche remote?
5. Quali categorie possono essere delegate e come confermare il passaggio senza sovrapposizioni di consegna?

**Confine della decisione.** Prima della Milestone 2 sono indispensabili le regole di identità, semantica, episodi, responsabilità e accesso. Lo storico incrementale completo, la raccolta passiva dei peer e la Knowledge Base non bloccano le notifiche locali. Nessuna delle proposte è un'autorizzazione a sviluppare o distribuire questi servizi.

Riferimenti di progetto disponibili nel tag analizzato · [specifica](https://github.com/CTApv/CCI_Edge/blob/5353076b99e07c6c259b7fc2ad52601d9ba6cbc1/docs/RELEASE_1.7.0_SPEC.md) · [avanzamento e precedenti prove di campo](https://github.com/CTApv/CCI_Edge/blob/5353076b99e07c6c259b7fc2ad52601d9ba6cbc1/docs/RELEASE_1.7.0_PROGRESS.md).
