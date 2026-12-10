import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, fmtDate } from "../api";
import { Badge, Empty, ExportButtons, PageHeader, Section, useMeta } from "../components/ui";

const LABELS: Record<string, string> = {
  nuevo: "Nuevo", prioritario: "Prioritario", pendiente_contactar: "Pendiente de contactar", contactado: "Contactado", respondio: "Respondió",
  reunion: "Reunión", propuesta_enviada: "Propuesta enviada", negociacion: "Negociación", cliente: "Cliente", descartado: "Descartado", no_contactar: "No contactar",
};

export function CrmBox({ companyId, personId, records, onChange }: { companyId?: number; personId?: number; records: any[]; onChange: () => void }) {
  const [note, setNote] = useState("");
  const [next, setNext] = useState("");
  const [nextAt, setNextAt] = useState("");
  const rec = records?.[0];
  const save = async (extra: any = {}) => {
    await api("/crm", { method: "POST", json: { id: rec?.id, company_id: companyId, person_id: personId, activity: note || undefined,
      next_action: next || undefined, next_action_at: nextAt ? new Date(nextAt).toISOString() : undefined, ...extra } });
    setNote(""); setNext(""); setNextAt(""); onChange();
  };
  return (
    <Section title="CRM">
      <div className="card p-4 space-y-3">
        <div className="flex flex-wrap gap-1.5">{Object.entries(LABELS).map(([k, l]) => (
          <button key={k} onClick={() => save({ status: k })} className={`chip ${rec?.status === k ? "border-accent text-accent bg-accent/10" : "border-ink-600 text-zinc-400 hover:text-zinc-200"}`}>{l}</button>))}</div>
        <textarea className="input w-full h-16" placeholder="Nota (llamada, reunión, contexto)…" value={note} onChange={(e) => setNote(e.target.value)} />
        <div className="flex gap-2"><input className="input flex-1" placeholder="Próxima acción" value={next} onChange={(e) => setNext(e.target.value)} />
          <input className="input" type="date" value={nextAt} onChange={(e) => setNextAt(e.target.value)} /><button className="btn-primary" onClick={() => save()}>Guardar</button></div>
        {rec?.next_action && <div className="text-sm">Próxima acción: <b>{rec.next_action}</b> · {fmtDate(rec.next_action_at)}</div>}
        <div className="space-y-1 max-h-40 overflow-y-auto">{(rec?.activities || []).map((a: any) => (
          <div key={a.id} className="text-xs text-zinc-400"><span className="text-zinc-600">{fmtDate(a.created_at, true)} · {a.author} · {a.kind}</span> {a.content}</div>))}</div>
        <p className="text-[11px] text-zinc-600">Wide Radar nunca envía emails ni mensajes automáticamente: todo contacto lo realiza una persona.</p>
      </div>
    </Section>
  );
}

export default function Crm() {
  useMeta();
  const { data } = useQuery({ queryKey: ["crm"], queryFn: () => api("/crm"), refetchInterval: 30000 });
  const cols = ["prioritario", "pendiente_contactar", "contactado", "respondio", "reunion", "propuesta_enviada", "negociacion", "cliente"];
  const by = (s: string) => (data || []).filter((r: any) => r.status === s);
  return (
    <div>
      <PageHeader title="CRM" subtitle="Estados comerciales, notas, fechas de contacto y próximas acciones. Agregá registros desde la ficha de una empresa o un decisor." actions={<ExportButtons entity="crm" />} />
      {!data?.length && <Empty>Todavía no hay registros. Abrí una empresa o un decisor y asignale un estado.</Empty>}
      <div className="grid grid-cols-2 lg:grid-cols-4 xl:grid-cols-8 gap-3">
        {cols.map((s) => (
          <div key={s} className="card p-3 min-h-[200px]">
            <div className="label mb-2 flex justify-between"><span>{LABELS[s]}</span><span>{by(s).length}</span></div>
            {by(s).map((r: any) => (
              <div key={r.id} className="bg-ink-950 border border-ink-700 rounded-lg p-2 mb-2 text-xs">
                <div className="text-zinc-100 text-sm">{r.person || r.company}</div>
                {r.person && <div className="text-zinc-500">{r.title} · {r.company}</div>}
                {r.next_action && <div className="mt-1 text-amber-300">{fmtDate(r.next_action_at)} · {r.next_action}</div>}
              </div>))}
          </div>))}
      </div>
      {(data || []).filter((r: any) => ["nuevo", "descartado", "no_contactar"].includes(r.status)).length > 0 && (
        <div className="mt-6"><h3 className="label mb-2">Nuevos, descartados y no contactar</h3>
          {(data || []).filter((r: any) => ["nuevo", "descartado", "no_contactar"].includes(r.status)).map((r: any) => (
            <div key={r.id} className="text-sm py-1 flex gap-2"><Badge value={r.status} />{r.person || r.company}</div>))}</div>)}
    </div>
  );
}
