import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, fmtDate, qs } from "../api";
import { Badge, CountrySelect, Empty, ExportButtons, ExtLink, PageHeader, Pager } from "../components/ui";

const KINDS = { email: "Email", whatsapp_empresa: "WhatsApp comercial oficial", telefono_corporativo: "Teléfono corporativo", formulario: "Formulario", perfil_empresa: "Perfil de empresa", portal_proveedores: "Portal de proveedores" };

export default function Contacts() {
  const [f, setF] = useState<any>({ kind: "", status: "", area: "", country: [], p: 1 });
  const { data } = useQuery({ queryKey: ["contacts", f], queryFn: () => api(`/contacts${qs({ ...f, size: 50 })}`) });
  const set = (k: string, v: any) => setF({ ...f, [k]: v, p: 1 });
  return (
    <div>
      <PageHeader title="Explorador de contactos" subtitle="Solo canales profesionales publicados por las empresas o por fuentes autorizadas. Un MX válido no confirma un buzón individual. Nunca se generan emails especulativos."
        actions={<ExportButtons entity="contacts" country={f.country} />} />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
        <select className="input" value={f.kind} onChange={(e) => set("kind", e.target.value)}><option value="">Todos los tipos</option>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className="input" value={f.status} onChange={(e) => set("status", e.target.value)}><option value="">Todo estado</option>
          {["publicado_por_empresa", "publicado_fuente_profesional", "contrastado", "verificado_proveedor", "dominio_valido_buzon_no_confirmado", "pendiente_verificacion", "invalido", "desactualizado"].map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}</select>
        <select className="input" value={f.area} onChange={(e) => set("area", e.target.value)}><option value="">Toda área</option><option value="marketing">Marketing</option><option value="compras">Compras</option><option value="comunicacion">Comunicación</option><option value="comercial">Comercial</option></select>
        <CountrySelect value={f.country} onChange={(v) => set("country", v)} />
      </div>
      {data?.items?.length ? (
        <div className="card overflow-x-auto"><table className="w-full">
          <thead><tr><th className="th">Empresa</th><th className="th">Tipo</th><th className="th">Valor</th><th className="th">Alcance</th><th className="th">Área</th><th className="th">Verificación</th><th className="th">Fuente</th><th className="th">Comprobado</th></tr></thead>
          <tbody>{data.items.map((c: any) => (
            <tr key={c.id}><td className="td">{c.company || "—"} <span className="text-xs text-zinc-500">{c.country}</span></td><td className="td text-xs">{(KINDS as any)[c.kind] || c.kind}</td>
              <td className="td text-zinc-100 break-all">{c.value}</td><td className="td text-xs">{c.scope}</td><td className="td text-xs">{c.area || "—"}</td>
              <td className="td"><Badge value={c.verification_status} /></td><td className="td text-xs"><ExtLink href={c.source_url}>fuente</ExtLink></td><td className="td text-xs">{fmtDate(c.last_checked_at)}</td></tr>))}</tbody></table></div>)
        : <Empty>Contacto no encontrado. Los canales se obtienen al recorrer los sitios oficiales en búsquedas profundas.</Empty>}
      {data && <Pager page={f.p} total={data.total} size={50} onPage={(p) => setF({ ...f, p })} />}
    </div>
  );
}
