import { createPortal } from "react-dom";
import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  request,
  type DashboardSummary,
  type FleetControlStatus,
} from "../api";
import "./Cci.css";

type Config = {
  name: string;
  ip: string | null;
  enabled: boolean;
  profile: string;
  order: string;
  port: number;
  unit: number;
  interval: number;
  timeout: number;
  attempts: number;
  tolerance: number;
  discrete_start: number;
};
type Values = Record<string, number | boolean | null>;
type Sample = {
  device_id: string;
  at: string;
  name: string;
  state: string;
  quality: string;
  valid_at: string | null;
  latency_ms: number | null;
  error: string | null;
  storage_error: string | null;
  errors: number;
  values: Values;
  alarms: {
    id: string;
    description: string;
    active: boolean;
    since: string;
    cleared: string | null;
  }[];
};
type Status = Sample & {
  registers: [number, string, string][];
  inputs: Record<string, string>;
};
const states: Record<string, string> = {
  unconfigured: "Non configurato",
  disabled: "Disabilitato",
  pending: "In attesa",
  online: "Online",
  offline: "Offline",
  stale: "Dati non aggiornati",
};
const quality: Record<string, string> = {
  missing: "Assenti",
  good: "Validi",
  partial: "Parziali",
  stale: "Non aggiornati",
};
const date = (v?: string | null) =>
  v ? new Date(v).toLocaleString("it-IT") : "—";
function fmt(v: Values[string] | undefined, u = "") {
  if (v == null) return "—";
  if (typeof v === "boolean") return v ? "Sì" : "No";
  return (
    v.toLocaleString("it-IT", {
      maximumFractionDigits: Math.abs(v) > 0 && Math.abs(v) < 0.01 ? 5 : 2,
    }) + (u && u !== "-" ? " " + u : "")
  );
}
const icons = {
  bell: "M18 9a6 6 0 0 0-12 0c0 6-3 6-3 8h18c0-2-3-2-3-8M10 20a2.5 2.5 0 0 0 4 0",
  pulse: "M2 12h5l3-9 4 18 3-9h5",
  bolt: "M14 2 4 14h7l-1 8 10-12h-7z",
  wave: "M2 12Q7 0 12 12T22 12M2 17Q7 5 12 17T22 17",
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  meter: "M3 18a10 10 0 1 1 18 0H3zM12 15l5-6",
  signal: "M3 19V15m6 4V11m6 8V7m6 12V3",
  cross: "M6 6l12 12M6 18 18 6",
  adjust: "M3 6h6m4 0h8M3 18h10m4 0h4M9 4h4v4H9zM13 16h4v4h-4z",
  compare: "M3 7h17l-4-4M21 17H4l4 4",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
  alert: "M12 3 2 21h20L12 3zM12 10v4m0 3v.2",
};
type SymbolName = keyof typeof icons;
function Icon({ name }: { name: SymbolName }) {
  return (
    <svg
      aria-hidden="true"
      width="19"
      height="19"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={icons[name]} />
    </svg>
  );
}

