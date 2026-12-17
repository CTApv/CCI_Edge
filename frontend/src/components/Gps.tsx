import { useEffect, useState } from "react";
import { request } from "../api";
import { Modal } from "./Cci";
import "./Gps.css";

type Config = {
  enabled: boolean;
  source?: "gpsd" | "cellulink";
  ip: string;
  port: number;
};
type Snapshot = {
  config: Config;
};
type Fix = { latitude: string; longitude: string };

export function GpsSettings() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="secondary-button settings-toggle-button"
        onClick={() => setOpen(true)}
      >
        Configura GPS
      </button>
      {open && <GpsPanel close={() => setOpen(false)} />}
    </>
  );
}

function GpsPanel({ close }: { close: () => void }) {
  const [saved, set] = useState<Snapshot>(),
    [draft, edit] = useState<Config>(),
    [busy, wait] = useState(""),
    [error, fail] = useState(""),
    [fix, preview] = useState<Fix>(),
    [message, tell] = useState("");
  function load(data: Snapshot) {
    set(data);
    edit(data.config);
  }
  useEffect(() => {
    const controller = new AbortController();
    request<Snapshot>("/gps/config", {
      signal: controller.signal,
      cache: "no-store",
    })
      .then(load)
      .catch((e) => {
        if (!controller.signal.aborted) fail(String(e));
      });
    return () => controller.abort();
  }, []);
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved?.config);
  function change(value: Partial<Config>) {
    if (draft) edit({ ...draft, ...value });
    preview(undefined);
    fail("");
    tell("");
  }
  async function run(test: boolean) {
    wait(test ? "test" : "save");
    preview(undefined);
    fail("");
    tell("");
    try {
      if (test)
        preview(
          await request<Fix>("/gps/test", {
            method: "POST",
            timeoutMs: 8000,
            cache: "no-store",
          }),
        );
      else {
        load(
          await request<Snapshot>("/gps/config", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(draft),
          }),
        );
        tell("Impostazioni salvate.");
      }
    } catch (e) {
      fail(String(e));
    } finally {
      wait("");
    }
  }
  return (
    <Modal
      eyebrow="Monitoraggio e notifiche"
      title="Configurazione GPS"
      close={() => {
        if (!dirty || window.confirm("Scartare le modifiche GPS?")) close();
      }}
    >
      <div className="gps-panel">
        {saved && draft ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void run(false);
            }}
          >
            <section className="gps-bar">
              <div>
                <b>Posizione GPS</b>
                <p data-online={saved.config.enabled}>
                  {saved.config.enabled
                    ? saved.config.source === "cellulink" ? "CELLULINK · HTTPS" : "GPSD o NMEA su richiesta"
                    : "Disattivata"}
                </p>
              </div>
              <input
                type="checkbox"
                role="switch"
                aria-label="Abilita GPS"
                disabled={!!busy}
                checked={draft.enabled}
                onChange={() => change({ enabled: !draft.enabled })}
              />
            </section>
            <div className="gps-fields">
              <label className="gps-source">
                Sorgente posizione
                <select
                  disabled={!!busy}
                  value={draft.source ?? "gpsd"}
                  onChange={(e) => change({ source: e.target.value === "cellulink" ? "cellulink" : "gpsd" })}
                >
                  <option value="gpsd">GPSD / NMEA</option>
                  <option value="cellulink">Phoenix Contact CELLULINK</option>
                </select>
              </label>
              <label>
                IP antenna GNSS
                <input
                  required
                  disabled={!!busy}
                  value={draft.ip}
                  onChange={(e) => change({ ip: e.target.value.trim() })}
                />
              </label>
              <label>
                {draft.source === "cellulink" ? "Porta HTTPS" : "Porta TCP"}
                <input
                  required
                  disabled={!!busy || draft.source === "cellulink"}
                  type="number"
                  min={1}
                  max={65535}
                  value={draft.source === "cellulink" ? 443 : draft.port || ""}
                  onChange={(e) => change({ port: Number(e.target.value) })}
                />
              </label>
            </div>
            <section className="gps-test">
              <div>
                <b>{draft.source === "cellulink" ? "Router GNSS" : "Antenna"}</b>
                <p>
                  {busy === "test"
                    ? "Acquisizione in corso…"
                    : fix
                      ? "Fix valido · " + fix.latitude + ", " + fix.longitude
                      : !draft.enabled
                        ? "GPS disattivato nella configurazione selezionata."
                        : dirty
                          ? "Salva le modifiche prima della prova."
                          : draft.source === "cellulink"
                            ? "Accesso e certificato si configurano sul gateway."
                            : "La prova legge la posizione una volta, senza salvarla."}
                </p>
              </div>
              <button
                type="button"
                className="secondary-button"
                disabled={!draft.enabled || dirty || !!busy}
                onClick={() => void run(true)}
              >
                Test acquisizione GPS
              </button>
            </section>
            <div className="gps-actions">
              <span role="status">
                {!error && (message || (dirty ? "Modifiche da salvare" : ""))}
              </span>
              <button
                className="primary-button"
                type="submit"
                disabled={!dirty || !!busy}
              >
                {busy === "save" ? "Salvataggio…" : "Salva"}
              </button>
            </div>
          </form>
        ) : (
          !error && "Caricamento…"
        )}
        {error && <p role="alert">{error}</p>}
      </div>
    </Modal>
  );
}
