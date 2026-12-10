import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fmtDate, qs } from "../api";
import { Badge, CountrySelect, Empty, ExportButtons, ExtLink, FavButton, PageHeader, Pager, useMeta } from "../components/ui";

export default function Signals() {
  const meta = useMeta();
  const qc = useQueryClient();
  const [f, setF] = useState<any>({ q: "", country: [], type: [], days: 60, p: 1 });
  const { data } = useQuery({ queryKey: ["signals", f], queryFn: () => api(`/signals${qs({ ...f, size: 50 })}`) });
  const set = (k: string, v: any) => setF({ ...f, [k]: v, p: 1 });
  const fav = async (s: any) => { await api(`/signals/${s.id}`, { method: "PATCH", json: { favorite: !s.favorite } }); qc.invalidateQueries({ queryKey: ["signals"] }); };
  return (
    <div>
      <PageHeader title="Radar de señales comerciales" subtitle="Nombramientos, cambios de agencia, lanzamientos, expansiones, rebranding e inversiones detectados en GDELT y medios especializados. Todas son inferencias comerciales."
        actions={<ExportButtons entity="signals" country={f.country} />} />
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 mb-4">
        <input className="input lg:col-span-2" placeholder="Empresa o texto" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <CountrySelect value={f.country} onChange={(v) => set("country", v)} />
        <select className="input" value={f.type[0] || ""} onChange={(e) => set("type", e.target.value ? [e.target.value] : [])}><option value="">Todos los tipos</option>{(meta.data?.signal_types || []).map((t: string) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}</select>
        <select className="input" value={f.days} onChange={(e) => set("days", +e.target.value)}><option value={7}>7 días</option><option value={30}>30 días</option><option value={60}>60 días</option><option value={365}>12 meses</option></select>
      </div>
      {data?.items?.length ? (
        <div className="space-y-2">{data.items.map((s: any) => (
          <div key={s.id} className="card p-4">
            <div className="flex items-center gap-2 text-xs text-zinc-500"><FavButton on={s.favorite} onToggle={() => fav(s)} /><Badge value={s.signal_type} /><span>{fmtDate(s.published_at)}</span>·<span>{s.source_domain || s.source_key}</span>·<span>{s.country || "país no identificado"}</span>
              {s.company_name && <span className="chip border-accent/40 text-accent">{s.company_name}</span>}<span className="ml-auto">confianza {s.confidence}</span></div>
            <div className="mt-2 text-zinc-100"><ExtLink href={s.url}>{s.title}</ExtLink></div>
            {s.summary && <div className="text-sm text-zinc-400 mt-1 line-clamp-2">{s.summary}</div>}
            <div className="grid md:grid-cols-3 gap-3 mt-3 text-xs">
              <div><span className="label">Servicio potencial</span><div>{(s.potential_services || []).map((x: string) => meta.data?.services?.[x] || x).join(", ")}</div></div>
              <div><span className="label">Justificación (inferencia)</span><div className="text-zinc-400">{s.rationale}</div></div>
              <div><span className="label">Próxima acción sugerida</span><div className="text-zinc-400">{s.next_action}</div></div>
            </div>
          </div>))}</div>) : <Empty>Sin señales para estos filtros.</Empty>}
      {data && <Pager page={f.p} total={data.total} size={50} onPage={(p) => setF({ ...f, p })} />}
    </div>
  );
}