export function Modal({
  eyebrow,
  title,
  close,
  children,
  tools,
  summary,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  eyebrow?: string;
  tools?: ReactNode;
  summary?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return createPortal(
    <dialog
      className={"cci-dialog" + (tools ? " cci-wide" : "")}
      ref={ref}
      aria-label={title}
      onCancel={close}
    >
      <header>
        <div className="cci-title">
          <i>
            <Icon name={tools ? "pulse" : "adjust"} />
          </i>
          <div>
            <small>{eyebrow ?? (tools ? "Supervisione CCI" : "Configurazione")}</small>
            <h2>{title}</h2>
          </div>
        </div>
        {summary}
        <button
          type="button"
          className="cci-close"
          aria-label="Chiudi"
          title="Chiudi"
          onClick={close}
        >
          <Icon name="cross" />
        </button>
      </header>
      {tools}
      {children}
    </dialog>,
    document.body,
  );
}

const fields = {
  port: ["Porta TCP", 1, 65535],
  unit: ["Unit ID", 0, 255],
  interval: ["Polling (s)", 2, 3600],
  timeout: ["Timeout (s)", 0.2, 10],
  attempts: ["Tentativi", 1, 3],
  tolerance: ["Tolleranza offline (s)", 1, 86400],
  discrete_start: ["Primo ingresso FC02", 0, 1],
} as const;
export function CciSettings() {
  const [cfg, set] = useState<Config>();
  const [message, tell] = useState("");
  const [busy, working] = useState(false);
  const open = async () => {
    tell("");
    try {
      const saved = await request<Config>("/cci/config");
      set({ ...saved, ip: saved.ip ?? "10.56.69.1" });
    } catch (e) {
      tell(String(e));
    }
  };
  async function run(test: boolean) {
    working(true);
    tell("");
    try {
      const result = await request<{
        values: Values;
        latency_ms: number;
        error: string;
      }>("/cci/" + (test ? "test" : "config"), {
        method: test ? "POST" : "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cfg),
        timeoutMs: 95000,
      });
      if (!test) {
        tell("Configurazione salvata");
        window.dispatchEvent(new Event("cci-config"));
        return;
      }
      const v = result.values;
      tell(
        result.error
          ? result.error + " · " + result.latency_ms + " ms"
          : (Object.values(v).includes(null)
              ? "TCP e FC04/FC02 · dati parziali · "
              : "TCP e FC04/FC02 validi · ") +
              result.latency_ms +
              " ms · Watchdog " +
              fmt(v.r0) +
              " · " +
              fmt(v.r27, "Hz") +
              " · " +
              fmt(v.r1, "kW") +
              " · Controllare i valori sul CCI prima di attivare.",
      );
    } catch (e) {
      tell(String(e));
    } finally {
      working(false);
    }
  }
  return (
    <>
      <button
        type="button"
        className="secondary-button settings-toggle-button"
        onClick={open}
      >
        Configura CCI
      </button>
      {!cfg && message && <p>{message}</p>}
      {cfg && (
        <Modal
          title="Monitoraggio CCI"
          close={() => {
            set(undefined);
            tell("");
          }}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void run(
                (e.nativeEvent as SubmitEvent).submitter?.id === "cci-test",
              );
            }}
            onChange={() => tell("")}
          >
            <fieldset disabled={busy}>
              <label>
                <input
                  type="checkbox"
                  checked={cfg.enabled}
                  onChange={(e) => set({ ...cfg, enabled: e.target.checked })}
                />{" "}
                Abilita monitoraggio in sola lettura
              </label>
              <div className="cci-grid">
                <label>
                  Nome
                  <input
                    required
                    maxLength={64}
                    value={cfg.name}
                    onChange={(e) => set({ ...cfg, name: e.target.value })}
                  />
                </label>
                <label>
                  Indirizzo IPv4
                  <input
                    required={cfg.enabled}
                    value={cfg.ip ?? ""}
                    onChange={(e) =>
                      set({ ...cfg, ip: e.target.value || null })
                    }
                  />
                </label>
                <label>
                  Profilo e versione
                  <select
                    value={cfg.profile}
                    onChange={(e) => set({ ...cfg, profile: e.target.value })}
                  >
                    <option>CCI-1</option>
                  </select>
                </label>
                <label>
                  Ordine float
                  <select
                    value={cfg.order}
                    onChange={(e) => set({ ...cfg, order: e.target.value })}
                  >
                    {["CDAB", "ABCD", "BADC", "DCBA"].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                {(Object.keys(fields) as (keyof typeof fields)[]).map((k) => (
                  <label key={k}>
                    {fields[k][0]}
                    <input
                      type="number"
                      min={fields[k][1]}
                      max={fields[k][2]}
                      step={k === "timeout" ? 0.1 : 1}
                      required
                      value={Number.isNaN(cfg[k]) ? "" : cfg[k]}
                      onChange={(e) =>
                        set({ ...cfg, [k]: e.target.valueAsNumber })
                      }
                    />
                  </label>
                ))}
              </div>
              <div className="cci-actions">
                <button
                  id="cci-test"
                  className="secondary-button"
                  disabled={!cfg.ip}
                  type="submit"
                >
                  Test comunicazione
                </button>{" "}
                <button className="primary-button" type="submit">
                  Salva
                </button>
              </div>
            </fieldset>
            {(busy || message) && (
              <p className="cci-response" role="status">
                {busy ? "Operazione in corso…" : message}
              </p>
            )}
          </form>
        </Modal>
      )}
    </>
  );
}

