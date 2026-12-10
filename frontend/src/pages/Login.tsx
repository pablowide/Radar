import { FormEvent, useEffect, useState } from "react";
import { Radar } from "lucide-react";
import { api } from "../api";

type Mode = "login" | "setup" | "register" | "forgot" | "reset" | "verify";

function initialMode(): Mode {
  const p = window.location.pathname;
  if (p.startsWith("/verificar")) return "verify";
  if (p.startsWith("/restablecer")) return "reset";
  return "login";
}

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [mode, setMode] = useState<Mode>(initialMode());
  const [opts, setOpts] = useState<any>(null);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [p, setP] = useState("");
  const [p2, setP2] = useState("");
  const [err, setErr] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const token = new URLSearchParams(window.location.search).get("token") || "";

  useEffect(() => {
    api("/auth/options").then((o) => { setOpts(o); if (o.setup_required && mode === "login") setMode("setup"); });
    if (mode === "verify") {
      api("/auth/verify", { method: "POST", json: { token } })
        .then(() => { setInfo("Email confirmado. Ya podés entrar."); go("login"); })
        .catch((e) => { setErr(e.message); go("login"); });
    }
  }, []);

  const go = (m: Mode) => {
    setMode(m); setErr("");
    if (m === "login" && window.location.pathname !== "/") window.history.replaceState(null, "", "/");
  };
  const domains = (opts?.domains || ["widecreative.ai"]).map((d: string) => "@" + d).join(" o ");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(""); setInfo(""); setBusy(true);
    try {
      if ((mode === "setup" || mode === "register" || mode === "reset") && p !== p2) throw new Error("Las contraseñas no coinciden");
      if (mode === "setup") {
        await api("/auth/setup", { method: "POST", json: { username: email, password: p } });
        await api("/auth/login", { method: "POST", json: { username: email, password: p } });
        onLogin();
      } else if (mode === "login") {
        await api("/auth/login", { method: "POST", json: { username: email, password: p } });
        onLogin();
      } else if (mode === "register") {
        const r = await api("/auth/register", { method: "POST", json: { email, password: p, full_name: name } });
        setInfo(r.message); setP(""); setP2(""); go("login");
      } else if (mode === "forgot") {
        const r = await api("/auth/forgot", { method: "POST", json: { email } });
        setInfo(r.message); go("login");
      } else if (mode === "reset") {
        await api("/auth/reset", { method: "POST", json: { token, password: p } });
        setInfo("Contraseña actualizada. Ya podés entrar."); setP(""); setP2(""); go("login");
      }
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };

  const title: Record<Mode, string> = {
    login: "Plataforma privada de Wide Creative Lab.",
    setup: "Primer inicio: creá el usuario administrador (contraseña de 10+ caracteres).",
    register: `Creá tu cuenta con tu email ${domains}. Te enviamos un enlace para confirmarla.`,
    forgot: "Te enviamos un enlace para elegir una contraseña nueva.",
    reset: "Elegí una contraseña nueva (10+ caracteres).",
    verify: "Confirmando tu email…",
  };

  return (
    <div className="h-full flex items-center justify-center p-4">
      <form onSubmit={submit} className="card p-8 w-full max-w-[400px] space-y-4">
        <div className="flex items-center gap-2 mb-2"><Radar className="text-accent" /><span className="text-xl font-semibold text-white">Wide Radar</span></div>
        <p className="text-sm text-zinc-500">{title[mode]}</p>
        {info && <div className="text-sm text-accent">{info}</div>}
        {mode !== "verify" && mode !== "reset" && (
          <input className="input w-full" placeholder={mode === "setup" || mode === "login" ? "Email o usuario" : `nombre${domains.split(" ")[0]}`}
            type={mode === "register" || mode === "forgot" ? "email" : "text"} autoComplete="username"
            value={email} onChange={(e) => setEmail(e.target.value)} autoFocus required />
        )}
        {mode === "register" && <input className="input w-full" placeholder="Nombre y apellido" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />}
        {(mode === "login" || mode === "setup" || mode === "register" || mode === "reset") && (
          <input className="input w-full" placeholder="Contraseña" type="password" value={p} onChange={(e) => setP(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "login" ? 1 : 10} />
        )}
        {(mode === "setup" || mode === "register" || mode === "reset") && (
          <input className="input w-full" placeholder="Repetir contraseña" type="password" value={p2} onChange={(e) => setP2(e.target.value)} autoComplete="new-password" required />
        )}
        {err && <div className="text-sm text-rose-400">{err}</div>}
        {mode !== "verify" && (
          <button className="btn-primary w-full justify-center" disabled={busy}>
            {{ login: "Entrar", setup: "Crear y entrar", register: "Crear cuenta", forgot: "Enviar enlace", reset: "Guardar contraseña", verify: "" }[mode]}
          </button>
        )}
        <div className="flex justify-between text-xs text-zinc-500">
          {mode === "login" && opts?.registration && <button type="button" className="hover:text-zinc-300" onClick={() => go("register")}>Crear cuenta</button>}
          {mode === "login" && opts?.email_ready && <button type="button" className="hover:text-zinc-300" onClick={() => go("forgot")}>Olvidé mi contraseña</button>}
          {(mode === "register" || mode === "forgot" || mode === "reset") && <button type="button" className="hover:text-zinc-300" onClick={() => go("login")}>Volver a entrar</button>}
        </div>
      </form>
    </div>
  );
}
