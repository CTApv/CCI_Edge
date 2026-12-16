# PV Guardian v1.7.0

## Milestone 1 · v1.7.0-alpha.3

Monitorare un CCI per Edge tramite Modbus TCP in sola lettura. Il servizio parte disabilitato. Preservare server slave Guardian, inverter, HSM, comandi, matrici e preferenze. Mostrare separatamente controllo, comunicazione, regolazione e condizioni diagnostiche. Configurazione e test dal Centro configurazione, supervisione in Lite, Operatore e Pro, storico limitato e API additive.

La sorgente è Mappatura CCI Modbus.xlsx, Sheet1. Il profilo CCI-1 è una revisione interna. La validazione richiede riscontro sul posto di misure, segno, ingressi e setpoint. Le differenze di potenza sono indicative e non generano azioni. Nessuna distribuzione automatica.

## Milestone 2 · v1.7.0-alpha.5

Notification Center per CCI, inverter, impianto e sistema. Gestire transizioni, aggregazione, assenza fisiologica di produzione, SMTP, destinatari, preferenze, storico invii e report periodici. Riutilizzare qualità e identificativi della prima fase. Una perdita di comunicazione lascia indeterminato il rientro. Preparare immagini finali e distribuzione solo al termine della seconda fase.

## Posizione GNSS · v1.7.0-alpha.6

Il backend Docker serve GET /posizione su TCP 5000 per il solo IP della Control Room. Ogni richiesta effettua una lettura GPSD con limite complessivo di cinque secondi. Nessuna cache o acquisizione periodica sul gateway. Vedere [configurazione Docker](../deployment/docker/GPS_BRIDGE.md).
