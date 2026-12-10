# Confronto SINVERT commentato

Verifica offline del 10 dicembre 2026. Base applicativa v1.6.11. Le modifiche locali in SINVERT MODULATION/pv_guardian sono state consultate e preservate.

## Materiale e metodo

Archivio fornito SHA256 0436baa239ab1a1813dd677e1d7620d037143df34bf87e73138f7f1ca21e79f2.
Fonti relative a C:/Users/CTA_FILIPPO/Desktop/SINVERT MODULATION/indagine.
Tutte le tabelle SUBBLK.DBF attive dei cinque progetti sono state esaminate. I memo DBT hanno puntatori a settori da 512 byte, intestazione da 8 byte e lunghezze confrontate con MC5LEN. Il codice MC7 e' confrontato con i segmenti delle acquisizioni del banco, escludendo le intestazioni.

## Risultati

| Progetto | Cartella | FB570 MC7 | FB572 uguale al banco | DB579 byte | DB511 byte |
|---|---|---|---|---|---|
| Casale | 00000027 | 3026 byte, differente | si, 532 byte | 98 | 64 |
| Casale | 0000002a | 3026 byte, differente | si, 532 byte | 98 | 64 |
| Mosezzo | 00000001 | assente | assente | assente | 32 |
| Martinengo | 00000002 | 3022 byte, differente | si, 532 byte | 98 | 64 |
| Fragagnano | 00000004 | 3058 byte, differente | si, 532 byte | 98 | 64 |
| Fragagnano | 0000000d | 3020 byte, differente | si, 532 byte | 98 | 64 |
| Lamezia Terme | 00000004 | 3058 byte, differente | si, 532 byte | 98 | 64 |
| Lamezia Terme | 0000000d | 3020 byte, differente | si, 532 byte | 98 | 64 |

Mosezzo contiene DB511 da 32 byte e non contiene FB570, FB572, DB579, DB944 o DB945 nelle tabelle analizzate. Il percorso esterno da offset 32 richiede pertanto una verifica specifica per quella variante.
Le altre quattro versioni hanno DB579 da 98 byte. Le cartelle 0000000d di Fragagnano e Lamezia hanno nomi e tarature differenti a parit? di posizioni. Le istanze DB570 e DB572 sono da 246 e 98 byte. FB570 differisce dal banco in tutte le versioni esaminate.

## Layout DB579 corretto

| Simbolo | Offset REAL | Unit? documentata |
|---|---|---|
| Q_RANGE | 48 | kVA |
| P_RANGE | 52 | kW |
| Q_GRADIENT | 62 | kVA/ciclo |
| P_GRADIENT | 66 | kW/ciclo |
| P_ERSATZ | 70 | kW/container |
| Q_ERSATZ | 74 | kVA/container |
| P_max_stat_WRx | 78 | kW/inverter |
| S_max_WRx | 82 | kVA/inverter |

Il riepilogo iniziale indicava Q_RANGE a 44 e P_RANGE a 48. Il sorgente dichiara due INT a 44 e 46, seguiti dai REAL Q_RANGE a 48 e P_RANGE a 52. Il banco archiviato legge 10 e 20 rispettivamente a 48 e 52. Gli offset sono calcolati con allineamento a parola e confrontati con i 98 byte del DB.
Limiti reattivi a 24/28 e cos phi a 32/36 sono esposti con provenienza. Le unit? dei limiti reattivi restano vuote. P_max_stat_WRx vale 367.5 a Martinengo e 525 nel banco, quindi le tarature non sono universali.
Il commento della rampa assume cicli da 100 ms. L'app mostra incrementi per ciclo. Il periodo reale va verificato sulla variante installata.

## Percorso del riferimento e conferme

Canali A/B seguono DB511.DBD32/36, DB944.DBD32/36, DB570.DBD2/6. La copia richiede DB100.DBX135.0 e .1. Remoto e' osservabile in DB3.DBX0.7 e DB570.DBX24.5. Watchdog in DB600.DBX24.4; errore passato al regolatore in DB570.DBX0.0. Nel banco, T163 e altre condizioni selezionano i fallback DB579.DBD70/74.
FB572 ha lo stesso codice MC7 da 532 byte nelle quattro versioni che lo contengono e nel banco. Il ramo B ripartisce e limita il riferimento prima di codificarlo come TRUNC(valore selezionato * 10) in WORD con segno. Questo passaggio non determina la scala del riferimento A.
La prova archiviata 4501 in sorgente, copia e ingresso FB570 con uscita 2500 dimostra il livello di ingresso al regolatore. Selezione esterna e modulazione fisica restano da validare. L'app espone i livelli separatamente e restituisce il livello confermato da rilettura.
DB579 resta configurazione di fallback e dinamica, esposta in lettura. Il riferimento operativo resta sul percorso nativo. Il comando esterno mantiene valori PLC grezzi.

