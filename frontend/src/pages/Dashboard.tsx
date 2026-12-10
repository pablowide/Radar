import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Building2, UserRound, Landmark, Activity, Database, Contact } from "lucide-react";
import { Link } from "react-router-dom";
import { api, fmtDate } from "../api";
import { Badge, Empty, ExtLink, PageHeader, Score, Stat } from "../components/ui";

export default function Dashboard() {
  const { data } = useQuery({ queryKey: ["dashboard"], queryFn: () => api("/dashboard"), refetchInterval: 30000 });
  if (!data) return null;
  const k = data.kpis;
  const sig = Object.entries(data.signals_by_type || {}).map(([name, v]) => ({ name: name.replace(/_/g, " "), v }));
  return (
    <div>
      <PageHeader title="Dashboard ejecutivo" subtitle="Datos reales de fuentes autorizadas. Las señales comerciales son inferencias, no intenciones confirmadas." />
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3 mb-6">
        <Stat label="Empresas" value={k.empresas.toLocaleString("es-AR")} icon={<Building2 size={16} />} />
        <Stat label="Decisores" value={k.decisores} icon={<UserRound size={16} />} />
        <Stat label="Canales de contacto" value={k.contactos} icon={<Contact size={16} />} />
        <Stat label="Oportunidades activas" value={k.oportunidades_activas} hint={`+${k.oportunidades_sin_fecha} abiertas sin fecha límite publicada`} icon={<Landmark size={16} />} />
        <Stat label="Señales 30 días" value={k.senales_30d} icon={<Activity size={16} />} />
        <Stat label="Fuentes operativas" value={`${k.fuentes_operativas}/${k.fuentes_total}`} icon={<Database size={16} />} />
      </div>
      <div className="grid lg:grid-cols-3 gap-4 mb-4">
        <div className="card p-4 lg:col-span-2">
          <div className="flex justify-between mb-3"><h3 className="label">Oportunidades relevantes recientes</h3><Link className="link text-xs" to="/licitaciones">Ver radar →</Link></div>
          {data.top_opportunities.length ? (
            <table className="w-full"><tbody>
              {data.top_opportunities.map((o: any) => (
                <tr key={o.id}>
                  <td className="td w-24"><Badge value={o.status} /></td>
                  <td className="td"><div className="text-zinc-100 line-clamp-2">{o.title}</div><div className="text-xs text-zinc-500">{o.buyer} · {o.country}</div></td>
                  <td className="td w-28 text-xs text-zinc-400">{fmtDate(o.deadline_at || o.published_at)}</td>
                  <td className="td w-24"><Score v={o.fit_score} /></td>
                </tr>))}
            </tbody></table>
          ) : <Empty>Todavía no hay oportunidades relevantes.</Empty>}
        </div>
        <div className="card p-4">
          <h3 className="label mb-3">Cierran en los próximos 15 días</h3>
          {data.closing_soon.length ? data.closing_soon.map((o: any) => (
            <div key={o.id} className="py-2 border-b border-ink-800 text-sm">
              <div className="text-zinc-100 line-clamp-2">{o.title}</div>
              <div className="text-xs text-amber-300">Vence {fmtDate(o.deadline_at, true)}</div>
            </div>)) : <Empty>Ninguna licitación compatible vence pronto.</Empty>}
        </div>
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="card p-4">
          <h3 className="label mb-3">Señales por tipo (30 días)</h3>
          <div className="h-56">
            <ResponsiveContainer><BarChart data={sig} layout="vertical" margin={{ left: 30 }}>
              <CartesianGrid stroke="#232836" horizontal={false} /><XAxis type="number" stroke="#71717a" fontSize={11} />
              <YAxis type="category" dataKey="name" stroke="#a1a1aa" fontSize={11} width={120} />
              <Tooltip contentStyle={{ background: "#11141b", border: "1px solid #232836" }} />
              <Bar dataKey="v" fill="#c6ff3d" radius={[0, 4, 4, 0]} />
            </BarChart></ResponsiveContainer>
          </div>
        </div>
        <div className="card p-4">
          <h3 className="label mb-3">Cambios de agencia, liderazgo y rebranding</h3>
          {data.top_signals.length ? data.top_signals.map((s: any) => (
            <div key={s.id} className="py-2 border-b border-ink-800 text-sm">
              <div className="flex gap-2 items-center"><Badge value={s.signal_type} /><span className="text-xs text-zinc-500">{fmtDate(s.published_at)}</span></div>
              <div className="mt-1"><ExtLink href={s.url}>{s.title}</ExtLink></div>
            </div>)) : <Empty>Sin señales fuertes todavía.</Empty>}
        </div>
        <div className="card p-4">
          <h3 className="label mb-3">Empresas con mayor potencial</h3>
          {data.top_companies.length ? data.top_companies.map((c: any) => (
            <div key={c.id} className="flex items-center justify-between py-2 border-b border-ink-800 text-sm">
              <div><div className="text-zinc-100">{c.name}</div><div className="text-xs text-zinc-500">{c.industry || "Rubro no encontrado"} · {c.country || "—"}</div></div>
              <Score v={c.commercial_potential} />
            </div>)) : <Empty>Ejecutá una búsqueda para poblar la base.</Empty>}
          {data.reminders.length > 0 && <>
            <h3 className="label mt-4 mb-2">Próximas acciones CRM</h3>
            {data.reminders.map((r: any) => <div key={r.id} className="text-sm py-1">{fmtDate(r.next_action_at)} — {r.next_action} <span className="text-zinc-500">({r.company || r.person})</span></div>)}
          </>}
        </div>
      </div>
    </div>
  );
}
