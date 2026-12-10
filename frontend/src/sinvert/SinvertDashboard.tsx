import { SinvertOperationalPanel } from "./SinvertOperationalPanel";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { getSinvertBench, setSinvertBench, getSinvertNative, startSinvertNative, stopSinvertNative, sinvertTraceUrl, checkSinvertCommand, getDeviceOverview, getDevices, saveSinvertReferenceLimit, saveSinvertCommissioningMode, sendDeviceCommand,
  type Device, type DeviceOverview, type CommandResponse, type SinvertNativeStatus } from "../api";
import { commandNames, explainBlocker, groupState, number, summary, timestamp, type Group, type Tab, type Tone } from "./presentation";
import { requestedSinvertDevice, sinvertDeviceUrl } from "./routing";

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  const paths: Record<string, ReactNode> = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
    bolt: <path d="m13 2-8 12h6l-1 8 9-13h-7z"/>,
    alert: <><path d="m10.3 4.1-8 14a2 2 0 0 0 1.7 3h16a2 2 0 0 0 1.7-3l-8-14a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4m0 4h.01"/></>,
    settings: <><path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/></>,
    chip: <><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4"/><path d="M10 10h4v4h-4z"/></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M6.3 6.3A8 8 0 0 1 20 12M4 12a8 8 0 0 0 13.7 5.7"/></>,
    arrow: <path d="M5 12h14m-5-5 5 5-5 5"/>,
    check: <path d="m5 12 4 4L19 6"/>,
    play: <path d="m8 4 12 8-12 8z"/>,
    stop: <rect x="5" y="5" width="14" height="14" rx="2"/>,
    lock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/></>,
    link: <><path d="m10 13 4-4m-7 5-2 2a4 4 0 0 0 6 6l3-3m-4-9 3-3a4 4 0 0 1 6 6l-2 2"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    inverter: <><rect x="5" y="2" width="14" height="20" rx="2"/><path d="M8 6h8M8 10h8m-8 7c2-5 4 5 8 0"/></>,
    close: <path d="m6 6 12 12M6 18 18 6"/>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] ?? paths.grid}</svg>;
}
export function Badge({ tone = "muted", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`sv-badge sv-badge--${tone}`}><i/>{children}</span>;
}
function Empty({ children }: { children: ReactNode }) { return <div className="sv-empty"><Icon name="chip" size={28}/><p>{children}</p></div>; }
function GroupCard({ group, fresh, select }: { group: Group; fresh: boolean; select: () => void }) {
  const state = groupState(group, fresh);
  const enabled = group.configured !== false;
  const valid = fresh && group.measurement_quality === "plc_reported";
  const alarms = group.active_messages.filter(message => message.kind === "alarm").length;
  return <article className={`sv-inverter ${enabled ? "" : "sv-inverter--unused"}`}>
    <div className="sv-inverter-head"><span className="sv-device-icon"><Icon name="inverter" size={25}/></span><div><h3>Inverter {String(group.index).padStart(2,"0")}</h3><span>Posizione {group.index} del PLC</span></div><span className={`sv-dot sv-dot--${state.tone}`}/></div>
    <div className="sv-inverter-statusline"><Badge tone={state.tone}>{state.label}</Badge>{fresh && enabled && alarms > 0 && <span className="sv-mini-alert"><Icon name="alert" size={12}/>{alarms} {alarms === 1 ? "allarme PLC" : "allarmi PLC"}</span>}</div>
    {enabled ? <><div className="sv-inverter-power"><span>Potenza attiva</span><strong>{number(valid ? group.measurements.active_power : null)} <small>kW</small></strong></div>
    <div className="sv-mini-metrics"><div><span>Potenza reattiva</span><b>{number(valid ? group.measurements.reactive_power : null)} <small>kvar</small></b></div><div><span>Frequenza</span><b>{number(valid ? group.measurements.frequency : null, 2)} <small>Hz</small></b></div></div></> : <p className="sv-unused-body">Nessuna misura attesa per questa posizione.</p>}
    <div className="sv-inverter-foot"><span>{!enabled ? "Escluso dal controllo" : !fresh ? "Dati non aggiornati" : group.consent ? "Segnale di disponibilità attivo" : "Disponibilità non confermata"}</span><button onClick={select} aria-label={`Apri diagnostica inverter ${group.index}`}><Icon name="arrow" size={17}/></button></div>
  </article>;
}

type Outcome = { result: CommandResponse; at: string; kind: "check" | "send" };
const tabs: { key: Tab; label: string; icon: string }[] = [
  {key:"overview",label:"Panoramica",icon:"grid"}, {key:"alarms",label:"Allarmi e avvisi",icon:"alert"},
  {key:"diagnostics",label:"Diagnostica",icon:"chip"}, {key:"commissioning",label:"Collaudo",icon:"settings"},
];

