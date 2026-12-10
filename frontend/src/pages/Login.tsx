import { FormEvent, useEffect, useState } from "react";
import { Radar } from "lucide-react";
import { api } from "../api";

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [setup, setSetup] = useState(false);
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [p2, setP2] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => { api("/health").then((h) => setSetup(h.setup_required)); }, []);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      if (setup) {
        if (p !== p2) return setErr("Las contraseñas no coinciden");
        await api("/auth/setup", { method: "POST", json: { username: u, password: p } });
      }
      await api("/auth/login", { method: "POST", json: { username: u, password: p } });
      onLogin();
    } catch (e: any) { setErr(e.message); }
  };
  return (
    <div className="h-full flex items-center justify-center">
      <form onSubmit={submit} className="card p-8 w-[380px] space-y-4">
        <div className="flex items-center gap-2 mb-2"><Radar className="text-accent" /><span className="text-xl font-semibold text-white">Wide Radar</span></div>
        <p className="text-sm text-zinc-500">{setup ? "Primer inicio: creá el usuario administrador (contraseña de 10+ caracteres)." : "Plataforma privada de Wide Creative Lab."}</p>
        <input className="input w-full" placeholder="Usuario" value={u} onChange={(e) => setU(e.target.value)} autoFocus />
        <input className="input w-full" placeholder="Contraseña" type="password" value={p} onChange={(e) => setP(e.target.value)} />
        {setup && <input className="input w-full" placeholder="Repetir contraseña" type="password" value={p2} onChange={(e) => setP2(e.target.value)} />}
        {err && <div className="text-sm text-rose-400">{err}</div>}
        <button className="btn-primary w-full justify-center">{setup ? "Crear y entrar" : "Entrar"}</button>
      </form>
    </div>
  );
}
