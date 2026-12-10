# Regolazione operativa SINVERT S7

Il catalogo SINVERT include M/TL S7-300 - Regolazione. Il modello richiede il programma PLC identificato da sinvert_s7_command_reference.json. La verifica del programma e dei DB precede l'apertura del canale e viene ripetuta durante la sessione.

## Configurazione e avvio

Impostare nella dashboard SINVERT la potenza nominale del container in kW e il massimo riferimento ammesso. Il massimo deve essere almeno pari alla nominale. L'avvio esplicito invia il setpoint iniziale in kW tramite il telegramma ISO-on-TCP a DB511.DBD32. Il comando percentuale standard active_power_limit, incluso il controllo flotta/CCI, viene convertito sulla nominale configurata. Il comando active_power_limit_kw accetta direttamente kW.

Il pulsante Avvia regolazione attiva una sessione continuativa. Il periodo nominale di invio e' 0.8 secondi. La scadenza di dieci minuti continua ad applicarsi ai profili di collaudo esistenti. Dopo riavvio del gateway, perdita connessione, perdita dei consensi o modifica del profilo, serve un nuovo avvio esplicito; i comandi CCI ricevuti a canale fermo sono rifiutati.

## Riscontri e condizioni

Prima di ogni invio vengono verificati CPU RUN, remoto, assenza di comandi HMI incompatibili e proprieta' esclusiva del canale. La disponibilita' delle unita' resta gestita dal PLC. Con riferimento zero, il canale resta attivo anche durante la sequenza di arresto autonoma del PLC e quando M55 indica unita' ferme. L'app abilita le due copie DB100.DBX135.0/.1 e ne verifica la rilettura. L'ingresso fisico del remoto rimane una condizione del PLC.

La ricezione e' verificata separatamente in DB511.DBD32, DB944.DBD32 e DB570.DBD2, insieme al watchdog. DB570.DBD140 e' letto come riferimento dopo selezione e rampa. La dashboard mostra separatamente questi livelli e il fallback. Il messaggio positivo del comando conferma l'ingresso al regolatore; la selezione esterna e la risposta fisica richiedono riscontro del valore elaborato e delle misure degli inverter.

Un errore o un intervallo tra invii superiore a 3.5 secondi interrompe la sessione. Alla chiusura il software ripristina i bit di copia iniziali e chiude il canale; il PLC gestisce watchdog e fallback. Il setpoint precedente non viene riscritto durante l'arresto. L'arresto del canale non equivale a un comando OFF agli inverter.

## Validazione

Test con simulatore del PLC per invio continuativo oltre la durata della sessione di collaudo, conversione percentuale/kW attraverso il normale servizio comandi, rifiuto dei comandi senza avvio, perdita del remoto, limiti e verifica senza scrittura. Il confronto software della variante esaminata documenta i kW dell'ingresso P_AC_MAX_EVU. La prova fisica della selezione esterna e della modulazione resta da eseguire sul PLC e sugli inverter di destinazione.