export function SinvertDashboard() {
  const [devices, setDevices] = useState<Device[]>([]);
  const [selected, setSelected] = useState("");
  const [overview, setOverview] = useState<DeviceOverview | null>(null);
  const [tab, setTab] = useState<Tab>(() => {
    const requested = new URLSearchParams(window.location.search).get("tab");
    return ["overview","alarms","commissioning","diagnostics"].includes(requested ?? "") ? requested as Tab : "overview";
  });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [bench, setBench] = useState({active:false,remaining_seconds:0});
  const [cpuOnly, setCpuOnly] = useState(false);
  const [benchMessage, setBenchMessage] = useState("");
  const [native, setNative] = useState<SinvertNativeStatus>({active:false,state:"stopped",remaining_seconds:0});
  const [nativeExclusive, setNativeExclusive] = useState(false);
  const [nativeMessage, setNativeMessage] = useState("");
  const [raw, setRaw] = useState("");
  const [limit, setLimit] = useState("");
  const [saving, setSaving] = useState(false);
  const [settingsMessage, setSettingsMessage] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [actionError, setActionError] = useState("");
  const [groupIndex, setGroupIndex] = useState(1);
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const mounted = useRef(true);
  const inFlight = useRef(false);
  const commandInFlight = useRef(false);
  const selectedRef = useRef(selected); selectedRef.current = selected;
  const fetchData = useCallback(async (id: string) => {
    if (!id || inFlight.current) return;
    inFlight.current = true;
    try {
      const [data, benchState, nativeState] = await Promise.all([getDeviceOverview(id), getSinvertBench(id), getSinvertNative(id)]);
      if (mounted.current && selectedRef.current === id) setBench(benchState);
      if (mounted.current && selectedRef.current === id) setNative(nativeState);
      if (mounted.current && selectedRef.current === id) { setOverview(data); setLoadError(""); }
    } catch (error) { if (mounted.current && selectedRef.current === id) setLoadError(error instanceof Error ? error.message : "Acquisizione non disponibile"); }
    finally { inFlight.current = false; if (mounted.current) setLoading(false); }
  }, []);
  useEffect(() => {
    mounted.current = true;
    getDevices().then(list => {
      if (!mounted.current) return;
      const found = list.filter(device => device.protocol === "s7_tcp" && (device.brand === "SINVERT" || device.brand === "SINVERT RA1"));
      setDevices(found);
      const requested = requestedSinvertDevice(window.location.search);
      if (requested && !found.some(device => device.device_id === requested)) {
        setLoadError("Il PLC indicato nel link non è presente o non usa il profilo SINVERT S7. Nessun altro dispositivo è stato selezionato.");
        setLoading(false);
      } else if (found.length) setSelected(requested ?? found[0].device_id);
      else setLoading(false);
    }).catch(error => { if (mounted.current) { setLoadError(String(error)); setLoading(false); } });
    return () => { mounted.current = false; };
  }, []);
  useEffect(() => {
    if (!selected) return;
    setOverview(null); setBench({active:false,remaining_seconds:0}); setCpuOnly(false); setBenchMessage(""); setOutcome(null); setLoading(true);
    setNative({active:false,state:"stopped",remaining_seconds:0}); setNativeExclusive(false); setNativeMessage("");
    void fetchData(selected);
    const timer = window.setInterval(() => void fetchData(selected), 5000);
    return () => window.clearInterval(timer);
  }, [selected, fetchData]);
  useEffect(() => {
    if (selected) window.history.replaceState(null, "", sinvertDeviceUrl(selected) + (tab === "overview" ? "" : `&tab=${tab}`));
  }, [selected, tab]);
  const model = summary(overview, Boolean(loadError));
  const { monitor, fresh, configured, reporting, alarms, power } = model;
  const device = overview?.device ?? devices.find(entry => entry.device_id === selected);
  const max = Number(device?.connection_settings.sinvert_reference_max_raw ?? 0);
  const operational = device?.model === "M/TL S7-300 - Regolazione";
  const commissioning = Boolean(device?.model.includes("Collaudo comandi"));
  const profileEnabled = device?.connection_settings.sinvert_write_mode === "commissioning";
  const writable = fresh && commissioning && profileEnabled && !savingProfile;
  const startBlocked = !monitor || monitor.on_blockers.length > 0;
  const connection = !overview ? "In attesa" : fresh ? "Collegato" : "Da verificare";
  const problems = [...new Set((monitor?.on_blockers ?? []).map(explainBlocker))];
  const messages = (monitor?.groups ?? []).filter(group => group.configured === true).flatMap(group => group.active_messages.map(message => ({ ...message, index: group.index, complete: group.messages_complete })));
  const filtered = messages.filter(message => (filter === "all" || message.kind === filter) && `${message.label} ${message.address} inverter ${message.index}`.toLowerCase().includes(search.toLowerCase()));
  const rawValue = Number(raw);
  const numericValid = Boolean(raw.trim()) && Number.isFinite(rawValue) && rawValue >= 0 && rawValue <= max && max > 0;

  async function perform(key: string, value: number, intent: "check" | "send" = "check") {
    if (!device || commandInFlight.current || busy || (intent === "send" && !writable)) return;
    if (intent === "send" && key === "sinvert_power_reference_raw" && !native.active) return;
    commandInFlight.current=true;
    const deviceId=device.device_id;
    setBusy(key);setActionError("");
    try {
      const result=intent === "send"
        ? await sendDeviceCommand(deviceId,key,{value})
        : await checkSinvertCommand(deviceId,key,value);
      if (!mounted.current || selectedRef.current !== deviceId) return;
      setOutcome({result,at:new Date().toISOString(),kind:intent === "send" ? "send" : "check"});
      void fetchData(deviceId);
    } catch(error) {setActionError(error instanceof Error ? error.message : "Esito non disponibile: controllare prima di ripetere.");}
    finally {commandInFlight.current=false;setBusy(null);}
  }
  async function saveLimit() {
    if (!device || saving) return;
    setSaving(true); setSettingsMessage("");
    try {
      if (!limit.trim()) throw new Error("Inserire un limite numerico; 0 disabilita l'invio.");
      await saveSinvertReferenceLimit(device.device_id, Number(limit));
      setSettingsMessage("Limite locale salvato. Nessun riferimento inviato al PLC.");
      await fetchData(device.device_id);
    } catch (error) { setSettingsMessage(error instanceof Error ? error.message : "Salvataggio non riuscito"); }
    finally { setSaving(false); }
  }
  async function saveProfile(enabled: boolean) {
    if (!device || savingProfile || busy) return;
    const deviceId = device.device_id;
    setProfileMessage(""); setSavingProfile(true);
    try {
      const updated = await saveSinvertCommissioningMode(deviceId, enabled);
      if (!mounted.current || selectedRef.current !== deviceId) return;
      setOverview(current => current && current.device.device_id === deviceId ? { ...current, device: updated } : current);
            setProfileMessage(enabled
        ? "Comandi abilitati per questa pagina. Nessun comando inviato al PLC."
        : "Profilo riportato in sola lettura. Nessun comando inviato al PLC.");
    } catch (error) { setProfileMessage(error instanceof Error ? error.message : "Salvataggio del profilo non riuscito."); }
    finally { setSavingProfile(false); }
  }
  async function toggleBench() {
    if (!device || busy) return;
    setBusy("bench"); setBenchMessage("");
    try {
      const status=await setSinvertBench(device.device_id,!bench.active,cpuOnly);
      setBench(status);
      setBenchMessage(status.active ? "Banco attivo per 10 minuti. Il riferimento inviato resta scritto nel PLC." : "Banco disattivato. Controlli di campo ripristinati.");
    } catch(error) { setBenchMessage(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(null); }
  }
  function openDiagnostics(index: number) { setGroupIndex(index); setTab("diagnostics"); }
  async function nativeAction(stop: boolean) {
    if (!device || commandInFlight.current || busy) return;
    const id=device.device_id;
    commandInFlight.current=true; setBusy("native"); setNativeMessage("");
    try {
      const status=stop ? await stopSinvertNative(id) : await startSinvertNative(id,rawValue,bench.active,nativeExclusive);
      if (!mounted.current || selectedRef.current !== id) return;
      setNative(status);
      setNativeMessage(stop ? "Trasmissione fermata. Il riferimento non viene ripristinato: valgono selezione e fallback del PLC." : "Sessione avviata: riferimento confermato all'ingresso del regolatore, watchdog alimentato. Applicazione fisica da verificare.");
    } catch(error) {if(mounted.current && selectedRef.current===id) setNativeMessage(error instanceof Error ? error.message : String(error));}
    finally {commandInFlight.current=false;setBusy(null);void fetchData(id);}
  }
  const group = monitor?.groups.find(entry => entry.index === groupIndex);


  return <div className="sv-shell">
    <aside className="sv-sidebar">
      <a className="sv-brand" href="/" aria-label="Torna alla dashboard PV Guardian"><picture><source media="(max-width: 1050px)" srcSet="/favicon_cta.png"/><img src="/logo_HBA_STE.png" alt="HBA e STE"/></picture><span>PV Guardian<small>Supervisione fotovoltaica</small></span></a>
      <div className="sv-workspace-label">DISPOSITIVO <span>SINVERT</span></div>
      <nav aria-label="Navigazione SINVERT">{tabs.filter(item => device?.model !== "M/TL S7-300 - Regolazione" || item.key !== "commissioning").map(item => <button key={item.key} className={tab === item.key ? "active" : ""} aria-current={tab === item.key ? "page" : undefined} onClick={() => setTab(item.key)}><Icon name={item.icon}/>{item.label}{item.key === "alarms" && alarms.length > 0 && <em>{alarms.length}</em>}</button>)}</nav>
      <div className="sv-sidebar-divider"/>
      <p className="sv-nav-caption">CONNESSIONE SELEZIONATA</p>
      <div className="sv-plc-tile"><Icon name="chip"/><div><strong>PLC SINVERT</strong><span>{String(device?.connection_settings.host ?? "Nessun PLC")}</span></div><i className={`sv-dot sv-dot--${fresh ? "ok" : "muted"}`}/></div>
      <div className="sv-sidebar-bottom"><div><Icon name="lock" size={16}/><span>Controllo e diagnostica</span></div><p>Comandi rapidi disponibili quando il profilo di collaudo è abilitato.</p><a href="/">Torna alla dashboard <Icon name="arrow" size={16}/></a></div>
    </aside>
    <div className="sv-workspace">
      <header className="sv-topbar"><div><a className="sv-breadcrumb" href="/" aria-label="Torna alla dashboard PV Guardian">PV Guardian</a><span>/</span><strong>SINVERT</strong><span className="sv-preview">{device?.model === "M/TL S7-300 - Regolazione" ? "Regolazione" : "Profilo di collaudo"}</span></div><div><span className="sv-live"><i className={`sv-dot sv-dot--${fresh ? "ok" : "muted"}`}/>{fresh ? "Dati dal PLC" : "Dati da verificare"}</span><span className="sv-avatar">PV</span></div></header>
      <main className="sv-main">
        <div className="sv-page-heading"><div><div className="sv-eyebrow">SUPERVISIONE E CONTROLLO</div><h1>{tabs.find(item => item.key === tab)?.label === "Panoramica" ? "Dettaglio SINVERT" : tabs.find(item => item.key === tab)?.label}</h1><p>Un solo punto di controllo. Stato dei gruppi, disponibilità e richieste al PLC.</p></div><div className="sv-page-actions"><span><Icon name="clock" size={15}/>{timestamp(overview?.diagnostics.last_valid_data_at)}</span><button className="sv-button sv-button--white" disabled={loading || !selected} onClick={() => void fetchData(selected)}><Icon name="refresh" size={16}/>Aggiorna</button></div></div>
        {devices.length > 1 && <label className="sv-selector">PLC da visualizzare<select value={selected} disabled={Boolean(busy)} onChange={event => { const target=devices.find(d => d.device_id===event.target.value); if (target?.brand === "SINVERT RA1") window.location.assign(sinvertDeviceUrl(target.device_id)); else setSelected(event.target.value); }}>{devices.map(item => <option value={item.device_id} key={item.device_id}>{item.name}</option>)}</select></label>}
        {loadError && <div className="sv-notice sv-notice--bad" role="alert"><Icon name="alert"/><div><strong>Acquisizione non disponibile</strong><p>{loadError} Gli ultimi valori non sono un consenso operativo.</p></div></div>}
        {loading && !overview ? <Empty>Acquisizione dello stato del PLC…</Empty> : !device ? <Empty>Nessun dispositivo SINVERT configurato. Aggiungi il PLC in PV Guardian per visualizzarlo qui.</Empty> : !monitor ? <Empty>Diagnostica SINVERT non disponibile. Attendere il prossimo campione o verificare il profilo del dispositivo.</Empty> : <>
          {device.model === "M/TL S7-300 - Regolazione" && overview && <SinvertOperationalPanel
            device={device} overview={overview} native={native} refresh={() => fetchData(selected)}/>}
          <section className="sv-status-strip" aria-label="Stato collegamenti"><div><span className="sv-status-icon"><Icon name="chip"/></span><div><small>CONTROLLER</small><strong>SIMATIC S7-300</strong><span>{String(device.connection_settings.host)} · CP343-1</span></div><Badge tone={fresh ? "ok" : "warn"}>{connection}</Badge></div><span className="sv-status-separator"/><div><span className="sv-status-icon"><Icon name="link"/></span><div><small>FEEDBACK INVERTER</small><strong>{fresh ? `${reporting.length} di ${configured.length} gruppi con dati validi` : "Non confermati"}</strong><span>Distinti dalla connessione Ethernet al PLC</span></div></div><span className="sv-status-separator"/><div><span className="sv-status-icon"><Icon name="settings"/></span><div><small>MODALITÀ INTERFACCIA</small><strong>{operational ? "Regolazione nativa" : profileEnabled ? "Collaudo manuale" : "Consultazione"}</strong><span>{operational ? "Setpoint in kW e consensi PLC" : profileEnabled ? "Controlli PLC sempre attivi" : "Nessuna scrittura abilitata in questa pagina"}</span></div></div></section>

          {tab === "overview" && <>
            <div className={`sv-readiness ${!fresh || startBlocked ? "sv-readiness--warn" : "sv-readiness--ok"}`}><Icon name={!fresh || startBlocked ? "alert" : "check"} size={23}/><div><h2>{!fresh ? "Stato operativo da aggiornare" : startBlocked ? "Avvio non disponibile" : "Consensi presenti nel campione"}</h2><p>{!fresh ? "Attendere dati aggiornati prima di valutare i comandi." : startBlocked ? problems[0] : "La verifica del programma e dei consensi viene ripetuta prima di ogni invio."}</p></div><button onClick={() => setTab("commissioning")}>Vedi condizioni <Icon name="arrow" size={17}/></button></div>
            <section className="sv-kpis" aria-label="Riepilogo unità"><Metric label="GRUPPI CONFIGURATI" value={`${configured.length}`} unit="/ 4" note="Posizioni abilitate dal programma" icon="grid"/><Metric label="POTENZA ATTIVA" value={number(power)} unit="kW" note={power === null ? "Misura non disponibile o qualità non confermata" : "Somma dei gruppi · scala da validare sul campo"} icon="bolt"/><Metric label="BIT DI ALLARME ATTIVI" value={fresh ? String(alarms.length) : "—"} note="Finestre monitorate dei gruppi configurati" icon="alert" tone={alarms.length ? "bad" : "muted"}/><Metric label="ULTIMA ACQUISIZIONE" value={number(overview?.diagnostics.response_time_ms,0)} unit="ms" note={`${overview?.telemetry.length ?? 0} punti · ${overview?.diagnostics.failed_points ?? 0} errori di lettura`} icon="clock"/></section>
            <div className="sv-overview-layout"><div><div className="sv-section-title"><div><h2>Inverter dell'unità</h2><p>Disponibilità e misure riportate dal PLC.</p></div><span>FINO A 4 GRUPPI</span></div><div className="sv-inverter-grid">{monitor.groups.map(item => <GroupCard key={item.index} group={item} fresh={fresh} select={() => openDiagnostics(item.index)}/>)}</div><div className="sv-data-footnote"><Icon name="chip" size={16}/><p>Le indicazioni ON e contattore AC condividono la stessa logica del controller: non sono due conferme fisiche indipendenti.</p></div></div>
              {!operational && <aside className="sv-control-column"><section className="sv-panel"><div className="sv-panel-heading"><Icon name="settings"/><h2>Controllo del gruppo</h2></div><p>Le richieste agiscono su tutte le posizioni gestite da questo PLC.</p><button className="sv-button sv-button--primary sv-button--full" disabled={!writable || (startBlocked && !bench.active) || native.active || Boolean(busy)} onClick={() => void perform("sinvert_on_request",1,"send")}><Icon name="play" size={17}/>ON</button><button className="sv-button sv-button--stop sv-button--full" disabled={!writable || Boolean(busy)} onClick={() => void perform("sinvert_off_request",1,"send")}><Icon name="stop" size={16}/>OFF</button><div className="sv-control-hint"><Icon name="lock" size={16}/><span>{!profileEnabled ? "Comandi disponibili nella modalità Collaudo." : !fresh ? "Servono dati aggiornati dal PLC." : startBlocked ? "Avvio bloccato dalle condizioni del PLC." : "Ogni richiesta passa da una verifica preventiva."}</span></div><button className="sv-text-button" onClick={() => setTab("commissioning")}>Apri collaudo manuale <Icon name="arrow" size={16}/></button></section>
                <section className="sv-panel sv-power-panel"><div className="sv-panel-heading"><Icon name="bolt"/><h2>Regolazione potenza</h2></div><Badge tone="warn">Scala da validare</Badge><div className="sv-power-placeholder">— <small>kW / %</small></div><p>La conversione del riferimento non è ancora confermata. Il collaudo tecnico utilizza valori PLC grezzi.</p><button className="sv-text-button" onClick={() => setTab("commissioning")}>Vedi riferimento tecnico <Icon name="arrow" size={16}/></button></section>
              </aside>}</div>
          </>}

          {tab === "alarms" && <section className="sv-panel sv-table-panel"><div className="sv-section-title"><div><h2>Messaggi attivi del PLC</h2><p>Gruppi configurati · {fresh ? "ultimo campione disponibile" : "campione non aggiornato"}</p></div><Badge tone={alarms.length ? "bad" : "muted"}>{alarms.length} bit di allarme</Badge></div><div className="sv-table-tools"><div className="sv-segmented">{[["all","Tutti"],["alarm","Allarmi"],["warning","Avvisi"]].map(([value,label]) => <button key={value} className={filter === value ? "active" : ""} onClick={() => setFilter(value)}>{label}</button>)}</div><input aria-label="Cerca messaggi" placeholder="Cerca messaggio, inverter o indirizzo…" value={search} onChange={event => setSearch(event.target.value)}/></div><div className="sv-table-scroll"><table><thead><tr><th>Tipo</th><th>Inverter</th><th>Descrizione documentale</th><th>Indirizzo</th><th>Fonte</th></tr></thead><tbody>{filtered.map(message => <tr key={`${message.index}-${message.address}`}><td><Badge tone={message.kind === "alarm" ? "bad" : "warn"}>{message.kind === "alarm" ? "Allarme" : "Avviso"}</Badge></td><td>INV {String(message.index).padStart(2,"0")}</td><td>{message.label}</td><td><code>{message.address}</code></td><td>{message.manual_page ? `Manuale, p. ${message.manual_page}` : "Non documentato"}</td></tr>)}</tbody></table>{!filtered.length && <Empty>{messages.length ? "Nessun messaggio corrisponde al filtro." : "Nessun bit attivo nel campione delle finestre monitorate. Questo non certifica l'assenza di ogni allarme dell'impianto."}</Empty>}</div><p className="sv-source-note">Descrizioni dal manuale Siemens V1.0, da verificare nella variante software. Sono monitorati i primi 128 bit di avvisi e allarmi per inverter. Letture incomplete: {configured.some(item => !item.messages_complete) ? "sì" : "no"}.</p></section>}

          {tab === "commissioning" && device.model !== "M/TL S7-300 - Regolazione" && <>
            <section className="sv-panel"><div className="sv-section-title"><h2>Banco e registrazione prove</h2><a className="sv-button sv-button--white" href={sinvertTraceUrl(selected)}>Scarica traccia e comandi ZIP</a></div><p>Il polling viene registrato automaticamente sul gateway, anche a pagina chiusa, con rotazione fino a circa 40 MiB. Include valori grezzi, qualità, consensi ed esiti dei comandi PV Guardian. Le scritture Node-RED non sono incluse.</p><label className="sv-toggle"><input type="checkbox" checked={cpuOnly} disabled={bench.active} onChange={e=>setCpuOnly(e.target.checked)}/><span>Confermo: solo CPU e CP, nessun inverter o periferica collegata.</span></label><button className="sv-button sv-button--white" disabled={Boolean(busy) || (!bench.active && !cpuOnly)} onClick={()=>void toggleBench()}>{bench.active ? `Disattiva banco · ${bench.remaining_seconds}s residui` : "Attiva banco sola CPU · 10 minuti"}</button>{benchMessage && <p role="status">{benchMessage}</p>}{bench.active && <div className="sv-notice"><p>PROVA SU BANCO: le richieste possono essere scritte senza feedback inverter. I consensi PLC restano invariati. Il riferimento inviato resta nel PLC. Disattivare prima di collegare apparecchiature di campo.</p></div>}</section>
            <section className="sv-panel"><div className="sv-section-title"><div><h2>Reset allarmi</h2><p>Riconoscimento collettivo dei messaggi del PLC. Gli allarmi la cui causa è ancora presente possono restare attivi.</p></div><button className="sv-button sv-button--stop" disabled={!writable || Boolean(busy)} onClick={()=>void perform("sinvert_alarm_ack",1,"send")}>Reset allarmi</button></div><p className="sv-inline-result" role="status">{outcome?.result.command === "sinvert_alarm_ack" ? outcome.result.message : ""}</p></section>
            <section className="sv-panel"><h2>Reset</h2><p>Un clic invia TRUE sul bit AUTO/TEST della posizione, attende la rilettura TRUE e invia subito FALSE. È l'impulso richiesto sul selettore; non dimostra il reset degli allarmi.</p><p>Manual ON: {fresh ? String(monitor.general_status?.manual_on ?? "—") : "—"} · Selezione: {!fresh || monitor.general_status?.remote == null ? "—" : monitor.general_status.remote ? "Remote" : "Local"}</p><div className="sv-table-scroll"><table><thead><tr><th>Posizione</th><th>Richiesta / eco AUTO/TEST</th><th>Comando rapido</th></tr></thead><tbody>{monitor.groups.map(g=><tr key={g.index}><td>INV {g.index} · DB402.{842+194*(g.index-1)}.1</td><td>{!fresh || g.test_mode == null ? "—" : g.test_mode ? "TRUE" : "FALSE"} / {!fresh || g.test_feedback == null ? "—" : g.test_feedback ? "TRUE" : "FALSE"}</td><td><button className="sv-button sv-button--primary" disabled={!writable || g.configured!==true || Boolean(busy)} onClick={()=>void perform(`sinvert_unit_${g.index}_reset`,1,"send")}>Reset</button></td></tr>)}</tbody></table></div></section>
            <div className="sv-notice"><Icon name="settings"/><div><strong>Collaudo manuale · intero PLC</strong><p>Premi il comando e controlla l'esito. Una risposta S7 positiva non conferma il movimento o la produzione dell'inverter.</p></div></div>
            <div className="sv-commissioning-grid"><section className="sv-panel"><div className="sv-panel-heading"><h2>1. Condizioni di controllo</h2><Badge tone={fresh && !startBlocked ? "ok" : "warn"}>{fresh && !startBlocked ? "Da verificare online" : "Blocchi presenti"}</Badge></div><ul className="sv-condition-list"><Condition ok={fresh} title="Collegamento al PLC" detail={fresh ? "Dati aggiornati disponibili" : "Collegamento o dati non confermati"}/><Condition ok={reporting.length === configured.length && configured.length > 0 && fresh} title="Feedback dei gruppi" detail={`${fresh ? reporting.length : 0} di ${configured.length} gruppi con misure di qualità confermata dal PLC`}/><Condition ok={fresh && !startBlocked} title="Disponibilità all'avvio" detail={problems[0] ?? "Nessun blocco nel campione; serve la verifica online"}/><Condition ok={profileEnabled && commissioning} title="Profilo di collaudo" detail={profileEnabled && commissioning ? "Abilitato nelle impostazioni locali" : "Scritture non abilitate nel profilo"}/></ul><button className="sv-button sv-button--white" disabled={Boolean(busy)} onClick={() => void perform("sinvert_on_request",1)}><Icon name="refresh" size={16}/>{busy === "sinvert_on_request" ? "Verifica in corso…" : "Verifica avvio · sola lettura"}</button><details className="sv-details"><summary>Tutte le condizioni rilevate</summary><ul>{[...new Set(monitor.power_blockers.map(explainBlocker))].map(item => <li key={item}>{item}</li>)}</ul></details></section>
              <section className="sv-panel"><div className="sv-panel-heading"><h2>2. Richieste manuali</h2><Icon name="lock"/></div><div className="sv-profile-setting"><strong>Impostazione del profilo nell'app</strong><p>{profileEnabled ? "Collaudo manuale abilitato nel profilo." : "Il profilo è in sola lettura. Il pulsante abilita il collaudo e i comandi della pagina."}</p>{commissioning ? <button className={profileEnabled ? "sv-button sv-button--white" : "sv-button sv-button--primary"} type="button" disabled={savingProfile || Boolean(busy)} onClick={() => void saveProfile(!profileEnabled)}>{savingProfile ? "Salvataggio?" : profileEnabled ? "Riporta il profilo in sola lettura" : "Abilita profilo di collaudo nell'app"}</button> : <p>Per i comandi selezionare il modello ?M/TL S7-300 - Collaudo comandi? nella configurazione del dispositivo.</p>}{profileMessage && <p role="status">{profileMessage}</p>}<small>Salva solo un?impostazione di PV Guardian: non scrive nel PLC e non supera M55 o altri interblocchi.</small></div><p>Comandi rapidi: ogni clic invia subito la richiesta, con controlli online nel backend.</p><div className="sv-command-pair"><button className="sv-button sv-button--primary" disabled={!writable || (startBlocked && !bench.active) || native.active || Boolean(busy)} onClick={() => void perform("sinvert_on_request",1,"send")}><Icon name="play" size={16}/>ON</button><button className="sv-button sv-button--stop" disabled={!writable || Boolean(busy)} onClick={() => void perform("sinvert_off_request",1,"send")}><Icon name="stop" size={16}/>OFF</button></div><button className="sv-text-button" disabled={Boolean(busy)} onClick={() => void perform("sinvert_off_request",1)}>Verifica arresto senza inviare <Icon name="arrow" size={16}/></button><p className="sv-source-note">L'arresto software non sostituisce l'arresto di emergenza dell'impianto.</p></section></div>
            <section className="sv-panel"><div className="sv-section-title"><h2>Canale nativo e watchdog</h2><Badge tone={native.active ? "ok" : native.state === "fault" ? "warn" : "muted"}>{native.active ? "ATTIVO" : native.state === "fault" ? "ERRORE" : "FERMO"}</Badge></div><p>Inserire il valore PLC iniziale nel campo potenza sottostante. L'avvio lo invia al regolatore e abilita la copia esterna A/B, senza forzare remoto, M55 o uscite.</p><label className="sv-toggle"><input type="checkbox" checked={nativeExclusive} disabled={native.active} onChange={e=>setNativeExclusive(e.target.checked)}/><span>Confermo il riferimento iniziale e il controllo esclusivo del canale: nessun altro mittente o comando HMI/TEST durante la sessione.</span></label><p>Modo: <strong>{bench.active ? "BANCO SOLA CPU" : "COLLAUDO CON INVERTER - consensi PLC richiesti"}</strong>. Con inverter collegato, disattivare il banco sola CPU.</p><div className="sv-command-pair"><button className="sv-button sv-button--primary" disabled={!writable || !numericValid || !nativeExclusive || native.active || Boolean(busy)} onClick={()=>void nativeAction(false)}>Avvia con il riferimento inserito</button><button className="sv-button sv-button--stop" disabled={Boolean(busy)} onClick={()=>void nativeAction(true)}>Ferma canale nativo</button></div><p role="status">{native.error || native.cleanup_error || (native.active ? `Invii: ${native.sent_count}; ${native.remaining_seconds}s residui. Watchdog: ${native.feedback?.watchdog_healthy ? "valido" : "da verificare"}. Ingresso regolatore: ${native.feedback?.regulator_input_confirmed ? "confermato" : "da verificare"}.` : nativeMessage || "Nessuna trasmissione nativa attiva.")}</p><small>Sessione massima 10 minuti, anche a pagina chiusa. Arresto per errori o perdita dei consensi, senza riconnessione automatica. Dopo l'arresto serve un nuovo avvio esplicito. OFF interrompe il canale prima della richiesta di arresto; per ON e comandi HMI fermare prima il canale.</small></section><section className="sv-panel sv-power-panel"><div className="sv-section-title"><div><h2>Riferimento di potenza · collaudo tecnico</h2><p>Valori PLC grezzi. Nessuna equivalenza automatica con kW o percentuale.</p></div><Badge tone="warn">Unità da confermare</Badge></div><div className="sv-reference-track">{[["Esterno",monitor.reference_chain.controller_a_external_raw],["Copia PLC",monitor.reference_chain.controller_a_copied_raw],["Ingresso regolatore",monitor.reference_chain.controller_a_input_raw],["Dopo selezione / rampa",monitor.reference_chain.controller_a_processed_raw]].map(([label,value], index) => <div key={String(label)}><span><em>{index+1}</em>{label}</span><strong>{fresh ? number(value as number | null,3) : "—"}</strong></div>)}</div><p className="sv-source-note">Ultimo riferimento trasmesso dal canale nativo: {number(native.raw_value,3)} (valore PLC).</p><p className="sv-source-note">Esterno è il valore scritto nel PLC. La copia e l’ingresso regolatore mostrano se il programma lo ha trasferito; non sono una conferma dell’inverter.</p><p className="sv-source-note">Fallback P_ERSATZ configurato: {number(monitor.reference_chain.controller_fallback_a,3)} kW/container (commento Martinengo, layout confrontato con il banco). La ricezione di un valore non dimostra che sia stato selezionato o applicato dall'inverter.</p><div className="sv-reference-form"><label>Potenza da inviare <span>VALORE PLC · MAX {number(max,3)}</span><input type="number" min="0" max={max} step="any" placeholder="Inserisci un valore PLC" value={raw} onChange={event => setRaw(event.target.value)} onKeyDown={event=>{if(event.key==="Enter" && !event.repeat && numericValid && writable && native.active) void perform("sinvert_power_reference_raw",rawValue,"send");}}/></label><button className="sv-button sv-button--primary" disabled={!native.active || !numericValid || !writable || (!bench.active && monitor.power_blockers.length > 0) || Boolean(busy)} onClick={() => void perform("sinvert_power_reference_raw",rawValue,"send")}>Invia potenza <Icon name="arrow" size={16}/></button></div><p className="sv-power-result sv-inline-result" role="status">{outcome?.result.command === "sinvert_power_reference_raw" ? outcome.result.message : ""}</p><details className="sv-details" open><summary>Impostazioni del limite locale · attuale {number(max,3)}</summary><p>Questo limite controlla l'intervallo accettato dall'app, non la potenza nominale. Con 0 l'invio è disabilitato.</p><div className="sv-reference-form"><label>Massimo valore PLC consentito<input type="number" min="0" max="1000000" step="any" value={limit} placeholder={String(max)} onChange={event => setLimit(event.target.value)}/></label><button className="sv-button sv-button--white" disabled={saving || !limit.trim()} onClick={() => void saveLimit()}>{saving ? "Salvataggio…" : "Salva solo nell'app"}</button></div>{settingsMessage && <p role="status">{settingsMessage}</p>}</details></section>
          </>}

          {tab === "diagnostics" && <div className="sv-diagnostic-layout"><section className="sv-panel"><div className="sv-section-title"><div><h2>Origine dei segnali</h2><p>Dati di progetto per la verifica tecnica.</p></div><select aria-label="Inverter da analizzare" value={groupIndex} onChange={event => setGroupIndex(Number(event.target.value))}>{monitor.groups.map(item => <option key={item.index} value={item.index}>Inverter {item.index}</option>)}</select></div>{group && <><dl className="sv-definition-list"><div><dt>Configurato nel PLC</dt><dd>{group.configured === null ? "Non noto" : group.configured ? "Sì" : "No"}</dd></div><div><dt>Codice stato della variante</dt><dd>{group.state_code ?? "—"} · {group.state_label}</dd></div><div><dt>Segnale disponibilità M55</dt><dd>{group.consent === null ? "Non noto" : group.consent ? "Attivo" : "Assente"}</dd></div><div><dt>ON HMI / contattore AC HMI</dt><dd>{group.hmi_on == null ? "—" : String(group.hmi_on)} / {group.hmi_ac_contactor == null ? "—" : String(group.hmi_ac_contactor)}</dd></div><div><dt>Qualità delle misure</dt><dd>{group.measurement_quality}</dd></div></dl><h3>Condizioni della formula</h3>{group.consent_reasons.length ? <ul className="sv-technical-reasons">{group.consent_reasons.map(item => <li key={item}><code>{item}</code></li>)}</ul> : <p>Nessuna discrepanza rilevata tra le sorgenti acquisite.</p>}<div className="sv-notice"><Icon name="chip"/><p>I feedback HMI ON e contattore AC derivano dalla stessa formula M55. Il campione non è atomico rispetto alla scansione PLC.</p></div></>}</section><section className="sv-panel"><h2>Acquisizione</h2><dl className="sv-definition-list"><div><dt>Protocollo</dt><dd>S7 TCP · porta {String(device.connection_settings.port ?? 102)}</dd></div><div><dt>Rack / slot</dt><dd>{String(device.connection_settings.rack ?? 0)} / {String(device.connection_settings.slot ?? 2)}</dd></div><div><dt>Ultimo campione</dt><dd>{timestamp(overview?.diagnostics.last_valid_data_at)}</dd></div><div><dt>Punti esposti</dt><dd>{overview?.telemetry.length ?? 0}</dd></div><div><dt>Letture non riuscite</dt><dd>{overview?.diagnostics.failed_points ?? 0}</dd></div><div><dt>Conferma fisica dei comandi</dt><dd>Non validata</dd></div></dl><details className="sv-details"><summary>Parametri fallback e dinamica del regolatore</summary><p>DB579 - Parkregler_Parameter. Unità dai commenti Martinengo v3.0; la durata del ciclo e la variante PLC vanno verificate sull'impianto.</p><dl className="sv-definition-list">{overview?.telemetry.filter(point => ["controller_fallback_a", "controller_fallback_b", "controller_p_gradient", "controller_q_gradient", "controller_p_range", "controller_q_range", "controller_p_max_per_unit", "controller_s_max_per_unit"].includes(point.key)).map(point => <div key={point.key}><dt>{point.label}</dt><dd>{point.display_value} {point.unit}</dd></div>)}</dl></details><details className="sv-details"><summary>Telemetria grezza e qualità</summary><div className="sv-table-scroll sv-raw-table"><table><thead><tr><th>Segnale</th><th>Raw</th><th>Valore</th></tr></thead><tbody>{overview?.telemetry.map(point => <tr key={point.key}><td>{point.label}</td><td><code>{String(point.raw_value ?? "—")}</code></td><td>{point.display_value} {point.unit}</td></tr>)}</tbody></table></div></details></section></div>}

          {(outcome || actionError) && <section className="sv-panel sv-outcome" aria-live="polite"><div className="sv-panel-heading"><h2>Ultima operazione</h2><span>{outcome ? timestamp(outcome.at) : ""}</span></div>{actionError ? <div className="sv-notice sv-notice--bad"><Icon name="alert"/><p>{actionError}</p></div> : outcome && <><div className="sv-outcome-title"><Badge tone={outcome.result.success ? "ok" : "warn"}>{outcome.kind === "check" ? "Verifica in sola lettura" : "Richiesta al PLC"}</Badge><strong>{commandNames[outcome.result.command] ?? outcome.result.command}</strong></div><p>{outcome.kind === "check" ? outcome.result.success ? "Controlli superati. Nessun comando è stato inviato." : outcome.result.message : outcome.result.message}</p><div className="sv-result-steps"><span className={outcome.result.diagnostics.write_accepted ? "done" : ""}><Icon name={outcome.result.diagnostics.write_accepted ? "check" : "clock"} size={16}/>Accettazione S7</span><Icon name="arrow" size={15}/><span className={outcome.result.diagnostics.request_consumed || outcome.result.diagnostics.regulator_input_confirmed ? "done" : ""}><Icon name={outcome.result.diagnostics.request_consumed || outcome.result.diagnostics.regulator_input_confirmed ? "check" : "clock"} size={16}/>{outcome.result.command === "sinvert_power_reference_raw" ? "Ingresso regolatore" : "Elaborazione PLC"}</span><Icon name="arrow" size={15}/><span><Icon name="clock" size={16}/>Riscontro fisico non confermato</span></div><details className="sv-details"><summary>Dettagli tecnici dell'esito</summary><pre>{JSON.stringify(outcome.result.diagnostics,null,2)}</pre></details></>}</section>}
        </>}
        <footer className="sv-footer"><span><i className="sv-dot sv-dot--ok"/>PV Guardian · SINVERT</span><span>Profilo di collaudo · riscontro fisico da validare</span><span>{timestamp(overview?.diagnostics.last_valid_data_at)} · nessun dato simulato</span></footer>
      </main>
    </div>
    <nav className="sv-mobile-nav" aria-label="Navigazione mobile SINVERT">{tabs.filter(item => device?.model !== "M/TL S7-300 - Regolazione" || item.key !== "commissioning").map(item => <button key={item.key} className={tab === item.key ? "active" : ""} aria-current={tab === item.key ? "page" : undefined} onClick={() => setTab(item.key)}><Icon name={item.icon} size={20}/>{item.label}</button>)}</nav>
    {busy && <div className="sv-working" role="status"><Icon name="refresh" size={17}/>{commandNames[busy] ?? "Operazione"} · controlli in corso…</div>}

  </div>;
}

export function Metric({ label, value, unit, note, icon, tone }: { label: string; value: string; unit?: string; note: string; icon: string; tone?: Tone }) {
  return <article className={`sv-metric ${tone === "bad" ? "sv-metric--alert" : ""}`}><div><span>{label}</span><Icon name={icon} size={18}/></div><strong>{value} {unit && <small>{unit}</small>}</strong><p>{note}</p></article>;
}
function Condition({ ok, title, detail }: { ok: boolean; title: string; detail: string }) {
  return <li><span className={`sv-condition-icon ${ok ? "sv-condition-icon--ok" : ""}`}><Icon name={ok ? "check" : "alert"} size={17}/></span><div><strong>{title}</strong><p>{detail}</p></div></li>;
}
