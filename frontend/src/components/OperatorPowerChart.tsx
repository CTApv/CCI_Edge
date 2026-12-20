import { memo, useEffect, useMemo, useRef, useState } from "react";
import { getDashboardPowerHistory, type FleetPowerHistoryResponse } from "../api";
import { POWER_HISTORY_RANGE_PRESETS as presets } from "./PowerHistoryChart";
import "./OperatorPowerChart.css";

type WindowSpec = { duration: number; end: number | null; calendar?: boolean };

function calendarWindow(offset: number, anchor = Date.now()): WindowSpec {
  const start = new Date(anchor);
  start.setHours(0,0,0,0);
  start.setDate(start.getDate()+offset);
  const end = new Date(start);
  end.setDate(end.getDate()+1);
  return { duration: end.getTime()-start.getTime(), end: end.getTime() > Date.now() ? null : end.getTime(), calendar:true };
}

function windowStart(range: WindowSpec, end: number) {
  return range.calendar && range.end === null ? new Date(end).setHours(0,0,0,0) : end - range.duration;
}
type Snapshot = { data: FleetPowerHistoryResponse; start: number; end: number };
const format = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 2 });
const shortDate = new Intl.DateTimeFormat("it-IT", { day: "2-digit", month: "short" });
const clock = new Intl.DateTimeFormat("it-IT", { hour: "2-digit", minute: "2-digit" });
const stamp = (ms: number) => Number.isFinite(ms) ? shortDate.format(ms) + " · " + clock.format(ms) : "—";
const day = 86400000;
const value = (kw: number) => Number.isFinite(kw) ? format.format(kw) + " kW" : "—";
const local = (ms: number) => new Date(ms - new Date(ms).getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const total = "plant";
const palette = ["var(--accent-cool)", "var(--accent-warm)", "#b18af7", "#fb8969", "#53bdde", "#cb7fbe"];
const sampleColor = (index: number) => palette[index] ?? "hsl(" + ((index * 137) % 360) + " 64% 55%)";

function useTrend(range: WindowSpec) {
  const cache = useRef(new Map<string, Snapshot>());
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const key = JSON.stringify(range) + (range.calendar ? new Date().toDateString() : "");
    const controller = new AbortController();
    const { signal } = controller;
    const saved = cache.current.get(key);
    setSnapshot(saved);
    setError("");
    const live = range.end === null;
    const delay = range.duration >= 30 * day ? 120000 : range.duration >= 7 * day ? 60000 :
      range.duration >= day ? 30000 : 10000;
    let timer: number;
    let busy = false;
    async function update() {
      if (busy || document.hidden || signal.aborted) return;
      window.clearTimeout(timer);
      busy = true;
      const end = range.end ?? Date.now();
      const start = windowStart(range, end);
      const max = presets.find(p => p.durationMs >= range.duration)?.maxPoints ?? 900;
      try {
        const data = await getDashboardPowerHistory({
          start: new Date(start).toISOString(), end: new Date(end).toISOString(),
          max_points: max, compact: true,
        }, signal);
        if (signal.aborted) return;
        const next = { data, start, end };
        cache.current.delete(key);
        cache.current.set(key, next);
        if (cache.current.size > 5) cache.current.delete(cache.current.keys().next().value!);
        setError("");
        setSnapshot(next);
      } catch {
        if (!signal.aborted) setError("Storico non aggiornato");
      } finally {
        busy = false;
        if (live && !signal.aborted) timer = window.setTimeout(update, delay);
      }
    }
    const resume = () => { if (!document.hidden && (live || !cache.current.has(key))) void update(); };
    document.addEventListener("visibilitychange", resume);
    timer = window.setTimeout(update, saved ? 0 : 90);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [range, retry]);
  return { snapshot, error, reload: () => setRetry(i => i + 1) };
}

