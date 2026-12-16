# Control Room · Migrazione GPS a PV Guardian v1.8.1

Aggiornare il client GPS del backend Control Room per usare l’API ordinaria di ogni PV Guardian. Riutilizzare la base URL e le impostazioni di rete già impiegate per leggere /api/system/health. Sostituire la chiamata alla porta 5000 e il parsing del testo con una sola GET JSON. Nessun fallback al vecchio listener.

## Contratto HTTP

- Metodo e percorso: `GET /api/gps/position`. Nessun parametro o corpo. Effettuare la richiesta dal backend della Control Room, usando lo stesso accesso delle API Edge.
- Esempio Foggia 1: `http://100.119.142.49/api/gps/position`. Se la base configurata termina con /api, aggiungere solo /gps/position.
- Timeout HTTP complessivo lato Control Room di 10 secondi. Il gateway legge GPSD su richiesta per circa 5 secondi al massimo, senza cache.
- Non usare POST /api/gps/test, riservato alla prova operatore. Il contratto CCI in GET /api/system/health rimane invariato.

Esempio indicativo di HTTP 200 con Content-Type application/json e Cache-Control no-store

```json
{
  "latitude": 36.847002333,
  "longitude": 14.501458167,
  "status": "ok",
  "timestamp": "2026-12-16T13:59:11.123456Z"
}
```

Le coordinate sono numeri decimali. Il timestamp ISO 8601 UTC indica quando l’Edge ha acquisito la risposta. Accettare la frazione di secondo facoltativa. Il dato non rappresenta l’ora satellitare del fix.

## Aggiornamento dei dati

Usare un unico client per avvio, ciclo automatico configurabile (60 minuti di default) e pulsante «Aggiorna posizione». Limitare la concorrenza fra impianti e accorpare richieste simultanee sullo stesso Edge.

Aggiornare in una sola transazione latitude, longitude, gps_last_updated_at e gps_last_status solo con HTTP 200, status uguale a ok, timestamp valido e coordinate numeriche finite negli intervalli inclusivi [-90, 90] e [-180, 180]. Rifiutare booleani, stringhe, null e campi mancanti. Lo zero è valido. Evitare che una risposta tardiva sostituisca una posizione più recente. Conservare la regola concordata per il primo fix, che può sostituire le coordinate manuali. Aggiornare scheda e marker dopo il salvataggio.

In caso di errore conservare entrambe le coordinate precedenti e la data dell’ultimo successo. Registrare separatamente il tentativo e lo stato. Usare il codice HTTP per classificare l’errore. Il campo JSON detail è un messaggio diagnostico facoltativo, per esempio `{"detail":"GPS disabilitato"}`.

| Esito | Gestione |
|---|---|
| 409 | GPS disattivato o configurazione cambiata durante la lettura. Evitare tentativi immediati ripetuti. |
| 503 | Configurazione GPS indisponibile. |
| 504 | Antenna irraggiungibile, occupata, disconnessa o senza fix valido. |
| 404 | Endpoint assente, controllare versione Edge e base URL. |
| Altri errori, timeout o JSON non valido | Segnalare il mancato aggiornamento senza bloccare gli altri impianti. |

## Collaudo

Dal server Control Room eseguire `curl -i --max-time 10 http://100.119.142.49/api/gps/position`. Verificare anche la richiesta dal processo applicativo, il pulsante manuale e il successivo ciclo automatico. Simulare 409, 504, JSON incompleto e nodo offline verificando che marker e data dell’ultimo successo rimangano invariati. Evitare di scrivere coordinate nei log.
