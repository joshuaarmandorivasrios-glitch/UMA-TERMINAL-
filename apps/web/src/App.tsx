import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import TerminalView from "./TerminalView";
import {
  Activity, Bot, Boxes, CheckCircle2, ChevronDown, CircleHelp, Command,
  Cpu, FileCode2, FileText, Folder, FolderGit2, Gauge, GitBranch, HardDrive,
  LayoutDashboard, Menu, Monitor, Network, Plus, Radio, RefreshCw, Search,
  Settings2, ShieldCheck, Smartphone, TerminalSquare, Wifi, X, PanelLeftClose,
  PanelBottomClose, Sparkles, Clock3, Zap, LockKeyhole, Code2
} from "lucide-react";

type Section = "overview" | "workspace" | "projects" | "agents" | "terminal" | "activity" | "security";
const nav: { id: Section; label: string; icon: typeof LayoutDashboard; group: string }[] = [
  { id: "overview", label: "Resumen", icon: LayoutDashboard, group: "PLATAFORMA" },
  { id: "workspace", label: "Espacio de código", icon: Code2, group: "PLATAFORMA" },
  { id: "projects", label: "Proyectos", icon: FolderGit2, group: "PLATAFORMA" },
  { id: "agents", label: "Agentes", icon: Bot, group: "AUTOMATIZACIÓN" },
  { id: "terminal", label: "Terminal", icon: TerminalSquare, group: "AUTOMATIZACIÓN" },
  { id: "activity", label: "Actividad", icon: Activity, group: "SISTEMA" },
  { id: "security", label: "Seguridad", icon: ShieldCheck, group: "SISTEMA" }
];

const codeFiles = [
  { name: "README.md", icon: "text", path: "UMA / README.md", language: "markdown", code: "# UMA — Operations Platform\n\nPlataforma local y multiplataforma para administrar proyectos, terminales y agentes.\n\n## Arquitectura\n- Core local: procesos, archivos, permisos y trabajos.\n- Relay: transporte autenticado entre consola y nodos.\n- Web: panel de control y observabilidad.\n\n## Estado\nLa interfaz de trabajo está en evolución. La ejecución real permanece en el dispositivo local." },
  { name: "agent_runtime.py", icon: "code", path: "UMA / agent_runtime.py", language: "python", code: "class AgentRuntime:\n    \"\"\"Ejecutor local de trabajos UMA.\"\"\"\n\n    def __init__(self, workspace, state_dir):\n        self.workspace = workspace\n        self.state_dir = state_dir\n        self.events = []\n\n    def validate_step(self, step):\n        # Cada operación se valida antes de ejecutarse.\n        if not isinstance(step, dict):\n            raise ValueError(\"Paso inválido\")\n        return step.get(\"op\") in ALLOWED_OPS\n\n    def submit(self, job):\n        # Las operaciones sensibles esperan aprobación local.\n        return self.queue_job(job)" },
  { name: "uma_relay.py", icon: "code", path: "UMA / relay / uma_relay.py", language: "python", code: "class RelayStore:\n    \"\"\"Cola autenticada; el relay no ejecuta comandos.\"\"\"\n\n    def queue(self, device_id, payload):\n        self.validate_payload(payload)\n        command_id = secrets.token_hex(12)\n        self.db.execute(\n            \"INSERT INTO commands(id, device_id, payload, status)\"\n            \" VALUES(?,?,?,?)\",\n            (command_id, device_id, safe_json(payload), \"queued\"),\n        )\n        return {\"id\": command_id, \"status\": \"queued\"}" },
  { name: "HYBRID_ARCHITECTURE.md", icon: "text", path: "UMA / docs / HYBRID_ARCHITECTURE.md", language: "markdown", code: "# Arquitectura híbrida\n\n## Plano de ejecución\nEl core se ejecuta en el dispositivo del usuario.\n\n## Plano de control\nLa consola consulta el relay autenticado.\n\n## Seguridad\n- Tokens separados por rol.\n- Aprobaciones ligadas a la operación exacta.\n- Revocación y auditoría.\n- Sin puertos locales expuestos." }
];

type LiveJob = { id: string; title: string; status: string; created: number | null; updated: number | null; step_count: number; completed_count: number; approval_required: boolean };
type LiveEvent = { time: number | null; job_id: string; type: string; detail: { op?: string; index?: number; steps?: number } };
type WorkspaceEntry = { name: string; type: "file" | "directory"; size: number | null; modified: number | null; readable: boolean };
type Project = { id: string; name: string; location: string; created: number; active: boolean };
type WorkspaceFile = { path: string; content: string; size: number; sha256: string };

