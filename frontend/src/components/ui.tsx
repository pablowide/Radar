import { ReactNode, useEffect, useState } from "react";
import { X, Star, ExternalLink, Download } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="flex items-end justify-between gap-4 mb-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
        {subtitle && <p className="text-sm text-zinc-500 mt-1 max-w-3xl">{subtitle}</p>}
      </div>
      <div className="flex gap-2 shrink-0">{actions}</div>
    </div>
  );
}

const STATUS_COLORS: Record<string, string> = {
  operativo: "border-emerald-500/40 text-emerald-300 bg-emerald-500/10",
  abierta_confirmada: "border-emerald-500/40 text-emerald-300 bg-emerald-500/10",
  convocatoria_proxima: "border-sky-500/40 text-sky-300 bg-sky-500/10",
  concurso_privado_publicado: "border-violet-500/40 text-violet-300 bg-violet-500/10",
  revision_agencia_anunciada: "border-violet-500/40 text-violet-300 bg-violet-500/10",
  registro_proveedor: "border-sky-500/40 text-sky-300 bg-sky-500/10",
  adjudicada: "border-zinc-500/40 text-zinc-400 bg-zinc-500/10",
  cerrada: "border-zinc-600/40 text-zinc-500 bg-zinc-600/10",
  fecha_desconocida: "border-amber-500/40 text-amber-300 bg-amber-500/10",
  senal_no_confirmada: "border-amber-500/40 text-amber-300 bg-amber-500/10",
  pendiente_configuracion: "border-amber-500/40 text-amber-300 bg-amber-500/10",
  pendiente_autorizacion: "border-amber-500/40 text-amber-300 bg-amber-500/10",
  pendiente_integracion: "border-zinc-500/40 text-zinc-400 bg-zinc-500/10",
  cuota_agotada: "border-orange-500/40 text-orange-300 bg-orange-500/10",
  fuente_caida: "border-rose-500/40 text-rose-300 bg-rose-500/10",
  acceso_restringido: "border-rose-500/40 text-rose-300 bg-rose-500/10",
  deshabilitado: "border-zinc-600/40 text-zinc-500 bg-zinc-600/10",
  solo_consulta_manual: "border-zinc-500/40 text-zinc-300 bg-zinc-500/10",
  sin_comprobar: "border-zinc-600/40 text-zinc-400",
  completado: "border-emerald-500/40 text-emerald-300",
  en_curso: "border-sky-500/40 text-sky-300",
  pendiente: "border-zinc-500/40 text-zinc-300",
  pausado: "border-amber-500/40 text-amber-300",
  error: "border-rose-500/40 text-rose-300",
  cancelado: "border-zinc-600/40 text-zinc-500",
  publicado_por_empresa: "border-emerald-500/40 text-emerald-300",
  contrastado: "border-emerald-500/40 text-emerald-300",
  verificado_proveedor: "border-emerald-500/40 text-emerald-200 bg-emerald-500/10",
  dominio_valido_buzon_no_confirmado: "border-amber-500/40 text-amber-300",
  invalido: "border-rose-500/40 text-rose-300",
  decisor: "border-accent/50 text-accent",
  influenciador: "border-sky-500/40 text-sky-300",
  administrativo: "border-zinc-500/40 text-zinc-400",
};

export function Badge({ value, label }: { value?: string | null; label?: string }) {
  if (!value) return <span className="text-zinc-600 text-xs">—</span>;
  return <span className={`chip whitespace-nowrap ${STATUS_COLORS[value] || "border-ink-600 text-zinc-300"}`}>{label || value.replace(/_/g, " ")}</span>;
}

export function Score({ v, max = 100 }: { v?: number | null; max?: number }) {
  const n = v ?? 0;
  const pct = Math.max(0, Math.min(100, (n / max) * 100));
  const color = pct >= 70 ? "bg-accent" : pct >= 40 ? "bg-sky-400" : "bg-zinc-500";
  return (
    <div className="flex items-center gap-2 min-w-[84px]">
      <div className="h-1.5 w-12 rounded-full bg-ink-700 overflow-hidden"><div className={`h-full ${color}`} style={{ width: `${pct}%` }} /></div>
      <span className="text-xs tabular-nums text-zinc-300">{n}</span>
    </div>
  );
}

export function Stat({ label, value, hint, icon }: { label: string; value: ReactNode; hint?: string; icon?: ReactNode }) {
  return (
    <div className="card p-4">
      <div className="flex items-center justify-between"><span className="label">{label}</span><span className="text-zinc-600">{icon}</span></div>
      <div className="text-3xl font-semibold text-white mt-2 tabular-nums">{value}</div>
      {hint && <div className="text-xs text-zinc-500 mt-1">{hint}</div>}
    </div>
  );
}

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex">
      <div className="flex-1 bg-black/50" onClick={onClose} />
      <div className="w-full max-w-3xl bg-ink-900 border-l border-ink-700 h-full overflow-y-auto">
        <div className="sticky top-0 bg-ink-900/95 backdrop-blur border-b border-ink-700 px-6 py-4 flex items-center justify-between z-10">
          <div className="text-lg font-semibold text-white">{title}</div>
          <button className="btn-ghost" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="p-6 space-y-6">{children}</div>
      </div>
    </div>
  );
}

