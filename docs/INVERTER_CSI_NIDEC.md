# Catalogo inverter CSI e Nidec

La famiglia visualizzata nei selettori proviene da `GET /api/catalog/models`, campo `family`. Per identificare un profilo continuare a usare marca, modello e protocollo. Le varianti con mappa comune restano selezionabili singolarmente.

## Comando CCI e verifica

I profili seguenti usano il percorso di regolazione della flotta. Il valore richiesto rappresenta la percentuale di potenza consentita. Le scritture sono indirizzate al singolo dispositivo (FC06). Gli indirizzi nella tabella sono offset Modbus PDU, a partire da zero.

| Profilo | Connessione proposta | Scrittura | Riscontro FC03 | Scala 0–100% |
| --- | --- | --- | --- | --- |
| Nidec ASI Solargate SCADA Plus | RTU 9600 8N2 | 11 | 411 | 0–26214 |
| Control Techniques Unidrive SP V1 | TCP 502 ID 255 | 1926 | 1926 | 0–1000 |
| Control Techniques Unidrive SP V2 A130 | RTU 19200 8N1 | 1819 | 1819 | 0–100 |
| Canadian Solar CSI-3PH Remote 231103 | RTU 9600 8N1 | 0x0708 | 0x0708 con 0x0602 = 1 | 0–1000 |

Il comando è arrotondato al passo rappresentabile più vicino. La conferma confronta il valore percentuale riletto con la richiesta entro mezzo passo. Un setpoint confermato indica che il dispositivo riporta quel riferimento. La variazione di potenza AC richiede verifica separata.

- Solargate richiede SUPRB Mod, funzioni di rete e limitazione abilitate e [35.02] su Net Plim. Verificare anche la configurazione alla perdita di comunicazione. L'energia è codificata con parola bassa prima.
- Su Unidrive lo zero arresta la macchina e il riavvio può richiedere un minuto. A130 consente passi interi di 1%. La nota non specifica tutte le scale e le dimensioni delle misure dei menu 70 e 160. Tali misure non sono interrogate. A160 è un controllore di misura, escluso dalle destinazioni CCI.
- La [mappa trifase 231103](https://www.scribd.com/document/884371788/NOVOS-CanadianSolar-three-phase-Inverter-RS485-Communication-Protocol-complete-231103-4) distingue la regolazione remota da quella locale. Selezionare questo profilo solo dopo conferma della revisione sul dispositivo. Prima di ogni scrittura PV Guardian verifica la modalità remota senza modificarla.

## Varianti CSI senza comando percentuale remoto confermato

- CSI-1PH documenta solo avvio e arresto via bobina 1000. Il registro 3163 è un indicatore. La misura di potenza è in W su FC04 3077–3078 e viene convertita in kW.
- CSI-3PH 1A e 1B riportano il derating 0x050E senza definire l'associazione alla modalità remota. Non applicare automaticamente la mappa 231103. La potenza è in decimi di kW su FC04 0x8106.

Tutti i profili richiedono riscontro sul campo prima di considerarli collaudati.

## Fonti

- Canadian Solar [CSI-1PH](https://support.csisolar.com/hc/en-us/articles/24574041254029-RS485-MODBUS-CSI-1PH) e [CSI-3PH 1A/B](https://support.csisolar.com/hc/en-us/articles/24573949333517-RS485-MODBUS-CSI-3PH-1A-B).
- Nidec ASI NA058RDV r00, tabelle Solargate e riferimento 40012 con eco 40412.
- Nota tecnica CT SPV1–SPV2 Rev.00, pagine 4–8. Per la conversione menu.parametro in indirizzo si veda [Unidrive SP Advanced User Guide, §7.2.3](https://www.nidec-netherlands.nl/media/2133-frequentieregelaars-unidrive-sp-advanced-user-guide-en-iss11-0471-0002-11.pdf#page=404).