const demoEvents = [
  { time: "19:04:32", kind: "Pruebas locales", detail: "32 pruebas aprobadas en Termux", tone: "success" },
  { time: "18:58:10", kind: "Relay", detail: "Validación de aislamiento entre dispositivos", tone: "info" },
  { time: "18:42:06", kind: "Agent Bridge", detail: "Aprobación humana verificada en integración HTTP", tone: "success" },
  { time: "18:17:44", kind: "Git", detail: "Rama híbrida sincronizada con origin", tone: "info" }
];

export default function App() {
  const [section, setSection] = useState<Section>("overview");
  const [menuOpen, setMenuOpen] = useState(false);
  const [treeOpen, setTreeOpen] = useState(true);
  const [terminalOpen, setTerminalOpen] = useState(true);
  const [clock, setClock] = useState(new Date());
  const [lastSync, setLastSync] = useState(new Date());
  const [refreshKey, setRefreshKey] = useState(0);
  const [bridgeStatus, setBridgeStatus] = useState<{ connected: boolean; name?: string; version?: string }>({ connected: false });
  const [liveJobs, setLiveJobs] = useState<LiveJob[]>([]);
  const [liveEvents, setLiveEvents] = useState<LiveEvent[]>([]);
  const [bridgeError, setBridgeError] = useState("Esperando conexión con el Agent Bridge local.");
  const [activeFile, setActiveFile] = useState(codeFiles[1].name);
  const [workspacePath, setWorkspacePath] = useState(".");
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectId] = useState("");
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState("");
  const [workspaceEntries, setWorkspaceEntries] = useState<WorkspaceEntry[]>([]);
  const [workspaceFile, setWorkspaceFile] = useState<WorkspaceFile | null>(null);
  const [workspaceLoading, setWorkspaceLoading] = useState(false);
  const [workspaceError, setWorkspaceError] = useState("");
  const [editorTab, setEditorTab] = useState<"code" | "preview">("code");
  const [filter, setFilter] = useState("");
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("Vista de demostración: no hay un nodo conectado a esta consola.");
  const [noticeVisible, setNoticeVisible] = useState(true);

  useEffect(() => {
    const timer = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    let active = true;
    const sync = async () => {
      try {
        const [statusResponse, jobsResponse, eventsResponse] = await Promise.all([
          fetch("/api/status", { cache: "no-store" }),
          fetch("/api/jobs?limit=12", { cache: "no-store" }),
          fetch("/api/events?limit=30", { cache: "no-store" })
        ]);
        if (!statusResponse.ok || !jobsResponse.ok || !eventsResponse.ok) throw new Error("El servicio local no está disponible.");
        const [statusData, jobsData, eventsData] = await Promise.all([statusResponse.json(), jobsResponse.json(), eventsResponse.json()]);
        if (!active) return;
        setBridgeStatus(statusData);
        setLiveJobs(Array.isArray(jobsData.jobs) ? jobsData.jobs : []);
        setLiveEvents(Array.isArray(eventsData.events) ? eventsData.events : []);
        setBridgeError(statusData.connected ? "" : "Agent Bridge apagado o sin token local válido.");
        setLastSync(new Date());
      } catch {
        if (!active) return;
        setBridgeStatus({ connected: false });
        setLiveJobs([]);
        setLiveEvents([]);
        setBridgeError("No se pudo conectar con el Agent Bridge local. Comprueba que esté encendido.");
      }
    };
    void sync();
    const timer = window.setInterval(() => void sync(), 8000);
    const onRefresh = () => void sync();
    window.addEventListener("uma-refresh", onRefresh);
    return () => { active = false; window.clearInterval(timer); window.removeEventListener("uma-refresh", onRefresh); };
  }, [refreshKey]);

  useEffect(() => {
    let active = true;
    setProjectsLoading(true);
    fetch("/api/projects", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error("No se pudo consultar el registro local de proyectos.");
        return response.json();
      })
      .then((data) => {
        if (!active) return;
        const rows = Array.isArray(data.projects) ? data.projects as Project[] : [];
        setProjects(rows);
        setActiveProjectId(typeof data.active_id === "string" ? data.active_id : "");
        setProjectsError("");
      })
      .catch((error) => {
        if (!active) return;
        setProjects([]);
        setActiveProjectId("");
        setProjectsError(error instanceof Error ? error.message : "Registro de proyectos no disponible.");
      })
      .finally(() => { if (active) setProjectsLoading(false); });
    return () => { active = false; };
  }, [refreshKey]);

  useEffect(() => {
    let active = true;
    if (!activeProjectId) {
      setWorkspaceEntries([]);
      setWorkspaceFile(null);
      setWorkspaceError("");
      return () => { active = false; };
    }
    setWorkspaceLoading(true);
    fetch("/api/workspace/list?project_id=" + encodeURIComponent(activeProjectId) + "&path=" + encodeURIComponent(workspacePath), { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error("No se pudo abrir esta carpeta.");
        return response.json();
      })
      .then((data) => {
        if (!active) return;
        setWorkspaceEntries(Array.isArray(data.entries) ? data.entries : []);
        setWorkspaceError("");
      })
      .catch((error) => {
        if (!active) return;
        setWorkspaceEntries([]);
        setWorkspaceError(error instanceof Error ? error.message : "Error al consultar el proyecto.");
      })
      .finally(() => { if (active) setWorkspaceLoading(false); });
    return () => { active = false; };
  }, [activeProjectId, workspacePath, refreshKey]);

  async function openWorkspaceFile(entry: WorkspaceEntry) {
    if (!entry.readable) {
      setWorkspaceError("Este archivo supera el límite de lectura o no es compatible.");
      return;
    }
    setWorkspaceLoading(true);
    setWorkspaceError("");
    try {
      const relative = workspacePath === "." ? entry.name : workspacePath + "/" + entry.name;
      const response = await fetch("/api/workspace/read?project_id=" + encodeURIComponent(activeProjectId) + "&path=" + encodeURIComponent(relative), { cache: "no-store" });
      if (!response.ok) throw new Error("No se pudo leer el archivo.");
      const data = await response.json() as WorkspaceFile;
      setWorkspaceFile(data);
      setActiveFile(entry.name);
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : "Error al leer el archivo.");
    } finally {
      setWorkspaceLoading(false);
    }
  }

  const title = nav.find((item) => item.id === section)?.label ?? "Resumen";
  const time = useMemo(() => clock.toLocaleTimeString("es-HN", { hour: "2-digit", minute: "2-digit" }), [clock]);
  const selectedFile = codeFiles.find((file) => file.name === activeFile) ?? codeFiles[0];
  const activeProject = projects.find((project) => project.id === activeProjectId) ?? null;
  const filteredProjects = projects.filter((project) => (project.name + project.location).toLowerCase().includes(filter.toLowerCase()));

  async function activateProject(project: Project) {
    try {
      const response = await fetch("/api/projects/active", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_id: project.id })
      });
      if (!response.ok) throw new Error("No se pudo activar el proyecto.");
      const selected = await response.json();
      setActiveProjectId(selected.id);
      setProjects((current) => current.map((item) => ({ ...item, active: item.id === selected.id })));
      setWorkspacePath(".");
      setWorkspaceFile(null);
      setWorkspaceError("");
      setNotice("Proyecto activo: " + selected.name);
      setNoticeVisible(true);
      openSection("workspace");
    } catch (error) {
      setProjectsError(error instanceof Error ? error.message : "No se pudo cambiar el proyecto.");
    }
  }

  function refresh() {
    setRefreshKey((value) => value + 1);
    setNotice(bridgeStatus.connected ? "Consultando el Agent Bridge local…" : bridgeError);
    setNoticeVisible(true);
  }

  function openSection(next: Section) {
    setSection(next);
    setMenuOpen(false);
  }

  return (
    <div className={`shell ${section === "terminal" ? "terminal-mode" : ""}`}>
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Command size={21} /></div>
          <div><strong>UMA</strong><span>OPERATIONS STUDIO</span></div>
          <button className="icon-btn mobile-close" onClick={() => setMenuOpen(false)} aria-label="Cerrar menú"><X size={18}/></button>
        </div>
        <div className="workspace-label">ESPACIO DE TRABAJO</div>
        <button className="workspace-switch" onClick={() => openSection("projects")}><span className="workspace-dot"/> {activeProject?.name ?? "Sin proyecto activo"} <ChevronDown size={15}/></button>
        {["PLATAFORMA", "AUTOMATIZACIÓN", "SISTEMA"].map((group) => (
          <div className="nav-group" key={group}>
            <div className="nav-label">{group}</div>
            <nav>{nav.filter((item) => item.group === group).map(({ id, label, icon: Icon }) => (
              <button key={id} className={`nav-item ${section === id ? "active" : ""}`} onClick={() => openSection(id)}>
                <Icon size={17}/><span>{label}</span>
                {id === "agents" && <i className="nav-count">01</i>}
              </button>
            ))}</nav>
          </div>
        ))}
        <div className="sidebar-bottom">
          <div className="node-card">
            <div className="node-head"><span className="pulse-dot amber"/> NODO LOCAL</div>
            <strong>{bridgeStatus.connected ? "Agent Bridge conectado" : "Esperando conexión"}</strong>
            <small>{bridgeStatus.connected ? `Runtime local v${bridgeStatus.version || "?"} · solo lectura` : bridgeError}</small>
            <div className="node-footer"><span>Este dispositivo</span><span className={bridgeStatus.connected ? "online" : "offline"}>{bridgeStatus.connected ? "ONLINE" : "OFFLINE"}</span></div>
          </div>
          <div className="user-row"><div className="avatar">A</div><div><strong>Administrador</strong><small>Control del dispositivo</small></div><ChevronDown size={15}/></div>
        </div>
      </aside>

      {menuOpen && <button className="scrim" onClick={() => setMenuOpen(false)} aria-label="Cerrar menú"/>}
      <main className="main">
        <header className="topbar">
          <div className="crumb"><button className="icon-btn menu-toggle" onClick={() => setMenuOpen(true)} aria-label="Abrir menú"><Menu size={20}/></button><span>UMA</span><b>/</b><strong>{title}</strong></div>
          <div className="top-actions"><div className={`connection ${bridgeStatus.connected ? "connected" : ""}`}><span className={`pulse-dot ${bridgeStatus.connected ? "live" : "amber"}`}/> {bridgeStatus.connected ? "NODO LOCAL CONECTADO" : "NODO DESCONECTADO"}</div><button className="icon-btn" onClick={refresh} title="Actualizar vista"><RefreshCw size={17}/></button><div className="clock">{time}</div></div>
        </header>

        <div className="content">
          <div className="page-heading">
            <div><div className="eyebrow">UMA OPERATIONS PLATFORM <span>•</span> WORKSPACE PREVIEW</div><h1>{section === "overview" ? "Tu centro de operaciones" : title}</h1><p>{descriptions[section]}</p></div>
            <button className="primary-btn" onClick={() => openSection("workspace")}><Code2 size={16}/> Abrir espacio de código</button>
          </div>

          {noticeVisible && <div className="notice-banner"><div className="notice-symbol"><Radio size={16}/></div><div><strong>{bridgeStatus.connected ? "Conexión local activa · solo lectura" : "Consola local sin nodo conectado"}</strong><span>{bridgeStatus.connected ? "Estado, trabajos y eventos consultados desde Agent Bridge. Las aprobaciones siguen siendo exclusivas del operador en Termux." : `${notice} ${bridgeError}`}</span></div><button className="icon-btn" onClick={() => setNoticeVisible(false)} aria-label="Cerrar aviso"><X size={16}/></button></div>}

          {section === "overview" && <>
            <div className="stats-grid">
              <Stat icon={<FolderGit2/>} label="Proyectos" value={String(projects.length).padStart(2, "0")} note="Espacios registrados localmente" tone="teal"/>
              <Stat icon={<Bot/>} label="Agentes" value={bridgeStatus.connected ? "01" : "00"} note={bridgeStatus.connected ? "Agent Bridge conectado" : "Sin runtime conectado"} tone="indigo"/>
              <Stat icon={<Activity/>} label="Trabajos" value={String(liveJobs.length).padStart(2, "0")} note={bridgeStatus.connected ? "Trabajos recientes del runtime" : "Esperando Agent Bridge"} tone="green"/>
              <Stat icon={<ShieldCheck/>} label="Aprobaciones" value={String(liveJobs.filter((job) => job.approval_required).length).padStart(2, "0")} note="Pendientes de decisión humana" tone="amber"/>
            </div>
            <div className="overview-grid">
              <section className="panel project-panel">
                <div className="panel-head"><div><h2>Proyectos recientes</h2><p>Repositorios y espacios independientes</p></div><button className="text-btn" onClick={() => openSection("projects")}>Explorar <span>↗</span></button></div>
<div className="project-list">{projects.slice(0, 4).map((p) => <div className="project-row" key={p.id}><div className="project-icon teal"><Boxes size={18}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.location}</span><code>{p.active ? "Proyecto activo" : "Espacio registrado"}</code></div><span className="status-pill">{p.active ? "Activo" : "Registrado"}</span></div>)}{!projects.length && <div className="empty-state">Aún no hay proyectos registrados en este dispositivo.</div>}</div></section>}

          {section === "terminal" && <TerminalView onExit={() => openSection("overview")}/>}

          {section === "activity" && <section className="panel full-panel"><div className="panel-head"><div><h2>Actividad y auditoría</h2><p>Hitos de desarrollo documentados; la fuente de eventos en vivo aún no está conectada.</p></div><span className="readonly-pill">DATOS DOCUMENTALES</span></div><EventList events={liveEvents} connected={bridgeStatus.connected}/></section>}

          {section === "security" && <section className="panel full-panel"><div className="panel-head"><div><h2>Seguridad y permisos</h2><p>Controles obligatorios antes de habilitar operaciones remotas.</p></div><ShieldCheck size={20} className="muted-icon"/></div>{["Credenciales separadas para agente, operador y dispositivo","Aprobación ligada al hash de la operación exacta","Validación de rutas y límites por proyecto","Auditoría de eventos y respaldos recuperables","Revocación de dispositivos y kill switch","Relay local sin puertos entrantes expuestos"].map(x=><div className="security-row" key={x}><CheckCircle2 size={17}/><span>{x}</span><b>IMPLEMENTADO / EN AUDITORÍA</b></div>)}<div className="notice warning"><ShieldCheck size={17}/> El motor no es todavía un sandbox. La aprobación humana no elimina el riesgo de ejecutar código con los permisos del usuario.</div></section>}

          <footer><span>UMA OPERATIONS STUDIO <b>0.2.0-preview</b></span><span>Vista actualizada: {lastSync.toLocaleTimeString("es-HN", {hour:"2-digit",minute:"2-digit",second:"2-digit"})} · SIN TELEMETRÍA EN VIVO</span></footer>
        </div>
      </main>
    </div>
  );
}

