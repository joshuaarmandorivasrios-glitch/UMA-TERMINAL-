import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity, Bot, Boxes, CheckCircle2, ChevronDown, CircleHelp, Command,
  Cpu, FolderGit2, Gauge, HardDrive, LayoutDashboard, Menu, Monitor,
  Network, Plus, Radio, RefreshCw, Search, ShieldCheck, Smartphone,
  TerminalSquare, Wifi, X
} from "lucide-react";

type Section = "overview" | "projects" | "agents" | "terminal" | "security";
const nav: { id: Section; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Resumen", icon: LayoutDashboard },
  { id: "projects", label: "Proyectos", icon: FolderGit2 },
  { id: "agents", label: "Agentes", icon: Bot },
  { id: "terminal", label: "Terminal", icon: TerminalSquare },
  { id: "security", label: "Seguridad", icon: ShieldCheck }
];

const demoProjects = [
  { name: "UMA", detail: "Consola multiplataforma", branch: "feat/uma-hybrid-platform-foundation", status: "En desarrollo", color: "violet" },
  { name: "NOVA-ALERT-1", detail: "Inteligencia artificial propia", branch: "Repositorio independiente", status: "Separado", color: "blue" },
  { name: "RIW 3D Studio", detail: "Entorno creativo 3D", branch: "Proyecto independiente", status: "Separado", color: "cyan" }
];

