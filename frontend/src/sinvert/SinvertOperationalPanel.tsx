import { useEffect, useState } from "react";
import { preflightSinvertNative, saveSinvertOperationalLimits, sendDeviceCommand, startSinvertNative, stopSinvertNative,
  type Device, type DeviceOverview, type SinvertNativeStatus } from "../api";
import { number } from "./presentation";

type Props = {
  device: Device;
  overview: DeviceOverview;
  native: SinvertNativeStatus;
  refresh: () => Promise<void>;
};

export function SinvertOperationalPanel({device, overview, native, refresh}: Props) {
  const [nominal, setNominal] = useState("");
  const [maximum, setMaximum] = useState("");
  const [localTsap, setLocalTsap] = useState("");
  const [remoteTsap, setRemoteTsap] = useState("");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => {
    setNominal(String(device.connection_settings.sinvert_nominal_power_kw ?? 0));
    setMaximum(String(device.connection_settings.sinvert_reference_max_kw ?? 0));
    setLocalTsap(String(device.connection_settings.sinvert_local_tsap_hex ?? ""));
    setRemoteTsap(String(device.connection_settings.sinvert_remote_tsap_hex ?? ""));
    setReference("");
    setMessage("");
  }, [device.device_id, device.connection_settings.sinvert_nominal_power_kw,
    device.connection_settings.sinvert_reference_max_kw, device.connection_settings.sinvert_local_tsap_hex,
    device.connection_settings.sinvert_remote_tsap_hex]);
  const configuredMaximum = Number(device.connection_settings.sinvert_reference_max_kw ?? 0);
  const valid = reference.trim() !== "" && Number.isFinite(Number(reference)) &&
    Number(reference) >= 0 && configuredMaximum > 0 && Number(reference) <= configuredMaximum;
  async function act(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setMessage("");
    try {
      await action();
      setMessage(success);
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : String(error));
    } finally { setBusy(false); }
  }
  const values = overview.telemetry;
  const read = (key: string) => values.find(point => point.key === key);
  return <section className="sv-panel">
    <h2>Regolazione potenza attiva</h2>
    <p>Stato {native.active ? "attivo, invio continuo" : native.state}.
      {" "}Un errore di comunicazione o la perdita dei consensi interrompe il canale.
      {" "}Dopo il riavvio serve una nuova attivazione.</p>
    <details className="sv-details" open={!configuredMaximum}>
      <summary>Potenza del container e limite del riferimento</summary>
      <div className="sv-reference-form">
        <label>Potenza nominale del container (kW)
          <input type="number" min="0" max="1000000" step="any" value={nominal}
            disabled={busy || native.active} onChange={event => setNominal(event.target.value)}/>
        </label>
        <label>Massimo riferimento ammesso (kW)
          <input type="number" min="0" max="1000000" step="any" value={maximum}
            disabled={busy || native.active} onChange={event => setMaximum(event.target.value)}/>
        </label>
        <label>TSAP locale IoT (hex, collegamento CP Casale)
          <input value={localTsap} disabled={busy || native.active} onChange={event => setLocalTsap(event.target.value)}/>
        </label>
        <label>TSAP remoto PLC (hex, da NetPro)
          <input value={remoteTsap} disabled={busy || native.active} onChange={event => setRemoteTsap(event.target.value)}/>
        </label>
        <button className="sv-button sv-button--white" disabled={busy || native.active}
          onClick={() => void act(() => saveSinvertOperationalLimits(device.device_id, Number(nominal), Number(maximum), {local: localTsap, remote: remoteTsap}),
            "Limiti salvati.")}>Salva limiti</button>
      </div>
      <p>Il limite percentuale CCI viene convertito sulla potenza nominale del container.</p>
    </details>
    <button className="sv-button sv-button--white" disabled={busy || native.active}
      onClick={() => void act(async () => {
        const check = await preflightSinvertNative(device.device_id);
        if (!check.ready) throw new Error(`Profilo ${check.program_profile}, ricezione DB${check.receive_db}: ${check.blockers.join(" ")}`);
      }, "Programma PLC e condizioni preliminari verificati. La regolazione resta ferma.")}>Verifica PLC e consensi</button>
    <div className="sv-reference-form">
      <label>Setpoint attivo (kW)
        <input type="number" min="0" max={configuredMaximum} step="any" value={reference}
          disabled={busy} onChange={event => setReference(event.target.value)}/>
      </label>
      <button className="sv-button sv-button--primary" disabled={busy || !valid}
        onClick={() => void act(async () => {
          if (native.active) {
            const result = await sendDeviceCommand(device.device_id, "active_power_limit_kw", {value: Number(reference)});
            if (!result.success) throw new Error(result.message);
          } else {
            await startSinvertNative(device.device_id, Number(reference), false, true);
          }
        }, "Riferimento confermato all'ingresso del regolatore.")}>
        {native.active ? "Invia setpoint" : "Avvia regolazione"}
      </button>
      <button className="sv-button sv-button--stop" disabled={busy}
        onClick={() => void act(() => stopSinvertNative(device.device_id), "Canale fermato. Il PLC gestisce il fallback.")}>
        Ferma regolazione
      </button>
    </div>
    <p role="status">{message || native.error || native.cleanup_error}</p>
    <dl className="sv-definition-list">
      <div><dt>Profilo PLC</dt><dd>{native.program_profile ?? "Da verificare all?avvio"}</dd></div>
      <div><dt>Riferimento trasmesso</dt><dd>{number(native.raw_value, 3)} kW</dd></div>
      {[["controller_a_external_raw", "Buffer alternativo DB511"],
        ["controller_a_copied_raw", "Riferimento DB944"],
        ["controller_a_input_raw", "Ingresso FB570"],
        ["controller_a_processed_raw", "Dopo selezione e rampa"],
        ["controller_fallback_a", "Fallback configurato"]].map(([key, label]) =>
        <div key={key}><dt>{label}</dt><dd>{read(key)?.display_value ?? "-"} kW</dd></div>)}
      <div><dt>Watchdog</dt><dd>{native.active ? native.feedback?.watchdog_healthy ? "Valido" : "Da verificare" : "Canale fermo"}</dd></div>
      {[["external_consent_raw", "Consenso remoto"],
        ["controller_remote_input", "Remoto ricevuto da FB570"],
        ["controller_communication_fault", "Errore comunicazione FB570"]].map(([key, label]) =>
        <div key={key}><dt>{label}</dt><dd>{String(read(key)?.value ?? "-")}</dd></div>)}
    </dl>
    <p>La ricezione all'ingresso e il valore elaborato sono riscontri distinti.
      La potenza misurata degli inverter resta visibile nella panoramica.</p>
  </section>;
}
