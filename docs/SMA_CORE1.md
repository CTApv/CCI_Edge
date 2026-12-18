# SMA Sunny Tripower CORE1 STP 50-40 • 50 kW

## Prima del censimento

Controllare la targa di ciascuna macchina e leggere nell'interfaccia SMA la versione firmware e il set dati Paese. Usare questo profilo solo da 3.11.02.R con anno di riferimento del set Paese precedente al 2018. L'anno di fabbricazione non identifica il set. Se manca un dato o la variante è diversa, fermarsi e reperire la mappa specifica. Lasciare inalterate le impostazioni di rete elettrica.

Verificare che Modbus TCP SMA sia attivo sulla LAN protetta, porta 502, Unit ID 3 salvo diversa configurazione (3–123). Prima di aggiungere il dispositivo e senza altre interrogazioni in corso, dalla shell SSH dell'Edge aggiornato sostituire IP_INVERTER ed eventualmente 3 nel comando seguente.

    docker exec -i pv-guardian-backend python -B - IP_INVERTER 3 < /opt/pv-edge-manager-docker/current/deployment/docker/check-core1.py

La prova FC03 richiede almeno 10 secondi. Attendere altri 10 secondi prima di riprovare o aggiungere il dispositivo. Verificare codice 9338 e confrontare totale e fasi in kW con i valori istantanei SMA. Il ciclo ordinario acquisisce solo le potenze.

## Da v1.8.8 • browsing e recupero

Per un CORE1 diretto usare il browsing TCP con filtro SMA CORE1 su ID 126 (SunSpec) oppure 3 (SMA). Il Common Model SunSpec deve indicare SMA e STP 50-40. Se il modello non è leggibile via SunSpec, provare direttamente ID 3. Al salvataggio del profilo CORE1 con 126 il backend verifica FC03 30053 su ID 3 e salva 3 solo per [0, 9338]. Attendere il polling per la prima potenza. Se la verifica fallisce, controllare il messaggio prima di riprovare.

Le schede CORE1 esistenti su 126 sono verificate al polling e corrette in modo persistente, mantenendo identificativo e parametri. Per tornare alla versione precedente annotare prima gli ID o fare un backup. Il rollback software non ripristina la configurazione precedente. Gli ID nativi restano invariati. In caso di doppio censimento 3 e 126 sullo stesso endpoint risolvere manualmente il duplicato. Nessuna conversione dei profili STP 60 o altri modelli. Verificare online, dati freschi e potenza dopo due cicli.

In Dispositivi scegliere SMA → Sunny Tripower CORE1 STP 50-40 (50 kW), inserire IP reale e Unit ID, impostare 15 secondi e zero tentativi aggiuntivi. Controllare due aggiornamenti e il totale in dashboard. Ripetere per ogni inverter. Nessun comando CCI su questo profilo.

## Mappa di riferimento

[Elenco SMA V14, modbuslist_en.html](https://files.sma.de/downloads/MODBUS-HTML_STP50-40JP-40_V14.zip) e [specifica SMA §§3.5–3.7](https://files.sma.de/downloads/SMA-Modbus-general-TI-en-10.pdf). Indirizzi diretti, ordine big endian, massimo cinque valori per trasferimento e almeno 10 secondi tra richieste.

| Indirizzo | Tipo | Interpretazione | Impiego |
|---|---|---|---|
|30053|U32|Identificativo modello|Prova iniziale|
|30775, 30777, 30779, 30781|S32|W totali, L1, L2, L3 divisi per 1000|Ciclo unico di 8 registri, minimo S32 indisponibile|
|30513, 30517|U64|Wh totali e giornalieri|Riferimento|
|30783, 30785, 30787|U32|Tensioni fase-neutro in centesimi di V|Riferimento|
|30803|U32|Frequenza in centesimi di Hz|Riferimento|

La specifica esterna di potenza e la potenza AC misurata sono grandezze distinte. Prima di introdurre regolazione servono verifica di autorità del controllore, comportamento in perdita di comunicazione e collaudo con ripristino. Il dossier US non qualifica questa variante.
