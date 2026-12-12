# PV Guardian v1.6.17 - Xantrex GT250 E via PVGT

Profilo dedicato `Xantrex / GT250 E / PVGT1254EDI`, Modbus TCP porta 502,
Unit ID 1, separato da GT Series/Xanbus e dalle famiglie GT500.
Deriva dalla release v1.6.16.

La lettura acquisisce un blocco coerente di 34 holding register a offset 0.
Lo stato gateway 1 viene ritentato fino a cinque letture sulla stessa sessione,
con una pausa di un secondo. Solo stato 0 e firma coerente pubblicano valori;
guasti del collegamento e risposte incomplete non diventano produzione zero.
Potenza AC/DC in 0.1 kW, frequenza in 0.1 Hz; contatori energia non collaudati esclusi.

Il comando MPPT scrive solo il registro manuale 32 (PDU 31), FC16 con una parola,
intervallo 0-100%, passo 1%. Richiede `xantrex_pvgt_control_enabled=true`, firmware
GT250 1104/250E, modo automatico e assenza guasti. Il firmware GT500 0710/0C0D
rimane ammesso esclusivamente sui profili GT500. Rilettura ritardata fino a 12 s,
nessun replay automatico dopo una scrittura incerta, nessuna riscrittura del
valore gia presente. Il limite e persistente e il ripristino richiede un comando.
Nessun reset, start/stop, comando reattivo o broadcast.

La conferma del riferimento non certifica la variazione fisica di potenza:
`physical_execution_confirmed` resta false. Il catalogo distingue supporto
documentale e collaudo fisico del sito. Il controllo e disabilitato di default.

Fonte: Schneider/Xantrex 975-0582-01-01, tabella 1-1, sezioni 1-18..1-26,
[manuale del convertitore PVGT](https://manualzilla.com/doc/6114549/manuale-uso-gt500e--gt630e).

Per installazione usare GHCR privato e `deployment/docker/deploy-compose-release.sh`
con tag e versione espliciti, backup DB/configurazione e rollback predisposto.
La release non modifica NetworkManager: preserva gli alias LAN configurati sull'host.

Validazione locale: 546 test backend superati, compileall, build frontend,
controlli UI SINVERT e configurazioni Compose production/pilot validi.
