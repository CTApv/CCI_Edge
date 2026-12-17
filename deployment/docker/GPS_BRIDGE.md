# PV Guardian · Posizione GNSS via FastAPI

Dalla v1.8.1 la Control Room usa [GET /api/gps/position](../../docs/CONTROL_ROOM_GPS_v1.8.1.md) sullo stesso indirizzo delle altre API Edge. La porta 5000 e il controllo dell’IP sorgente sono stati rimossi. Chiunque raggiunga le API può leggere le coordinate. Limitare l’accesso agli operatori e ai sistemi autorizzati tramite rete di gestione, firewall e regole Tailscale.

Distribuire immagini e Compose della stessa release. Le precedenti variabili PV_EDGE_MANAGER_GPS_IP e PV_EDGE_MANAGER_GPS_CONTROL_ROOM_IP sono ignorate. Il caricamento della configurazione v1.8.0 conserva abilitazione, IP privato e porta GPSD, ignorando il vecchio campo control_room. Le nuove installazioni hanno GPS abilitato di default su 10.56.69.2 TCP 2947.

In **Impostazioni → Monitoraggio e notifiche → Configura GPS** salvare i parametri e selezionare **Test acquisizione GPS**. La prova locale usa POST /api/gps/test e mostra le coordinate senza salvarle. Lo stesso lock serializza le richieste della Control Room e i test locali. Ogni lettura ha un budget di 4,9 secondi inclusa l’attesa del lock, con timeout di connessione di 3 secondi e di ricezione di 2 secondi. Nessun polling o storico GPS sull’Edge.

Per il collaudo eseguire il test dal backend della Control Room, verificare la risposta JSON e controllare con `docker port pv-guardian-backend` che la vecchia porta sia assente. Per tornare alla versione precedente ripristinare insieme configurazione, immagini e Compose dal backup.

## Formati e diagnostica dalla v1.8.5

La lettura invia una richiesta WATCH con JSON e NMEA sulla connessione TCP configurata. Il primo TPV valido o una frase RMC/GGA valida con checksum conclude la richiesta. Per RMC si verificano data e ora UTC, per GGA solo l'ora UTC con gestione della mezzanotte. TPV senza timestamp resta accettato per compatibilità e non consente una verifica dell'età. Quando disponibile, l'orario deve distare al massimo 120 secondi da quello dell'Edge. Mantenere l'Edge sincronizzato. Il timestamp HTTP indica l'acquisizione da parte dell'Edge.

Se la connessione viene rifiutata, verificare che il dispositivo corretto esponga il servizio GNSS sulla porta impostata e autorizzi il gateway. Se la connessione scade o la rete è irraggiungibile, verificare indirizzo e instradamento. Con una connessione attiva ma senza fix valido verificare segnale, formato e orologio. I router che forniscono la posizione esclusivamente tramite API REST richiedono un'integrazione specifica.

## CELLULINK dalla v1.8.6

Verificato su 2401-4G EU M40 con firmware 2025.0.0. Il gateway usa il flusso di autenticazione WBM con PKCE e legge GET /api/v1/gnss via HTTPS sulla porta 443. Il router deve avere il servizio di localizzazione attivo e l'Edge deve avere un orologio sincronizzato. Le chiamate con credenziali rifiutate sospendono ulteriori tentativi per cinque minuti. L'accesso a PV Guardian va limitato alla rete di gestione.

1. Sul gateway creare il file cellulink-gnss.json nella directory dati del backend (normalmente /var/lib/pv-edge-manager). Usare un file regolare, proprietario root e permessi 0600. Proteggerlo anche nei backup e non inserirlo nel repository.
2. Inserire un oggetto JSON con quattro stringhe. Usare ip per l'IPv4 privato del router, username e password per un account preferibilmente di sola lettura e sha256 per l'impronta SHA-256 del certificato server in formato DER, espressa in 64 caratteri esadecimali minuscoli senza separatori. Verificarla con il gestore del router prima di autorizzarla. Aggiornare l'impronta alla sostituzione del certificato.
3. In Configura GPS scegliere Phoenix Contact CELLULINK, indicare lo stesso IP, salvare e avviare il test. Le credenziali restano sul gateway. Il campo port della configurazione conserva la porta TCP usata quando si torna a GPSD.
4. La Control Room continua a interrogare GET /api/gps/position. Se il fix è assente, troppo vecchio o non valido, mantenere la posizione precedente. Per il ripristino selezionare GPSD / NMEA prima di tornare a un backend precedente.
