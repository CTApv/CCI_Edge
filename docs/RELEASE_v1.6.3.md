# PV Guardian v1.6.3 ? Santerno SUNWAY TG/TG TE su Modbus TCP

Aggiunto il supporto nativo Modbus TCP per Santerno SUNWAY TG e SUNWAY TG TE. I modelli sono ora selezionabili nel catalogo anche con protocollo modbus_tcp e trasporto tcp, porta predefinita 502 e Unit ID configurabile. Il supporto seriale Modbus RTU esistente resta disponibile.

La mappa di telemetria e i comandi usano gli stessi registri del profilo seriale. Verificate sul campo identificazione e letture su cinque endpoint TCP; la modulazione fisica non e stata collaudata. I registri di attuazione GPC richiedono verifica per firmware/sito.

Per configurazione, compatibilita e rimozione di eventuali override locali precedenti: [SANTERNO_SUNWAY_TG.md](SANTERNO_SUNWAY_TG.md).

Immagini private GHCR linux/arm64:

- ghcr.io/ctapv/pv-guardian-edge-backend:v1.6.3
- ghcr.io/ctapv/pv-guardian-edge-web:v1.6.3

Installazione secondo deployment/docker/deploy-compose-release.sh e docs/DEPLOY_RUNBOOK.md. Nessun aggiornamento automatico dei device viene eseguito dalla pubblicazione.

Validazione: 491 test backend superati con pymodbus 3.12.1, compilazione Python, build frontend, controlli SINVERT e configurazioni Compose production/pilot.