function Trend({
  rows,
  signal,
  title,
}: {
  rows: Sample[];
  signal: string;
  title: string;
}) {
  const points = rows
    .map((r) => ({
      time: Date.parse(r.at),
      value: r.state === "online" ? r.values[signal] : null,
    }))
    .reverse();
  const values = points
    .map((p) => p.value)
    .filter((v): v is number => typeof v === "number");
  if (!values.length)
    return (
      <div className="cci-trend">
        {title}
        <p>Nessun valore valido</p>
      </div>
    );
  const lo = Math.min(...values),
    hi = Math.max(...values);
  const start = points[0].time,
    end = points[points.length - 1].time;
  let path = "",
    move = true;
  for (const { time, value } of points) {
    if (typeof value !== "number") {
      move = true;
      continue;
    }
    const x = 4 + (592 * (time - start)) / Math.max(1, end - start);
    const y = hi === lo ? 36 : 68 - (64 * (value - lo)) / (hi - lo);
    path += (move ? "M" : "L") + x + "," + y + "h0.1";
    move = false;
  }
  return (
    <div className="cci-trend">
      <Row label={title} value={"Min " + fmt(lo) + " · Max " + fmt(hi)} />
      {values.length === 1 ? (
        <p>Un solo valore valido. Il grafico richiede almeno due campioni.</p>
      ) : (
        <svg role="img" aria-label={title} viewBox="0 0 600 72" width="100%">
          <path
            d={path}
            fill="none"
            stroke="#77ddff"
            strokeWidth="3"
            strokeLinecap="round"
          />
        </svg>
      )}
    </div>
  );
}

