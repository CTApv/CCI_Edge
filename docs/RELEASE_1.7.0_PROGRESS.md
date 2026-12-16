# Milestone CCI · v1.7.0-alpha.6 · 16 dicembre 2026

Implementazione integrata su v1.6.18. Collaudo parziale in lettura su impianti. Nessun aggiornamento in produzione o scrittura Modbus. La versione di sviluppo è impostata nell'esempio backend e nel collaudo locale tramite PV_EDGE_MANAGER_VERSION. Restano invariati i metadati delle immagini esistenti.

## Profilo e architettura

- backend/app/services/cci_profile.py traduce Sheet1 in CCI-1. FC04 da 0 per 41 registri. Watchdog uint16 0–100, poi 20 float IEEE754 nelle unità del foglio, senza scaling aggiuntivo. Misure PDC agli indirizzi dispari 1–31, setpoint P e Q relativi e assoluti a 33/35/37/39. Per i primi tre la colonna C indica 5/6/7 ma la descrizione e la colonna F indicano lettura FC04. Nessuna funzione di scrittura. CDAB predefinito per riscontro sul campo, ordine modificabile. Valori non finiti esposti come null.
- FC02 da 1 per 19 bit, indirizzo iniziale configurabile a 0. d8 e d9 riservati esclusi. La mappa non definisce severità, codici allarme, stato operativo globale o identità firmware. d2–d6 a falso sono anomalie derivate dai segnali OK. IEC61850, DG e funzioni PF2/PF3 restano stati. Non dedurre guasti da una funzione inattiva.
- backend/app/services/cci_monitor.py usa un thread dedicato gestito da app/main.py, un client TCP per tentativo e due letture per ciclo. Attesa predefinita 10 s dopo il ciclo, timeout 2 s, 1 tentativo, offline dopo 30 s dal primo ciclo fallito. Uno scambio incompleto invalida il ciclo. Cache con ultimo valido e qualità, nessun rientro su errore. Al riavvio recupera l'ultimo campione come obsoleto se la sorgente coincide. Ogni modifica alla configurazione azzera la cache corrente.
- SQLite aggiuntivo nei due database esistenti. cci_config nel principale, cci_samples nel database storico tramite power_history_service.py. Salva al cambio di stato, qualità o bit e al primo ciclo dopo 60 s. Massimo 10.080 righe, meno di sette giorni se le transizioni sono frequenti. Conservare entrambi i database nei backup. Il provisioning senza configurazione lascia la funzione spenta. Per rollback ripristinare la build precedente secondo DEPLOY_RUNBOOK, che ignora le tabelle aggiunte. Non eliminare le tabelle.
- backend/app/api/routes_cci.py espone GET/PUT /api/cci/config, POST /api/cci/test senza salvataggio, GET /api/cci/status e GET /api/cci/history?limit=180 (massimo 1440, recenti prima). /api/system/health aggiunge cci_monitor. Stesso perimetro di accesso delle API Edge esistenti. Nessuna nuova autenticazione per ruolo. Limitare configurazione e test agli amministratori a livello di accesso di rete o proxy prima di esporli fuori dalla rete fidata.
- frontend/src/components/Cci.tsx e Cci.css, App.tsx, settingsSections.ts, api.ts e SystemHealthDrawer.tsx. Card Monitoraggio e notifiche, preferenza sfondo locale, indicatore separato dal controllo, supervisione, grafici e tabella dei campioni. dashboard_service.py aggiunge oldest_power_at a /api/dashboard/summary solo con copertura completa. Differenza PDC meno inverter solo con d4 attivo e dati entro 30 s. Verificare orologi e segno. Nessuna azione di controllo.

## Riscontri di campo

Tre CCI con risposte FC04 e FC02, porta 502 e Unit ID 1. Ordine CDAB confermato da frequenza e setpoint. Entrambi gli offset discreti rispondono con sequenze traslate. Validare il primo bit con un operatore sul quadro.

## Verifiche

