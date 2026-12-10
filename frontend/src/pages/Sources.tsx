import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { api, fmtDate } from "../api";
import { Badge, ExtLink, PageHeader } from "../components/ui";

export default function Sources() {
  const [cat, setCat] = useState("");
  const { data, refetch } = useQuery({ queryKey: ["sources"], queryFn: () => api("/sources"), refetchInterval: 20000 });
  const toggle = async (s: any) => { await api(`/sources/${s.key}`, { method: "PATCH", json: { enabled: !s.enabled } }); refetch(); };
  const check = async () => { await api("/sources/healthcheck", { method: "POST", json: null }); setTimeout(refetch, 4000); };
  const cats = Array.from(new Set((data || []).map((s: any) => s.category)));
  const rows = (data || []).filter((s: any) => !cat || s.category === cat);
  return (
    <div>
      <PageHeader title="Administrador de fuentes" subtitle="Cada conector muestra licencia, permiso de automatización, cuota gratuita y su estado comprobado con pruebas reales. Las fuentes descubiertas requieren aprobación."
        actions={<button className="btn-ghost" onClick={check}><RefreshCw size={14} /> Probar conectores</button>} />
      <div className="flex flex-wrap gap-1.5 mb-4">{["", ...cats].map((c: any) => <button key={c} onClick={() => setCat(c)} className={`chip ${cat === c ? "border-accent text-accent" : "border-ink-600 text-zinc-400"}`}>{c || "todas"}</button>)}</div>
      <div className="card overflow-x-auto"><table className="w-full">
        <thead><tr><th className="th">Fuente</th><th className="th">Estado</th><th className="th">Acceso</th><th className="th">Países</th><th className="th">Licencia / permiso</th><th className="th">API key / registro</th><th className="th">Límite gratuito</th><th className="th">Última OK</th><th className="th">Resultados</th><th className="th">Activa</th></tr></thead>
        <tbody>{rows.map((s: any) => (
          <tr key={s.key}>
            <td className="td max-w-xs"><div className="text-zinc-100">{s.name}</div><div className="text-xs"><ExtLink href={s.url?.startsWith("http") ? s.url : null}>{s.key}</ExtLink></div>
              {(s.last_error || s.notes) && <div className="text-[11px] text-zinc-500 mt-1 line-clamp-3">{s.last_error || s.notes}</div>}</td>
            <td className="td"><Badge value={s.status} />{s.paused_until && <div className="text-[10px] text-zinc-500 mt-1">pausa hasta {fmtDate(s.paused_until, true)}</div>}</td>
            <td className="td text-xs">{s.access_type}</td><td className="td text-xs">{(s.countries || []).join(", ")}</td>
            <td className="td text-xs"><div>{s.license || "—"}</div><Badge value={s.automation_permission} /></td>
            <td className="td text-xs">{s.requires_api_key ? "API key" : "—"} {s.requires_registration ? "· registro" : ""}</td>
            <td className="td text-xs max-w-[180px]">{s.free_limit || "—"}</td><td className="td text-xs">{fmtDate(s.last_success_at, true)}</td>
            <td className="td tabular-nums">{s.last_result_count}</td><td className="td"><input type="checkbox" checked={s.enabled} onChange={() => toggle(s)} /></td>
          </tr>))}</tbody></table></div>
    </div>
  );
}
