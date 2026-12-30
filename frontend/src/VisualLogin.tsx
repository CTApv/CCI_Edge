import { useState, useEffect, useRef, type ReactNode } from "react";

type Session = { token: string; scada: boolean };
const base =
  (import.meta.env.VITE_API_BASE_URL?.trim() || "/api") + "/visual/auth/";
const idleMs = 30 * 60 * 1000;

export function VisualLogin({
  exit,
  children,
}: {
  exit: () => void;
  children: (s: Session, close: () => void) => ReactNode;
}) {
  const [session, set] = useState<Session | null>(null);
  const [message, msg] = useState("");
  const [pending, busy] = useState(false);
  const [change, toggle] = useState(false);
  const exitRef = useRef(exit);
  exitRef.current = exit;

  function close() {
    if (session)
      void fetch(base + "logout", {
        method: "POST",
        headers: { Authorization: "Bearer " + session.token },
        keepalive: true,
      }).catch(() => {});
    exitRef.current();
  }
  useEffect(() => {
    if (!session) return;
    let lastActivity = Date.now(),
      lastPing = lastActivity;
    const check = (event?: Event) => {
      const now = Date.now();
      if (now - lastActivity >= idleMs) {
        close();
        return;
      }
      if (event?.isTrusted) lastActivity = now;
      if (lastActivity > lastPing && now - lastPing >= 30000) {
        lastPing = now;
        void fetch(base + "activity", {
          method: "POST",
          headers: { Authorization: "Bearer " + session.token },
        })
          .then((r) => {
            if (r.status === 401) exitRef.current();
          })
          .catch(() => {});
      }
    };
    const timer = window.setInterval(check, 10000);
    const actions = ["pointerdown", "keydown", "wheel", "touchstart"];
    actions.forEach((k) =>
      window.addEventListener(k, check, { passive: true }),
    );
    const expired = () => exitRef.current();
    window.addEventListener("pv-visual-expired", expired);
    return () => {
      clearInterval(timer);
      actions.forEach((k) => window.removeEventListener(k, check));
      window.removeEventListener("pv-visual-expired", expired);
    };
  }, [session]);
  if (session) return <>{children(session, close)}</>;
  return (
    <form
      className="xLogin"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const username = String(form.get("username")).trim();
        const password = String(form.get("password"));
        const new_password = change ? String(form.get("new")) : undefined;
        if (change && new_password !== form.get("repeat")) {
          msg("Le nuove password non coincidono.");
          return;
        }
        busy(true);
        msg("");
        try {
          const response = await fetch(base + "login", {
            method: "POST",
            cache: "no-store",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password, new_password }),
          });
          const data = await response.json();
          if (response.ok && data.token) set(data);
          else
            msg(
              typeof data.detail === "string"
                ? data.detail
                : "Accesso non riuscito.",
            );
        } catch {
          msg("Gateway non raggiungibile. Riprova.");
        } finally {
          busy(false);
        }
      }}
    >
      <small>PV GUARDIAN / AREA TECNICA</small>
      <h1>Pro Visual</h1>
      <p>Gestione inverter · Uscita dopo 30 minuti di inattività</p>
      <label>
        Utente
        <input
          name="username"
          required
          autoComplete="username"
          defaultValue="root"
        />
      </label>
      <label>
        Password
        <input
          type="password"
          name="password"
          required
          autoComplete="current-password"
          autoFocus
          maxLength={256}
        />
      </label>
      <button
        type="button"
        className="xLink"
        aria-expanded={change}
        onClick={() => {
          toggle(!change);
          msg("");
        }}
      >
        {change ? "Mantieni la password attuale" : "Cambia password"}
      </button>
      {change && (
        <>
          <p>
            La modifica chiude le altre sessioni Pro Visual. La password Linux
            rimane invariata.
          </p>
          <label>
            Nuova password · minimo 10 caratteri
            <input
              type="password"
              name="new"
              required
              minLength={10}
              maxLength={256}
              autoComplete="new-password"
            />
          </label>
          <label>
            Conferma password
            <input
              type="password"
              name="repeat"
              required
              minLength={10}
              maxLength={256}
              autoComplete="new-password"
            />
          </label>
        </>
      )}
      {message && <p role="alert">{message}</p>}
      <div className="xRow" style={{ marginTop: 16 }}>
        <button type="button" onClick={exit}>
          Annulla
        </button>
        <button className="xGo" disabled={pending}>
          {pending ? "Accesso…" : change ? "Salva ed entra" : "Accedi"}
        </button>
      </div>
    </form>
  );
}