function History({
  device,
  inputs,
}: {
  device: string;
  inputs: Status["inputs"];
}) {
  const [rows, set] = useState<Sample[]>();
  const [error, tell] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    request<Sample[]>("/cci/history?limit=120", { signal: controller.signal })
      .then((samples) => set(samples.filter((r) => r.device_id === device)))
      .catch((e) => {
        if (!controller.signal.aborted) tell(String(e));
      });
    return () => controller.abort();
  }, [device]);
  if (!rows?.length)
    return (
      <p role="status">
        {error ||
          (rows
            ? "Nessun campione disponibile per questo CCI."
            : "Caricamento dello storico…")}
      </p>
    );
  return (
    <>
      <p>
        {rows.length} {rows.length === 1 ? "campione" : "campioni"} ·{" "}
        {date(rows[rows.length - 1].at)} → {date(rows[0].at)}
      </p>
      <div className="cci-pair">
        <Trend rows={rows} signal="r1" title="P al PDC (kW)" />
        <Trend rows={rows} signal="r3" title="Q al PDC (kVAr)" />
        <Trend rows={rows} signal="r33" title="Setpoint P (%)" />
        <Trend rows={rows} signal="r37" title="Setpoint Q (%)" />
      </div>
      <div
        className="cci-table"
        tabIndex={0}
        role="region"
        aria-label="Campioni CCI"
      >
        <table>
          <thead>
            <tr>
              {[
                "Data",
                "Stato",
                "P kW",
                "Q kVAr",
                "P %",
                "Q %",
                "Anomalie attive",
                "Ingressi variati",
              ].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.at}>
                <td>{date(r.at)}</td>
                <td>
                  {states[r.state]} · {quality[r.quality]}
                </td>
                {["r1", "r3", "r33", "r37"].map((k) => (
                  <td key={k}>
                    {r.state === "online" ? fmt(r.values[k]) : "—"}
                  </td>
                ))}
                <td>
                  {r.alarms
                    .filter((a) => a.active)
                    .map((a) => alarmName(a.description))
                    .join(", ") || "—"}
                </td>
                <td>
                  {Object.keys(r.values)
                    .filter(
                      (k) =>
                        k.startsWith("d") &&
                        rows[i + 1]?.values[k] != null &&
                        rows[i + 1].values[k] !== r.values[k],
                    )
                    .map(
                      (k) =>
                        (inputs[k.slice(1)] ?? k) + " · " + fmt(r.values[k]),
                    )
                    .join(", ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="cci-row">
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}

export const CciSummary = createContext<DashboardSummary | null>(null);

export function CciBadge({
  fleet,
  card = false,
}: {
  fleet: FleetControlStatus | null;
  card?: boolean;
}) {
  const summary = useContext(CciSummary);
  const [snapshot, set] = useState<Status>();
  const [open, show] = useState(false);
  const [history, expand] = useState(false);
  const [failed, fail] = useState(false);
  useEffect(() => {
    let alive = true,
      seq = 0;
    const load = async () => {
      const id = ++seq;
      try {
        const next = await request<Status>("/cci/status", { timeoutMs: 4500 });
        if (alive && id === seq) {
          set(next);
          fail(false);
        }
      } catch {
        if (alive && id === seq) fail(true);
      }
    };
    void load();
    const timer = setInterval(load, 5000);
    window.addEventListener("cci-config", load);
    return () => {
      alive = false;
      clearInterval(timer);
      window.removeEventListener("cci-config", load);
    };
  }, []);
  if (!snapshot && !failed)
    return card ? (
      <div className="operator-summary-card cci-card" aria-busy="true">
        <span className="operator-summary-card__label">Supervisione CCI</span>
        Connessione…
      </div>
    ) : null;
  const data: Status = snapshot ?? {
    device_id: "",
    at: "",
    name: "CCI",
    state: "pending",
    quality: "missing",
    valid_at: null,
    latency_ms: null,
    error: null,
    storage_error: null,
    errors: 0,
    values: {},
    alarms: [],
    registers: [],
    inputs: {},
  };
  const v = data.values,
    c = fleet?.control_confidence;
  const active = data.alarms.filter((a) => a.active).length;
  const state = failed ? "API indisponibile" : states[data.state];
  const live = !failed && data.state === "online";
  const p = v.r1,
    inv = summary?.oldest_power_at ? summary.total_power_kw : null;
  const age = summary?.oldest_power_at
    ? Date.now() - Date.parse(summary.oldest_power_at)
    : Infinity;
  const comparable =
    age >= 0 &&
    age <= 30000 &&
    data.valid_at &&
    Math.abs(Date.parse(data.valid_at) - Date.now()) <= 30000;
  const notices =
    active +
    Number(Boolean(data.storage_error)) +
    Number(data.quality === "partial");
  const attention =
    notices > 0 ||
    failed ||
    Boolean(data.error) ||
    ["offline", "stale"].includes(data.state);
  const accessibleName =
    "Supervisione CCI · " +
    state +
    (notices
      ? " · " + notices + (notices === 1 ? " segnalazione" : " segnalazioni")
      : "");
  return (
    <>
      <button
        type="button"
        className={card ? "operator-summary-card cci-card" : "cci-badge"}
        data-online={live}
        aria-label={accessibleName}
        aria-haspopup="dialog"
        title={accessibleName}
        onClick={() => show(true)}
      >
        {card ? (
          <span className="operator-summary-card__label">Supervisione CCI</span>
        ) : (
          "Monitor CCI · "
        )}
        <span className="cci-status-line">
          <span className="cci-connection">{state}</span>
          {notices > 0 && (
            <span className="cci-notification" aria-hidden="true">
              <Icon name="bell" />
              {notices}
            </span>
          )}
        </span>
        {card && (
          <span className="cci-open">
            <span>
              {live && p != null ? "PdC · " + fmt(p, "kW") : "Apri dettagli"}
            </span>
            <svg
              width="16"
              height="16"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              aria-hidden="true"
            >
              <path d="M3 8h10m-5-5 5 5-5 5" />
            </svg>
          </span>
        )}
      </button>
      {open && (
        <Modal
          title={data.name}
          close={() => {
            show(false);
            expand(false);
          }}
          summary={
            <div className="cci-link">
              <Pill
                tone={
                  live
                    ? "green"
                    : failed ||
                        data.state === "offline" ||
                        data.state === "stale"
                      ? "amber"
                      : "quiet"
                }
              >
                Modbus · {state}
              </Pill>
              <span>Ultima lettura {date(data.valid_at)}</span>
            </div>
          }
          tools={
            <div className="cci-tools">
              <div className="cci-switch">
                <button
                  type="button"
                  aria-pressed={!history}
                  onClick={() => expand(false)}
                >
                  <Icon name="grid" />
                  Panoramica
                </button>
                <button
                  type="button"
                  aria-pressed={history}
                  onClick={() => expand(true)}
                >
                  <Icon name="clock" />
                  Storico
                </button>
              </div>
              <div className="cci-meta">
                <span>
                  Dati{" "}
                  <b>
                    {failed
                      ? "non aggiornati"
                      : quality[data.quality]?.toLowerCase()}
                  </b>
                </span>
                <span>
                  Ultimo ciclo <b>{fmt(data.latency_ms, "ms")}</b>
                </span>
                <span>
                  Errori <b>{data.errors}</b>
                </span>
                <span>
                  Watchdog <b>{fmt(v.r0)}</b>
                </span>
              </div>
            </div>
          }
        >
          <div className="cci-scroll" key={history ? "history" : "overview"}>
            {history ? (
              <History
                device={data.device_id}
                inputs={data.inputs}
                key={data.device_id}
              />
            ) : (
              <>
                {!live && (
                  <div
                    className={attention ? "cci-notice" : "cci-clear"}
                    role="status"
                  >
                    <Icon name={attention ? "alert" : "pulse"} />
                    <div>
                      <b>{state}</b> ·{" "}
                      {data.valid_at
                        ? "Ultimi dati noti. Le condizioni attuali non sono verificabili."
                        : data.state === "unconfigured"
                          ? "Configura il CCI in Monitoraggio e notifiche per vedere le misure."
                          : "Nessuna lettura disponibile."}
                      {data.error && <div>{data.error}</div>}
                    </div>
                  </div>
                )}
                {data.storage_error && (
                  <div className="cci-notice">
                    Errore di archiviazione · {data.storage_error}
                  </div>
                )}
                {live && data.quality === "partial" && (
                  <div className="cci-notice" role="status">
                    <Icon name="alert" />
                    Dati parziali · Alcune misure non sono disponibili.
                  </div>
                )}
                {!!data.alarms.length && (
                  <div className="cci-events" role="status">
                    {[...data.alarms]
                      .sort((a, b) => Number(b.active) - Number(a.active))
                      .map((a) => (
                        <div
                          className={a.active ? "cci-notice" : "cci-clear"}
                          key={a.id}
                        >
                          <Icon name={a.active ? "alert" : "clock"} />
                          <div>
                            <b>{alarmName(a.description)}</b> ·{" "}
                            {a.active
                              ? live
                                ? "Anomalia attiva"
                                : "Ultimo stato anomalo"
                              : "Rientrata"}
                            <div>
                              Dal {date(a.since)}
                              {a.cleared ? " al " + date(a.cleared) : ""} ·{" "}
                              {duration(a.since, a.cleared ?? data.valid_at)}
                            </div>
                          </div>
                        </div>
                      ))}
                  </div>
                )}
                <div className="cci-kpis">
                  <Metric
                    icon="bolt"
                    title="Potenza attiva"
                    value={v.r1}
                    unit="kW"
                  />
                  <Metric
                    icon="wave"
                    title="Potenza reattiva"
                    value={v.r3}
                    unit="kVAr"
                  />
                  <Metric
                    icon="meter"
                    title="Potenza apparente"
                    value={v.r5}
                    unit="kVA"
                  />
                  <Metric
                    icon="pulse"
                    title="Frequenza"
                    value={v.r27}
                    unit="Hz"
                  />
                </div>
                <div className="cci-pair">
                  <Panel title="Punto di connessione" icon="grid">
                    <table className="cci-phases">
                      <thead>
                        <tr>
                          <th>Misura</th>
                          <th>Fase 1</th>
                          <th>Fase 2</th>
                          <th>Fase 3</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <th>
                            Tensione <small>kV</small>
                          </th>
                          {[v.r15, v.r17, v.r19].map((x, i) => (
                            <td key={i}>{fmt(x)}</td>
                          ))}
                        </tr>
                        <tr>
                          <th>
                            Corrente <small>A</small>
                          </th>
                          {[v.r21, v.r23, v.r25].map((x, i) => (
                            <td key={i}>{fmt(x)}</td>
                          ))}
                        </tr>
                        <tr>
                          <th>
                            Concatenata <small>kV</small>
                          </th>
                          {[v.r9, v.r11, v.r13].map((x, i) => (
                            <td key={i}>
                              <small>{["U12", "U23", "U31"][i]}</small>
                              {fmt(x)}
                            </td>
                          ))}
                        </tr>
                      </tbody>
                    </table>
                    <Row label="Fattore di potenza" value={fmt(v.r7)} />
                    <div className="cci-energy">
                      <div>
                        Energia prelevata<b>{fmt(v.r29, "MWh")}</b>
                      </div>
                      <div>
                        Energia immessa<b>{fmt(v.r31, "MWh")}</b>
                      </div>
                    </div>
                  </Panel>
                  <Panel
                    icon="signal"
                    title="Comunicazioni e stati"
                    extra={
                      data.valid_at ? (
                        <Pill tone={active ? "amber" : "quiet"}>
                          {active === 1 ? "1 anomalia" : active + " anomalie"}
                        </Pill>
                      ) : null
                    }
                  >
                    {[
                      "Server IEC 61850",
                      "Comunicazione DSO",
                      "Sincronizzazione oraria",
                      "Acquisizione misure al PdC",
                      "Acquisizione segnali al PdC",
                      "Comunicazione con impianto",
                      "Dispositivo generale",
                    ].map((name, i) => (
                      <Signal
                        key={name}
                        name={name}
                        value={v["d" + (i + 1)]}
                        on={i === 6 ? "Chiuso" : i === 0 ? "Attivo" : "OK"}
                        off={
                          i === 6 ? "Aperto" : i === 0 ? "Inattivo" : "Anomalia"
                        }
                        diagnostic={i > 0 && i < 6}
                        live={live}
                      />
                    ))}
                  </Panel>
                </div>
                <div className="cci-pair">
                  <Panel title="Regolazione CCI" icon="adjust">
                    <div className="cci-targets">
                      {["P", "Q"].map((axis, i) => (
                        <div key={axis}>
                          <Signal
                            name={"Setpoint " + axis}
                            value={i ? v.d11 : v.d10}
                            on="Operativa"
                            off="Non operativa"
                            live={live}
                          />
                          <strong>{fmt(i ? v.r37 : v.r33, "%")}</strong> ·{" "}
                          {i ? fmt(v.r39, "kVAr") : fmt(v.r35, "kW")}
                        </div>
                      ))}
                    </div>
                    {Object.entries(data.inputs)
                      .filter(([a]) => Number(a) >= 12)
                      .map(([a, l]) => (
                        <Signal
                          key={a}
                          name={l
                            .replace(/ - ATTIVA$/i, "")
                            .replace(
                              /^(PF[23]) - ([^-]+?) ?- (.+)$/,
                              "$1 · $3 ($2)",
                            )}
                          value={v["d" + a]}
                          on="Attiva"
                          off="Inattiva"
                          live={live}
                        />
                      ))}
                  </Panel>
                  <Panel title="Confronto con gli inverter" icon="compare">
                    <Row label="Potenza al PdC" value={fmt(p, "kW")} />
                    <Row label="Potenza inverter" value={fmt(inv, "kW")} />
                    <Row
                      label="Differenza PdC − inverter"
                      value={
                        live &&
                        v.d4 &&
                        typeof p === "number" &&
                        inv != null &&
                        comparable
                          ? fmt(p - inv, "kW")
                          : "Non determinabile"
                      }
                    />
                    <p>
                      Campione inverter meno recente ·{" "}
                      {date(summary?.oldest_power_at)}
                      <br />
                      Perdite, autoconsumi e segno al PdC possono influire sulla
                      differenza.
                    </p>
                    <Row
                      label="Riferimento Guardian"
                      value={fmt(fleet?.active_power_limit_percent, "%")}
                    />
                    <Row
                      label="Distribuito agli inverter"
                      value={fmt(c?.written_percent, "%")}
                    />
                    <Row
                      label="Inverter allineati"
                      value={
                        c && c.eligible_devices
                          ? c.aligned_devices + " / " + c.eligible_devices
                          : "—"
                      }
                    />
                    <Row
                      label="Errori di comando"
                      value={c?.eligible_devices ? fmt(c.error_devices) : "—"}
                    />
                    <p>
                      Origine · {fleet?.updated_source ?? "—"} ·{" "}
                      {date(fleet?.updated_at)}
                      <br />
                      Ultima scrittura · {date(c?.last_write_at)}
                      <br />
                      Ultima conferma · {date(c?.last_confirmation_at)}
                    </p>
                  </Panel>
                </div>
              </>
            )}
          </div>
        </Modal>
      )}
    </>
  );
}

function alarmName(description: string) {
  return description
    .replace(/ OK$/, "")
    .replace(/^DSO - Stato comunicazione/, "Comunicazione DSO");
}
function duration(start: string, end: string | null) {
  if (!end) return "—";
  const seconds = Math.max(
    0,
    Math.floor((Date.parse(end) - Date.parse(start)) / 1000),
  );
  return seconds < 60
    ? seconds + " s"
    : seconds < 3600
      ? Math.floor(seconds / 60) + " min"
      : Math.floor(seconds / 3600) +
        " h " +
        Math.floor((seconds % 3600) / 60) +
        " min";
}
function Panel({
  title,
  icon,
  children,
  extra,
}: {
  title: string;
  icon: SymbolName;
  children: ReactNode;
  extra?: ReactNode;
}) {
  return (
    <section className="cci-panel">
      <div className="cci-heading">
        <Icon name={icon} />
        <h3>{title}</h3>
        {extra}
      </div>
      {children}
    </section>
  );
}
function Metric({
  icon,
  title,
  value,
  unit,
}: {
  icon: SymbolName;
  title: string;
  value: Values[string];
  unit: string;
}) {
  return (
    <div className="cci-metric">
      <div>
        <Icon name={icon} />
        {title}
      </div>
      <strong>{fmt(value)}</strong>
      {value != null && <small>{unit}</small>}
    </div>
  );
}
function Pill({
  tone,
  children,
}: {
  tone: "green" | "amber" | "quiet" | "blue";
  children: ReactNode;
}) {
  return (
    <span className="cci-pill" data-tone={tone}>
      {children}
    </span>
  );
}
function Signal({
  name,
  value,
  on,
  off,
  diagnostic = false,
  live,
}: {
  name: string;
  value: Values[string];
  on: string;
  off: string;
  diagnostic?: boolean;
  live: boolean;
}) {
  return (
    <div className="cci-row">
      <span>{name}</span>
      <Pill
        tone={
          !live || value == null
            ? "quiet"
            : value
              ? diagnostic
                ? "green"
                : "blue"
              : diagnostic
                ? "amber"
                : "quiet"
        }
      >
        {value == null ? "—" : value ? on : off}
      </Pill>
    </div>
  );
}
