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
    v.toLocaleString("it-IT", { maximumFractionDigits: 5 }) +
    (u && u !== "-" ? " " + u : "")
  );
}
function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      className="cci-dialog"
      ref={ref}
      aria-label={title}
      onCancel={close}
    >
      <header>
        <h2>{title}</h2>
        <button type="button" className="secondary-button" onClick={close}>
          Chiudi
        </button>
      </header>
      {children}
    </dialog>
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
      set(await request<Config>("/cci/config"));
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
            </fieldset>
            <p role="status">{busy ? "Operazione in corso…" : message}</p>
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
  if (!values.length) return null;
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
      <Row label={title} value={fmt(lo) + " – " + fmt(hi)} />
      <svg role="img" aria-label={title} viewBox="0 0 600 72" width="100%">
        <path
          d={path}
          fill="none"
          stroke="#77ddff"
          strokeWidth="3"
          strokeLinecap="round"
        />
      </svg>
    </div>
  );
}

function History({ device }: { device: string }) {
  const [rows, set] = useState<Sample[]>([]);
  const [error, tell] = useState("");
  useEffect(() => {
    request<Sample[]>("/cci/history")
      .then((samples) => set(samples.filter((r) => r.device_id === device)))
      .catch((e) => tell(String(e)));
  }, [device]);
  if (!rows.length) return <p>{error || "Nessun campione disponibile"}</p>;
  return (
    <>
      <a
        download="cci.json"
        href={
          "data:application/json;charset=utf-8," +
          encodeURIComponent(JSON.stringify(rows))
        }
      >
        Esporta {rows.length} campioni JSON
      </a>
      <p>
        {date(rows[rows.length - 1].at)} → {date(rows[0].at)} · Minimo e massimo
      </p>
      <Trend rows={rows} signal="r1" title="P al PDC (kW)" />
      <Trend rows={rows} signal="r3" title="Q al PDC (kVAr)" />
      <Trend rows={rows} signal="r33" title="Setpoint P (%)" />
      <Trend rows={rows} signal="r37" title="Setpoint Q (%)" />
      <div className="cci-table">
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
                    .map((a) => a.id)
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
                    .map((k) => k + " " + fmt(r.values[k]))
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

export function CciBadge({ fleet }: { fleet: FleetControlStatus | null }) {
  const summary = useContext(CciSummary);
  const [data, set] = useState<Status>();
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
  if (!data) return null;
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
  const label =
    data.state === "online" && !failed
      ? state +
        " · " +
        (data.quality === "partial" ? "Dati parziali · " : "") +
        "Anomalie " +
        active
      : state;
  return (
    <>
      <button
        type="button"
        className="cci-badge"
        data-warn={
          failed ||
          active > 0 ||
          ["offline", "stale"].includes(data.state) ||
          data.quality === "partial"
        }
        onClick={() => show(true)}
      >
        Monitor CCI · {label}
        {live ? " · P " + (v.d10 ? "operativa" : "non operativa") : ""}
      </button>
      {open && (
        <Modal
          title={"Supervisione · " + data.name}
          close={() => {
            show(false);
            expand(false);
          }}
        >
          <div className="cci-grid">
            {[
              ["Modbus TCP", state],
              ["Dati", failed ? "Non aggiornati" : quality[data.quality]],
              ["Ultima lettura valida", date(data.valid_at)],
              ["Ultimo ciclo", fmt(data.latency_ms, "ms")],
              ["Anomalie note", data.valid_at ? String(active) : "—"],
              ["Errori", String(data.errors)],
            ].map(([l, x]) => (
              <div className="cci-stat" key={l}>
                {l}
                <strong>{x}</strong>
              </div>
            ))}
          </div>
          {data.error && <p>{data.error}</p>}
          {data.storage_error && <p>{data.storage_error}</p>}
          {!live && (
            <p>
              {data.valid_at
                ? "Ultimo stato noto. Rientri e durate non verificabili durante l’interruzione."
                : "Nessun dato attuale disponibile."}
            </p>
          )}
          <h3>Allarmi e diagnostica</h3>
          <p>
            Un segnale OK a falso indica un’anomalia. La mappa non specifica
            severità o allarmi dedicati.
          </p>
          {data.alarms.map((a) => (
            <Row
              key={a.id}
              label={a.description + " · No dal " + date(a.since)}
              value={
                (a.active ? "Attiva" : "Rientro " + date(a.cleared)) +
                " · " +
                Math.max(
                  0,
                  Math.round(
                    (Date.parse(a.cleared ?? data.valid_at!) -
                      Date.parse(a.since)) /
                      1000,
                  ),
                ) +
                " s"
              }
            />
          ))}
          <h3>Confronto con gli inverter</h3>
          <Row label="Potenza al PDC" value={fmt(p, "kW")} />
          <Row
            label={
              "Inverter · campione meno recente " +
              date(summary?.oldest_power_at)
            }
            value={fmt(inv, "kW")}
          />
          <Row
            label="PDC − inverter (indicativo)"
            value={
              live && v.d4 && typeof p === "number" && inv != null && comparable
                ? fmt(p - inv, "kW")
                : "Non determinabile"
            }
          />
          <Row label="Setpoint CCI" value={fmt(v.r33, "%")} />
          <Row
            label={
              "Riferimento Guardian · " +
              (fleet?.updated_source ?? "—") +
              " · " +
              date(fleet?.updated_at)
            }
            value={fmt(fleet?.active_power_limit_percent, "%")}
          />
          <Row
            label={"Distribuito · " + date(c?.last_write_at)}
            value={fmt(c?.written_percent, "%")}
          />
          <Row
            label={"Inverter allineati · " + date(c?.last_confirmation_at)}
            value={
              c
                ? c.aligned_devices +
                  " / " +
                  c.eligible_devices +
                  " · " +
                  c.error_devices +
                  " errori"
                : "—"
            }
          />
          <p>
            Campioni non sincronizzati. Perdite, autoconsumi e segno al punto di
            connessione possono incidere sul confronto. Nessuna correzione
            automatica.
          </p>
          {["Misure elettriche", "Regolazione", "Comunicazioni e stati"].map(
            (title, i) => (
              <details key={title}>
                <summary>{title}</summary>
                {data.registers
                  .filter(([a]) =>
                    i === 0 ? a > 0 && a < 33 : i === 1 ? a >= 33 : a === 0,
                  )
                  .map(([a, l, u]) => (
                    <Row
                      key={a}
                      label={l.replace(
                        "Energy meter punto di connessione - ",
                        "",
                      )}
                      value={fmt(v["r" + a], u)}
                    />
                  ))}
                {Object.entries(data.inputs)
                  .filter(([a]) => (i === 1 ? +a >= 10 : i === 2 && +a < 10))
                  .map(([a, l]) => (
                    <Row
                      key={a}
                      label={"d" + a + " · " + l}
                      value={fmt(v["d" + a])}
                    />
                  ))}
              </details>
            ),
          )}
          <details onToggle={(e) => expand(e.currentTarget.open)}>
            <summary>Storico ed esportazione</summary>
            {history && <History device={data.device_id} />}
          </details>
        </Modal>
      )}
    </>
  );
}
