import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ColumnDef, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { Check, Trash2, X } from "lucide-react";
import { api, fmtDate, qs } from "../api";
import { Badge, CountrySelect, Drawer, Empty, EvidenceList, ExportButtons, ExtLink, FavButton, PageHeader, Pager, Score, Section, useMeta } from "../components/ui";
import { CrmBox } from "./Crm";

export function CompanyTable({ rows, onOpen, onFav }: { rows: any[]; onOpen?: (id: number) => void; onFav?: (r: any) => void }) {
  const cols = useMemo<ColumnDef<any>[]>(() => [
    { id: "fav", header: "", cell: ({ row }) => <FavButton on={row.original.favorite} onToggle={() => onFav?.(row.original)} /> },
    { header: "Empresa", accessorKey: "name", cell: ({ row }) => <div><div className="text-zinc-100">{row.original.name}</div>
      {row.original.legal_name && row.original.legal_name !== row.original.name && <div className="text-xs text-zinc-500">{row.original.legal_name}</div>}</div> },
    { header: "País", accessorKey: "country", cell: (c) => c.getValue() || "—" },
    { header: "Rubro", accessorKey: "industry", cell: (c) => <span className="text-xs">{(c.getValue() as string) || "No encontrado"}</span> },
    { header: "Tipo", accessorKey: "entity_type", cell: (c) => <span className="text-xs text-zinc-400">{c.getValue() as string}</span> },
    { header: "Dominio", accessorKey: "domain", cell: ({ row }) => row.original.domain ? <ExtLink href={row.original.website}>{row.original.domain}</ExtLink> : <span className="text-zinc-600 text-xs">No encontrado</span> },
    { header: "ID público", accessorKey: "public_id", cell: ({ row }) => <span className="text-xs text-zinc-400">{row.original.public_id ? `${row.original.public_id_type} ${row.original.public_id}` : "—"}</span> },
    { header: "Fuentes", accessorKey: "sources", cell: (c) => <span className="text-xs text-zinc-500">{(c.getValue() as string[]).join(", ")}</span> },
    { header: "Revisión", accessorKey: "review_status", cell: (c) => <Badge value={c.getValue() as string} /> },
    { header: "Potencial", accessorKey: "commercial_potential", cell: (c) => <Score v={c.getValue() as number} /> },
  ], [onFav]);
  const table = useReactTable({ data: rows, columns: cols, getCoreRowModel: getCoreRowModel() });
  if (!rows.length) return <Empty>Sin empresas para estos filtros.</Empty>;
  return (
    <div className="card overflow-x-auto">
      <table className="w-full">
        <thead>{table.getHeaderGroups().map((hg) => <tr key={hg.id}>{hg.headers.map((h) => <th key={h.id} className="th">{flexRender(h.column.columnDef.header, h.getContext())}</th>)}</tr>)}</thead>
        <tbody>{table.getRowModel().rows.map((r) => (
          <tr key={r.id} className="hover:bg-ink-800/50 cursor-pointer" onClick={() => onOpen?.(r.original.id)}>
            {r.getVisibleCells().map((c) => <td key={c.id} className="td">{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}
          </tr>))}</tbody>
      </table>
    </div>
  );
}

export default function Companies() {
  const meta = useMeta();
  const qc = useQueryClient();
  const [f, setF] = useState<any>({ q: "", country: [], industry: "", entity_type: "", has_domain: "", review_status: "", p: 1 });
  const [open, setOpen] = useState<number | null>(null);
  const { data } = useQuery({ queryKey: ["companies", f], queryFn: () => api(`/companies${qs({ ...f, size: 50 })}`) });
  const fav = async (r: any) => { await api(`/companies/${r.id}`, { method: "PATCH", json: { favorite: !r.favorite } }); qc.invalidateQueries({ queryKey: ["companies"] }); };
  const set = (k: string, v: any) => setF({ ...f, [k]: v, p: 1 });
  const industries = Object.values(meta.data?.industries || {}).map((x: any) => x.name);
  return (
    <div>
      <PageHeader title="Explorador de empresas" subtitle="Cada empresa conserva sus fuentes y evidencia. Un registro societario no prueba actividad comercial actual." actions={<ExportButtons entity="companies" country={f.country} />} />
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3 mb-4">
        <input className="input lg:col-span-2" placeholder="Buscar por nombre, razón social o CUIT/RFC/NIT" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <CountrySelect value={f.country} onChange={(v) => set("country", v)} />
        <select className="input" value={f.industry} onChange={(e) => set("industry", e.target.value)}><option value="">Todos los rubros</option>{industries.map((i) => <option key={i}>{i}</option>)}</select>
        <select className="input" value={f.has_domain} onChange={(e) => set("has_domain", e.target.value)}><option value="">Con o sin dominio</option><option value="true">Con dominio oficial</option><option value="false">Sin dominio</option></select>
        <select className="input" value={f.review_status} onChange={(e) => set("review_status", e.target.value)}><option value="">Toda revisión</option><option value="pendiente">Pendiente de revisión</option><option value="aprobada">Aprobada</option><option value="descartada">Descartada</option></select>
      </div>
      <CompanyTable rows={data?.items || []} onOpen={setOpen} onFav={fav} />
      {data && <Pager page={f.p} total={data.total} size={50} onPage={(p) => setF({ ...f, p })} />}
      {open && <CompanyDrawer id={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

export function CompanyDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const { data, refetch } = useQuery({ queryKey: ["company", id], queryFn: () => api(`/companies/${id}`) });
  const [domain, setDomain] = useState("");
  const patch = async (body: any) => { await api(`/companies/${id}`, { method: "PATCH", json: body }); refetch(); qc.invalidateQueries({ queryKey: ["companies"] }); };
  const del = async () => { if (confirm("¿Eliminar esta empresa y su evidencia?")) { await api(`/companies/${id}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["companies"] }); onClose(); } };
  if (!data) return null;
  return (
    <Drawer open onClose={onClose} title={<div className="flex items-center gap-3">{data.name}<Badge value={data.entity_type} /></div>}>
      <div className="flex flex-wrap gap-2">
        <button className="btn-ghost" onClick={() => patch({ review_status: "aprobada" })}><Check size={14} /> Aprobar</button>
        <button className="btn-ghost" onClick={() => patch({ review_status: "descartada" })}><X size={14} /> Descartar</button>
        <button className="btn-ghost" onClick={() => patch({ favorite: !data.favorite })}>{data.favorite ? "Quitar de favoritos" : "Agregar a favoritos"}</button>
        <button className="btn-ghost text-rose-300" onClick={del}><Trash2 size={14} /> Eliminar</button>
      </div>
      <div className="grid grid-cols-2 gap-4 text-sm">
        <Info k="Razón social" v={data.legal_name} /><Info k="País" v={data.country} />
        <Info k="Rubro" v={data.industry} /><Info k="Identificador" v={data.public_id && `${data.public_id_type} ${data.public_id}`} />
        <Info k="Dominio" v={data.domain ? <ExtLink href={data.website}>{data.domain}</ExtLink> : null} extra={<Badge value={data.domain_status} />} />
        <Info k="Estado de actividad" v={data.activity_status} /><Info k="Wikidata" v={data.wikidata_id && <ExtLink href={`https://www.wikidata.org/wiki/${data.wikidata_id}`}>{data.wikidata_id}</ExtLink>} />
        <Info k="Última comprobación" v={fmtDate(data.last_checked_at, true)} />
      </div>
      {!data.domain && <div className="flex gap-2"><input className="input flex-1" placeholder="Agregar dominio oficial confirmado (ej. empresa.com.ar)" value={domain} onChange={(e) => setDomain(e.target.value)} />
        <button className="btn-ghost" onClick={() => patch({ domain, website: `https://${domain}` })}>Guardar</button></div>}
      {data.extra?.nota && <div className="text-sm text-amber-300">{data.extra.nota}</div>}
      {data.lead_score && <Section title={`Lead score · ${data.lead_score.score}/100 (potencial comercial, no calidad de datos)`}>
        <div className="space-y-1">{data.lead_score.breakdown.map((b: any) => (
          <div key={b.criterio} className="grid grid-cols-[180px_70px_1fr] text-sm gap-2"><span className="text-zinc-400">{b.criterio}</span><span className="tabular-nums">{b.puntos}/{b.max}</span><span className="text-zinc-500 text-xs">{b.evidencia}</span></div>))}</div>
      </Section>}
      {data.activities?.length > 0 && <Section title="Actividades declaradas"><div className="text-xs text-zinc-400 space-y-0.5">{data.activities.map((a: any, i: number) => <div key={i}>{a.code} — {a.desc || "s/d"} {a.primary && <span className="text-accent">(principal)</span>}</div>)}</div></Section>}
      <Section title={`Grupo, subsidiarias y relaciones (${data.relationships.length})`}>
        {data.relationships.length ? <div className="text-sm space-y-1">{data.relationships.map((r: any, i: number) => (
          <div key={i} className="flex gap-2 items-center"><Badge value={r.relation} /><span>{r.direction === "hijo" ? "→" : "←"} {r.company?.name}</span><span className="text-xs text-zinc-500">{r.company?.country}</span><Badge value={r.status} /></div>))}</div> : <Empty>No encontrado</Empty>}
      </Section>
      <Section title={`Marcas (${data.brands.length})`}>
        {data.brands.length ? <div className="flex flex-wrap gap-1.5">{data.brands.map((b: any) => <span key={b.id} className={`chip ${b.status === "historica" ? "border-zinc-700 text-zinc-500 line-through" : "border-ink-600 text-zinc-300"}`} title={b.status}>{b.name}</span>)}</div> : <Empty>No encontrado</Empty>}
        <p className="text-xs text-zinc-500 mt-2">Las marcas de Wikidata quedan “pendientes de verificación”: no se asignan como vigentes en un país sin evidencia local actual.</p>
      </Section>
      <Section title={`Decisores (${data.people.length})`}>
        {data.people.length ? data.people.map((p: any) => (
          <div key={p.id} className="flex justify-between text-sm py-1.5 border-b border-ink-800"><div><div className="text-zinc-100">{p.full_name}</div><div className="text-xs text-zinc-500">{p.title_raw}</div></div><Badge value={p.decision_level} /></div>)) : <Empty>No encontrado</Empty>}
      </Section>
      <Section title={`Canales institucionales (${data.contacts.length})`}>
        {data.contacts.length ? data.contacts.map((c: any) => (
          <div key={c.id} className="flex justify-between text-sm py-1.5 border-b border-ink-800"><div><span className="text-zinc-500 text-xs mr-2">{c.kind}</span>{c.value}</div><Badge value={c.verification_status} /></div>)) : <Empty>Contacto no encontrado</Empty>}
      </Section>
      <Section title={`Señales (${data.signals.length})`}>
        {data.signals.slice(0, 10).map((s: any) => <div key={s.id} className="text-sm py-1"><Badge value={s.signal_type} /> <ExtLink href={s.url}>{s.title}</ExtLink> <span className="text-xs text-zinc-500">{fmtDate(s.published_at)}</span></div>)}
        {!data.signals.length && <Empty>Sin señales</Empty>}
      </Section>
      <CrmBox companyId={id} records={data.crm} onChange={refetch} />
      <Section title="Evidencia y fuentes"><EvidenceList items={data.evidence} /></Section>
      <Section title="Historial de modificaciones">
        {data.history.length ? data.history.map((h: any, i: number) => <div key={i} className="text-xs text-zinc-500">{fmtDate(h.at, true)} · {h.user} · {h.action} {h.after && JSON.stringify(h.after)}</div>) : <Empty>Sin cambios</Empty>}
      </Section>
    </Drawer>
  );
}

function Info({ k, v, extra }: { k: string; v: any; extra?: any }) {
  return <div><div className="label">{k}</div><div className="text-zinc-200 mt-0.5 flex items-center gap-2">{v || <span className="text-zinc-600">No encontrado</span>}{extra}</div></div>;
}
