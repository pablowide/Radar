import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import {
  LayoutDashboard, Search, Building2, Network, UserRound, Contact, Landmark, Megaphone, Activity, KanbanSquare, Star,
  Bell, Timer, Database, Gauge, Settings, Download, LogOut, Radar, Bookmark,
} from "lucide-react";
import "./index.css";
import { api } from "./api";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import SearchPage from "./pages/Search";
import Companies from "./pages/Companies";
import GroupMap from "./pages/GroupMap";
import People from "./pages/People";
import Contacts from "./pages/Contacts";
import Opportunities from "./pages/Opportunities";
import Signals from "./pages/Signals";
import Crm from "./pages/Crm";
import Favorites from "./pages/Favorites";
import Alerts from "./pages/Alerts";
import Automations from "./pages/Automations";
import Sources from "./pages/Sources";
import Monitor from "./pages/Monitor";
import SettingsPage from "./pages/Settings";
import ExportPage from "./pages/Export";
import SavedSearches from "./pages/SavedSearches";

const qc = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/buscar", label: "Buscador", icon: Search },
  { to: "/empresas", label: "Empresas", icon: Building2 },
  { to: "/grupos", label: "Grupos y marcas", icon: Network },
  { to: "/decisores", label: "Decision makers", icon: UserRound },
  { to: "/contactos", label: "Contactos", icon: Contact },
  { to: "/licitaciones", label: "Licitaciones públicas", icon: Landmark },
  { to: "/concursos", label: "Concursos privados", icon: Megaphone },
  { to: "/senales", label: "Señales comerciales", icon: Activity },
  { to: "/crm", label: "CRM", icon: KanbanSquare },
  { to: "/favoritos", label: "Favoritos", icon: Star },
  { to: "/busquedas", label: "Búsquedas guardadas", icon: Bookmark },
  { to: "/alertas", label: "Alertas", icon: Bell },
  { to: "/automatizaciones", label: "Automatizaciones", icon: Timer },
  { to: "/fuentes", label: "Fuentes", icon: Database },
  { to: "/monitor", label: "Motores y cuotas", icon: Gauge },
  { to: "/configuracion", label: "Configuración", icon: Settings },
  { to: "/exportar", label: "Exportación", icon: Download },
];

function Shell() {
  const nav = useNavigate();
  const health = useQuery({ queryKey: ["health"], queryFn: () => api("/health"), refetchInterval: 60000 });
  const logout = async () => { await api("/auth/logout", { method: "POST" }); window.location.href = "/"; };
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/me") });
  return (
    <div className="flex h-full">
      <aside className="w-60 shrink-0 border-r border-ink-800 bg-ink-950 flex flex-col">
        <button onClick={() => nav("/")} className="flex items-center gap-2 px-5 h-16 border-b border-ink-800">
          <Radar className="text-accent" size={22} />
          <div className="text-left leading-tight"><div className="font-semibold text-white tracking-tight">Wide Radar</div>
            <div className="text-[10px] text-zinc-500 uppercase tracking-widest">LATAM Intelligence</div></div>
        </button>
        <nav className="flex-1 overflow-y-auto py-3 px-2 space-y-0.5">
          {NAV.map(({ to, label, icon: I }) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) =>
              `flex items-center gap-2.5 px-3 py-1.5 rounded-lg text-[13px] ${isActive ? "bg-ink-800 text-white" : "text-zinc-400 hover:text-zinc-200 hover:bg-ink-900"}`}>
              <I size={15} /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="p-3 border-t border-ink-800 text-[11px] text-zinc-500 space-y-2">
          <div className="flex items-center gap-2">
            <span className={`h-2 w-2 rounded-full ${health.data?.ia_local?.ok ? "bg-emerald-400" : "bg-amber-400"}`} />
            {health.data?.ia_local?.ok ? "IA local activa" : "Modo reglas (sin IA local)"}
          </div>
          <div>Costo operativo: <span className="text-accent">USD 0</span></div>
          {me.data && <div className="truncate" title={me.data.email || me.data.username}>{me.data.name || me.data.email || me.data.username}</div>}
          <button className="flex items-center gap-1.5 hover:text-zinc-300" onClick={logout}><LogOut size={13} /> Salir</button>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-[1400px] mx-auto px-8 py-8">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/buscar" element={<SearchPage />} />
            <Route path="/empresas" element={<Companies />} />
            <Route path="/grupos" element={<GroupMap />} />
            <Route path="/decisores" element={<People />} />
            <Route path="/contactos" element={<Contacts />} />
            <Route path="/licitaciones" element={<Opportunities kind="licitacion_publica" />} />
            <Route path="/concursos" element={<Opportunities kind="concurso_privado" />} />
            <Route path="/senales" element={<Signals />} />
            <Route path="/crm" element={<Crm />} />
            <Route path="/favoritos" element={<Favorites />} />
            <Route path="/busquedas" element={<SavedSearches />} />
            <Route path="/alertas" element={<Alerts />} />
            <Route path="/automatizaciones" element={<Automations />} />
            <Route path="/fuentes" element={<Sources />} />
            <Route path="/monitor" element={<Monitor />} />
            <Route path="/configuracion" element={<SettingsPage />} />
            <Route path="/exportar" element={<ExportPage />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

function App() {
  const [auth, setAuth] = useState<"checking" | "in" | "out">("checking");
  useEffect(() => {
    api("/me").then(() => setAuth("in")).catch(() => setAuth("out"));
    const h = () => setAuth("out");
    window.addEventListener("wr-unauth", h);
    return () => window.removeEventListener("wr-unauth", h);
  }, []);
  if (auth === "checking") return null;
  const authPath = /^\/(verificar|restablecer)/.test(window.location.pathname);
  if (auth === "out" || authPath) return <Login onLogin={() => { qc.clear(); window.history.replaceState(null, "", "/"); setAuth("in"); }} />;
  return <Shell />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter><App /></BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