function Period({ range, change }: { range: WindowSpec; change: (next: WindowSpec) => void }) {
  const [edit, setEdit] = useState(false);
  const [warning, setWarning] = useState("");
  const { duration, end } = range;
  const until = end ?? Date.now();
  function shift(step: number) {
    if (range.calendar) {
      change(calendarWindow(step, windowStart(range, until)));
      setEdit(false);
      return;
    }
    const next = until + duration * step;
    change({ duration, end: next >= Date.now() - 1000 ? null : next });
    setEdit(false);
  }
  return <>
    <div className="op-period">
      <div className="op-presets" role="group" aria-label="Durata">
        {["Oggi", "Ieri"].map((label,i) => <button type="button" key={label}
          aria-pressed={!!range.calendar && end === calendarWindow(-i).end}
          onClick={() => {change(calendarWindow(-i)); setEdit(false);}}>{label}</button>)}
        {presets.map(p => <button key={p.id} type="button" aria-pressed={!range.calendar && p.durationMs === duration}
          onClick={() => { change({ duration: p.durationMs, end: null }); setEdit(false); }}>{p.label}</button>)}
      </div>
      <div className="op-nav">
        <button type="button" aria-label="Periodo precedente" onClick={() => shift(-1)}>‹</button>
        <button type="button" aria-expanded={edit} onClick={() => { setWarning(""); setEdit(!edit); }}>Intervallo</button>
        <button type="button" aria-label="Periodo successivo" disabled={!end} onClick={() => shift(1)}>›</button>
        <button type="button" aria-pressed={!end} onClick={() => { change(range.calendar ? calendarWindow(0) : { duration, end: null }); setEdit(false); }}>Live</button>
      </div>
    </div>
    {edit && <form className="op-editor" onSubmit={event => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      const start = Date.parse(String(fields.get("from")));
      const stop = Date.parse(String(fields.get("to")));
      if (!(stop > start && stop <= Date.now())) return setWarning("Scegli una fine successiva all’inizio e non futura.");
      change({ duration: stop - start, end: stop });
      setEdit(false);
    }}>
      <label>Dal <input name="from" type="datetime-local" required defaultValue={local(windowStart(range,until))} /></label>
      <label>Al <input name="to" type="datetime-local" required defaultValue={local(until)} /></label>
      <button>Applica</button>
      {warning && <span role="alert">{warning}</span>}
    </form>}
  </>;
}

