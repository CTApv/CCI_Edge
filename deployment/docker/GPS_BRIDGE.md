# PV Guardian · Posizione GNSS su richiesta

Il bridge fa parte del processo Python nel container backend. Il ciclo di vita FastAPI avvia e arresta il listener HTTP multithread. L’antenna viene interrogata solo da una richiesta autorizzata. Il listener usa la porta 5000 dedicata. L’API sulla porta 8000 e il frontend web non espongono la posizione.

## Configurazione operatore dalla v1.8.0

In **Impostazioni → Monitoraggio e notifiche → Configura GPS** abilitare o sospendere il servizio e impostare IP privato e porta dell’antenna e l’IPv4 Tailscale della Control Room. Il GPS è abilitato alla prima installazione. Salva applica subito i valori e li conserva nella tabella SQLite gps_config. Se disabilitato il listener viene chiuso e il test locale è sospeso. Un valore salvato dalla UI ha precedenza sul valore iniziale della Control Room nel file di ambiente.

Lo stato del servizio indica se la porta è in ascolto. **Test acquisizione GPS** interroga l’antenna una volta con i parametri salvati e mostra il risultato nel popup. È possibile provare l’antenna anche quando manca l’IP Tailscale dell’Edge. Il test locale non interroga il backend della Control Room né aggiorna il catalogo. Il risultato non viene memorizzato dall’Edge.

L’API operatore espone GET e PUT /api/gps/config e POST /api/gps/test. Chi ha accesso all’interfaccia di gestione può cambiare il peer autorizzato e leggere la posizione con una prova esplicita. Limitare la rete di gestione agli operatori autorizzati.

## Configurazione Docker

Distribuire insieme immagine backend, Compose e script di deploy della stessa revisione. Nel progetto di produzione `pv-guardian-edge`, `deploy-compose-release.sh` legge l’IPv4 di `tailscale0` sull’host e lo registra in `compose.env` come `PV_EDGE_MANAGER_GPS_IP`. L’aggiornamento della sola immagine con un vecchio Compose non pubblica la porta.

Con Compose manuale configurare nel file passato a `--env-file` le seguenti variabili.

- `PV_EDGE_MANAGER_GPS_IP` deve essere l’IPv4 del nodo indicato da `tailscale ip -4`. Docker pubblica TCP 5000 solo su quell’indirizzo. Senza indirizzo il listener è spento e Compose riserva solo una porta effimera di loopback. Il progetto pilot non attiva automaticamente il bridge.
- `PV_EDGE_MANAGER_GPS_CONTROL_ROOM_IP` è il solo IPv4 sorgente autorizzato. Il valore iniziale `100.120.132.11` deriva dall’host amministrativo indicato nel repository. Confermare che corrisponda all’uscita del backend Control Room. Il frontend deve passare dal proprio backend. Non vengono accettati indirizzi dichiarati negli header HTTP.

Verificare che la porta sia libera e che le regole della tailnet consentano l’accesso solo alla Control Room. Nel container il listener usa 0.0.0.0 sulla rete Docker privata. Il vincolo sull’IP esterno è applicato dal port mapping dell’host. Il peer TCP deve mantenere l’IP originale, altrimenti il bridge rifiuta la connessione. Se cambia l’IPv4 del nodo aggiornare Compose e ricreare il backend nella finestra di manutenzione prevista. La procedura di rollback è quella della release Docker.

## Collaudo

Dopo il deploy verificare la pubblicazione con `docker port pv-guardian-backend 5000/tcp`. Dalla Control Room sostituire IP_TAILSCALE_IOT con l’indirizzo del gateway.

```sh
curl -i --max-time 10 http://IP_TAILSCALE_IOT:5000/posizione
```

- HTTP 200, `text/plain; charset=utf-8`, solo latitudine e longitudine in gradi decimali, per esempio `36.847002333, 14.501458167`. La lettura GPSD (predefinita su 10.56.69.2 TCP 2947) termina al primo TPV con numeri nei limiti geografici. Se presente, mode deve essere 2 o 3.
- HTTP 504 con testo descrittivo per errore, assenza di fix o attesa eccessiva. Il limite complessivo comprende attesa del lock, connessione (massimo 3 s) e letture (massimo 2 s per ricezione). Il bridge riserva 100 ms dei 5 s per rispondere.
- Nessuna cache, registrazione di coordinate o lettura periodica sull’Edge. La Control Room gestisce il timeout HTTP di 10 secondi, l’intervallo di polling, la validazione e la conservazione dell’ultimo dato valido in caso di errore.

Le prove automatiche in `backend/tests/test_gps_bridge.py` usano solo loopback e un simulatore GPSD.
