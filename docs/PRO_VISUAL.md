# Pro Visual

Vista tecnica locale di PV Guardian, caricata alla prima apertura. Non avvia comandi di campo. Il Mirror Modbus rimane fuori da questa implementazione.

## Accesso

In Operator premere Ctrl+Alt+P o toccare cinque volte in 3,5 secondi il titolo Centro configurazione nelle impostazioni. Inserire la password dell'utente applicativo root, separato da Linux. Cambia password richiede la password attuale e la conferma della nuova (10-256 caratteri). Il cambio revoca le altre sessioni. Dopo cinque errori in un minuto attendere prima di riprovare.

Per inizializzare o recuperare l'accesso, dalla console amministrativa del gateway eseguire `docker exec -it pv-guardian-backend python -m app.services.visual_auth`. Il file visual-auth.json accanto al database contiene sale e hash PBKDF2. Proteggere anche le copie di backup. Dopo un recupero da console riavviare il backend in manutenzione per revocare subito le sessioni attive. Nessuna password condivisa nelle immagini. Senza configurazione il login rimane disabilitato. La vecchia variabile PV_VISUAL_TOKEN non viene accettata.

Il browser conserva la sessione solo in memoria. Durata di inattività 30 minuti. Il polling non rinnova la sessione. Le API SCADA restano separate e richiedono PV_SCADA_TOKEN, un segreto casuale di almeno 32 caratteri, nel file privato di ambiente del backend.

Usare HTTPS tramite proxy o rete privata protetta. Consentire ai sistemi esterni solo GET su `/api/v1/scada/` e sottopercorsi. Le API preesistenti di Operator mantengono le proprie regole di accesso. Il login di Pro Visual non costituisce una protezione dell'intero gateway.

## Prova tecnica

1. Controllare identità, firmware e qualità in Inverter. L'indirizzo e la scala sono quelli dichiarati dal profilo, anche nel caso di mappe relative o dinamiche. HEX e BIN convertono gli interi esposti dal driver.
2. Assegnare facoltativamente il gruppo cabina / sottocampo. Il sinottico è una rappresentazione logica. La potenza aggregata è quella di impianto e non rappresenta una misura al punto di consegna. Gruppi e preferenza del trend sono locali al browser.
3. Controllare stato del client e registri dello slave locale in CCI. La presenza di valori nel blocco non prova che il client sia connesso. I valori grezzi possono essere a zero anche in assenza di misura.
4. In Collaudo scegliere l'inverter e iniziare la registrazione prima della prova effettuata dal responsabile del CCI. Monitorare la sorgente e distinguere obiettivo, esito di trasmissione, eventuale limite percentuale riletto e risposta AC. La lettura percentuale è mostrata quando il driver espone un punto valido `active_power_limit` in percentuale. Verificare anche la disponibilità di potenza e la freschezza dei dati.
5. Il responsabile della prova gestisce il ripristino tramite il sistema di controllo. Verificare la rilettura e la potenza. Terminare la registrazione, annotare l'esito ed esportare il CSV completo e il verbale con Stampa / Salva come PDF. I dati della prova restano in memoria fino al cambio di dispositivo, nuova prova o chiusura della sessione. Limite di 3600 osservazioni. La registrazione è campionata dal browser, quindi può perdere eventi rapidi o campioni con scheda in background.

I trend di potenza usano lo storico del gateway. Le altre curve sono campioni di sessione fino a 600 osservazioni. Le percentuali nelle comunicazioni si riferiscono alle osservazioni della cache, non al numero di pacchetti fisici. CPU indica il tempo del processo backend normalizzato a un core. RAM e disco dipendono dalla visibilità del filesystem del container.

## API SCADA

Esempio con variabili impostate nell'ambiente del chiamante.

```sh
curl -fsS -H "Authorization: Bearer $PV_SCADA_TOKEN" "$PV_BASE_URL/api/v1/scada/live"
```

| GET relativo | Uso |
| --- | --- |
| plant | Riepilogo impianto |
| devices | ID, nome, marca, modello, stato |
| live | Tutti i dispositivi dalla cache |
| devices/{device_id}/live | Singolo dispositivo |
| tags | Misure disponibili in cache |
| history | Potenze, parametri start ed end ISO 8601, max_points 32–900 |
| control | Sorgente, setpoint e stato flotta |
| alarms | Numero allarmi e dispositivi senza stato online |

Per acquisizioni multiple preferire live. Usare sample_at per l'istante del dato, generated_at per la risposta. Verificare state, freshness e quality. Un valore mancante, scaduto o non valido non va interpretato come zero. Le serie storiche seguono le regole di aggregazione dello storico esistente.

## Gestione inverter dalla v1.9.2

In Panoramica e Inverter si possono aggiungere dispositivi manualmente, cercarli o avviare la configurazione multipla. In Inverter selezionare un dispositivo e aprire Configura per provare la connessione, modificarlo o rimuoverlo con doppia conferma. Durante una registrazione la gestione è sospesa. Le modifiche salvate agiscono sullo stesso inventario di Operator e possono cambiare i destinatari del controllo. Verificare i setpoint prima di procedere.
