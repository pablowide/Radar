import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fmtDate, qs } from "../api";
import { Badge, CountrySelect, Drawer, Empty, EvidenceList, ExportButtons, ExtLink, PageHeader, Pager, Score, Section, useMeta } from "../components/ui";
import { CrmBox } from "./Crm";

export default function People() {
  const meta = useMeta();
  const [f, setF] = useState<any>({ q: "", country: [], area: "", level: "", p: 1 });
  const [open, setOpen] = useState<number | null>(null);
  const { data } = useQuery({ queryKey: ["people", f], queryFn: () => api(`/people${qs({ ...f, size: 50 })}`) });
  const set = (k: string, v: any) => setF({ ...f, [k]: v, p: 1 });
  return (
    <div>
      <PageHeader title="Decision makers" subtitle="Personas identificadas en fuentes públicas permitidas, con el fragmento que respalda cada cargo. No se navega LinkedIn ni se inventan datos."
        actions={<ExportButtons entity="people" country={f.country} />} />
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 mb-4">
        <input className="input lg:col-span-2" placeholder="Nombre o cargo" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <CountrySelect value={f.country} onChange={(v) => set("country", v)} />
        <select className="input" value={f.area} onChange={(e) => set("area", e.target.value)}><option value="">Todas las áreas</option>{Object.entries(meta.data?.areas || {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select>
        <select className="input" value={f.level} onChange={(e) => set("level", e.target.value)}><option value="">Todo nivel</option><option value="decisor">Decisor</option><option value="influenciador">Influenciador</option><option value="administrativo">Administrativo</option></select>
      </div>
      {data?.items?.length ? (
        <div className="card overflow-x-auto"><table className="w-full">
          <thead><tr><th className="th">Persona</th><th className="th">Cargo textual</th><th className="th">Cargo normalizado</th><th className="th">Empresa</th><th className="th">País</th><th className="th">Nivel</th><th className="th">Estado del cargo</th><th className="th">Perfil</th><th className="th">Decisión</th></tr></thead>
          <tbody>{data.items.map((p: any) => (
            <tr key={p.id} className="hover:bg-ink-800/50 cursor-pointer" onClick={() => setOpen(p.id)}>
              <td className="td text-zinc-100">{p.full_name}</td><td className="td text-xs">{p.title_raw}</td><td className="td text-xs">{p.title_normalized}</td>
              <td className="td text-xs">{p.company || "No encontrado"}</td><td className="td">{p.country || "—"}</td><td className="td"><Badge value={p.decision_level} /></td>
              <td className="td"><Badge value={p.role_status} /></td><td className="td text-xs">{p.profile_url ? <ExtLink href={p.profile_url}>perfil</ExtLink> : "No encontrado"}</td>
              <td className="td"><Score v={p.decision_score} /></td>
            </tr>))}</tbody></table></div>) : <Empty>Sin decisores todavía. Se identifican al ejecutar búsquedas profundas sobre sitios oficiales y notas de nombramientos.</Empty>}
      {data && <Pager page={f.p} total={data.total} size={50} onPage={(p) => setF({ ...f, p })} />}
      {open && <PersonDrawer id={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function PersonDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const { data, refetch } = useQuery({ queryKey: ["person", id], queryFn: () => api(`/people/${id}`) });
  const [url, setUrl] = useState("");
  const patch = async (body: any) => { await api(`/people/${id}`, { method: "PATCH", json: body }); refetch(); qc.invalidateQueries({ queryKey: ["people"] }); };
  const del = async () => { if (confirm("¿Eliminar a esta persona y excluirla de futuras búsquedas?")) { await api(`/people/${id}?exclude=true`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["people"] }); onClose(); } };
  if (!data) return null;
  return (
    <Drawer open onClose={onClose} title={data.full_name}>
      <div className="grid grid-cols-2 gap-4 text-sm">
        <div><div className="label">Cargo textual</div>{data.title_raw || "No encontrado"}</div><div><div className="label">Cargo normalizado</div>{data.title_normalized}</div>
        <div><div className="label">Empresa</div>{data.company || "No encontrado"}</div><div><div className="label">Área · nivel</div>{data.area} · <Badge value={data.decision_level} /></div>
        <div><div className="label">Estado del cargo</div><Badge value={data.role_status} /></div><div><div className="label">Última comprobación</div>{fmtDate(data.last_checked_at, true)}</div>
      </div>
      <div className="flex flex-wrap gap-2">
        <button className="btn-ghost" onClick={() => patch({ role_status: "vigente" })}>Marcar cargo vigente</button>
        <button className="btn-ghost" onClick={() => patch({ role_status: "historico" })}>Cargo histórico</button>
        <button className="btn-ghost" onClick={() => patch({ do_not_contact: true })}>No contactar</button>
        <button className="btn-ghost text-rose-300" onClick={del}>Eliminar a solicitud</button>
      </div>
      <Section title="Perfil profesional (ingreso manual)">
        <div className="flex gap-2"><input className="input flex-1" placeholder="https://www.linkedin.com/in/…" value={url} onChange={(e) => setUrl(e.target.value)} />
          <button className="btn-ghost" onClick={() => patch({ profile_url: url })}>Guardar</button></div>
        {data.profile_url && <div className="mt-2 text-sm"><ExtLink href={data.profile_url} /></div>}
      </Section>
      <Section title="Canales">{data.contacts.length ? data.contacts.map((c: any) => <div key={c.id} className="text-sm">{c.kind}: {c.value} <Badge value={c.verification_status} /></div>) : <Empty>Correo nominativo no encontrado. Usá el canal institucional del área de la empresa.</Empty>}</Section>
      <CrmBox personId={id} companyId={data.company_id} records={data.crm} onChange={refetch} />
      <Section title="Evidencia"><EvidenceList items={data.evidence} /></Section>
    </Drawer>
  );
}