export function FavButton({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return (
    <button onClick={(e) => { e.stopPropagation(); onToggle(); }} title="Favorito" className="text-zinc-500 hover:text-accent">
      <Star size={15} className={on ? "fill-accent text-accent" : ""} />
    </button>
  );
}

export function ExtLink({ href, children }: { href?: string | null; children?: ReactNode }) {
  if (!href) return <span className="text-zinc-600">No encontrado</span>;
  return (
    <a className="link inline-flex items-center gap-1 break-all" href={href} target="_blank" rel="noopener noreferrer nofollow">
      {children || href} <ExternalLink size={11} className="shrink-0" />
    </a>
  );
}

export function Section({ title, children, right }: { title: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section>
      <div className="flex items-center justify-between mb-2"><h3 className="label">{title}</h3>{right}</div>
      {children}
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="text-sm text-zinc-500 py-8 text-center border border-dashed border-ink-700 rounded-xl">{children}</div>;
}

export function ExportButtons({ entity, country }: { entity: string; country?: string[] }) {
  const q = new URLSearchParams({ entity });
  (country || []).forEach((c) => q.append("country", c));
  return (
    <>
      <a className="btn-ghost" href={`/api/export/csv?${q}`}><Download size={14} /> CSV</a>
      <a className="btn-ghost" href={`/api/export/xlsx?${q}`}><Download size={14} /> Excel</a>
    </>
  );
}

export function useMeta() {
  return useQuery({ queryKey: ["meta"], queryFn: () => api("/meta"), staleTime: Infinity });
}

export function CountrySelect({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const { data } = useMeta();
  const [open, setOpen] = useState(false);
  const all = (data?.countries || []) as { code: string; name: string; pilot?: boolean }[];
  const label = value.length === 0 ? "Toda Latinoamérica" : value.length <= 3 ? value.join(", ") : `${value.length} países`;
  return (
    <div className="relative">
      <button type="button" className="input w-full text-left" onClick={() => setOpen(!open)}>{label}</button>
      {open && (
        <div className="absolute z-30 mt-1 w-72 card p-2 max-h-80 overflow-y-auto shadow-xl" onMouseLeave={() => setOpen(false)}>
          <button className="text-xs text-accent mb-2 px-2" onClick={() => onChange([])}>Toda Latinoamérica (sin Brasil)</button>
          {all.map((c) => (
            <label key={c.code} className="flex items-center gap-2 px-2 py-1 text-sm hover:bg-ink-800 rounded cursor-pointer">
              <input type="checkbox" checked={value.includes(c.code)}
                onChange={(e) => onChange(e.target.checked ? [...value, c.code] : value.filter((x) => x !== c.code))} />
              <span>{c.name}</span>{c.pilot && <span className="chip border-accent/40 text-accent ml-auto">piloto</span>}
            </label>
          ))}
        </div>
      )}
    </div>
  );
}

export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <div className="flex items-center justify-between text-xs text-zinc-500 px-3 py-2">
      <span>{total.toLocaleString("es-AR")} resultados</span>
      <div className="flex items-center gap-2">
        <button className="btn-ghost !py-0.5" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹</button>
        <span>{page} / {pages}</span>
        <button className="btn-ghost !py-0.5" disabled={page >= pages} onClick={() => onPage(page + 1)}>›</button>
      </div>
    </div>
  );
}

export function EvidenceList({ items }: { items: any[] }) {
  if (!items?.length) return <Empty>Sin evidencia registrada.</Empty>;
  return (
    <div className="space-y-2">
      {items.map((e) => (
        <div key={e.id} className="border border-ink-700 rounded-lg p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-500">
            <span className="chip border-ink-600 text-zinc-300">{e.field}</span>
            <Badge value={e.status} />
            <span>{e.extraction_method}</span>·<span>{e.source_key}</span>·
            <span>publicado {e.published_at ? new Date(e.published_at).toLocaleDateString("es-AR") : "s/f"}</span>·
            <span>obtenido {new Date(e.retrieved_at).toLocaleDateString("es-AR")}</span>
          </div>
          <div className="mt-1 text-zinc-200">{e.value}</div>
          {e.evidence_excerpt && <div className="mt-1 text-xs text-zinc-500 italic">“{e.evidence_excerpt}”</div>}
          {e.source_url && <div className="mt-1 text-xs"><ExtLink href={e.source_url} /></div>}
        </div>
      ))}
    </div>
  );
}