## Impronte MC7

| Progetto/cartella | Blocco | SHA256 |
|---|---|---|
| Lamezia Terme/00000004 | FB572 | dcc46fc85d1370689d7b3eb70c7fb76dbd6329ea92f27be2e1839d7547cbef78 |
| Lamezia Terme/00000004 | FB570 | 4deb5f4a51c8be8574be2f4733078a33af562d5706d2cf45ca23adfdba0d115d |
| Lamezia Terme/0000000d | FB572 | dcc46fc85d1370689d7b3eb70c7fb76dbd6329ea92f27be2e1839d7547cbef78 |
| Lamezia Terme/0000000d | FB570 | 641e1b6e4a56365033121e6129f19da18a534d487f26070dc34649efcc6f0946 |
| Fragagnano/00000004 | FB572 | dcc46fc85d1370689d7b3eb70c7fb76dbd6329ea92f27be2e1839d7547cbef78 |
| Fragagnano/00000004 | FB570 | 4deb5f4a51c8be8574be2f4733078a33af562d5706d2cf45ca23adfdba0d115d |
| Fragagnano/0000000d | FB572 | dcc46fc85d1370689d7b3eb70c7fb76dbd6329ea92f27be2e1839d7547cbef78 |
| Fragagnano/0000000d | FB570 | 641e1b6e4a56365033121e6129f19da18a534d487f26070dc34649efcc6f0946 |
| Martinengo/00000002 | FB570 | 57861fac79006099db18a9a12e9a4555557c76f93c7b04aae4aee867dc9a01ad |
| Martinengo/00000002 | FB572 | dcc46fc85d1370689d7b3eb70c7fb76dbd6329ea92f27be2e1839d7547cbef78 |
| Casale/00000027 | FB572 | dcc46fc85d1370689d7b3eb70c7fb76dbd6329ea92f27be2e1839d7547cbef78 |
| Casale/00000027 | FB570 | 00ea0566482042ffcef0efdbb04a094413c5c8f326fb15167d1181024300a36b |
| Casale/0000002a | FB572 | dcc46fc85d1370689d7b3eb70c7fb76dbd6329ea92f27be2e1839d7547cbef78 |
| Casale/0000002a | FB570 | 00ea0566482042ffcef0efdbb04a094413c5c8f326fb15167d1181024300a36b |

## Limiti

Confronto offline. Nessun programma PLC, parametro DB579, servizio remoto o release installata e' stato modificato. La provenienza Martinengo richiede la verifica della variante del singolo impianto prima di attribuire unit? al comando esterno.

DB944 ha simbolo db_PR_RCV, ricezione dal regolatore di parco; DB945 ha simbolo db_PR_SND, invio DACO al regolatore. Nel banco il percorso remoto I4.0 passa per DB3.DBX0.7 fino a DB570.DBX24.5.

Acquisizioni di confronto: acquisizioni/backup_before_cp_20261116_161114/FB570.bin e DB579_runtime.bin; per FB572 acquisizioni/blocchi_20261104_152725/FB572.bin. Sorgente principale commentato: secuFEx_commentato/3/Martin_2/s7asrcom/00000001/0000000a.AWL.

Validazione applicativa: 507 test backend superati, compileall, build frontend e configurazioni Compose production e pilot GHCR.


## Precisazione sul riferimento attivo esterno

Il sorgente dell'interfaccia FB570 di Martinengo dichiara P_AC_MAX_EVU come REAL e commenta il valore in kW. Il punto di ingresso e' DB570.DBD2, alimentato da DB944.DBD32 attraverso DB511.DBD32.

Nel codice del banco, il riferimento attivo selezionato o sostitutivo resta in LD74, viene confrontato con P_RANGE a DB579.DBD52, trattato dalla rampa e memorizzato in DB570.DBD140. La moltiplicazione per 1000 a offset MC7 0404 conferma il passaggio interno da kW a W verso DB570.DBD28. La divisione per il conteggio delle unita' a offset 00f4 riguarda invece LD78, canale reattivo B. La ripartizione del ramo attivo deve essere seguita separatamente a valle.

Questa evidenza documenta la semantica software della variante esaminata. Il profilo operativo deve associare la variante e le condizioni di selezione al PLC di destinazione. La scelta del profilo definitivo richiede l'identificazione dell'impianto, in particolare per Mosezzo dove DB511 ha struttura differente.
