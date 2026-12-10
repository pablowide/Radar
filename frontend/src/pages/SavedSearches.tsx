import { useQuery } from "@tanstack/react-query";
import { api, fmtDate } from "../api";
import { Badge, Empty, PageHeader } from "../components/ui";

export default function SavedSearches() {
  const { data, refetch } = useQuery({ queryKey: ["searches"], queryFn: () => api("/searches") });
  const toggle = async (q: any) => { await api(`/searches/${q.id}`, { method: "PATCH", json: { saved: !q.saved } }); refetch(); };
  const rerun = async (q: any) => { await api("/search", { method: "POST", json: { ...q.params, name: q.name } }); refetch(); };
  return (
    <div>
      <PageHeader title="Búsquedas guardadas" subtitle="Las búsquedas guardadas se vuelven a ejecutar en el ciclo de descubrimiento empresarial (cada 15 días por defecto)." />
      {data?.length ? <div className="card"><table className="w-full"><thead><tr><th className="th">Búsqueda</th><th className="th">Modo</th><th className="th">Parámetros</th><th className="th">Creada</th><th className="th">Guardada</th><th className="th"></th></tr></thead>
        <tbody>{data.map((q: any) => <tr key={q.id}><td className="td text-zinc-100">{q.name || q.params.text}</td><td className="td"><Badge value={q.mode} /></td>
          <td className="td text-xs text-zinc-500">{[q.params.industry, q.params.company, (q.params.countries || []).join(",")].filter(Boolean).join(" · ")}</td>
          <td className="td text-xs">{fmtDate(q.created_at, true)}</td><td className="td"><input type="checkbox" checked={q.saved} onChange={() => toggle(q)} /></td>
          <td className="td"><button className="btn-ghost !py-0.5" onClick={() => rerun(q)}>Ejecutar</button></td></tr>)}</tbody></table></div> : <Empty>Sin búsquedas todavía.</Empty>}
    </div>
  );
}