type Line = { id: string; label: string; values: number[]; color: string };
function Plot({ snapshot, lines }: { snapshot: Snapshot; lines: Line[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  const [cursor, setCursor] = useState<number | null>(null);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(180, Math.floor(entry.contentRect.width))));
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  const { data, start, end } = snapshot;
  const height = width < 500 ? 246 : 292;
  const left = 60, right = width - 18, bottom = height - 33;
  const geometry = useMemo(() => {
    const times = data.labels.map(t => Date.parse(t));
    const x = (ms: number) => left + (ms - start) / (end - start) * (right - left);
    let lo = 0, hi = 0;
    for (const line of lines) for (const kw of line.values) {
      if (Number.isFinite(kw)) { hi = Math.max(hi, kw); lo = Math.min(lo, kw); }
    }
    const raw = Math.max(hi - lo, .04) / 4;
    const magnitude = 10 ** Math.floor(Math.log10(raw));
    const step = Math.ceil(raw / magnitude) * magnitude;
    const min = Math.floor(lo / step) * step;
    const max = Math.max(min + step, Math.ceil(hi / step) * step);
    const y = (kw: number) => bottom - (kw - min) / (max - min) * (bottom - 20);
    const ticks = Array.from({length: Math.round((max-min)/step)+1}, (_,i) => min+i*step);
    const paths = lines.map(line => {
      const coords = times.map((t,i) => Number.isFinite(line.values[i]) && Number.isFinite(t)
        ? x(t).toFixed(2) + "," + y(line.values[i]).toFixed(2) : "");
      const d = coords.map((point,i) => point ? (coords[i-1] ? "L" : "M")+point : "").join("");
      const fill = coords.map((point,i) => !point ? "" :
        (coords[i-1] ? "L" : "M"+x(times[i])+","+y(0)+"L")+point+
        (coords[i+1] ? "" : "L"+x(times[i])+","+y(0)+"Z")).join("");
      return { ...line, d, fill };
    });
    return { x, y, times, ticks, paths };
  }, [data, start, end, lines, bottom, right]);
  const { x, y, times, ticks, paths } = geometry;
  const last = times.length - 1;
  const active = cursor === null ? last : Math.min(last, cursor);
  const marker = x(times[active]);
  const count = Math.max(2, Math.floor((right-left) / (end-start > day ? 110 : 92)));
  const indexAt = (px: number) => {
    let a = 0, b = last;
    while (a < b) {
      const mid = Math.floor((a+b)/2);
      if (x(times[mid]) < px) a = mid+1;
      else b = mid;
    }
    return a > 0 && px-x(times[a-1]) < x(times[a])-px ? a-1 : a;
  };
  return <div ref={ref} className="op-plot">
    <svg width="100%" height={height} viewBox={"0 0 "+width+" "+height}
      role="slider" aria-label="Potenza per campione" tabIndex={0}
      aria-valuemin={0} aria-valuemax={last} aria-valuenow={active}
      aria-valuetext={stamp(times[active])+" "+value(lines[0].values[active])}
      onPointerMove={event => setCursor(indexAt(event.clientX - event.currentTarget.getBoundingClientRect().left))}
      onPointerDown={event => setCursor(indexAt(event.clientX - event.currentTarget.getBoundingClientRect().left))}
      onPointerLeave={() => setCursor(null)} onBlur={() => setCursor(null)}
      onKeyDown={event => {
        if (event.key === "Escape") setCursor(null);
        if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
          event.preventDefault();
          setCursor(Math.max(0, Math.min(last,active+(event.key==="ArrowRight"?1:-1))));
        }
      }}>
      <defs><linearGradient id="op-fill" x1="0" x2="0" y1="0" y2="1">
        <stop stopColor={lines[0].color} stopOpacity=".32"/><stop offset="100%" stopColor={lines[0].color} stopOpacity=".015"/>
      </linearGradient></defs>
      <text x="0" y="12">kW</text>
      {ticks.map(tick => <g key={tick}>
        <line x1={left} x2={right} y1={y(tick)} y2={y(tick)} stroke="var(--panel-border)" strokeDasharray={tick ? "4 4" : undefined}/>
        <text textAnchor="end" x={left-9} y={y(tick)+4}>{format.format(tick)}</text>
      </g>)}
      {Array.from({ length: count+1 }, (_,i) => {
        const ms = start+(end-start)*i/count;
        return <text key={i} x={x(ms)} y={height-7} textAnchor={!i?"start":i===count?"end":"middle"}>
          {end-start >= 3*day ? shortDate.format(ms) : clock.format(ms)}
        </text>;
      })}
      <g className="op-draw">
        {paths.length === 1 && <path d={paths[0].fill} fill="url(#op-fill)"/>}
        {paths.map(line => <path key={line.id} d={line.d} fill="none" stroke={line.color}
          strokeWidth={paths.length === 1 || line.id === total ? 2.6 : 1.7} strokeLinejoin="round"/>)}
      </g>
      {cursor !== null && <line x1={marker} x2={marker} y1="12" y2={bottom} stroke="var(--text-soft)" strokeDasharray="3 3"/>}
      {lines.map(line => Number.isFinite(line.values[active]) && <circle key={line.id} cx={marker}
        cy={y(line.values[active])} r="4" fill={line.color} stroke="var(--panel-strong)" strokeWidth="2"/>)}
    </svg>
    <div className="op-readout">
      <time>{cursor === null ? "Ultimo campione" : "Campione"} · {stamp(times[active])}</time>
      {lines.map(line => <span key={line.id} title={line.label}>
        <i style={{ background:line.color }}/><span>{line.label}</span><b>{value(line.values[active])}</b>
      </span>)}
    </div>
  </div>;
}

