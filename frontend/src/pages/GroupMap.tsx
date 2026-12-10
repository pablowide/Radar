import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, qs } from "../api";
import { Badge, Empty, PageHeader } from "../components/ui";

const COLORS: Record<string, string> = { grupo: "border-accent text-accent", subsidiaria: "border-sky-400 text-sky-300", empresa: "border-zinc-500 text-zinc-300", marca: "border-violet-400 text-violet-300", decisor: "border-amber-400 text-amber-300" };

export default function GroupMap() {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<number | null>(null);
  const groups = useQuery({ queryKey: ["groups", q], queryFn: () => api(`/companies${qs({ q, entity_type: q ? undefined : "grupo", size: 30 })}`) });
  const g = useQuery({ queryKey: ["graph", sel], enabled: !!sel, queryFn: () => api(`/graph/${sel}`) });
  const nodes = g.data?.nodes || [];
  const edges = g.data?.edges || [];
  const children = (id: string) => edges.filter((e: any) => e.from === id);
  const node = (id: string) => nodes.find((n: any) => n.id === id);
  const root = nodes[0];
  const Tree = ({ id, depth }: { id: string; depth: number }) => {
    const n = node(id);
    if (!n || depth > 3) return null;
    const ch = children(id);
    return (
      <div className={depth ? "ml-6 border-l border-ink-700 pl-4" : ""}>
        <div className="flex items-center gap-2 py-1">
          <span className={`chip ${COLORS[n.type] || "border-ink-600"}`}>{n.type}</span>
          <span className={n.status === "historica" ? "line-through text-zinc-500" : "text-zinc-100"}>{n.label}</span>
          {n.country && <span className="text-xs text-zinc-500">{n.country}</span>}
          {n.status && n.status !== "desconocido" && <Badge value={n.status} />}
        </div>
        {ch.map((e: any) => <div key={e.to}><Tree id={e.to} depth={depth + 1} /></div>)}
      </div>
    );
  };
  return (
    <div>
      <PageHeader title="Mapa de grupos y marcas" subtitle="Grupo → subsidiaria → empresa → marca → decisor. Relaciones de Wikidata marcadas como publicadas en fuente abierta; las históricas aparecen tachadas." />
      <div className="grid lg:grid-cols-[320px_1fr] gap-4">
        <div className="card p-3">
          <input className="input w-full mb-3" placeholder="Buscar grupo o empresa" value={q} onChange={(e) => setQ(e.target.value)} />
          {(groups.data?.items || []).map((c: any) => (
            <button key={c.id} onClick={() => setSel(c.id)} className={`w-full text-left px-2 py-1.5 rounded text-sm ${sel === c.id ? "bg-ink-800 text-white" : "text-zinc-400 hover:bg-ink-800/60"}`}>
              {c.name} <span className="text-xs text-zinc-600">{c.country || "global"}</span></button>))}
        </div>
        <div className="card p-5 min-h-[400px]">{root ? <Tree id={root.id} depth={0} /> : <Empty>Elegí un grupo. Los grupos se cargan al buscar una empresa (ej. “Unilever México”).</Empty>}</div>
      </div>
    </div>
  );
}
