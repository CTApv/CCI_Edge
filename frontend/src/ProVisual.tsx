import { useState, useEffect, useRef, useMemo, type ReactNode } from "react";
import {
  getDashboardPowerHistory,
  type DashboardSummary,
  type Device,
  type DeviceOverview,
  type FleetControlStatus,
  type FleetPowerHistoryResponse,
  type SystemHealthResponse,
} from "./api";
import "./visual.css";

type Props = {
  summary: DashboardSummary | null;
  devices: Device[];
  fleetControl: FleetControlStatus | null;
  systemHealth: SystemHealthResponse | null;
  deviceOverviewMap: Record<string, DeviceOverview | null>;
  powerHistory: FleetPowerHistoryResponse | null;
  error: string | null;
  exit: () => void;
};
const root = import.meta.env.VITE_API_BASE_URL?.trim() || "/api";
async function read(path: string, token: string) {
  const response = await fetch(root + "/visual/" + path, {
    headers: { Authorization: "Bearer " + token },
    cache: "no-store",
  });
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => ({}))).detail ||
        "Servizio tecnico non disponibile",
    );
  return response.json();
}
export default function Visual(props: Props) {
  const [session, set] = useState<{ token: string; scada: boolean } | null>(
      null,
    ),
    [message, msg] = useState("");
  const exit = useRef(props.exit);
  exit.current = props.exit;
  useEffect(() => {
    if (!session) return;
    let timer = 0;
    const reset = () => {
      clearTimeout(timer);
      timer = window.setTimeout(() => exit.current(), 900000);
    };
    const check = setInterval(
      () => read("session", session.token).catch(() => exit.current()),
      300000,
    );
    reset();
    window.addEventListener("pointerdown", reset);
    window.addEventListener("keydown", reset);
    return () => {
      clearInterval(check);
      clearTimeout(timer);
      window.removeEventListener("pointerdown", reset);
      window.removeEventListener("keydown", reset);
    };
  }, [session]);
  return (
    <div className="pvx">
      {session ? (
        <Panel {...props} {...session} />
      ) : (
        <form
          className="xLogin"
          onSubmit={async (e) => {
            e.preventDefault();
            const token = String(
              new FormData(e.currentTarget).get("access"),
            ).trim();
            try {
              const data = await read("session", token);
              set({ token, scada: data.scada });
            } catch (err) {
              msg(String(err));
            }
          }}
        >
          <small>PV GUARDIAN / AREA TECNICA</small>
          <h1>Pro Visual</h1>
          <p>Sessione di sola lettura · 15 minuti di inattività</p>
          <label>
            Token tecnico
            <input
              name="access"
              type="password"
              autoComplete="off"
              required
              autoFocus
            />
          </label>
          {message && <p role="alert">{message}</p>}
          <button className="xGo">Accedi</button>{" "}
          <button type="button" onClick={props.exit}>
            Torna a Operator
          </button>
        </form>
      )}
    </div>
  );
}
const pages = [
  "Panoramica",
  "Sinottico",
  "Inverter",
  "Modulazione",
  "CCI",
  "Comunicazioni",
  "Trend",
  "Eventi",
  "API SCADA",
  "Sistema",
  "Collaudo",
];
const num = (v: unknown, u = "") =>
  typeof v === "number" && Number.isFinite(v)
    ? v.toLocaleString("it-IT", { maximumFractionDigits: 2 }) + u
    : "—";
const pct = (v: unknown) => num(v, " %");
const when = (t?: string | null) =>
  t ? new Date(t).toLocaleString("it-IT") : "—";
const text = (v: unknown) => (v == null || v === "" ? "—" : String(v));
const fresh = (o?: DeviceOverview | null) =>
  o?.diagnostics.communication_state === "online" &&
  o.diagnostics.data_freshness === "fresh";
