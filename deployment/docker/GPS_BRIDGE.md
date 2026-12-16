# PV Guardian · Posizione GNSS via FastAPI

Dalla v1.8.1 la Control Room usa [GET /api/gps/position](../../docs/CONTROL_ROOM_GPS_v1.8.1.md) sullo stesso indirizzo delle altre API Edge. La porta 5000 e il controllo dell’IP sorgente sono stati rimossi. Chiunque raggiunga le API può leggere le coordinate. Limitare l’accesso agli operatori e ai sistemi autorizzati tramite rete di gestione, firewall e regole Tailscale.

Distribuire immagini e Compose della stessa release. Le precedenti variabili PV_EDGE_MANAGER_GPS_IP e PV_EDGE_MANAGER_GPS_CONTROL_ROOM_IP sono ignorate. Il caricamento della configurazione v1.8.0 conserva abilitazione, IP privato e porta GPSD, ignorando il vecchio campo control_room. Le nuove installazioni hanno GPS abilitato di default su 10.56.69.2 TCP 2947.

In **Impostazioni → Monitoraggio e notifiche → Configura GPS** salvare i parametri e selezionare **Test acquisizione GPS**. La prova locale usa POST /api/gps/test e mostra le coordinate senza salvarle. Lo stesso lock serializza le richieste della Control Room e i test locali. Ogni lettura ha un budget di 4,9 secondi inclusa l’attesa del lock, con timeout di connessione di 3 secondi e di ricezione di 2 secondi. Nessun polling o storico GPS sull’Edge.

Per il collaudo eseguire il test dal backend della Control Room, verificare la risposta JSON e controllare con `docker port pv-guardian-backend` che la vecchia porta sia assente. Per tornare alla versione precedente ripristinare insieme configurazione, immagini e Compose dal backup.

## Formati e diagnostica dalla v1.8.5

La lettura invia una richiesta WATCH con JSON e NMEA sulla connessione TCP configurata. Il primo TPV valido o una frase RMC/GGA valida con checksum conclude la richiesta. Per RMC si verificano data e ora UTC, per GGA solo l'ora UTC con gestione della mezzanotte. TPV senza timestamp resta accettato per compatibilità e non consente una verifica dell'età. Quando disponibile, l'orario deve distare al massimo 120 secondi da quello dell'Edge. Mantenere l'Edge sincronizzato. Il timestamp HTTP indica l'acquisizione da parte dell'Edge.

Se la connessione viene rifiutata, verificare che il dispositivo corretto esponga il servizio GNSS sulla porta impostata e autorizzi il gateway. Se la connessione scade o la rete è irraggiungibile, verificare indirizzo e instradamento. Con una connessione attiva ma senza fix valido verificare segnale, formato e orologio. I router che forniscono la posizione esclusivamente tramite API REST richiedono un'integrazione specifica.
