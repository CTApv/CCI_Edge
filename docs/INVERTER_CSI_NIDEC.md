# Catalogo inverter CSI e Nidec

La famiglia visualizzata nei selettori proviene da `GET /api/catalog/models`, campo `family`. Per identificare un profilo continuare a usare marca, modello e protocollo. Le varianti con mappa comune restano selezionabili singolarmente.

## Profili di sola lettura

Indirizzi nella tabella in formato PDU, a partire da zero. Tutti i profili richiedono riscontro sul campo.

| Modello | Connessione proposta | Letture di riferimento |
| --- | --- | --- |
| Canadian Solar CSI-1PH | RTU 9600 8N1 | FC04, 3077–3078 W, 3047–3048 decimi di kWh, parola alta prima |
| Canadian Solar CSI-3PH 1A e 1B | RTU 9600 8N1 | FC04, 0x8106 decimi di kW con segno, 0x8015–16 kWh |
| Nidec ASI Solargate SCADA Plus | RTU 9600 8N2 | FC03, 314 decimi di kW, 325–326 kWh con parola bassa prima, 411 eco limite |
| Control Techniques Unidrive SP V1 | TCP 502 | FC03, 1926 decimi di percentuale e menu 70 grezzo |
| Control Techniques Unidrive SP V2 A130 | RTU 19200 8N1 | FC03, 1819 percentuale limite |
| Control Techniques Unidrive SP V2 A160 | TCP 502 | FC03, menu 160 grezzo |

Verificare indirizzo, Unit ID e firmware sul posto. L'ID TCP 255 riprende l'esempio SP V1 ed è una proposta per A160. Su SP V2 associare A130 e A160 allo stesso inverter fisico in fase di censimento. Le misure CT a 16 bit restano fuori dai totali finché non vengono confermati scala, segno e dimensione per singolo parametro. La lettura del limite non dimostra l'effettiva regolazione.

Per il collaudo confrontare frequenza, potenza, energia e stati con l'interfaccia locale nello stesso istante. Annotare parole lette, identificativo del dispositivo e versione firmware. Non usare il solo esito della connessione per convalidare la mappa.

## Fonti

- Canadian Solar [CSI-1PH](https://support.csisolar.com/hc/en-us/articles/24574041254029-RS485-MODBUS-CSI-1PH) e [CSI-3PH 1A/B](https://support.csisolar.com/hc/en-us/articles/24573949333517-RS485-MODBUS-CSI-3PH-1A-B).
- Nidec ASI NA058RDV r00, tabelle Solargate e riferimento 40012 con eco 40412.
- Nota tecnica CT SPV1–SPV2 Rev.00, pagine 4–8. Per la conversione menu.parametro in indirizzo si veda [Unidrive SP Advanced User Guide, §7.2.3](https://www.nidec-netherlands.nl/media/2133-frequentieregelaars-unidrive-sp-advanced-user-guide-en-iss11-0471-0002-11.pdf#page=404).
