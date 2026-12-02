# Santerno SUNWAY TG / SUNWAY TG TE

Da v1.6.3 sono disponibili entrambi i collegamenti:

- Modbus RTU su seriale RS485: profilo esistente, mantenuto.
- Modbus TCP nativo: porta 502, host e Unit ID specifici dell'inverter.

Il profilo TCP usa la stessa mappa registri del profilo seriale, con intestazione MBAP. Non selezionare RTU over TCP per un endpoint Modbus TCP nativo.

## Configurazione

Selezionare marca **Santerno**, modello **SUNWAY TG** oppure **SUNWAY TG TE**, protocollo **modbus_tcp**, trasporto **tcp**. Impostare indirizzo IP, porta e Unit ID rilevati sul sito: l'ID non e necessariamente 1. Il registro holding 476 contiene l'identificativo prodotto ST (0x5354). Questo identificativo conferma la famiglia, non distingue variante, taglia o firmware.

Il provisioning non richiede override di profilo o file montati nel container. Su gateway aggiornati da un commissioning con cataloghi montati manualmente, rimuovere quei bind mount prima di avviare l'immagine v1.6.3: altrimenti i vecchi file nascondono il catalogo incluso nella release. Fare prima backup e predisporre rollback secondo DEPLOY_RUNBOOK.md.

## Registri e verifica sul campo

Mappa: manuale Santerno SUNWAY TG / TG TE, Programming Instructions, 15R0710B300. Letture FC03, indirizzi PDU senza ulteriore sottrazione:

| Dato | Registro | Formato |
| --- | --- | --- |
| Identificativo | 476 | ASCII ST |
| Frequenza rete | 1651 | int16, 0.01 Hz |
| Potenza attiva | 1653 | int16, 0.1 kW |
| Energia totale | 1663?1664 | int32, word swapped, 0.1 kWh |
| Stato inverter | 1739 | 14 = RUN |
| Allarme attivo | 1740 | codice allarme |
| Allarme isolamento | 1825 | codice allarme |
| GPC configurato | 900 | enum |
| Limite configurato | 918 | 0.01% |
| GPC attuato | 3227 | enum |
| Limite attuato | 3228 | 0.01% |

Il 2 dicembre 2026 sono stati letti cinque endpoint TCP nativi con Unit ID 46, 68, 86, 99 e 102. Identita, potenza, stato e telemetria sono stati verificati sia da host sia dal container; cinque dispositivi online e senza errori di lettura. Non e stata verificata separatamente ogni variante TG/TG TE o firmware.

## Controllo potenza

I comandi esistenti sono disponibili anche sul profilo TCP: GPC 900, limite attivo 918 (0?100%, passo 0.01%), cosphi 919 e reattiva 920; scrittura multipla FC16 come sul profilo seriale. Il rilascio del profilo TCP non costituisce collaudo fisico della modulazione.

Sul sito osservato, tre inverter restituiscono zero nei registri di attuazione 3227/3228 nonostante GPC configurato 3 e limite configurato 100%. Prima del controllo su altri impianti, verificare compatibilita del firmware, parametri GPC e readback, quindi collaudare un limite con ripristino del riferimento iniziale. Non interpretare il solo ACK di scrittura come conferma della riduzione fisica di potenza.
