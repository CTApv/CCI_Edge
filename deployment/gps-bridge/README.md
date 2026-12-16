# PV Guardian · Posizione GNSS su richiesta

Il servizio gira sul sistema Linux dell’IOT2050, separato dai container. Richiede Python 3.7 o successivo, systemd, Tailscale con interfaccia tailscale0 e raggiungibilità LAN di 10.56.69.2 sulla porta TCP 2947. Usa solo la libreria standard. L’avvio e i controlli di servizio non interrogano l’antenna.

## Prima installazione

Confermare che il backend Control Room esca con l’IPv4 Tailscale **100.120.132.11**. È il valore iniziale ricavato dal riferimento al server amministrativo. Per un indirizzo diverso impostare `CONTROL_ROOM_IP=100.x.y.z` nel file host `/etc/pv-edge-manager/gps-bridge.env` con il vero IP prima di avviare il servizio. Il file è facoltativo. Limitare anche nelle regole della tailnet la porta TCP 5000 degli Edge al solo backend autorizzato.

Copiare la cartella sul gateway, verificare lo stato dei servizi e il backup del dispositivo. Dalla cartella eseguire come root sul sistema host

```sh
systemctl is-active tailscaled.service
tailscale ip -4
ss -ltn 'sport = :5000'
python3 -B test_gps_bridge.py -v
sh install.sh
systemctl is-active gps-bridge.service
ss -ltn 'sport = :5000'
```

L’installatore si ferma se la destinazione esiste già. Non modifica Docker, firewall o Tailscale. L’unità si avvia anche ai boot successivi. Se l’interfaccia tarda a ricevere un IPv4, systemd ritenta l’avvio ogni 5 secondi. Dopo un cambio di IP o una modifica del file di ambiente eseguire `systemctl restart gps-bridge.service`. Il kernel deve consentire SO_BINDTODEVICE senza privilegi aggiuntivi. Se l’interfaccia manca o il bind fallisce il servizio resta indisponibile. Consultare `journalctl -u gps-bridge.service -n 40 --no-pager`.

## Contratto con la Control Room

Eseguire dal backend autorizzato sostituendo IP_TAILSCALE_IOT con l’IPv4 Tailscale del nodo

```sh
curl -i --max-time 10 http://IP_TAILSCALE_IOT:5000/posizione
```

- HTTP 200, `text/plain; charset=utf-8`, solo latitudine e longitudine in gradi decimali, per esempio `36.847002333, 14.501458167`. Il primo TPV con numeri validi e nei limiti geografici chiude subito il socket. Se presente, mode deve essere 2 o 3.
- HTTP 504 con lo stesso tipo di contenuto e una descrizione in caso di errore, assenza di fix o attesa eccessiva. Il limite complessivo comprende coda, connessione (massimo 3 s) e letture (massimo 2 s per ricezione). Il bridge riserva 100 ms dei 5 s per rispondere.
- Il listener è vincolato sia all’IP Tailscale locale sia a tailscale0. Un altro IP sorgente viene disconnesso prima di servire HTTP. Nessuna fiducia negli header di proxy. La richiesta deve partire dal backend della Control Room, anche per il pulsante manuale.
- Nessuna cache, registrazione di coordinate o lettura periodica sull’Edge. Ogni richiesta ammessa apre un collegamento nuovo, uno alla volta. La Control Room gestisce il timeout HTTP di 10 secondi, l’intervallo di polling, la validazione e la conservazione dell’ultimo dato valido in caso di errore.

## Rimozione della prima installazione

Fermare il servizio e spostare i soli file installati in una cartella di ripristino. La configurazione facoltativa rimane al suo posto.

```sh
set -eu
save=$(mktemp -d /root/gps-bridge-backup.XXXXXXXX)
systemctl disable --now gps-bridge.service
mv /etc/systemd/system/gps-bridge.service "$save/"
mv /opt/pv-guardian-gps "$save/"
systemctl daemon-reload
```
