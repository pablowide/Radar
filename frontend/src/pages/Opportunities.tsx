import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fmtDate, qs } from "../api";
import { Badge, CountrySelect, Drawer, Empty, EvidenceList, ExportButtons, ExtLink, FavButton, PageHeader, Pager, Score, Section, useMeta } from "../components/ui";

export default function Opportunities({ kind }: { kind: "licitacion_publica" | "concurso_privado" }) {
  const meta = useMeta();
  const qc = useQueryClient();
  const [f, setF] = useState<any>({ q: "", country: [], status: [], service: "", min_fit: 40, active_only: true, p: 1 });
  const [open, setOpen] = useState<number | null>(null);
  const { data } = useQuery({ queryKey: ["opps", kind, f], queryFn: () => api(`/opportunities${qs({ ...f, kind, size: 50 })}`) });
  const set = (k: string, v: any) => setF({ ...f, [k]: v, p: 1 });
  const fav = async (o: any) => { await api(`/opportunities/${o.id}`, { method: "PATCH", json: { favorite: !o.favorite } }); qc.invalidateQueries({ queryKey: ["opps"] }); };
  const pub = kind === "licitacion_publica";
  return (
    <div>
      <PageHeader title={pub ? "Radar de licitaciones públicas" : "Concursos privados y pitches"}
        subtitle={pub ? "Portales oficiales y datos abiertos (SECOP II, Open Contracting, Banco Mundial, COMPR.AR). Una adjudicación no es una oportunidad de presentación."
          : "Concursos de agencias, revisiones de cuenta y RFP publicados en medios especializados. Estados inferidos de la nota: verificar antes de actuar."}
        actions={<ExportButtons entity="opportunities" country={f.country} />} />
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3 mb-4">
        <input className="input lg:col-span-2" placeholder="Buscar en título u organismo" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <CountrySelect value={f.country} onChange={(v) => set("country", v)} />
        <select className="input" value={f.status[0] || ""} onChange={(e) => set("status", e.target.value ? [e.target.value] : [])}>
          <option value="">Todos los estados</option>{Object.entries(meta.data?.opportunity_statuses || {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select>
        <select className="input" value={f.service} onChange={(e) => set("service", e.target.value)}><option value="">Todos los servicios</option>{Object.entries(meta.data?.services || {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select>
        <div className="flex items-center gap-3 text-sm">
          <label className="flex items-center gap-1"><input type="checkbox" checked={f.active_only} onChange={(e) => set("active_only", e.target.checked)} /> Solo vigentes</label>
          <label className="flex items-center gap-1">≥<input className="input w-14 !px-1" type="number" value={f.min_fit} onChange={(e) => set("min_fit", +e.target.value)} /></label>
        </div>
      </div>
      {data?.items?.length ? (
        <div className="card overflow-x-auto"><table className="w-full">
          <thead><tr><th className="th"></th><th className="th">Estado</th><th className="th">Oportunidad</th><th className="th">País</th><th className="th">Publicación</th><th className="th">Fecha límite</th><th className="th">Presupuesto</th><th className="th">Fuente</th><th className="th">Compatibilidad</th></tr></thead>
          <tbody>{data.items.map((o: any) => (
            <tr key={o.id} className="hover:bg-ink-800/50 cursor-pointer" onClick={() => setOpen(o.id)}>
              <td className="td"><FavButton on={o.favorite} onToggle={() => fav(o)} /></td>
              <td className="td"><Badge value={o.status} /></td>
              <td className="td max-w-xl"><div className="text-zinc-100 line-clamp-2">{o.title}</div><div className="text-xs text-zinc-500">{o.buyer || "Organismo no informado"}</div>
                <div className="flex flex-wrap gap-1 mt-1">{(o.services || []).map((s: string) => <span key={s} className="chip border-ink-600 text-zinc-400">{meta.data?.services?.[s] || s}</span>)}</div></td>
              <td className="td">{o.country || "—"}</td><td className="td text-xs">{fmtDate(o.published_at)}</td>
              <td className="td text-xs">{o.deadline_at ? fmtDate(o.deadline_at, true) : <span className="text-amber-300/80">No publicada</span>}</td>
              <td className="td text-xs tabular-nums">{o.budget ? `${Number(o.budget).toLocaleString("es-AR")} ${o.currency || ""}` : "No publicado"}</td>
              <td className="td text-xs text-zinc-500">{o.source_key}</td><td className="td"><Score v={o.fit_score} /></td>
            </tr>))}</tbody></table></div>) : <Empty>No hay oportunidades con estos filtros. Las fuentes se actualizan cada 6 horas (licitaciones) y 12 horas (concursos).</Empty>}
      {data && <Pager page={f.p} total={data.total} size={50} onPage={(p) => setF({ ...f, p })} />}
      {open && <OppDrawer id={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function OppDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const meta = useMeta();
  const { data } = useQuery({ queryKey: ["opp", id], queryFn: () => api(`/opportunities/${id}`) });
  if (!data) return null;
  return (
    <Drawer open onClose={onClose} title={<div className="flex items-center gap-2"><Badge value={data.status} label={meta.data?.opportunity_statuses?.[data.status]} /></div>}>
      <h2 className="text-lg text-white">{data.title}</h2>
      <div className="card p-4 text-sm text-zinc-300"><div className="label mb-1">Resumen ejecutivo</div>{data.summary}</div>
      <div className="grid grid-cols-2 gap-4 text-sm">
        <div><div className="label">Organismo / empresa</div>{data.buyer || "No encontrado"}</div><div><div className="label">País</div>{data.country || "—"}</div>
        <div><div className="label">Publicación</div>{fmtDate(data.published_at, true)}</div><div><div className="label">Fecha límite</div>{data.deadline_at ? fmtDate(data.deadline_at, true) : "No publicada"}</div>
        <div><div className="label">Presupuesto</div>{data.budget ? `${Number(data.budget).toLocaleString("es-AR")} ${data.currency || ""}` : "No publicado"}</div>
        <div><div className="label">Estado en la fuente</div>{data.status_detail || "—"}</div>
        <div className="col-span-2"><div className="label">URL original</div><ExtLink href={data.url} /></div>
        <div className="col-span-2"><div className="label">Canal oficial de presentación</div>{data.submission_channel || "No encontrado"}</div>
        {data.requirements && <div className="col-span-2"><div className="label">Requisitos / condiciones</div>{data.requirements}</div>}
        {data.description && <div className="col-span-2"><div className="label">Descripción</div><div className="text-zinc-400 whitespace-pre-wrap">{data.description}</div></div>}
      </div>
      <Section title={`Compatibilidad con Wide · ${data.fit_score}/100`}><ul className="text-sm text-zinc-400 space-y-0.5">{data.fit_explanation.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></Section>
      {data.documents.length > 0 && <Section title="Documentos">{data.documents.map((d: any, i: number) => <div key={i} className="text-sm"><ExtLink href={d.url}>{d.title || d.url}</ExtLink></div>)}</Section>}
      <Section title="Evidencia"><EvidenceList items={data.evidence} /></Section>
    </Drawer>
  );
}