function power(o?: DeviceOverview | null) {
  return fresh(o) && o?.metrics.physical_measurements_available !== false
    ? (o?.metrics.power_kw ?? null)
    : null;
}
function limit(o?: DeviceOverview | null) {
  const p = o?.telemetry.find(
    (t) =>
      t.key === "active_power_limit" && t.quality === "valid" && t.unit === "%",
  );
  return fresh(o) && typeof p?.value === "number" ? p.value : null;
}
function csv(name: string, rows: unknown[][]) {
  const str = rows
    .map((row) =>
      row
        .map((v) => {
          const s = String(v ?? "");
          return (
            '"' +
            (typeof v === "string" && /^\s*[=+@-]/.test(s) ? "'" : "") +
            s.replace(/"/g, '""') +
            '"'
          );
        })
        .join(";"),
    )
    .join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(["\ufeff" + str], { type: "text/csv;charset=utf-8" }),
  );
  link.download = name + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function Table({ heads, rows }: { heads: string; rows: ReactNode[][] }) {
  return (
    <div className="xScroll">
      <table>
        <thead>
          <tr>
            {heads.split("|").map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j}>{v ?? "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>Nessun dato disponibile</p>}
    </div>
  );
}
function Stats({ items }: { items: [string, ReactNode][] }) {
  return (
    <div className="xStats">
      {items.map(([k, v]) => (
        <article key={k}>
          <small>{k}</small>
          <strong>{v ?? "—"}</strong>
        </article>
      ))}
    </div>
  );
}
type Curve = { label: string; values: (number | null)[]; timestamps: string[] };
function Plot({ series, unit }: { series: Curve[]; unit: string }) {
  const [index, select] = useState<number | null>(null);
  const colors = ["#54e6bf", "#7fb6ff", "#ffc578", "#dd9afe"];
  const values = series.flatMap((s) =>
    s.values.filter((v): v is number => v != null && Number.isFinite(v)),
  );
  if (!values.length) return <p>In attesa di campioni validi · {unit}</p>;
  const max = Math.max(...values, 1),
    min = Math.min(0, ...values),
    times = series
      .flatMap((s) => s.timestamps.map(Date.parse))
      .filter(Number.isFinite);
  if (!times.length) return <p>Tempi di misura assenti</p>;
  const start = Math.min(...times),
    end = Math.max(...times),
    span = Math.max(1, end - start);
  const x = (t: string) => 58 + ((Date.parse(t) - start) / span) * 824,
    y = (v: number) => 180 - ((v - min) / (max - min)) * 160;
  const at = index == null ? end : start + span * index;
  return (
    <div className="xPlot">
      <div className="xRow">
        <b>{new Date(at).toLocaleString("it-IT")}</b>
        {series.map((s, i) => {
          const j = s.timestamps.reduce(
            (a, t, k) =>
              Math.abs(Date.parse(t) - at) <
              Math.abs(Date.parse(s.timestamps[a]) - at)
                ? k
                : a,
            0,
          );
          return (
            <span key={i} style={{ color: colors[i] }}>
              {s.label} · {num(s.values[j], " " + unit)}
            </span>
          );
        })}
      </div>
      <svg
        viewBox="0 0 900 215"
        role="img"
        aria-label={"Andamento " + unit}
        onPointerLeave={() => select(null)}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          select(
            Math.min(
              1,
              Math.max(0, (((e.clientX - r.left) / r.width) * 900 - 58) / 824),
            ),
          );
        }}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <g key={f}>
            <path stroke="#304050" d={"M58 " + (180 - f * 160) + "h824"} />
            <text x="0" y={184 - f * 160}>
              {num(min + (max - min) * f)}
            </text>
            <text
              x={58 + f * 824}
              textAnchor={f === 0 ? "start" : f === 1 ? "end" : "middle"}
              y="207"
            >
              {new Date(start + f * span).toLocaleTimeString("it-IT")}
            </text>
          </g>
        ))}
        {series.map((s, i) => (
          <g key={i} stroke={colors[i]} fill="none" strokeWidth="2.5">
            <path
              d={s.values
                .map((v, j) =>
                  v == null || !s.timestamps[j]
                    ? ""
                    : (s.values[j - 1] == null ? "M" : "L") +
                      x(s.timestamps[j]) +
                      " " +
                      y(v),
                )
                .join(" ")}
            />
            {s.values.length < 40 &&
              s.values.map(
                (v, j) =>
                  v != null && (
                    <circle key={j} cx={x(s.timestamps[j])} cy={y(v)} r="2" />
                  ),
              )}
          </g>
        ))}
        {index != null && (
          <path
            d={"M" + (58 + index * 824) + " 20v160"}
            stroke="#fff"
            strokeDasharray="4 4"
          />
        )}
      </svg>
    </div>
  );
}
type Sample = {
  time: string;
  source: string;
  cci: number | null;
  target: number | null;
  sent: number | null;
  read: number | null;
  kw: number | null;
  latency: number | null;
  sample: string | null;
  outcome: string;
  fault: string;
};
type Meta = Record<
  string,
  {
    address: number;
    register: string;
    type: string;
    scale: number;
    length: number;
  }
