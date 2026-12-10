import { useQuery } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { api, fmtDate } from "../api";
import { Badge, PageHeader } from "../components/ui";

export default function Automations() {
  const { data, refetch } = useQuery({ queryKey: ["schedules"], queryFn: () => api("/schedules"), refetchInterval: 15000 });
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => api("/jobs?size=30"), refetchInterval: 5000 });
  const upd = async (key: string, body: any) => { await api("/schedules", { method: "POST", json: { key, ...body } }); refetch(); };
  const run = async (key: string) => { await api("/refresh", { method: "POST", json: { schedule: key } }); jobs.refetch(); };
  return (
    <div className="space-y-6">
      <PageHeader title="Automatizaciones" subtitle="Frecuencias editables. Si el equipo estuvo apagado, al reiniciar se ejecuta una vez cada tarea vencida (sin duplicados) y el período queda registrado como no monitoreado." />
      <div className="card"><table className="w-full"><thead><tr><th className="th">Tarea</th><th className="th">Cada (horas)</th><th className="th">Activa</th><th className="th">Última ejecución</th><th className="th">Próxima</th><th className="th">Estado</th><th className="th"></th></tr></thead>
        <tbody>{(data?.items || []).map((s: any) => (
          <tr key={s.key}><td className="td text-zinc-100">{s.label}</td>
            <td className="td"><input className="input w-24" type="number" defaultValue={s.interval_hours} onBlur={(e) => +e.target.value !== s.interval_hours && upd(s.key, { interval_hours: +e.target.value })} /></td>
            <td className="td"><input type="checkbox" checked={s.enabled} onChange={(e) => upd(s.key, { enabled: e.target.checked })} /></td>
            <td className="td text-xs">{fmtDate(s.last_run_at, true)}</td><td className="td text-xs">{fmtDate(s.next_run_at, true)}</td><td className="td"><Badge value={s.last_status} /></td>
            <td className="td"><button className="btn-ghost !py-0.5" onClick={() => run(s.key)}><Play size={13} /> Ahora</button></td></tr>))}</tbody></table></div>
      <div><h3 className="label mb-2">Cola de trabajos (persistente)</h3>
        <div className="card"><table className="w-full"><thead><tr><th className="th">#</th><th className="th">Tipo</th><th className="th">Estado</th><th className="th">Paso</th><th className="th">Intentos</th><th className="th">Creado</th><th className="th">Error</th></tr></thead>
          <tbody>{(jobs.data?.items || []).map((j: any) => <tr key={j.id}><td className="td">{j.id}</td><td className="td text-xs">{j.kind} {j.payload?.schedule || j.payload?.params?.text || ""}</td><td className="td"><Badge value={j.status} /></td>
            <td className="td text-xs">{j.progress?.paso_actual}</td><td className="td">{j.attempts}</td><td className="td text-xs">{fmtDate(j.created_at, true)}</td><td className="td text-xs text-rose-300 max-w-xs truncate">{j.error}</td></tr>)}</tbody></table></div></div>
    </div>
  );
}
