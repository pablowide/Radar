import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, fmtDate } from "../api";
import { PageHeader, Section } from "../components/ui";

const LABELS: Record<string, string> = { oportunidad: "Oportunidad comercial detectada", afinidad: "Afinidad con servicios de Wide", decision: "Capacidad de decisión del contacto", canal: "Canal de contacto disponible", tamano: "Tamaño y potencial", actualidad: "Actualidad de la señal" };

export default function SettingsPage() {
  const { data, refetch } = useQuery({ queryKey: ["settings"], queryFn: () => api("/settings") });
  const ex = useQuery({ queryKey: ["exclusions"], queryFn: () => api("/exclusions") });
  const [w, setW] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const [exc, setExc] = useState({ kind: "email", value: "", reason: "" });
  useEffect(() => { if (data) setW(data.lead_weights); }, [data]);
  const total = w ? Object.values(w).reduce((a: number, b: any) => a + Number(b), 0) : 0;
  const save = async () => { try { await api("/settings/lead_weights", { method: "PUT", json: w }); await api("/scoring/recompute", { method: "POST" }); setMsg("Pesos guardados y puntajes recalculados."); refetch(); } catch (e: any) { setMsg(e.message); } };
  const addExc = async () => { const r = await api("/exclusions", { method: "POST", json: exc }); setMsg(`Exclusión agregada (${r.afectados} registros afectados).`); setExc({ ...exc, value: "" }); ex.refetch(); };
  const backup = async () => { const r = await api("/backup", { method: "POST" }); setMsg(`Backup creado: ${r.archivo}`); };
  return (
    <div className="space-y-8">
      <PageHeader title="Configuración" subtitle="Ponderaciones del Lead Score, perfil de cliente ideal, lista de exclusión y backups." />
      {msg && <div className="text-sm text-accent">{msg}</div>}
      {w && <Section title={`Ponderaciones del Lead Score (suman ${total}/100)`}>
        <div className="card p-4 grid md:grid-cols-3 gap-3">{Object.keys(LABELS).map((k) => (
          <label key={k} className="text-sm"><div className="text-zinc-400 mb-1">{LABELS[k]}</div><input className="input w-24" type="number" value={w[k]} onChange={(e) => setW({ ...w, [k]: +e.target.value })} /></label>))}
          <div className="md:col-span-3"><button className="btn-primary" disabled={total !== 100} onClick={save}>Guardar y recalcular</button></div></div>
      </Section>}
      {data && <Section title="Perfil de cliente ideal (afinidad)"><div className="card p-4 text-sm text-zinc-400"><div>Alta: {data.icp.industries_high.join(", ")}</div><div>Media: {data.icp.industries_medium.join(", ")}</div></div></Section>}
      <Section title="Lista de exclusión (no contactar / eliminación a solicitud)">
        <div className="card p-4 space-y-3">
          <div className="flex gap-2"><select className="input" value={exc.kind} onChange={(e) => setExc({ ...exc, kind: e.target.value })}><option value="email">Email</option><option value="dominio">Dominio</option><option value="persona">Persona</option><option value="empresa">Empresa</option></select>
            <input className="input flex-1" placeholder="Valor" value={exc.value} onChange={(e) => setExc({ ...exc, value: e.target.value })} />
            <input className="input flex-1" placeholder="Motivo" value={exc.reason} onChange={(e) => setExc({ ...exc, reason: e.target.value })} /><button className="btn-primary" onClick={addExc}>Agregar</button></div>
          <div className="max-h-48 overflow-y-auto text-xs text-zinc-400">{(ex.data || []).map((e: any) => <div key={e.id}>{e.kind}: {e.value} — {e.reason} ({fmtDate(e.created_at)})</div>)}</div>
        </div>
      </Section>
      <UsersSection onMsg={setMsg} />
      <Section title="Backups locales"><div className="card p-4 text-sm text-zinc-400">Backup diario automático (14 diarios + 8 semanales) en la carpeta backups/. <button className="btn-ghost ml-3" onClick={backup}>Crear backup ahora</button></div></Section>
      <Section title="IA local"><div className="card p-4 text-sm text-zinc-400">{data?.ia_local?.detail}. Modelo configurado en .env (WR_OLLAMA_MODEL).</div></Section>
    </div>
  );
}


function UsersSection({ onMsg }: { onMsg: (m: string) => void }) {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/me") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users"), enabled: me.data?.role === "admin" });
  if (me.data?.role !== "admin") return null;
  const patch = async (id: number, body: any) => {
    try { await api(`/users/${id}`, { method: "PATCH", json: body }); users.refetch(); onMsg("Usuario actualizado."); } catch (e: any) { onMsg(e.message); }
  };
  return (
    <Section title="Usuarios">
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-xs text-zinc-500 uppercase"><tr className="border-b border-ink-800">
            <th className="text-left p-3">Usuario</th><th className="text-left p-3">Rol</th><th className="text-left p-3">Estado</th>
            <th className="text-left p-3">Último ingreso</th><th className="p-3"></th></tr></thead>
          <tbody>
            {(users.data?.items || []).map((u: any) => (
              <tr key={u.id} className="border-b border-ink-900">
                <td className="p-3"><div className="text-zinc-200">{u.name || u.email || u.username}</div><div className="text-xs text-zinc-500">{u.email || u.username}</div></td>
                <td className="p-3">
                  <select className="input py-1" value={u.role} onChange={(e) => patch(u.id, { role: e.target.value })}>
                    <option value="usuario">usuario</option><option value="admin">admin</option>
                  </select>
                </td>
                <td className="p-3 text-xs">{!u.active ? <span className="text-amber-300">pendiente / inactivo</span> : u.email && !u.email_verified ? <span className="text-amber-300">email sin confirmar</span> : <span className="text-emerald-400">activo</span>}</td>
                <td className="p-3 text-xs text-zinc-500">{u.last_login_at ? fmtDate(u.last_login_at) : "—"}</td>
                <td className="p-3 text-right">
                  {u.active ? <button className="btn-ghost" onClick={() => patch(u.id, { active: false })}>Desactivar</button>
                    : <button className="btn-primary" onClick={() => patch(u.id, { active: true })}>Aprobar</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-zinc-500 mt-2">Cualquier persona con email del dominio de Wide puede registrarse y confirmar su cuenta por email. Los nuevos usuarios entran con rol "usuario"; solo los administradores ven esta sección.</p>
    </Section>
  );
}
