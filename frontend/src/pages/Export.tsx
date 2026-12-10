import { useState } from "react";
import { CountrySelect, ExportButtons, PageHeader } from "../components/ui";

const ENT = [["companies", "Empresas"], ["people", "Decisores"], ["contacts", "Canales de contacto"], ["opportunities", "Licitaciones y concursos"], ["signals", "Señales comerciales"], ["crm", "CRM"]];

export default function ExportPage() {
  const [c, setC] = useState<string[]>([]);
  return (
    <div>
      <PageHeader title="Exportación" subtitle="CSV (UTF-8, compatible con Excel) y XLSX. Cada fila incluye fuente y fecha de comprobación; los datos faltantes figuran como “No encontrado”. Las personas marcadas como 'No contactar' no se exportan." />
      <div className="w-72 mb-4"><CountrySelect value={c} onChange={setC} /></div>
      <div className="grid md:grid-cols-3 gap-3">{ENT.map(([k, l]) => <div key={k} className="card p-4 flex items-center justify-between"><span className="text-zinc-100">{l}</span><div className="flex gap-2"><ExportButtons entity={k} country={c} /></div></div>)}</div>
    </div>
  );
}
