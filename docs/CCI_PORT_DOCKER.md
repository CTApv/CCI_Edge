# Cambio porta CCI su Docker

Il deploy standard Linux usa /opt/pv-edge-manager-docker/current e /etc/pv-edge-manager/compose.env. Lo script deploy-compose-release.sh della nuova versione installa sul gateway il servizio systemd pv-guardian-cci-port.service. La sola sostituzione delle immagini non installa il servizio. Il backend deve usare il nuovo Compose e il frontend la nuova configurazione Nginx. Se l'installazione non include il gestore, la pagina segnala che l'operazione non è disponibile.

## Procedura

1. Programmare una breve interruzione della comunicazione CCI, del polling e della regolazione. Il cambio ricrea il backend. Le impostazioni del dispositivo CCI remoto rimangono invariate.
2. In una sessione amministrativa autorizzata sul gateway leggere il codice locale con `cat /etc/pv-edge-manager/cci-port.token`. Il servizio genera un codice casuale al primo avvio. Conservarlo in un gestore di segreti. Non copiarlo nel codice, in ticket o nei log. Usare il pannello attraverso un canale protetto.
3. Nelle impostazioni dello slave CCI salvare o annullare eventuali altre modifiche. Aprire **Cambia porta Docker**. Specificare la nuova porta, inserire il codice e confermare **Applica e verifica porta**. Sono accettate 502 e le porte da 1024 a 65535 salvo 8000, riservata all'API interna. La 502 richiede che nessun altro servizio usi lo stesso indirizzo e porta.
4. Attendere la verifica sul gateway. Se la pagina perde temporaneamente il backend, attendere il riavvio e riaprire le impostazioni. L'esito dell'ultima operazione è persistente e datato.
5. Allineare il client remoto e controllare il suo stato e le letture effettive. La richiesta FC04 locale è una prova di risposta del listener e può comparire nello storico come un collegamento transitorio. Se lo slave è disabilitato la verifica riguarda solo la pubblicazione Docker.

## Funzionamento

Il browser invia solo la porta, il bind atteso e il codice al percorso POST /api/fleet-control/docker-cci-port. GET sullo stesso percorso restituisce lo stato. Il backend comunica tramite il socket Unix dedicato in /run/pv-guardian-cci. Non riceve il socket Docker. Il servizio host conserva l'eventuale IP di bind e imposta la stessa porta interna ed esterna. Il valore scelto viene salvato in compose.env e prevale sulle precedenti impostazioni SQLite. La chiave PV_EDGE_MANAGER_MODBUS_TCP_SLAVE_EXPLICIT impedisce che una futura migrazione automatica riporti una 15020 esplicitamente selezionata a 10502.

La procedura verifica la disponibilità sul sistema host, crea /etc/pv-edge-manager/compose.env.cci-backup e sostituisce atomicamente compose.env. Ricrea soltanto il backend con le immagini locali, controlla il mapping tramite Docker inspect, la configurazione runtime e la risposta FC04 sullo Unit ID attivo. Un errore dopo la sostituzione avvia il rollback e la verifica della precedente pubblicazione. Il lock è condiviso con il deploy standard.

## Diagnostica

- `systemctl status pv-guardian-cci-port.service`
- `journalctl -u pv-guardian-cci-port.service`
- `docker port pv-guardian-backend`
- `cat /etc/pv-edge-manager/cci-port-state.json`

In caso di interruzione dell'host durante il cambio, confrontare il bind in compose.env, il backup dell'ultima operazione e la pubblicazione effettiva prima di un nuovo tentativo. I progetti pilota usano un percorso socket distinto e non amministrano il backend di produzione.
