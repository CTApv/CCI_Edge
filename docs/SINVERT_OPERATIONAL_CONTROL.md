# Regolazione operativa SINVERT S7

Il catalogo SINVERT include M/TL S7-300 - Regolazione. Il modello riconosce il programma di banco identificato da sinvert_s7_command_reference.json e la variante Casale identificata da sinvert_s7_casale_reference.json. Casale richiede anche il confronto SHA256 del codice MC7 di tutti i blocchi censiti prima dell'apertura del canale. La variante riconosciuta resta vincolata alla sessione; i controlli periodici verificano dimensioni e checksum senza caricare tutto il codice durante gli invii. La verifica del programma e dei DB precede l'apertura del canale e viene ripetuta durante la sessione.

## Configurazione e avvio

Impostare nella dashboard SINVERT la potenza nominale del container in kW e il massimo riferimento ammesso. Il massimo deve essere almeno pari alla nominale. L'avvio esplicito invia il setpoint iniziale in kW tramite il telegramma ISO-on-TCP a DB511.DBD32. Il comando percentuale standard active_power_limit, incluso il controllo flotta/CCI, viene convertito sulla nominale configurata. Il comando active_power_limit_kw accetta direttamente kW.

Il pulsante Avvia regolazione attiva una sessione continuativa. Il periodo nominale di invio e' 0.8 secondi. La scadenza di dieci minuti continua ad applicarsi ai profili di collaudo esistenti. Dopo riavvio del gateway, perdita connessione, perdita dei consensi o modifica del profilo, serve un nuovo avvio esplicito; i comandi CCI ricevuti a canale fermo sono rifiutati.

## Riscontri e condizioni

Prima di ogni invio vengono verificati CPU RUN, remoto, assenza di comandi HMI incompatibili e proprieta' esclusiva del canale. La disponibilita' delle unita' resta gestita dal PLC. Con riferimento zero, il canale resta attivo anche durante la sequenza di arresto autonoma del PLC e quando M55 indica unita' ferme. L'app abilita le due copie DB100.DBX135.0/.1 e ne verifica la rilettura. L'ingresso fisico del remoto rimane una condizione del PLC.

La ricezione e' verificata separatamente in DB511.DBD32, DB944.DBD32 e DB570.DBD2, insieme al watchdog. DB570.DBD140 e' letto come riferimento dopo selezione e rampa. La dashboard mostra separatamente questi livelli e il fallback. Il messaggio positivo del comando conferma l'ingresso al regolatore; la selezione esterna e la risposta fisica richiedono riscontro del valore elaborato e delle misure degli inverter.

Un errore o un intervallo tra invii superiore a 3.5 secondi interrompe la sessione. Alla chiusura il software ripristina i bit di copia iniziali e chiude il canale; il PLC gestisce watchdog e fallback. Il setpoint precedente non viene riscritto durante l'arresto. L'arresto del canale non equivale a un comando OFF agli inverter.

## Validazione

Test con simulatore del PLC per invio continuativo oltre la durata della sessione di collaudo, conversione percentuale/kW attraverso il normale servizio comandi, rifiuto dei comandi senza avvio, perdita del remoto, limiti e verifica senza scrittura. Il confronto software della variante esaminata documenta i kW dell'ingresso P_AC_MAX_EVU. La prova fisica della selezione esterna e della modulazione resta da eseguire sul PLC e sugli inverter di destinazione.

## Variante Casale (v1.6.16)

Acquisizione in sola lettura del 10 dicembre 2026: CPU 315-2 DP, ASName Anlage_A_MS_1700_16DC. Tutti i 16 blocchi del profilo coincidono byte per byte con MC5CODE delle tabelle SUBBLK.DBF di Casale 00000027/0000002a, nell'archivio SecuFEx documentato in SINVERT_COMMENTED_REGULATOR_COMPARISON.md. Le intestazioni online sono escluse dal confronto MC7. Non e' un profilo appreso automaticamente: soltanto le impronte revisionate sono distribuite.

Il profilo include OB1/OB35, FC10/30/55/60/120/350/360/402/500/501 e FB18/64/570/572. FB232/233, specifici del banco precedente, non sono richiesti da questa variante. FC500 usa FC360 per AG_RECV e T170 con S5T#5S per DB600.DBX24.4. FC500 e FC501 coincidono con i sorgenti commentati. Il profilo Casale usa ricezione diretta DB944.DBD32 -> DB570.DBD2, come configurato in DB600.DBW20=944. DB511 resta un produttore alternativo, non la conferma della ricezione CP. La sessione disabilita temporaneamente la copia alternativa DB100.DBX135.0 e abilita la selezione esterna DB100.DBX135.1, preservando gli altri bit; all'arresto ripristina i due bit iniziali. Non modifica DB600, il consenso remoto o DB400.DBX16.7. Il ramo CP deve essere gia' abilitato. ID=1, LADDR=440, invio DB504/0/1864 e ricezione DB944/0/64 vengono verificati prima di ogni invio.

I TSAP locali e remoti del collegamento NetPro devono essere impostati in sinvert_local_tsap_hex e sinvert_remote_tsap_hex, disponibili nel pannello operativo. Non si applicano automaticamente quelli del vecchio banco. TSAP mancanti o non validi impediscono l'apertura del canale. L'endpoint di preflight resta in sola lettura. Il collegamento ISO-on-TCP del CP, i consensi fisici e l'effetto sugli inverter richiedono comunque una prova sul dispositivo.

GET /api/devices/{id}/sinvert/native/preflight esegue la verifica completa in sola lettura, mostra profilo, consenso remoto, watchdog, riferimento elaborato e ingresso al regolatore. Non apre il canale nativo e non modifica i bit di copia. Il campo receive_db identifica il buffer di ricezione atteso. E' rifiutato durante una sessione attiva per non ritardarne il watchdog. Il campo ready indica controlli preliminari superati, non una conferma di modulazione fisica. Il consenso remoto non viene forzato.

Il tag intermedio v1.6.14 non e' stato installato: la pipeline e' stata interrotta per completare il supporto del percorso CP diretto prima del rilascio v1.6.16.

Casale e' una variante MS: non richiede DB100.DBX3.4 del vecchio profilo M/TL. Il controllo del numero di posizioni 1..32, CPU RUN, remoto, HMI neutra, proprieta' del buffer e parametri CP rimane attivo.
