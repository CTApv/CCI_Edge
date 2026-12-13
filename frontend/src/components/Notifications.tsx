import { useEffect, useState } from "react";
import { request } from "../api";
import { Modal } from "./Cci";
import "./Notifications.css";

type Config = {
  enabled: boolean;
  mail_enabled: boolean;
  host: string;
  port: number;
  tls: string;
  username: string;
  sender: string | null;
  recipients: string[];
  rules: string[];
  activation: boolean;
  recovery: boolean;
  validated_source: string | null;
  validated: string[];
  delay_s: number;
  mismatch_percent: number;
  sleep_devices: string[];
  night_from: number;
  night_to: number;
  reports: string[];
  report_hour: number;
};
type Data = {
  config: Config;
  revision: number;
  has_password: boolean;
  rules: Record<string, string>;
  verification: string[];
  source: string | null;
  devices: { id: string; name: string }[];
};
type Status = {
  open: {
    episode: string;
    rule: string;
    label: string;
    started: string;
    unknown: boolean;
  }[];
  sleeping: string[];
  pending: number;
  error: string | null;
  events: {
    event_id: string;
    transition: string;
    occurred_at: string;
    label: string;
    content: string;
    delivery: { state: string; error: string | null; n: number }[];
  }[];
};
const tabs = ["Registro", "Regole", "Riposo inverter", "E-mail", "Report"];
const terms: Record<string, string> = {
  activated: "Allarme",
  cleared: "Rientro",
  interrupted: "Interrotto",
  test: "Prova",
  report: "Report",
  pending: "In coda",
  sending: "Invio",
  sent: "Accettata dal server",
  cancelled: "Annullata",
  failed: "Fallita",
  uncertain: "Esito incerto",
  authentication: "Credenziali SMTP",
  tls: "Connessione TLS",
  connection: "Connessione",
  configuration: "Configurazione",
  recipient: "Destinatario rifiutato",
  acceptance_unknown: "Consegna da verificare",
  smtp_rejected: "Rifiuto SMTP",
  queue_full: "Coda piena",
  config_changed: "Configurazione cambiata",
};
function date(value: string) {
  return new Date(value).toLocaleString("it-IT", {
    dateStyle: "short",
    timeStyle: "medium",
    timeZone: "Europe/Rome",
  });
}
function toggle(values: string[], v: string) {
  return values.includes(v) ? values.filter((x) => x !== v) : [...values, v];
}
function api<T>(
  url: string,
  token = "",
  body?: unknown,
  method = body ? "POST" : "GET",
) {
  return request<T>("/notifications/" + url, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
}
function Switch({
  label,
  checked,
  change,
  disabled = false,
}: {
  label: string;
  checked: boolean;
  change: () => void;
  disabled?: boolean;
}) {
  return (
    <label className="nc-switch">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={change}
      />
      {label}
    </label>
  );
}
function NumberField({
  label,
  value,
  min = 0,
  max = 23,
  change,
}: {
  label: string;
  value: number;
  min?: number;
  max?: number;
  change: (n: number) => void;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        min={min}
        max={max}
        step={min === 0.1 ? 0.1 : 1}
        value={value}
        onChange={(e) => change(Number(e.target.value))}
      />
    </label>
  );
}
export function Notifications() {
  const [open, set] = useState(false);
  return (
    <>
      <button
        type="button"
        className="secondary-button settings-toggle-button"
        onClick={() => set(true)}
      >
        Centro notifiche
      </button>
      {open && <Panel close={() => set(false)} />}
    </>
  );
}
function Panel({ close }: { close: () => void }) {
  const [setup, init] = useState<boolean>(),
    [token, auth] = useState(""),
    [data, set] = useState<Data>(),
    [cfg, edit] = useState<Config>(),
    [status, show] = useState<Status>(),
    [tab, go] = useState(0),
    [busy, wait] = useState(false),
    [message, tell] = useState(""),
    [password, secret] = useState(""),
    [clear, erase] = useState(false),
    [addresses, write] = useState("");
  useEffect(() => {
    api<{ setup: boolean }>("access")
      .then((x) => init(x.setup))
      .catch((e) => tell(String(e)));
  }, []);
  useEffect(() => {
    if (!token) return;
    let active = true;
    async function refresh() {
      try {
        const next = await api<Status>("status", token);
        if (active) show(next);
      } catch (e) {
        if (active) {
          show(undefined);
          tell(String(e));
        }
      }
    }
    void refresh();
    const timer = setInterval(refresh, 10000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [token]);
  function load(d: Data) {
    set(d);
    const c = d.config;
    if (c.validated.length && d.source !== c.validated_source) {
      edit({
        ...c,
        rules: c.rules.filter((k) => !d.verification.includes(k)),
        validated: [],
        validated_source: null,
      });
      tell(
        "Sorgente CCI cambiata. Verificare nuovamente i segnali prima di abilitarli.",
      );
    } else edit(c);
    write(c.recipients.join(", "));
    secret("");
    erase(false);
  }
  async function run(action: () => Promise<void>) {
    wait(true);
    tell("");
    try {
      await action();
    } catch (e) {
      tell(String(e));
    } finally {
      wait(false);
    }
  }
  const dirty = !!(
    password ||
    clear ||
    JSON.stringify(cfg) !== JSON.stringify(data?.config)
  );
  function exit() {
    if (dirty && !window.confirm("Chiudere e scartare le modifiche?")) return;
    if (token) void api("session", token, undefined, "DELETE").catch(() => {});
    close();
  }
  function patch(part: Partial<Config>) {
    if (cfg) edit({ ...cfg, ...part });
    tell("");
  }
  if (!data || !cfg)
    return (
      <Modal title="Centro notifiche" close={exit} eyebrow="Accesso locale">
        <form
          className="nc nc-login"
          onSubmit={(e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            const pw = form.get("pw");
            if (setup && pw !== form.get("confirm"))
              return tell("Le password non coincidono.");
            void run(async () => {
              const result = await api<{ token: string }>("session", "", {
                password: pw,
                setup,
              });
              auth(result.token);
              init(false);
              load(await api<Data>("config", result.token));
            });
          }}
        >
          {setup !== undefined && (
            <>
              <h3>
                {setup ? "Proteggi le impostazioni" : "Accesso amministratore"}
              </h3>
              <p>
                {setup
                  ? "Al primo accesso crea una password dedicata di almeno 12 caratteri. Chi la possiede può gestire destinatari e invii. "
                  : ""}
                Usa solo HTTPS o una rete privata protetta.
              </p>
              <label>
                Password amministratore
                <input
                  name="pw"
                  required
                  minLength={setup ? 12 : 1}
                  maxLength={256}
                  type="password"
                  autoComplete={setup ? "new-password" : "current-password"}
                />
              </label>
              {setup && (
                <label>
                  Conferma password
                  <input
                    name="confirm"
                    required
                    type="password"
                    autoComplete="new-password"
                  />
                </label>
              )}
              <button className="nc-action" disabled={busy}>
                {setup ? "Crea accesso" : "Accedi"}
              </button>
            </>
          )}
          {message && <strong role="alert">{message}</strong>}
        </form>
      </Modal>
    );
  const c = cfg,
    d = data;
  const list = (
    key: "rules" | "reports" | "sleep_devices",
    id: string,
    label: string,
    disabled = false,
  ) => (
    <Switch
      key={id}
      label={label}
      disabled={disabled}
      checked={c[key].includes(id)}
      change={() => patch({ [key]: toggle(c[key], id) })}
    />
  );
  const bool = (
    key: "enabled" | "mail_enabled" | "activation" | "recovery",
    label: string,
  ) => (
    <Switch
      label={label}
      checked={c[key]}
      change={() => patch({ [key]: !c[key] })}
    />
  );
  return (
    <Modal
      title="Centro notifiche"
      eyebrow="Supervisione locale"
      close={exit}
      tools={
        <nav className="nc-tabs">
          {tabs.map((name, i) => (
            <button key={name} aria-pressed={tab === i} onClick={() => go(i)}>
              {name}
            </button>
          ))}
        </nav>
      }
    >
      <div className="nc nc-top">
        {bool("enabled", "Monitoraggio")}
        {bool("mail_enabled", "Invii automatici")}
        <span>
          {!c.enabled
            ? "Monitoraggio in pausa"
            : !c.mail_enabled
              ? "Solo registro locale"
              : "Registro ed e-mail"}
          {dirty ? " · Bozza" : ""}
        </span>
      </div>
      <div className="nc nc-scroll" key={tab}>
        {tab === 0 &&
          (status ? (
            <>
              <div className="nc-metrics">
                {[
                  ["Episodi aperti", status.open.length],
                  [
                    "Inverter a riposo",
                    d.config.enabled ? status.sleeping.length : "—",
                  ],
                  ["E-mail in coda", status.pending],
                ].map(([label, n]) => (
                  <section key={label}>
                    <span>{label}</span>
                    <b>{n}</b>
                  </section>
                ))}
              </div>
              {status.error && (
                <strong role="alert">
                  Errore del servizio di{" "}
                  {status.error === "scan" ? "monitoraggio" : "invio"}
                </strong>
              )}
              {d.config.enabled && status.sleeping.length > 0 && (
                <p>Riposo previsto · {status.sleeping.join(", ")}</p>
              )}
              {status.open.map((o) => (
                <section className="nc-event nc-active" key={o.episode}>
                  <div>
                    <b>{d.rules[o.rule]}</b>
                    <p>
                      {o.label} · dal {date(o.started)}
                    </p>
                  </div>
                  <strong>
                    {!d.config.enabled
                      ? "In pausa"
                      : o.unknown
                        ? "Dato non disponibile"
                        : "Aperto"}
                  </strong>
                </section>
              ))}
              <h3>Ultimi 100 eventi</h3>
              <p>Ora italiana · Aggiornamento ogni 10 secondi</p>
              {!status.events.length && (
                <section className="nc-empty">
                  <h3>Nessun evento registrato</h3>
                  <p>
                    {d.config.enabled
                      ? "Qui compariranno allarmi, rientri e report."
                      : "Scegli le regole e attiva il monitoraggio per iniziare."}
                  </p>
                  <button onClick={() => go(1)}>Configura le regole →</button>
                </section>
              )}
              {status.events.map((e) => (
                <section key={e.event_id} className="nc-event">
                  <div>
                    <b data-state={e.transition}>{terms[e.transition]}</b>
                    <p>{date(e.occurred_at)}</p>
                  </div>
                  <div>
                    <b>{e.label}</b>
                    <p>{e.content}</p>
                  </div>
                  <div>
                    {!e.delivery.length
                      ? "Solo registro"
                      : e.delivery.map((x) => (
                          <p key={x.state + x.error} data-state={x.state}>
                            {x.n} · {terms[x.state]}
                            {x.error && " · " + terms[x.error]}
                          </p>
                        ))}
                  </div>
                </section>
              ))}
            </>
          ) : (
            <p>Caricamento registro…</p>
          ))}
        {tab === 1 && (
          <>
            <h3>Quando segnalare</h3>
            <section className="nc-grid">
              {bool("activation", "E-mail all’attivazione")}
              {bool("recovery", "E-mail al rientro")}
              <NumberField
                label="Persistenza minima (s)"
                value={c.delay_s}
                max={3600}
                change={(delay_s) => patch({ delay_s })}
              />
            </section>
            <p>
              Il ritardo vale per l’apertura. Le segnalazioni ravvicinate
              vengono riunite in un’unica e-mail per destinatario.
            </p>
            <div className="nc-pairs nc-groups">
              {Object.entries({
                cci: "CCI",
                inverter: "Inverter",
                plant: "Impianto",
                system: "Sistema",
              }).map(([prefix, title]) => (
                <section key={prefix}>
                  <h3>{title}</h3>
                  {Object.entries(d.rules)
                    .filter(([id]) => id.startsWith(prefix + "."))
                    .map(([id, label]) => {
                      if (!d.verification.includes(id))
                        return list("rules", id, label);
                      const confirmed = c.validated.includes(id);
                      return (
                        <div key={id} className="nc-verify">
                          {list("rules", id, label, !confirmed)}
                          <Switch
                            label={
                              id === "plant.mismatch"
                                ? "Confermo stessa base % e stessa sorgente Modbus"
                                : "Confermo il significato di " +
                                  id.slice(4).toUpperCase() +
                                  " su questo CCI"
                            }
                            disabled={!d.source}
                            checked={confirmed}
                            change={() => {
                              const validated = toggle(c.validated, id);
                              patch({
                                validated,
                                validated_source: validated.length
                                  ? d.source
                                  : null,
                                rules: c.rules.filter((k) => k !== id),
                              });
                            }}
                          />
                          {id === "plant.mismatch" && confirmed && (
                            <NumberField
                              label="Scarto minimo (punti %)"
                              value={c.mismatch_percent}
                              min={0.1}
                              max={100}
                              change={(mismatch_percent) =>
                                patch({ mismatch_percent })
                              }
                            />
                          )}
                        </div>
                      );
                    })}
                </section>
              ))}
            </div>
            {!d.source && (
              <p>
                Per convalidare gli ingressi digitali e il setpoint abilita il
                CCI.
              </p>
            )}
          </>
        )}
        {tab === 2 && (
          <>
            <h3>Fascia di riposo · Europe/Rome</h3>
            <p>
              Seleziona solo gli inverter che spengono la comunicazione di
              notte. Durante la fascia, in assenza di produzione rilevata, la
              perdita di contatto resta sospesa. I guasti aperti restano
              visibili.
            </p>
            <section className="nc-grid">
              <NumberField
                label="Dalle ore"
                value={c.night_from}
                change={(night_from) => patch({ night_from })}
              />
              <NumberField
                label="Alle ore"
                value={c.night_to}
                change={(night_to) => patch({ night_to })}
              />
            </section>
            <h3>Inverter selezionati · {c.sleep_devices.length}</h3>
            <section className="nc-pairs">
              {d.devices.map((x) => list("sleep_devices", x.id, x.name))}
              {!d.devices.length && "Nessun inverter configurato."}
            </section>
          </>
        )}
        {tab === 3 && (
          <>
            <h3>Server SMTP</h3>
            <section className="nc-grid">
              <label>
                Server
                <input
                  autoComplete="off"
                  value={c.host}
                  onChange={(e) => patch({ host: e.target.value })}
                />
              </label>
              <NumberField
                label="Porta"
                min={1}
                max={65535}
                value={c.port}
                change={(port) => patch({ port })}
              />
              <label>
                Protezione
                <select
                  value={c.tls}
                  onChange={(e) =>
                    patch({
                      tls: e.target.value,
                      port: e.target.value === "implicit" ? 465 : 587,
                    })
                  }
                >
                  <option value="starttls">STARTTLS</option>
                  <option value="implicit">TLS implicito</option>
                </select>
              </label>
              <label>
                Utente
                <input
                  autoComplete="off"
                  value={c.username}
                  onChange={(e) => patch({ username: e.target.value })}
                />
              </label>
              <label>
                Password SMTP
                <input
                  type="password"
                  autoComplete="new-password"
                  placeholder={
                    d.has_password && !clear ? "Salvata sul dispositivo" : ""
                  }
                  value={password}
                  onChange={(e) => {
                    secret(e.target.value);
                    erase(false);
                    tell("");
                  }}
                />
              </label>
              {d.has_password && (
                <Switch
                  label="Rimuovi password"
                  checked={clear}
                  change={() => {
                    secret("");
                    erase(!clear);
                  }}
                />
              )}
            </section>
            <p>
              Se cambi server, porta, protezione o utente devi reinserire la
              password. Usa un collegamento protetto all’Edge.
            </p>
            <h3>Indirizzi</h3>
            <section>
              <label>
                Mittente
                <input
                  type="email"
                  placeholder="impianto@example.com"
                  value={c.sender || ""}
                  onChange={(e) => patch({ sender: e.target.value || null })}
                />
              </label>
              <label>
                Destinatari · massimo 20, separati da virgola
                <textarea
                  value={addresses}
                  onChange={(e) => {
                    write(e.target.value);
                    patch({
                      recipients: e.target.value
                        .split(/[,;\n]/)
                        .map((s) => s.trim())
                        .filter(Boolean),
                    });
                  }}
                />
              </label>
            </section>
            <p>
              La prova invia un’e-mail reale a ciascun destinatario salvato
              anche con gli automatismi spenti.
            </p>
            <button
              disabled={
                busy || dirty || !c.host || !c.sender || !c.recipients.length
              }
              onClick={() => {
                if (
                  window.confirm(
                    "Inviare una prova a tutti i destinatari salvati?",
                  )
                )
                  void run(async () => {
                    await api("test", token, { revision: d.revision });
                    tell("Prova in coda. Verifica l’esito nel registro.");
                    go(0);
                  });
              }}
            >
              Invia prova
            </button>
          </>
        )}
        {tab === 4 && (
          <>
            <h3>Riepiloghi automatici</h3>
            <p>
              Attivazioni e rientri per regola nel periodo concluso, con il
              numero di episodi ancora aperti alla generazione. I periodi senza
              monitoraggio non vengono ricostruiti.
            </p>
            <section>
              {list("reports", "daily", "Ogni giorno · giorno precedente")}
              {list("reports", "weekly", "Ogni lunedì · settimana precedente")}
              {list("reports", "monthly", "Primo del mese · mese precedente")}
            </section>
            <section>
              <NumberField
                label="Ora di generazione · Europe/Rome"
                value={c.report_hour}
                change={(report_hour) => patch({ report_hour })}
              />
              <p>
                Attiva il monitoraggio per generare i report e gli invii
                automatici per recapitarli via e-mail.
              </p>
            </section>
          </>
        )}
      </div>
      <footer className="nc nc-bottom">
        <span role="status">
          {message ||
            (dirty
              ? "Le modifiche annullano gli invii ancora in coda."
              : "Configurazione salvata · v" + d.revision)}
        </span>
        <button
          className="nc-action"
          disabled={!dirty || busy}
          onClick={() =>
            void run(async () => {
              load(
                await api<Data>(
                  "config",
                  token,
                  {
                    config: c,
                    revision: d.revision,
                    password,
                    clear_password: clear,
                  },
                  "PUT",
                ),
              );
              tell("Impostazioni salvate.");
            })
          }
        >
          Salva modifiche
        </button>
      </footer>
    </Modal>
  );
}