>;
function Panel({
  summary: s,
  devices: ds,
  fleetControl: f,
  systemHealth: h,
  deviceOverviewMap: map,
  powerHistory: history,
  error,
  exit,
  token,
  scada,
}: Props & { token: string; scada: boolean }) {
  const [page, go] = useState(0),
    [chosen, pick] = useState(""),
    [query, filter] = useState(""),
    [faultOnly, issues] = useState(false);
  const dev = ds.find((x) => x.device_id === chosen) ?? ds[0],
    id = dev?.device_id ?? "",
    o = map[id],
    cci = f?.modbus_tcp_slave;
  const controls = useMemo(
      () => new Map(f?.device_control_states.map((a) => [a.device_id, a])),
      [f],
    ),
    c = controls.get(id);
  const [meta, setMeta] = useState<Meta>({}),
    [problem, warn] = useState(""),
    [format, fmt] = useState(10);
  const plant = h?.identity.plant_name || h?.identity.hostname || "Impianto";
  const key = "pvx:" + (h?.identity.edge_id || location.host);
  const [areas, group] = useState<Record<string, string>>(() =>
    JSON.parse(localStorage.getItem(key + ":areas") || "{}"),
  );
  const [area, selectArea] = useState("");
  const [samples, record] = useState<Sample[]>([]),
    [trial, startTrial] = useState<Sample[] | null>(null),
    [running, run] = useState(false),
    [notes, note] = useState("");
  const [stats, setStats] = useState<Record<string, number>>({});
  const [tag, track] = useState(""),
    [peer, compare] = useState(""),
    [trend, append] = useState<
      { time: string; a: number | null; b: number | null }[]
    >([]);
  const [registers, setRegisters] = useState<{
    cci_percent: number | null;
    reactive_percent: number | null;
    inputs: number[];
    holding: number[];
  } | null>(null);
  useEffect(() => {
    if (page !== 4 && page !== 3 && page !== 10 && !running) return;
    let active = true;
    async function refresh() {
      try {
        const data = await read("cci", token);
        if (active) setRegisters(data);
      } catch (e) {
        if (active) {
          warn(String(e));
          setRegisters(null);
        }
      }
    }
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => {
      active = false;
      clearInterval(timer);
      setRegisters(null);
    };
  }, [page, token, running]);
  const [overview, setOverview] = useState(history);
  useEffect(() => {
    if (page !== 0) return;
    const controller = new AbortController();
    const refresh = () =>
      getDashboardPowerHistory(
        { compact: true, max_points: 180 },
        controller.signal,
      )
        .then((data) =>
          setOverview({
            ...data,
            total_series: { ...data.total_series, timestamps: data.labels },
          }),
        )
        .catch((e) => {
          if (!controller.signal.aborted) warn(String(e));
        });
    refresh();
    const timer = setInterval(refresh, 60000);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [page]);
  const [past, setPast] = useState<FleetPowerHistoryResponse | null>(null);
  const observations = useRef(
    new Map<
      string,
      {
        count: number;
        fresh: number;
        timeouts: number;
        last: string;
        errors: string[];
      }
    >(),
  );
  useEffect(() => {
    if (error) return;
    for (const [deviceId, entry] of Object.entries(map)) {
      const diag = entry?.diagnostics;
      if (!diag || diag.poll_kind === "fallback") continue;
      const stats = observations.current.get(deviceId) ?? {
        count: 0,
        fresh: 0,
        timeouts: 0,
        last: "",
        errors: [] as string[],
      };
      stats.count++;
      if (fresh(entry)) stats.fresh++;
      const detail =
        diag.last_error || Object.values(diag.read_errors ?? {}).join(" ");
      if (/timeout|timed out/i.test(detail)) stats.timeouts++;
      if (detail && detail !== stats.last)
        stats.errors = [
          new Date().toLocaleTimeString("it-IT") + " " + detail,
          ...stats.errors.slice(0, 4),
        ];
      stats.last = detail;
      observations.current.set(deviceId, stats);
    }
  }, [map, error]);
  const [windowHours, hours] = useState(24);
  const unit = o?.telemetry.find((p) => p.key === tag)?.unit ?? "";
  const [mode, trendMode] = useState("power");
  const visible = ds.filter(
    (d) =>
      (!area || areas[d.device_id] === area) &&
      (!faultOnly ||
        !fresh(map[d.device_id]) ||
        controls.get(d.device_id)?.last_error) &&
      [d.name, d.brand, d.model, d.connection_settings.host, areas[d.device_id]]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  const change = (newId: string) => {
    if (running || newId === id) return;
    pick(newId);
    startTrial(null);
    note("");
    track("");
    compare("");
  };
  const show = (d: Device) => (
    <button
      className="xLink"
      disabled={running && d.device_id !== id}
      onClick={() => {
        change(d.device_id);
        go(2);
      }}
    >
      {d.name}
    </button>
  );
  const state = (d: Device) => (
    <span className={"xBadge " + (fresh(map[d.device_id]) ? "ok" : "bad")}>
      {map[d.device_id]?.diagnostics.communication_state ?? d.status} ·{" "}
      {{ fresh: "aggiornato", stale: "scaduto", missing: "assente" }[
        map[d.device_id]?.diagnostics.data_freshness ?? "missing"
      ] ?? "—"}
    </span>
  );
  useEffect(() => {
    let alive = true;
    setMeta({});
    warn("");
    if (id && (page === 2 || page === 10))
      read("points/" + encodeURIComponent(id), token)
        .then((x) => {
          if (alive) setMeta(x);
        })
        .catch((e) => {
          if (alive) warn(String(e));
        });
    return () => {
      alive = false;
    };
  }, [id, page, token]);
  useEffect(() => {
    if (page !== 9) return;
    let active = true,
      prev: Record<string, number> | undefined;
    async function update() {
      try {
        const current = await read("resources", token);
        if (!active) return;
        if (prev && current.clock > prev.clock)
          current.cpu =
            (100 * (current.cpu_time - prev.cpu_time)) /
            (current.clock - prev.clock);
        prev = current;
        setStats(current);
      } catch (e) {
        if (active) warn(String(e));
      }
    }
    update();
    const timer = setInterval(update, 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [page, token]);
  useEffect(() => {
    record([]);
  }, [id]);
  useEffect(() => {
    append([]);
  }, [tag, peer, id]);
  useEffect(() => {
    if (!id || !h?.generated_at || error) return;
    if (running && trial && trial.length >= 3600) {
      run(false);
      warn("Registrazione conclusa a 3600 campioni. Esportare il registro.");
      return;
    }
    const time = h.generated_at;
    const sample: Sample = {
      time,
      source: f?.updated_source ?? "—",
      cci: registers?.cci_percent ?? null,
      target: c?.desired_percent ?? null,
      sent: c?.last_sent_percent ?? null,
      read: limit(o),
      kw: power(o),
      latency: o?.diagnostics.response_time_ms ?? null,
      sample: o?.diagnostics.last_valid_data_at ?? null,
      outcome: c?.last_dispatch_outcome ?? "—",
      fault: c?.last_error || o?.diagnostics.last_error || "",
    };
    record((old) =>
      old[old.length - 1]?.time === time ? old : [...old.slice(-599), sample],
    );
    if (running)
      startTrial((old) =>
        old && old[old.length - 1]?.time !== time ? [...old, sample] : old,
      );
    if (tag) {
      const value = (entry?: DeviceOverview | null) => {
        const p = entry?.telemetry.find(
          (t) => t.key === tag && t.unit === unit && t.quality === "valid",
        );
        return fresh(entry) && typeof p?.value === "number" ? p.value : null;
      };
      append((old) =>
        old[old.length - 1]?.time === time
          ? old
          : [...old.slice(-599), { time, a: value(o), b: value(map[peer]) }],
      );
    }
  }, [id, h?.generated_at, tag, peer, running, error, o, c]);
  useEffect(() => {
    if (page !== 6 || mode !== "power") return;
    const abort = new AbortController();
    setPast(null);
    getDashboardPowerHistory(
      {
        start: new Date(Date.now() - windowHours * 3600000).toISOString(),
        end: new Date().toISOString(),
        max_points: 360,
      },
      abort.signal,
    )
      .then(setPast)
      .catch((e) => {
        if (!abort.signal.aborted) warn(String(e));
      });
    return () => abort.abort();
  }, [windowHours, page, mode]);
  const timeline = (
    data: Sample[],
    keys: (keyof Pick<
      Sample,
      "kw" | "cci" | "target" | "sent" | "read" | "latency"
    >)[],
    labels: string[],
  ) =>
    keys.map((k, i) => ({
      label: labels[i],
      values: data.map((r) => r[k]),
      timestamps: data.map((r) => r.time),
    }));
  const charts = (data: Sample[]) => (
    <>
      <Plot
        series={timeline(
          data,
          ["cci", "target", "sent", "read"],
          ["Ultimo CCI", "Obiettivo", "Inviato", "Riletto"],
        )}
        unit="%"
      />
      <Plot series={timeline(data, ["kw"], ["Potenza AC"])} unit="kW" />
    </>
  );
  const selector = (
    <select
      aria-label="Inverter"
      value={id}
      disabled={running}
      onChange={(e) => change(e.target.value)}
    >
      {ds.map((d) => (
        <option key={d.device_id} value={d.device_id}>
          {d.name} · {d.model}
        </option>
      ))}
    </select>
  );
  const search = (
    <div className="xRow">
      <input
        aria-label="Cerca"
        placeholder="Nome, modello o IP"
        value={query}
        onChange={(e) => filter(e.target.value)}
      />
      <select
        aria-label="Cabina"
        value={area}
        onChange={(e) => selectArea(e.target.value)}
      >
        <option value="">Tutte le cabine</option>
        {Array.from(new Set(Object.values(areas)))
          .filter(Boolean)
          .map((a) => (
            <option key={a}>{a}</option>
          ))}
      </select>
      <button aria-pressed={faultOnly} onClick={() => issues(!faultOnly)}>
        Solo anomalie
      </button>
      <small>
        {visible.length} / {ds.length}
      </small>
    </div>
  );
  const rows =
    o?.telemetry.map((t) => {
      const m = meta[t.key],
        raw = t.raw_value;
      return [
        t.label,
        t.key,
        m?.register,
        m?.address,
        m?.type,
        m?.scale,
        typeof raw === "number" && Number.isInteger(raw) && format !== 10
          ? (raw < 0 ? "-" : "") +
            (format === 16 ? "0x" : "0b") +
            Math.abs(raw).toString(format)
          : raw,
        t.display_value,
        t.unit,
        t.quality,
        t.quality_reason,
      ];
    }) ?? [];
  const signal =
    "Misura|Chiave|Registro|Indirizzo|Tipo|Scala|RAW|Valore|Unità|Qualità|Dettaglio";
  const groups = Array.from(
    new Set(visible.map((d) => areas[d.device_id] || "Senza cabina")),
  );
  const initial = trial?.[0],
    final = trial?.[trial.length - 1];
  const selection =
    past?.device_series.filter(
      (d) => d.device_id === id || d.device_id === peer,
    ) ?? [];
  const saved = key + ":trend:" + id;
  const fw = o?.telemetry
    .filter((p) => /firmware|software_version/i.test(p.key))
    .map((p) => p.display_value)
    .join(" / ");

  return (
    <div className="xShell">
      <aside>
        <div className="xBrand">
          <small>PV GUARDIAN</small>
          <h2>Pro Visual</h2>
        </div>
        <nav>
          {pages.map((title, i) => (
            <button
              key={title}
              aria-current={page === i ? "page" : undefined}
              onClick={() => go(i)}
            >
              <span>{String(i + 1).padStart(2, "0")}</span>
              {title}
            </button>
          ))}
        </nav>
        <button onClick={exit}>Esci · Operator</button>
      </aside>
      <main key={page}>
        <header>
          <div>
            <small>
              {plant} / {h?.identity.app_version}
            </small>
            <h1>{pages[page]}</h1>
          </div>
          <div>
            <small>SOLA LETTURA · {when(h?.generated_at)}</small>
            <p>
              CCI · {text(cci?.cci_connection.status)}{" "}
              {running && " / Registrazione attiva"}
            </p>
          </div>
        </header>
        {(problem || error) && <p role="alert">{problem || error}</p>}
        {!ds.length && (
          <p>Inventario vuoto. Configurare gli inverter in Operator.</p>
        )}
        {[2, 3, 6, 10].includes(page) && dev && (
          <div className="xRow">
            {selector}
            {state(dev)}
            <small>
              {dev.brand} · {dev.protocol} ·{" "}
              {text(
                dev.connection_settings.host ??
                  dev.connection_settings.serial_port,
              )}
            </small>
          </div>
        )}
        {page === 0 && (
          <>
            <Stats
              items={[
                [
                  "Potenza AC",
                  s?.physical_measurements_available === false
                    ? "—"
                    : num(s?.total_power_kw, " kW"),
                ],
                [
                  "Online",
                  s ? s.online_devices + " / " + s.total_devices : "—",
                ],
                [
                  "Setpoint · " + text(f?.updated_source),
                  pct(f?.active_power_limit_percent),
                ],
                ["Allarmi", num(s?.active_alarms)],
              ]}
            />
            <section>
              <h2>Produzione di impianto</h2>
              <Plot
                unit="kW"
                series={overview ? [overview.total_series] : []}
              />
            </section>
            <div className="xRow">
              <h2>Inverter</h2>
              <button onClick={() => go(3)}>
                Controllo · {num(f?.device_summary.eligible_devices)} abilitati
                →
              </button>
            </div>
            {search}
            <div className="xGrid">
              {visible.map((d) => {
                const a = map[d.device_id];
                return (
                  <article key={d.device_id}>
                    {show(d)}
                    <p>{d.model}</p>
                    {state(d)}
                    <strong>{num(power(a), " kW")}</strong>
                    <small>
                      Obiettivo{" "}
                      {pct(controls.get(d.device_id)?.desired_percent)} ·
                      Riletto {pct(limit(a))}
                    </small>
                  </article>
                );
              })}
            </div>
          </>
        )}
        {page === 1 && (
          <>
            {search}
            <div className="xDiagram">
              <article>
                <small>AC · TOTALE INVERTER</small>
                <strong>
                  {s?.physical_measurements_available === false
                    ? "—"
                    : num(s?.total_power_kw, " kW")}
                </strong>
              </article>
              {groups.map((g) => (
                <section key={g}>
                  <h2>{g}</h2>
                  <div className="xGrid">
                    {visible
                      .filter(
                        (d) => (areas[d.device_id] || "Senza cabina") === g,
                      )
                      .map((d) => {
                        const v = power(map[d.device_id]);
                        return (
                          <article
                            key={d.device_id}
                            className={v != null && v > 0 ? "flow" : ""}
                          >
                            {show(d)}
                            <strong>{num(v, " kW")}</strong>
                            {state(d)}
                            <p>☀ FV</p>
                          </article>
                        );
                      })}
                  </div>
                </section>
              ))}
            </div>
            <p>
              Schema logico per cabina e sottocampo. Il flusso indica potenza AC
              positiva. I gruppi si configurano in Inverter e restano su questo
              browser.
            </p>
          </>
        )}
        {page === 2 && dev && (
          <>
            <Stats
              items={[
                ["Potenza AC", num(power(o), " kW")],
                ["Firmware", fw || "—"],
                ["Ultima misura", when(o?.diagnostics.last_valid_data_at)],
                [
                  "Modulazione",
                  c?.eligibility === "eligible"
                    ? "Abilitata"
                    : c?.eligibility_reason || "—",
                ],
              ]}
            />
            <section>
              <div className="xRow">
                <label>
                  Cabina / sottocampo{" "}
                  <input
                    key={id}
                    defaultValue={areas[id]}
                    placeholder="Cabina A / Campo 1"
                    maxLength={70}
                    onBlur={(e) => {
                      const a = { ...areas, [id]: e.target.value.trim() };
                      group(a);
                      localStorage.setItem(key + ":areas", JSON.stringify(a));
                    }}
                  />
                </label>
                <span>
                  Porta {text(dev.connection_settings.port)} · ID{" "}
                  {text(dev.connection_settings.unit_id)}
                </span>
                <button onClick={() => go(6)}>Trend →</button>
              </div>
              <div className="xRow">
                <h2>Registri del profilo</h2>
                {[10, 16, 2].map((n, i) => (
                  <button
                    key={n}
                    aria-pressed={format === n}
                    onClick={() => fmt(n)}
                  >
                    {["DEC", "HEX", "BIN"][i]}
                  </button>
                ))}
                <button
                  onClick={() => csv(dev.name, [signal.split("|"), ...rows])}
                >
                  Esporta CSV
                </button>
              </div>
              <p>
                Indirizzi e scale del profilo. Le mappe dinamiche possono usare
                offset relativi. RAW indica il valore fornito dal driver.
              </p>
              <Table heads={signal} rows={rows} />
              <h2>Valori di targa e stringhe</h2>
              <Table
                heads="Variabile|Valore|Unità|Qualità"
                rows={(o?.telemetry ?? [])
                  .filter((t) =>
                    /mppt|serial|matricola|string|rated|nominal|firmware/i.test(
                      t.key + " " + t.label,
                    ),
                  )
                  .map((t) => [t.label, t.display_value, t.unit, t.quality])}
              />
            </section>
          </>
        )}
        {page === 3 && (
          <>
            <Stats
              items={[
                ["Sorgente", text(f?.updated_source)],
                ["Limite impianto", pct(f?.active_power_limit_percent)],
                ["Ultimo invio", when(f?.last_dispatch_at)],
                ["Durata invio", num(f?.last_dispatch_latency_ms, " ms")],
              ]}
            />
            <section>
              <h2>Catena di regolazione</h2>
              {search}
              <Table
                heads="Dispositivo|Obiettivo|Inviato|Esito|Riletto %|AC|Ultimo invio|Diagnosi"
                rows={visible.map((d) => {
                  const a = controls.get(d.device_id);
                  return [
                    show(d),
                    pct(a?.desired_percent),
                    pct(a?.last_sent_percent),
                    a?.last_dispatch_outcome,
                    pct(limit(map[d.device_id])),
                    num(power(map[d.device_id]), " kW"),
                    when(a?.last_dispatch_at),
                    a?.eligibility_reason || a?.last_error || a?.note,
                  ];
                })}
              />
            </section>
            <section>
              <h2>{dev?.name} · andamento durante la sessione</h2>
              <p>
                La rilettura usa il limite percentuale presente in telemetria.
                L’esito di invio da solo non conferma la variazione della
                potenza.
              </p>
              {charts(samples)}
            </section>
          </>
        )}
        {page === 4 && (
          <>
            <Stats
              items={[
                ["Listener", cci ? (cci.running ? "Attivo" : "Fermo") : "—"],
                ["Client", cci?.cci_connection.active_connections],
                ["Porta", cci?.port],
                ["Unit ID", cci?.unit_id],
              ]}
            />
            <section>
              <h2>Slave CCI</h2>
              <Table
                heads="Parametro|Valore"
                rows={[
                  ["Indirizzo", cci?.host],
                  ["Docker", cci?.docker_bind],
                  [
                    "Ultima connessione",
                    when(cci?.cci_connection.last_connected_at),
                  ],
                  [
                    "Ultima attività",
                    when(cci?.cci_connection.last_activity_at),
                  ],
                  [
                    "Ultima disconnessione",
                    when(cci?.cci_connection.last_disconnected_at),
                  ],
                  ["Sorgente attiva", f?.updated_source],
                  ["Setpoint attivo", pct(f?.active_power_limit_percent)],
                  [
                    "Verifica rilettura",
                    cci?.cci_readback_enabled ? "Attiva" : "Disattiva",
                  ],
                  ["Tolleranza", pct(cci?.cci_readback_range_percent)],
                  ["Stabilità", num(cci?.cci_readback_stable_seconds, " s")],
                ]}
              />
            </section>
            <section>
              <h2>Registri locali CCI</h2>
              <p>
                Indirizzi PDU da zero. Valori grezzi della memoria dello slave,
                anche quando il client non comunica.
              </p>
              <Table
                heads="Blocco|PDU|Variabile|RAW|Valore"
                rows={
                  registers
                    ? [
                        [
                          "FC03",
                          1,
                          "Ultimo limite CCI",
                          registers.holding[1],
                          pct(registers.cci_percent),
                        ],
                        [
                          "FC03",
                          2,
                          "Reattiva",
                          registers.holding[2],
                          pct(registers.reactive_percent),
                        ],
                        [
                          "FC04",
                          0,
                          "Potenza impianto",
                          registers.inputs[0],
                          num(registers.inputs[0], " kW"),
                        ],
                        [
                          "FC04",
                          248,
                          "Limite attivo",
                          registers.inputs[248],
                          pct(f?.active_power_limit_percent),
                        ],
                        ...ds
                          .slice(0, 247)
                          .map((d, i) => [
                            "FC04",
                            i + 1,
                            d.name,
                            registers.inputs[i + 1],
                            num(registers.inputs[i + 1], " kW"),
                          ]),
                      ]
                    : []
                }
              />
            </section>
            <section>
              <h2>Ultime risposte dei driver</h2>
              <Table
                heads="Ora|Inverter|Comando|Esito|Dettaglio"
                rows={
                  f?.last_device_results.map((r) => [
                    when(r.timestamp),
                    r.name,
                    r.command,
                    r.outcome,
                    r.message,
                  ]) ?? []
                }
              />
            </section>
          </>
        )}
        {page === 5 && (
          <>
            {search}
            <section>
              <Table
                heads="Dispositivo|Stato|Campioni freschi|Timeout osservati|Risposta|Tentativi extra|Ultimo contatto|Ultima misura|Errore"
                rows={visible.map((d) => {
                  const a = map[d.device_id]?.diagnostics;
                  const sampled = observations.current.get(d.device_id);
                  return [
                    show(d),
                    state(d),
                    sampled ? pct((sampled.fresh * 100) / sampled.count) : null,
                    sampled?.timeouts,
                    a?.poll_kind === "fallback"
                      ? null
                      : num(a?.response_time_ms, " ms"),
                    a?.retries,
                    when(a?.last_contact_at),
                    when(a?.last_valid_data_at),
                    a?.last_error ||
                      Object.values(a?.read_errors ?? {}).join(" "),
                  ];
                })}
              />
            </section>
            <section>
              <p>
                Percentuali e timeout contano le osservazioni della cache in
                sessione. Uno stesso errore può comparire in campioni
                consecutivi.
              </p>
              <h2>Ultimi errori osservati</h2>
              <Table
                heads="Dispositivo|Ora e dettaglio"
                rows={visible.flatMap((d) =>
                  (observations.current.get(d.device_id)?.errors || []).map(
                    (line) => [d.name, line],
                  ),
                )}
              />
            </section>
            <section>
              <h2>Connessioni fisiche</h2>
              <Table
                heads="Endpoint|Stato|Online|Errori consecutivi|Cicli saltati|Attesa|Fase|Dettaglio"
                rows={
                  h?.endpoint_runtimes.map((a) => [
                    a.endpoint_label,
                    a.state,
                    a.online_count + "/" + a.device_count,
                    a.consecutive_connect_failures,
                    a.skipped_polls,
                    num(a.remaining_backoff_seconds, " s"),
                    a.last_error_stage,
                    a.last_error,
                  ]) ?? []
                }
              />
            </section>
          </>
        )}
        {page === 6 && (
          <section>
            <div className="xRow">
              <select
                aria-label="Tipo trend"
                value={mode}
                onChange={(e) => trendMode(e.target.value)}
              >
                <option value="power">Storico AC</option>
                <option value="live">Telemetria di sessione</option>
                <option value="latency">Latenza</option>
              </select>
              {mode !== "latency" && (
                <select
                  aria-label="Confronto"
                  value={peer}
                  onChange={(e) => compare(e.target.value)}
                >
                  <option value="">Confronta con…</option>
                  {ds
                    .filter((d) => d.device_id !== id)
                    .map((d) => (
                      <option key={d.device_id} value={d.device_id}>
                        {d.name}
                      </option>
                    ))}
                </select>
              )}
              {mode === "power" &&
                [1, 6, 24, 168].map((n) => (
                  <button
                    key={n}
                    aria-pressed={windowHours === n}
                    onClick={() => hours(n)}
                  >
                    {n} h
                  </button>
                ))}
              {mode === "live" && (
                <select
                  aria-label="Variabile"
                  value={tag}
                  onChange={(e) => track(e.target.value)}
                >
                  <option value="">Scegli una misura</option>
                  {o?.telemetry
                    .filter((p) => typeof p.value === "number")
                    .map((p) => (
                      <option key={p.key} value={p.key}>
                        {p.label} · {p.unit}
                      </option>
                    ))}
                </select>
              )}
            </div>
            {mode === "power" ? (
              <Plot unit="kW" series={selection} />
            ) : mode === "latency" ? (
              <Plot
                unit="ms"
                series={timeline(samples, ["latency"], ["Risposta"])}
              />
            ) : (
              <Plot
                unit={unit}
                series={(peer ? (["a", "b"] as const) : (["a"] as const)).map(
                  (k) => ({
                    label:
                      (k === "a" ? dev?.name : map[peer]?.device.name) ?? "—",
                    timestamps: trend.map((t) => t.time),
                    values: trend.map((t) => t[k]),
                  }),
                )}
              />
            )}
            <p>
              Storico AC su richiesta. Le altre serie conservano fino a 600
              campioni in questa sessione per il dispositivo selezionato.
            </p>
            <div className="xRow">
              <button
                onClick={() => {
                  localStorage.setItem(
                    saved,
                    JSON.stringify({ tag, peer, mode, windowHours }),
                  );
                  warn("");
                }}
              >
                Salva vista
              </button>
              <button
                onClick={() => {
                  const v = JSON.parse(localStorage.getItem(saved) || "null");
                  if (!v) {
                    warn("Nessuna vista salvata");
                    return;
                  }
                  warn("");
                  track(v.tag);
                  compare(v.peer);
                  trendMode(v.mode);
                  hours(v.windowHours);
                }}
              >
                Ripristina vista
              </button>
              <button
                onClick={() =>
                  csv(
                    "trend",
                    mode === "power"
                      ? [
                          ["Inverter", "Ora", "kW"],
                          ...selection.flatMap((a) =>
                            a.timestamps.map((t, i) => [
                              a.label,
                              t,
                              a.values[i],
                            ]),
                          ),
                        ]
                      : mode === "latency"
                        ? [
                            ["Ora", "ms"],
                            ...samples.map((a) => [a.time, a.latency]),
                          ]
                        : [
                            ["Ora", dev?.name, map[peer]?.device.name, tag],
                            ...trend.map((t) => [t.time, t.a, t.b, unit]),
                          ],
                  )
                }
              >
                Esporta CSV
              </button>
            </div>
          </section>
        )}
        {page === 7 && (
          <section>
            <h2>Cronologia di controllo</h2>
            <Table
              heads="Ora|Categoria|Livello|Evento|Dettaglio"
              rows={
                f?.timeline_events.map((e) => [
                  when(e.timestamp),
                  e.category,
                  e.level,
                  e.title,
                  e.message,
                ]) ?? []
              }
            />
          </section>
        )}
        {page === 8 && (
          <section>
            <h2>API REST · v1</h2>
            <p>
              {scada
                ? "Credenziale SCADA configurata"
                : "Servizio bloccato · configurare PV_SCADA_TOKEN"}{" "}
              · Solo GET · Authorization Bearer
            </p>
            <Table
              heads="Percorso|Contenuto"
              rows={[
                ["plant", "Totali impianto"],
                ["devices", "Anagrafica"],
                ["live", "Telemetria dalla cache con qualità e data"],
                ["devices/" + (id || "{id}") + "/live", "Singolo inverter"],
                ["tags", "Dizionario misure"],
                ["history", "Potenza storica · start, end, max_points"],
                ["control", "Stato regolazione"],
                ["alarms", "Conteggio allarmi e dispositivi senza connessione"],
              ].map(([path, label]) => [
                <code>/api/v1/scada/{path}</code>,
                label,
              ])}
            />
            <p>
              Usare un collegamento HTTPS o una rete privata. Pubblicare solo i
              percorsi SCADA verso sistemi esterni.
            </p>
            <pre>
              {'curl -H "Authorization: Bearer $PV_SCADA_TOKEN" ' +
                location.origin +
                "/api/v1/scada/live"}
            </pre>
            <button
              onClick={() =>
                csv("tags", [
                  ["ID", "Inverter", "Variabile", "Nome", "Unità"],
                  ...ds.flatMap(
                    (d) =>
                      map[d.device_id]?.telemetry.map((t) => [
                        d.device_id,
                        d.name,
                        t.key,
                        t.label,
                        t.unit,
                      ]) ?? [],
                  ),
                ])
              }
            >
              Dizionario CSV
            </button>
          </section>
        )}
        {page === 9 && (
          <>
            <Stats
              items={[
                ["CPU backend · 1 core", pct(stats.cpu)],
                ["RAM host disponibile", num(stats.ram_free / 1048576, " MiB")],
                ["Disco libero", num(stats.disk_free / 1073741824, " GiB")],
                [
                  "Docker",
                  stats.container == null
                    ? "—"
                    : stats.container
                      ? "Rilevato"
                      : "Non rilevato",
                ],
              ]}
            />
            <section>
              <h2>{h?.identity.hostname}</h2>
              <Table
                heads="Parametro|Valore"
                rows={[
                  ["Edge", h?.identity.edge_id],
                  ["Piattaforma", h?.identity.platform],
                  ["Versione", h?.identity.app_version],
                  ["Build", h?.identity.build_commit],
                  ["Avvio", when(h?.identity.backend_started_at)],
                  ["Ultimo ciclo", when(h?.polling.last_cycle_completed_at)],
                  ["RAM totale", num(stats.ram_total / 1048576, " MiB")],
                  ["Disco totale", num(stats.disk_total / 1073741824, " GiB")],
                ]}
              />
            </section>
          </>
        )}
        {page === 10 && dev && (
          <>
            <section>
              <h2>
                Verifica · {plant} / {dev.name}
              </h2>
              <Table
                heads="Controllo|Evidenza"
                rows={[
                  ["Dispositivo", dev.brand + " " + dev.model],
                  ["Inverter", dev.name + " / " + dev.device_id],
                  ["Ultimo limite CCI", pct(registers?.cci_percent)],
                  ["Connessione CCI", cci?.cci_connection.status],
                  ["Firmware", fw || "—"],
                  ["Misura", state(dev)],
                  ["Controllo", c?.eligibility_reason || c?.eligibility],
                  ["Sorgente", f?.updated_source],
                  ["CCI", cci?.cci_connection.status],
                  ["Rilettura iniziale", pct(initial?.read)],
                  ["Rilettura finale", pct(final?.read)],
                  [
                    "Potenza iniziale / finale",
                    num(initial?.kw, " kW") + " / " + num(final?.kw, " kW"),
                  ],
                  [
                    "Ritorno al limite iniziale",
                    running ||
                    initial?.read == null ||
                    final?.read == null ||
                    initial.sample === final.sample
                      ? "Da verificare"
                      : initial.read === final.read
                        ? "Stesso valore osservato"
                        : "Valore diverso",
                  ],
                ]}
              />
              <p>
                Acquisizione passiva della prova comandata da CCI. La
                registrazione non invia comandi e non ripristina setpoint.
              </p>
              <div className="xRow">
                <button
                  className="xGo"
                  disabled={running || !fresh(o) || !samples.length || !!error}
                  onClick={() => {
                    startTrial(samples.slice(-1));
                    run(true);
                  }}
                >
                  Avvia registrazione
                </button>
                <button disabled={!running} onClick={() => run(false)}>
                  Termina
                </button>
                <button
                  disabled={running || !trial?.length}
                  onClick={() => window.print()}
                >
                  Stampa / PDF
                </button>
                <button
                  disabled={!trial?.length}
                  onClick={() =>
                    trial &&
                    csv("collaudo-" + dev.name, [
                      Object.keys(trial[0]),
                      ...trial.map((t) => Object.values(t)),
                    ])
                  }
                >
                  Registro CSV
                </button>
              </div>
              <textarea
                placeholder="Tecnico, condizioni della prova ed esito osservato"
                value={notes}
                onChange={(e) => note(e.target.value)}
              />
              <p className="xPrint">{notes}</p>
            </section>
            {trial && (
              <section>
                <h2>
                  {when(initial?.time)} — {when(final?.time)} · {trial.length}{" "}
                  campioni
                </h2>
                {charts(trial)}
                <Table
                  heads="Ora|Sorgente|CCI|Richiesto|Inviato|Esito|Riletto|AC|Istante misura"
                  rows={trial
                    .filter(
                      (t, i) =>
                        !i ||
                        i === trial.length - 1 ||
                        t.cci !== trial[i - 1].cci ||
                        t.target !== trial[i - 1].target ||
                        t.read !== trial[i - 1].read ||
                        t.outcome !== trial[i - 1].outcome,
                    )
                    .map((t) => [
                      when(t.time),
                      t.source,
                      pct(t.cci),
                      pct(t.target),
                      pct(t.sent),
                      t.outcome,
                      pct(t.read),
                      num(t.kw, " kW"),
                      when(t.sample),
                    ])}
                />
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}
