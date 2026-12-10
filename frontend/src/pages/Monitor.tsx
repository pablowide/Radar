import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, Empty, PageHeader, Stat } from "../components/ui";

export default function Monitor() {
  const h = useQuery({ queryKey: ["sources-health"], queryFn: () => api("/sources/health"), refetchInterval: 20000 });
  const q = useQuery({ queryKey: ["quotas"], queryFn: () => api("/quotas") });
  const by = h.data?.by_status || {};
  return (
    <div className="space-y-6">
      <PageHeader title="Monitor de motores y cuotas gratuitas" subtitle={q.data?.policy} />
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        {Object.entries(by).map(([k, v]: any) => <Stat key={k} label={k.replace(/_/g, " ")} value={v} />)}
      </div>
      <div className="card p-4"><h3 className="label mb-2">IA local (Ollama)</h3>
        <div className="text-sm"><Badge value={h.data?.ia_local?.ok ? "operativo" : "pendiente_configuracion"} /> {h.data?.ia_local?.detail}</div>
        {h.data?.ia_local?.models?.length > 0 && <div className="text-xs text-zinc-500 mt-1">Modelos instalados: {h.data.ia_local.models.join(", ")}</div>}</div>
      <div><h3 className="label mb-2">Consumo de cuotas</h3>
        {q.data?.usage?.length ? <div className="card"><table className="w-full"><thead><tr><th className="th">Fuente</th><th className="th">Período</th><th className="th">Usado</th><th className="th">Límite interno</th><th className="th">Agotada</th></tr></thead>
          <tbody>{q.data.usage.map((u: any, i: number) => <tr key={i}><td className="td">{u.source_key}</td><td className="td">{u.period}</td><td className="td">{u.used}</td><td className="td">{u.limit ?? "—"}</td><td className="td">{u.exhausted ? "sí" : "no"}</td></tr>)}</tbody></table></div> : <Empty>Sin consumo de servicios con cuota en este período.</Empty>}</div>
      <div><h3 className="label mb-2">Límites gratuitos declarados</h3>
        <div className="card"><table className="w-full"><tbody>{(q.data?.limits || []).map((l: any) => <tr key={l.key}><td className="td">{l.name}</td><td className="td text-xs text-zinc-400">{l.free_limit}</td><td className="td"><Badge value={l.status} /></td></tr>)}</tbody></table></div></div>
    </div>
  );
}