export default function App() {
  const [section, setSection] = useState<Section>("overview");
  const [menuOpen, setMenuOpen] = useState(false);
  const [clock, setClock] = useState(new Date());
  const [apiState, setApiState] = useState<"demo" | "online">("demo");
  const [lastSync, setLastSync] = useState(new Date());

  useEffect(() => {
    const timer = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const title = nav.find((item) => item.id === section)?.label ?? "Resumen";
  const time = useMemo(() => clock.toLocaleTimeString("es-HN", { hour: "2-digit", minute: "2-digit" }), [clock]);

  function refresh() {
    setLastSync(new Date());
    setApiState("demo");
  }

  return (
    <div className="shell">
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Command size={21} /></div>
          <div><strong>UMA</strong><span>OPERATIONS</span></div>
          <button className="icon-btn mobile-close" onClick={() => setMenuOpen(false)} aria-label="Cerrar menú"><X size={18}/></button>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <button className="workspace-switch"><span className="workspace-dot"/> Personal <ChevronDown size={15}/></button>
        <div className="nav-label">PLATAFORMA</div>
        <nav>
          {nav.map(({ id, label, icon: Icon }) => (
            <button key={id} className={`nav-item ${section === id ? "active" : ""}`} onClick={() => { setSection(id); setMenuOpen(false); }}>
              <Icon size={18}/><span>{label}</span>{id === "agents" && <i className="nav-count">1</i>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="node-card">
            <div className="node-head"><span className="pulse-dot"/> NODO LOCAL</div>
            <strong>Sin conectar</strong>
            <small>El agente aún no está vinculado</small>
            <div className="node-footer"><span>Android / Desktop</span><span className="offline">OFFLINE</span></div>
          </div>
          <div className="user-row"><div className="avatar">J</div><div><strong>Administrador</strong><small>Control local</small></div><ChevronDown size={15}/></div>
        </div>
      </aside>

      {menuOpen && <button className="scrim" onClick={() => setMenuOpen(false)} aria-label="Cerrar menú"/>}
      <main className="main">
        <header className="topbar">
          <div className="crumb"><button className="icon-btn menu-toggle" onClick={() => setMenuOpen(true)} aria-label="Abrir menú"><Menu size={20}/></button><span>UMA</span><b>/</b><strong>{title}</strong></div>
          <div className="top-actions"><div className="connection"><span className="pulse-dot muted"/> MODO DEMOSTRACIÓN</div><button className="icon-btn" onClick={refresh} title="Actualizar vista"><RefreshCw size={17}/></button><div className="clock">{time}</div></div>
        </header>

        <div className="content">
          <div className="page-heading">
            <div><div className="eyebrow">PERSONAL OPERATIONS PLATFORM <span>•</span> PREVIEW 0.1</div><h1>{section === "overview" ? "Centro de operaciones" : title}</h1><p>{section === "overview" ? "Tu espacio de trabajo, proyectos y agentes en un solo lugar." : descriptions[section]}</p></div>
            <button className="primary-btn" onClick={() => setSection("projects")}><Plus size={17}/> Nuevo proyecto</button>
          </div>

          <div className="demo-banner"><div className="demo-icon"><Radio size={17}/></div><div><strong>Vista previa — datos de demostración</strong><span>La conexión con nodos reales y la sincronización en vivo se activarán en una fase posterior.</span></div><span className="demo-tag">DEMO</span></div>

          {section === "overview" && <>
            <div className="stats-grid">
              <Stat icon={<FolderGit2/>} label="Proyectos" value="03" note="Muestra de interfaz" tone="purple"/>
              <Stat icon={<Bot/>} label="Agentes" value="01" note="Sin conexión" tone="blue"/>
              <Stat icon={<Activity/>} label="Trabajos activos" value="00" note="Sin procesos remotos" tone="green"/>
              <Stat icon={<ShieldCheck/>} label="Seguridad" value="LOCAL" note="Políticas por validar" tone="orange"/>
            </div>
            <div className="dashboard-grid">
              <section className="panel projects-panel">
                <div className="panel-head"><div><h2>Proyectos recientes</h2><p>Espacios de trabajo independientes</p></div><button className="text-btn" onClick={() => setSection("projects")}>Ver todos <span>→</span></button></div>
                <div className="project-list">{demoProjects.map((p) => <div className="project-row" key={p.name}><div className={`project-icon ${p.color}`}><Boxes size={19}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.detail}</span><code>{p.branch}</code></div><span className="status-pill">{p.status}</span></div>)}</div>
              </section>
              <section className="panel system-panel">
                <div className="panel-head"><div><h2>Estado del sistema</h2><p>Datos locales pendientes</p></div><Gauge size={18} className="muted-icon"/></div>
                <div className="system-empty"><div className="system-orb"><Network size={25}/></div><strong>Esperando conexión</strong><span>Cuando un nodo UMA se conecte, sus métricas aparecerán aquí.</span></div>
                <div className="system-foot"><span><Wifi size={14}/> Relay</span><b>NO CONFIGURADO</b></div>
              </section>
            </div>
            <section className="panel activity-panel"><div className="panel-head"><div><h2>Actividad reciente</h2><p>Registro de eventos de la plataforma</p></div><span className="live-label"><i/> SIN EVENTOS REALES</span></div><div className="empty-activity"><Activity size={20}/><span>La actividad aparecerá aquí cuando conectemos el motor UMA.</span></div></section>
          </>}

          {section === "projects" && <section className="panel full-panel"><div className="panel-head"><div><h2>Espacios de trabajo</h2><p>Los proyectos mantienen sus permisos y datos separados.</p></div><button className="primary-btn small" onClick={() => alert("La creación de proyectos se habilitará al conectar el núcleo local.")}><Plus size={15}/> Crear proyecto</button></div>{demoProjects.map(p => <div className="project-row expanded" key={p.name}><div className={`project-icon ${p.color}`}><FolderGit2 size={19}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.detail}</span><code>{p.branch}</code></div><span className="status-pill">{p.status}</span></div>)}</section>}

          {section === "agents" && <section className="panel full-panel"><div className="panel-head"><div><h2>Centro de agentes</h2><p>Agentes independientes con capacidades y permisos explícitos.</p></div><span className="status-pill">1 perfil de ejemplo</span></div><div className="agent-card"><div className="agent-avatar"><Bot size={23}/></div><div className="agent-info"><strong>UMA Agent Runtime</strong><span>Motor experimental v4 · ejecución local</span><div className="tag-row"><i>LECTURA</i><i>ESCRITURA CON APROBACIÓN</i></div></div><span className="offline-label">NO CONECTADO</span></div><div className="notice"><CircleHelp size={17}/> Este perfil representa el motor experimental de la rama. Aún no está conectado a esta consola web.</div></section>}

          {section === "terminal" && <section className="terminal-window"><div className="terminal-top"><div><i/><i/><i/></div><span>uma-terminal — preview</span><span className="terminal-readonly">SOLO VISTA</span></div><div className="terminal-body"><p className="terminal-muted">UMA Shell Preview · No ejecuta comandos en el navegador</p><p><b>uma@workspace</b>:<span>~</span>$ <em>status</em></p><div className="terminal-output">Núcleo local: <span>sin conectar</span><br/>Relay: <span>no configurado</span><br/>Modo: <span>demostración</span><br/>Ejecución remota: <span>deshabilitada</span></div><p><b>uma@workspace</b>:<span>~</span>$ <i className="cursor"/></p></div></section>}

          {section === "security" && <section className="panel full-panel"><div className="panel-head"><div><h2>Seguridad y permisos</h2><p>Controles que deben estar activos antes de habilitar ejecución remota.</p></div><ShieldCheck size={20} className="muted-icon"/></div>{["Credenciales separadas por dispositivo y agente","Aprobación humana ligada a la operación exacta","Lista de capacidades y límites por proyecto","Auditoría, copias de seguridad y revocación","Canal saliente autenticado; sin puertos públicos locales"].map(x=><div className="security-row" key={x}><CheckCircle2 size={17}/><span>{x}</span><b>PLANIFICADO</b></div>)}<div className="notice warning"><ShieldCheck size={17}/> El motor v4 todavía no es un sandbox. No conectar proyectos sensibles ni habilitar exposición pública hasta completar la auditoría.</div></section>}

          <footer><span>UMA PLATFORM <b>0.1.0-preview</b></span><span>Última actualización visual: {lastSync.toLocaleTimeString("es-HN", {hour:"2-digit",minute:"2-digit",second:"2-digit"})} · {apiState === "demo" ? "DEMO" : "ONLINE"}</span></footer>
        </div>
      </main>
    </div>
  );
}

const descriptions: Record<Section, string> = {
  overview: "Vista general del entorno.",
  projects: "Administra tus proyectos sin mezclar sus archivos ni permisos.",
  agents: "Controla los agentes que pueden trabajar con el núcleo UMA.",
  terminal: "Vista de la terminal real cuando se conecte un nodo local.",
  security: "Permisos, aprobaciones y protección de tus dispositivos."
};

function Stat({icon,label,value,note,tone}:{icon:ReactNode;label:string;value:string;note:string;tone:string}) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><div className="stat-copy"><span>{label}</span><strong>{value}</strong><small>{note}</small></div></div>;
}