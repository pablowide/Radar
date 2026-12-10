import { useQuery } from "@tanstack/react-query";
import { api, fmtDate } from "../api";
import { Badge, Empty, ExtLink, PageHeader } from "../components/ui";

export default function Alerts() {
  const d = useQuery({ queryKey: ["dashboard"], queryFn: () => api("/dashboard") });
  const s = useQuery({ queryKey: ["schedules"], queryFn: () => api("/schedules") });
  const src = useQuery({ queryKey: ["sources"], queryFn: () => api("/sources") });
  const broken = (src.data || []).filter((x: any) => x.enabled && ["fuente_caida", "cuota_agotada", "acceso_restringido"].includes(x.status));
  return (
    <div className="space-y-6">
      <PageHeader title="Alertas" subtitle="Vencimientos, recordatorios del CRM, señales fuertes y fuentes con problemas. (Alertas por email/Telegram: mejora propuesta, pendiente.)" />
      <div><h3 className="label mb-2">Licitaciones que vencen en 15 días</h3>{d.data?.closing_soon?.length ? d.data.closing_soon.map((o: any) => <div key={o.id} className="text-sm py-1">{fmtDate(o.deadline_at, true)} · <ExtLink href={o.url}>{o.title}</ExtLink></div>) : <Empty>Ninguna</Empty>}</div>
      <div><h3 className="label mb-2">Recordatorios CRM (7 días)</h3>{d.data?.reminders?.length ? d.data.reminders.map((r: any) => <div key={r.id} className="text-sm py-1">{fmtDate(r.next_action_at)} · {r.next_action} · {r.company || r.person}</div>) : <Empty>Ninguno</Empty>}</div>
      <div><h3 className="label mb-2">Señales fuertes</h3>{d.data?.top_signals?.map((x: any) => <div key={x.id} className="text-sm py-1"><Badge value={x.signal_type} /> <ExtLink href={x.url}>{x.title}</ExtLink></div>)}</div>
      <div><h3 className="label mb-2">Fuentes con problemas</h3>{broken.length ? broken.map((x: any) => <div key={x.key} className="text-sm py-1"><Badge value={x.status} /> {x.name} <span className="text-xs text-zinc-500">{x.last_error}</span></div>) : <Empty>Todas las fuentes habilitadas responden</Empty>}</div>
      <div><h3 className="label mb-2">Períodos con el equipo apagado (sin monitoreo)</h3>{s.data?.offline_periods?.length ? s.data.offline_periods.map((p: any, i: number) => <div key={i} className="text-sm">{fmtDate(p.from, true)} → {fmtDate(p.to, true)}</div>) : <Empty>Sin interrupciones registradas</Empty>}</div>
    </div>
  );
}