- Backend con ambiente virtuale del repository e pymodbus 3.12.1. 559 test superati e compileall riuscito. Sei test CCI in backend/tests/test_cci_monitor.py con server TCP simulato, fixture CDAB, ordini alternativi, dati invalidi, timeout, recupero, persistenza e riavvio.
- Build npm riuscita. Controlli SINVERT di presentazione, routing, RA1 e profili superati. Compose production, pilot-ghcr e test SINVERT validati con config --quiet.
- Chrome con backend temporaneo, slave Guardian attivo in loopback e simulatore CCI. Confronto visivo Operatore prima/dopo a 1440×940, corretta sovrapposizione del badge. Configurazione, test, salvataggio, anomalia simulata e apertura dei quattro grafici in Pro, Lite e Operatore. Dialogo a 390×844 senza overflow orizzontale. Database senza inverter reali.
- Prova locale di 100 cicli, 200 richieste, circa 1,4 ms CPU per ciclo incluso simulatore. 10.081 inserimenti di test, 10.080 mantenuti, circa 41 MB. Questi dati non misurano il carico ARM.

## Collaudo ARM64

Su un gateway in servizio, dopo il backup verificato di entrambi i database, il backend candidato è stato eseguito in un contenitore temporaneo con dati separati. Il CCI reale ha chiuso la connessione prima della risposta FC04 in nove cicli a intervalli di 15 s. Dopo 30 s lo stato è passato da stale a offline con qualità missing, nessuna misura sintetica e storico disponibile. Il polling di produzione e il collegamento inverso sono rimasti attivi, con cinque inverter online ai controlli. I contenitori temporanei sono stati rimossi.

Con un simulatore in un secondo contenitore senza rete esterna, la sequenza online, stale, offline e online è stata registrata correttamente. L'anomalia è rimasta attiva fino alla lettura valida di rientro. Il collaudo continuativo del CCI reale rimane aperto.

## Interfaccia di alpha.2

La panoramica mostra potenze e frequenza, misure per fase, stati, anomalie, regolazione e confronto con gli inverter senza sezioni richiudibili. Lo storico carica fino a 120 campioni soltanto all'apertura e filtra la sorgente corrente. Chiudendo la vista si interrompe la richiesta ancora in corso e si rilascia lo stato della tabella. Rimosso il download JSON lato browser. Conservazione SQLite e API invariate.

Verifica locale con Chrome e simulatore, dati di esempio per la panoramica e 120 campioni sintetici per i grafici. Controllati configurazione, test, salvataggio, tre modalità della dashboard, perdita di comunicazione, assenza di esportazione e larghezze da 320 a 1440 px. Nessun aggiornamento in campo per questa revisione.

## Interfaccia di alpha.3

Terza card CCI in modalità Operatore. Il verde indica la connessione attiva, la campanella conta le segnalazioni e i dettagli appaiono in apertura del popup. In Lite e Pro resta il pulsante compatto. Il modulo suggerisce 10.56.69.1 quando manca un IP salvato. Nessuna attivazione automatica.

Prove locali con simulatore e Chrome da 320 a 1920 px. Verificati stato online con anomalia, perdita di connessione, rientro, IP iniziale e conservazione di un indirizzo personalizzato.

## Milestone 2 · Centro notifiche locale

Accesso diretto senza password dedicata da alpha.5. Prerelease per collaudo, disattivata per impostazione iniziale. Vedere [configurazione e limiti](NOTIFICATION_CENTER.md). Il contratto Control Room rimane invariato.

## Alpha.6 · Posizione GNSS

Bridge GPSD integrato nel backend Docker. Il [contratto con la Control Room](../deployment/docker/GPS_BRIDGE.md) descrive accesso, timeout e configurazione del deploy. Verificato con simulatore in rete isolata. Rimane il collaudo dalla Control Room verso un Edge con antenna reale.

## Checklist prima del rilascio stabile

- [ ] Confermare abilitazione server, porta e Unit ID. Confrontare in sola lettura watchdog, frequenza, segno, potenze e setpoint con HMI. Riscontrare d1, d2, d4, d7 e regolazioni per scegliere offset.
- [ ] In finestra concordata, controllare servizi, backup consistente di configurazione e storico, rollback disponibile. Installare solo sul dispositivo di prova autorizzato. Verificare ripristino e disabilitazione iniziale.
- [ ] Verificare accessi amministrativi, coesistenza continuativa con inverter, slave e HSM, latenza API, CPU, RAM e crescita disco su IOT2050. Osservare comandi esistenti senza inviarne. Riprodurre perdita e rientro solo in simulazione.
- [ ] Prima dell’attivazione in campo confermare la semantica dei segnali OK con il fornitore. Usare edge_id più device_id (impronta di endpoint e profilo) e alarms[].id, source, active, since, cleared, description, quality. Un cambio di endpoint o decodifica cambia l'identità. Considerare i buchi di acquisizione nella durata. Non notificare automaticamente false transizioni o disallineamenti.
