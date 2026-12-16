# PV Guardian · Posizione GNSS via FastAPI

Dalla v1.8.1 la Control Room usa [GET /api/gps/position](../../docs/CONTROL_ROOM_GPS_v1.8.1.md) sullo stesso indirizzo delle altre API Edge. La porta 5000 e il controllo dell’IP sorgente sono stati rimossi. Chiunque raggiunga le API può leggere le coordinate. Limitare l’accesso agli operatori e ai sistemi autorizzati tramite rete di gestione, firewall e regole Tailscale.

Distribuire immagini e Compose della stessa release. Le precedenti variabili PV_EDGE_MANAGER_GPS_IP e PV_EDGE_MANAGER_GPS_CONTROL_ROOM_IP sono ignorate. Il caricamento della configurazione v1.8.0 conserva abilitazione, IP privato e porta GPSD, ignorando il vecchio campo control_room. Le nuove installazioni hanno GPS abilitato di default su 10.56.69.2 TCP 2947.

In **Impostazioni → Monitoraggio e notifiche → Configura GPS** salvare i parametri e selezionare **Test acquisizione GPS**. La prova locale usa POST /api/gps/test e mostra le coordinate senza salvarle. Lo stesso lock serializza le richieste della Control Room e i test locali. Ogni lettura ha un budget di 4,9 secondi inclusa l’attesa del lock, con timeout di connessione di 3 secondi e di ricezione di 2 secondi. Nessun polling o storico GPS sull’Edge.

Per il collaudo eseguire il test dal backend della Control Room, verificare la risposta JSON e controllare con `docker port pv-guardian-backend` che la vecchia porta sia assente. Per tornare alla versione precedente ripristinare insieme configurazione, immagini e Compose dal backup.
