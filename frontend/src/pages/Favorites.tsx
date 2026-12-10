import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, Empty, ExtLink, PageHeader } from "../components/ui";
import { CompanyDrawer, CompanyTable } from "./Companies";

export default function Favorites() {
  const [open, setOpen] = useState<number | null>(null);
  const c = useQuery({ queryKey: ["fav-c"], queryFn: () => api("/companies?favorite=true&size=200") });
  const o = useQuery({ queryKey: ["fav-o"], queryFn: () => api("/opportunities?size=500") });
  const s = useQuery({ queryKey: ["fav-s"], queryFn: () => api("/signals?size=500") });
  const fo = (o.data?.items || []).filter((x: any) => x.favorite);
  const fs = (s.data?.items || []).filter((x: any) => x.favorite);
  return (
    <div className="space-y-6">
      <PageHeader title="Favoritos" subtitle="Empresas favoritas reciben actualización semanal de directivos y prioridad en el refresco de contactos." />
      <div><h3 className="label mb-2">Empresas</h3><CompanyTable rows={c.data?.items || []} onOpen={setOpen} /></div>
      <div><h3 className="label mb-2">Oportunidades</h3>{fo.length ? fo.map((x: any) => <div key={x.id} className="text-sm py-1"><Badge value={x.status} /> <ExtLink href={x.url}>{x.title}</ExtLink></div>) : <Empty>Sin oportunidades favoritas</Empty>}</div>
      <div><h3 className="label mb-2">Señales</h3>{fs.length ? fs.map((x: any) => <div key={x.id} className="text-sm py-1"><Badge value={x.signal_type} /> <ExtLink href={x.url}>{x.title}</ExtLink></div>) : <Empty>Sin señales favoritas</Empty>}</div>
      {open && <CompanyDrawer id={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
