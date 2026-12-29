import { useEffect, useState } from "react";
import { request } from "../api";

type Result = {
  stage: "idle" | "unavailable" | "applying" | "done" | "rollback" | "error";
  message?: string;
  port?: number;
  at?: number;
};

const path = "/fleet-control/docker-cci-port";

export function DockerCciPort({
  bind,
  blocked,
  clients,
  onBusy,
}: {
  bind: string;
  blocked: boolean;
  clients: number;
  onBusy: (busy: boolean) => void;
}) {
  const [result, setResult] = useState<Result>();
  const [port, setPort] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [posting, setPosting] = useState(false);
  const changing = result?.stage === "applying";
  const current = Number(bind.split(":").pop());
  const target = Number(port);
  const valid =
    Number.isInteger(target) &&
    (target === 502 || (target >= 1024 && target <= 65535 && target !== 8000));
  useEffect(() => {
    onBusy(changing || posting);
    return () => onBusy(false);
  }, [changing, posting, onBusy]);

  useEffect(() => {
    if (posting) return;
    let cancelled = false;
    let timer: number;
    let attempts = 0;
    async function poll() {
      try {
        const status = await request<Result>(path, {
          cache: "no-store",
          timeoutMs: 5500,
        });
        if (cancelled) return;
        setResult(status);
        if (status.stage !== "applying") return;
      } catch {
        if (cancelled) return;
        if (!changing && attempts > 1) {
          setResult({ stage: "unavailable" });
          return;
        }
      }
      if (++attempts > 100) {
        setResult({
          stage: "error",
          message:
            "Verifica scaduta. Controllare Docker sul gateway prima di riprovare.",
        });
        return;
      }
      timer = window.setTimeout(poll, 3000);
    }
    void poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [changing, posting]);

  async function apply() {
    if (
      !window.confirm(
        "Cambiare la porta CCI da " +
          current +
          " a " +
          target +
          "? Il backend verrà riavviato. Letture e regolazione saranno temporaneamente interrotte. Client collegati: " +
          clients +
          ". Configurare il CCI sulla nuova porta.",
      )
    )
      return;
    setError("");
    setPosting(true);
    try {
      const status = await request<Result>(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          port: target,
          expected: bind,
          key: code.trim(),
        }),
      });
      setResult(status);
      setPort("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Richiesta non riuscita");
    } finally {
      setCode("");
      setPosting(false);
    }
  }

  return (
    <div className="operator-settings-card__description">
      <strong>Pubblicazione Docker · {bind}</strong>
      {!result && <p>Verifica del gestore porta…</p>}
      {result?.stage === "unavailable" ? (
        <p>
          Gestore porta non disponibile sul gateway. Nessuna modifica applicata.
        </p>
      ) : (
        result && (
          <>
            {result.message && (
              <p role="status">
                {result.at
                  ? new Date(result.at * 1000).toLocaleString("it-IT") + " · "
                  : ""}
                {result.port ? "Porta " + result.port + " · " : ""}
                {result.message}
              </p>
            )}
            {changing || posting ? (
              <p>
                Attendere la verifica sul gateway. La pagina si aggiorna
                automaticamente.
              </p>
            ) : (
              <details>
                <summary style={{ cursor: "pointer" }}>
                  Cambia porta Docker
                </summary>
                <p>
                  Il cambio conserva l’indirizzo di rete. Il backend si riavvia
                  e verifica la pubblicazione. La prova locale FC04 non conferma
                  il collegamento del CCI remoto.
                </p>
                <label className="field">
                  <span className="field-label">Nuova porta</span>
                  <input
                    type="number"
                    className="field-control"
                    placeholder="10502"
                    min="502"
                    max="65535"
                    value={port}
                    onChange={(e) => setPort(e.currentTarget.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">
                    Codice tecnico del gateway
                  </span>
                  <input
                    className="field-control"
                    type="password"
                    autoComplete="off"
                    value={code}
                    onChange={(e) => setCode(e.currentTarget.value)}
                  />
                </label>
                {blocked && (
                  <p>
                    Salva o annulla le altre modifiche prima di cambiare porta.
                  </p>
                )}
                {port && !valid && (
                  <p>Usare 502 oppure 1024–65535, esclusa la porta 8000.</p>
                )}
                <button
                  type="button"
                  className="secondary-button"
                  disabled={
                    blocked || !code.trim() || !valid || target === current
                  }
                  onClick={() => void apply()}
                >
                  Applica e verifica porta
                </button>
              </details>
            )}
          </>
        )
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
