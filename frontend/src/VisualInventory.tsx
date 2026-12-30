import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Device } from "./api";
import { AddDeviceModal } from "./components/AddDeviceModal";
import { DeviceConnectionDrawer } from "./components/DeviceConnectionDrawer";
import {
  DeviceDiscoveryModal,
  type DeviceDiscoveryPrefill,
} from "./components/DeviceDiscoveryModal";
import {
  OperatorProvisioningDrawer,
  type OperatorProvisioningProgressState,
} from "./components/OperatorProvisioningDrawer";

type Props = {
  devices: Device[];
  selected?: Device;
  visible: boolean;
  locked: boolean;
  target: number | null;
  refresh: () => Promise<void>;
  select: (id: string) => void;
};
type Tool = "manual" | "scan" | "batch" | "edit";
export function VisualInventory({
  devices,
  selected,
  visible,
  locked,
  target,
  refresh,
  select,
}: Props) {
  const [tool, open] = useState<Tool | null>(null);
  const [editing, edit] = useState<Device | null>(null);
  const [prefill, fill] = useState<DeviceDiscoveryPrefill | null>(null);
  const [progress, report] = useState<OperatorProvisioningProgressState | null>(
    null,
  );
  const [busy, working] = useState(false);
  const [cancel, stop] = useState(0);
  const [message, notify] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (tool && !el.open) el.showModal();
    if (!tool && el.open) el.close();
  }, [tool]);
  const close = () => open(null);
  async function added(created: Device[]) {
    await refresh();
    if (created.length) {
      select(created[0].device_id);
      notify(
        created.length === 1
          ? created[0].name + " aggiunto all’impianto."
          : created.length + " inverter aggiunti.",
      );
    }
  }
  const blocked = busy || locked;
  return (
    <>
      {visible && (
        <div className="xRow xManage">
          <button
            className="xGo"
            disabled={blocked}
            onClick={() => {
              fill(null);
              open("manual");
            }}
          >
            + Aggiungi manualmente
          </button>
          <button disabled={blocked} onClick={() => open("scan")}>
            Ricerca dispositivi
          </button>
          <button
            disabled={blocked}
            onClick={() => {
              report(null);
              open("batch");
            }}
          >
            Configurazione multipla
          </button>
          {selected && (
            <button
              disabled={blocked}
              onClick={() => {
                edit(selected);
                open("edit");
              }}
            >
              Configura {selected.name}
            </button>
          )}
          {locked && <p>Termina il collaudo per modificare l’inventario.</p>}
          {target != null && (
            <p className="bad">
              Setpoint attivo al {target}%. Un nuovo inverter abilitato può
              ricevere la regolazione di impianto.
            </p>
          )}
        </div>
      )}
      {message && (
        <div className="xRow" role="status">
          {message}
          <button onClick={() => notify("")}>Chiudi avviso</button>
        </div>
      )}
      {progress && (
        <article>
          <div className="xRow">
            Inserimento multiplo · {progress.completed} / {progress.total}
            {busy ? (
              <button onClick={() => stop((n) => n + 1)}>Interrompi</button>
            ) : (
              <button onClick={() => report(null)}>Chiudi riepilogo</button>
            )}
          </div>
          <progress
            value={progress.completed}
            max={Math.max(1, progress.total)}
          />
          {progress.items
            .filter((item) => item.status === "error")
            .map((item) => (
              <p key={item.key}>
                {item.name} · {item.message}
              </p>
            ))}
        </article>
      )}
      {createPortal(
        <dialog
          className="pvxInventory"
          aria-label="Gestione inverter"
          ref={dialog}
          onCancel={(e) => e.preventDefault()}
        >
          <OperatorProvisioningDrawer
            open={tool === "batch"}
            existingDevices={devices}
            onClose={close}
            onCreated={added}
            onBusyChange={working}
            onProgressChange={report}
            cancelRequestToken={cancel}
          />
          {tool === "manual" && (
            <AddDeviceModal
              prefill={prefill}
              onClose={close}
              onCreated={(device) => added([device])}
            />
          )}
          {tool === "scan" && (
            <DeviceDiscoveryModal
              open
              existingDevices={devices}
              onClose={close}
              onBrowsingStateChange={noop}
              onResultCountChange={noop}
              onSelectResult={(result) => {
                fill(result);
                open("manual");
              }}
            />
          )}
          {tool === "edit" && editing && (
            <DeviceConnectionDrawer
              device={editing}
              onClose={close}
              onUpdated={async () => {
                await refresh();
                notify("Configurazione aggiornata.");
              }}
              onDeleted={async () => {
                close();
                await refresh();
                select("");
                notify(editing.name + " rimosso dall’impianto.");
              }}
            />
          )}
        </dialog>,
        document.body,
      )}
    </>
  );
}
function noop() {}
