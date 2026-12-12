# PV Guardian v1.6.18 · Ripristino del preflight MPPT GT250 E

Sul pilota SUGARONI, v1.6.17 legge i due GT250 E tramite PVGT su TCP 502,
unità 3, firmware 1104/250E. Le catture di campo mostrano FC03 accettate
a livello TCP senza risposta Modbus entro 5 s. Il comando al 10% si fermava
in preflight con `write_attempted=false`.

La strategia GT250 E recupera timeout e stato di avvio 1 sotto il lock
dell'endpoint. Dopo due errori di trasporto consecutivi tenta una
riconnessione controllata durante la lettura. Il budget preflight e polling
è 18 s, configurabile tramite `xantrex_pvgt_read_budget_seconds` da 5 a 30 s,
con al massimo nove letture e timeout per richiesta limitato a 3 s.
Il budget parte quando il gestore ha acquisito la sessione TCP. Un blocco
incompleto o uno stato diverso da 0 e 1 viene respinto. Il GT500 conserva
il percorso di lettura e comando precedente.

Il comando conserva firmware ammesso, consenso, stato MPPT, verifica
guasti e FC16 con una parola all'offset 31. Dopo un ACK mancante o
incoerente il GT250 tenta la riconciliazione tramite FC03 entro 12 s.
Il risultato distingue ACK, riferimento osservato e variazione fisica.
Un esito incerto resta pendente nel controllo flotta e si risolve con
un campione valido e successivo all'invio che confermi il valore esatto.
Un nuovo riferimento costituisce un nuovo comando.

La release non richiede migrazioni delle configurazioni o dello storico.
I dispositivi conservano UUID, impostazioni TCP, override e consenso.
La release pilota richiede il coordinamento dell'interruzione del CCI.
Usare il deploy Compose con il tag immutabile e acquisire un backup SQLite
prima del cambio. Per il rollback ripristinare il Compose e il collegamento
alla release v1.6.17, verificando API, web, collegamento CCI e inventario.
I database salvati servono al recupero in caso di danno verificato.

Resta da collaudare un cambio di riferimento approvato dall'operatore,
con cattura FC16, rilettura, corrente DC, potenza attiva e ripristino.
Discovery, inserimento manuale e potenza nominale sono interventi separati.

Attualmente marca, modello, protocollo e trasporto risolvono il profilo nel
catalogo dell'immagine. Per futuri aggiornamenti selettivi, introdurre un
identificativo stabile del driver e una revisione della mappa. Conservare
in parallelo le revisioni che cambiano comportamento e associare in modo
persistente ogni impianto a una revisione compatibile. Provare gli aggiornamenti
su un pilota, registrare il cambio e verificare il rollback prima di esporre
in Control Room stato di compatibilità, firmware e aggiornamenti disponibili.