export const OperatorPowerChart = memo(function OperatorPowerChart() {
  const [range, setRange] = useState<WindowSpec>({ duration:day, end:null });
  const [selected, setSelected] = useState<string[]>([total]);
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const { snapshot, error, reload } = useTrend(range);
  const data = snapshot?.data;
  const all = useMemo<Line[]>(() => !data ? [] : [
    { id:total, label:"Totale impianto", values:data.total_series.values, color:"var(--accent)" },
    ...data.device_series.map((line,i) => ({ id:line.device_id ?? String(i), label:line.label,
      values:line.values, color:sampleColor(i) })),
  ], [data]);
  const lines = useMemo(() => {
    const picked = all.filter(line => selected.includes(line.id));
    return picked.length ? picked : all.slice(0,1);
  }, [all,selected]);
  const matches = all.slice(1).filter(line => line.label.toLowerCase().includes(search.trim().toLowerCase()));
  const peak = useMemo(() => {
    if (!data || !lines.length) return -1;
    const values = lines[0].values;
    return values.reduce((best,n,i) => Number.isFinite(n) && (best < 0 || n > values[best]) ? i : best,-1);
  }, [data,lines]);
  const ready = !!snapshot && !!data?.labels.length && snapshot.end > snapshot.start;
  return <div className="op-trend">
    <div className="op-heading">
      <div><p className="panel-kicker">Andamento impianto</p><h2>Potenza attiva</h2></div>
      {ready && <div className="op-stat">
        <span>{stamp(snapshot.start)} — {stamp(snapshot.end)}</span>
        {peak >= 0 && lines.length === 1 && <strong>Picco {value(lines[0].values[peak])} · {stamp(Date.parse(data.labels[peak]))}</strong>}
      </div>}
    </div>
    <Period range={range} change={setRange}/>
    <div className="op-series">
      <button type="button" aria-pressed={lines.length===1 && lines[0].id===total}
        onClick={() => {setSelected([total]);setOpen(false);}}>Totale impianto</button>
      <button type="button" aria-expanded={open} disabled={all.length<2}
        onClick={() => setOpen(!open)}>Inverter · {Math.max(0,all.length-1)} {open?"▴":"▾"}</button>
      {lines.length > 1 && <span>{lines.length} curve visibili</span>}
      {ready && <small>{data.labels.length} campioni</small>}
    </div>
    {open && <div className="op-picker">
      <div><input type="search" placeholder="Cerca inverter" aria-label="Cerca inverter"
        value={search} onChange={event => setSearch(event.target.value)} />
        <button type="button" disabled={!matches.length} onClick={() => setSelected(matches.map(line => line.id))}>
          {search ? "Confronta risultati":"Tutti gli inverter"}</button>
        <button type="button" onClick={() => setOpen(false)}>Chiudi</button>
      </div>
      <div className="op-options">
        {[...all.slice(0,1),...matches].map(line => <label key={line.id}>
          <input type="checkbox" checked={lines.includes(line)} onChange={() => {
            const ids = lines.filter(l => l !== line).map(l => l.id);
            if (!lines.includes(line)) ids.push(line.id);
            setSelected(ids.length ? ids : [total]);
          }}/><i style={{background:line.color}}/>{line.label}
          {line.id !== total && <button type="button" onClick={() => {setSelected([line.id]);setOpen(false);}}>Solo</button>}
        </label>)}
        {!matches.length && <span>Nessun inverter trovato</span>}
      </div>
    </div>}
    {error && <div role="alert">{error} <button type="button" onClick={reload}>Riprova</button></div>}
    {ready ? <Plot snapshot={snapshot} lines={lines} key={JSON.stringify(range)}/>
      : <div className="op-wait" role="status">{error ? "Dati non disponibili" : data ?
        "Nessun campione nel periodo selezionato" : "Caricamento potenza…"}</div>}
  </div>;
});
