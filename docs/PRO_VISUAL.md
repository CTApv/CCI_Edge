# Pro Visual

Vista tecnica locale di PV Guardian, caricata alla prima apertura. Non avvia comandi di campo. Il Mirror Modbus rimane fuori da questa implementazione.

## Accesso

Configurare nel file di ambiente privato del backend due segreti casuali distinti di almeno 32 caratteri, senza inserirli nel repository o nella build frontend. Generarli separatamente con un gestore di segreti. Le credenziali sono indipendenti.

- `PV_VISUAL_TOKEN` abilita la sessione tecnica e le API sotto `/api/visual`.
- `PV_SCADA_TOKEN` abilita le sole API di acquisizione sotto `/api/v1/scada`.

Il backend legge l'ambiente all'avvio. Con Docker il file è quello associato a `PV_EDGE_MANAGER_ENV_FILE`. Nella distribuzione di una nuova versione ricreare il servizio con il normale flusso di deploy. Un token assente o troppo corto produce HTTP 503 per il relativo servizio, un token errato produce HTTP 401.

In Operator premere Ctrl+Alt+P o toccare cinque volte in 3,5 secondi il titolo Centro configurazione nelle impostazioni. Inserire il token tecnico. La sessione termina dopo 15 minuti senza interazioni o all'uscita. Il token rimane nella memoria della pagina. La scadenza della vista non revoca il segreto sul server. Per revocarlo ruotarlo nel backend.

Usare HTTPS tramite proxy o rete privata protetta. Consentire ai sistemi esterni solo GET su `/api/v1/scada/` e sottopercorsi. Le API preesistenti di Operator mantengono le proprie regole di accesso. Il token di Pro Visual non costituisce una protezione dell'intero gateway.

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