const descriptions: Record<Section, string> = {
  overview: "Proyectos, estado del sistema y herramientas de trabajo en un único espacio.",
  workspace: "Explora archivos de referencia y visualiza código en una distribución más amplia.",
  projects: "Administra proyectos sin mezclar sus archivos, credenciales ni permisos.",
  agents: "Consulta las capacidades del motor local y sus límites de seguridad.",
  terminal: "Terminal local interactiva a pantalla completa. Los comandos se ejecutan en este dispositivo.",
  activity: "Historial de validaciones, operaciones y eventos de la plataforma.",
  security: "Permisos, aprobaciones y protección de tus dispositivos."
};

function Stat({icon,label,value,note,tone}:{icon:ReactNode;label:string;value:string;note:string;tone:string}) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><div className="stat-copy"><span>{label}</span><strong>{value}</strong><small>{note}</small></div></div>;
}
function HealthRow({label,value,tone}:{label:string;value:string;tone:string}) {
  return <div className="health-row"><span><i className={tone}/>{label}</span><b>{value}</b></div>;
}
function EventList({events,connected}:{events:LiveEvent[];connected:boolean}) {
  if (connected) return <div className="event-list">{events.length ? events.map((event,index) => <div className="event-row" key={`${event.job_id}-${event.time}-${index}`}><time>{event.time ? new Date(event.time * 1000).toLocaleTimeString("es-HN", {hour:"2-digit",minute:"2-digit",second:"2-digit"}) : "—"}</time><i className={event.type.includes("completed") ? "success" : event.type.includes("approval") ? "warn" : "info"}/><div><strong>{event.type}</strong><span>{[event.detail.op, typeof event.detail.index === "number" ? `paso ${event.detail.index + 1}` : ""].filter(Boolean).join(" · ") || "Evento del Agent Bridge"}</span></div><span className="event-origin">AGENT BRIDGE</span></div>) : <div className="empty-state">No hay eventos recientes en el nodo.</div>}</div>;
  return <div className="event-list">{demoEvents.map((event) => <div className="event-row" key={event.time}><time>{event.time}</time><i className={event.tone}/><div><strong>{event.kind}</strong><span>{event.detail}</span></div><span className="event-origin">REGISTRO DOCUMENTAL</span></div>)}</div>;
}
function Capability({icon,title,text}:{icon:ReactNode;title:string;text:string}) {
  return <div className="capability"><div>{icon}</div><strong>{title}</strong><span>{text}</span></div>;
}
