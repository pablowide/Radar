import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Pause, Play, Square, Search as SearchIcon, Sparkles } from "lucide-react";
import { api, fmtDate } from "../api";
import { Badge, CountrySelect, Empty, PageHeader, useMeta } from "../components/ui";
import { CompanyTable } from "./Companies";

const PROGRESS_LABELS: [string, string][] = [
  ["consultas_generadas", "Consultas generadas"], ["consultas_ejecutadas", "Consultas ejecutadas"], ["fuentes_consultadas", "Fuentes consultadas"],
  ["empresas_nuevas", "Empresas nuevas"], ["empresas_descartadas", "Empresas descartadas"], ["decisores_encontrados", "Decisores encontrados"],
  ["contactos_identificados", "Contactos identificados"], ["oportunidades_detectadas", "Oportunidades detectadas"], ["senales", "Señales"],
  ["fuentes_descubiertas", "Fuentes descubiertas"], ["errores", "Errores"],
];

export default function SearchPage() {
  const meta = useMeta();
  const [f, setF] = useState<any>({ text: "", industry: "", company: "", countries: [], areas: [], services: [], depth: "rapido", company_size: "", contact_required: false });
  const [jobId, setJobId] = useState<number | null>(null);
  const [local, setLocal] = useState<any[]>([]);
  const [plan, setPlan] = useState<any>(null);
  const set = (k: string, v: any) => setF({ ...f, [k]: v });

  const job = useQuery({
    queryKey: ["job", jobId], enabled: !!jobId, queryFn: () => api(`/search/jobs/${jobId}`),
    refetchInterval: (q) => (["completado", "error", "cancelado"].includes((q.state.data as any)?.status) ? false : 2500),
  });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = { ...f, industry: f.industry || null, company: f.company || null, company_size: f.company_size || null, save: f.depth === "continuo" };
    const r = await api("/search", { method: "POST", json: body });
    setJobId(r.job_id);
    setLocal(r.local_results);
  };
  const preview = async () => setPlan(await api("/search/plan", { method: "POST", json: { ...f, industry: f.industry || null, company: f.company || null } }));
  const act = async (a: string) => { await api(`/search/jobs/${jobId}/${a}`, { method: "POST" }); job.refetch(); };
  const p = job.data?.progress || {};
  const shownPlan = job.data?.plan || plan;

  return (
    <div>
      <PageHeader title="Buscador inteligente" subtitle="Interpreta la búsqueda, amplía términos en español e inglés y ejecuta un plan de investigación sobre fuentes autorizadas." />
      <form onSubmit={submit} className="card p-5 space-y-4 mb-6">
        <div className="flex gap-3">
          <input className="input flex-1 !py-2.5 !text-base" placeholder='Ej.: "Granos Argentina", "Unilever México", "agencias de medios licitación"' value={f.text} onChange={(e) => set("text", e.target.value)} />
          <button type="button" className="btn-ghost" onClick={preview}><Sparkles size={15} /> Ver plan</button>
          <button className="btn-primary !px-5"><SearchIcon size={15} /> Buscar</button>
        </div>
        <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
          <div><div className="label mb-1">Rubro</div>
            <select className="input w-full" value={f.industry} onChange={(e) => set("industry", e.target.value)}>
              <option value="">Detectar automáticamente</option>
              {Object.entries(meta.data?.industries || {}).map(([k, v]: any) => <option key={k} value={k}>{v.name}</option>)}
            </select></div>
          <div><div className="label mb-1">Empresa / marca / grupo</div><input className="input w-full" value={f.company} onChange={(e) => set("company", e.target.value)} /></div>
          <div><div className="label mb-1">Países</div><CountrySelect value={f.countries} onChange={(v) => set("countries", v)} /></div>
          <div><div className="label mb-1">Área de decisión</div>
            <select className="input w-full" value={f.areas[0] || ""} onChange={(e) => set("areas", e.target.value ? [e.target.value] : [])}>
              <option value="">Todas</option>{Object.entries(meta.data?.areas || {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}
            </select></div>
          <div><div className="label mb-1">Servicio de Wide</div>
            <select className="input w-full" value={f.services[0] || ""} onChange={(e) => set("services", e.target.value ? [e.target.value] : [])}>
              <option value="">Todos</option>{Object.entries(meta.data?.services || {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}
            </select></div>
          <div><div className="label mb-1">Modo</div>
            <select className="input w-full" value={f.depth} onChange={(e) => set("depth", e.target.value)}>
              <option value="rapido">Rápido: base local + fuentes prioritarias</option>
              <option value="profundo">Profundo: descubrimiento + enriquecimiento</option>
              <option value="continuo">Continuo: guardar y actualizar</option>
            </select></div>
        </div>
      </form>

      {shownPlan && (
        <div className="card p-5 mb-6">
          <div className="flex items-center gap-2 mb-3"><h3 className="label">Plan de investigación</h3>
            <span className="chip border-ink-600 text-zinc-400">{shownPlan.ai_used ? "ampliado con IA local" : "reglas y diccionarios"}</span></div>
          <div className="grid md:grid-cols-3 gap-4 text-sm">
            <div><div className="label mb-1">Intención</div>{shownPlan.intent} {shownPlan.entity && <b className="text-white">· {shownPlan.entity}</b>} {shownPlan.industry_name && <b className="text-white">· {shownPlan.industry_name}</b>}
              <div className="label mt-3 mb-1">Países</div>{shownPlan.countries.join(", ")}</div>
            <div><div className="label mb-1">Términos (es / en)</div><div className="flex flex-wrap gap-1">{[...shownPlan.terms_es, ...shownPlan.terms_en].map((t: string) => <span key={t} className="chip border-ink-600 text-zinc-300">{t}</span>)}</div>
              {shownPlan.exclusions.length > 0 && <><div className="label mt-3 mb-1">Exclusiones</div><div className="text-zinc-500 text-xs">{shownPlan.exclusions.join(" · ")}</div></>}</div>
            <div><div className="label mb-1">Consultas ({shownPlan.queries.length})</div>
              <div className="max-h-40 overflow-y-auto text-xs text-zinc-400 space-y-0.5">{shownPlan.queries.map((q: any, i: number) => <div key={i}><span className="text-zinc-600">{q.type}</span> {q.q}</div>)}</div></div>
          </div>
        </div>
      )}

      {jobId && job.data && (
        <div className="card p-5 mb-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3"><h3 className="label">Progreso real · trabajo #{jobId}</h3><Badge value={job.data.status} />
              <span className="text-xs text-zinc-500">{p.paso_actual}</span></div>
            <div className="flex gap-2">
              <button className="btn-ghost" onClick={() => act("pause")}><Pause size={14} /> Pausar</button>
              <button className="btn-ghost" onClick={() => act("resume")}><Play size={14} /> Reanudar</button>
              <button className="btn-ghost" onClick={() => act("cancel")}><Square size={14} /> Cancelar</button>
            </div>
          </div>
          <div className="grid grid-cols-3 md:grid-cols-6 lg:grid-cols-11 gap-2 mb-4">
            {PROGRESS_LABELS.map(([k, l]) => <div key={k} className="bg-ink-950 rounded-lg p-2 border border-ink-800"><div className="text-[10px] text-zinc-500 leading-tight h-6">{l}</div><div className="text-lg text-white tabular-nums">{p[k] ?? 0}</div></div>)}
          </div>
          {(p.fuentes_pendientes || []).length > 0 && <div className="text-xs text-amber-300 mb-3">Fuentes pendientes: {(p.fuentes_pendientes || []).join(" · ")}</div>}
          <div className="max-h-56 overflow-y-auto">
            <table className="w-full"><thead><tr><th className="th">Fuente / paso</th><th className="th">Estado</th><th className="th">Registros</th><th className="th">Detalle</th></tr></thead>
              <tbody>{(job.data.runs || []).map((r: any, i: number) => (
                <tr key={i}><td className="td text-xs">{r.step}</td><td className="td"><Badge value={r.status === "ok" ? "operativo" : r.status === "bloqueado" ? "acceso_restringido" : r.status === "omitido" ? "pendiente_configuracion" : "fuente_caida"} label={r.status} /></td>
                  <td className="td tabular-nums">{r.items}</td><td className="td text-xs text-zinc-500">{r.detail}</td></tr>))}</tbody></table>
          </div>
          {job.data.error && <pre className="text-xs text-rose-300 mt-3 whitespace-pre-wrap">{job.data.error}</pre>}
        </div>
      )}

      {local.length > 0 && <div className="mb-6"><h3 className="label mb-2">Resultados inmediatos de la base local</h3><CompanyTable rows={local} /></div>}
      {!jobId && !plan && <Empty>Escribí una búsqueda. Ejemplos de validación: “Granos Argentina” · “Unilever México” · Radar de licitaciones para agencias en Latinoamérica.</Empty>}
      {job.data?.status === "completado" && <div className="text-sm text-zinc-400">Búsqueda finalizada {fmtDate(job.data.finished_at, true)}. Revisá los resultados en Empresas, Decision makers, Licitaciones y Señales.</div>}
    </div>
  );
}
