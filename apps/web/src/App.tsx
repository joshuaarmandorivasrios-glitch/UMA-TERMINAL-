import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import TerminalView from "./TerminalView";
import {
  Activity, Bot, Boxes, CheckCircle2, ChevronDown, CircleHelp, Command, CloudUpload,
  Cpu, FileCode2, FileText, Folder, FolderGit2, Gauge, GitBranch, HardDrive,
  LayoutDashboard, Menu, Monitor, Network, Plus, Radio, RefreshCw, Search,
  Settings2, ShieldCheck, Smartphone, TerminalSquare, Wifi, X, PanelLeftClose,
  PanelBottomClose, Sparkles, Clock3, Zap, LockKeyhole, Code2
} from "lucide-react";

type Section = "overview" | "workspace" | "projects" | "git" | "agents" | "terminal" | "activity" | "security";
const nav: { id: Section; label: string; icon: typeof LayoutDashboard; group: string }[] = [
  { id: "overview", label: "Resumen", icon: LayoutDashboard, group: "PLATAFORMA" },
  { id: "workspace", label: "Espacio de código", icon: Code2, group: "PLATAFORMA" },
  { id: "projects", label: "Proyectos", icon: FolderGit2, group: "PLATAFORMA" },
  { id: "git", label: "Git / GitHub", icon: GitBranch, group: "PLATAFORMA" },
  { id: "agents", label: "Agentes", icon: Bot, group: "AUTOMATIZACIÓN" },
  { id: "terminal", label: "Terminal", icon: TerminalSquare, group: "AUTOMATIZACIÓN" },
  { id: "activity", label: "Actividad", icon: Activity, group: "SISTEMA" },
  { id: "security", label: "Seguridad", icon: ShieldCheck, group: "SISTEMA" }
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
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : "Error al leer el archivo.");
    } finally {
      setWorkspaceLoading(false);
    }
  }

  const title = nav.find((item) => item.id === section)?.label ?? "Resumen";
  const time = useMemo(() => clock.toLocaleTimeString("es-HN", { hour: "2-digit", minute: "2-digit" }), [clock]);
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
                <div className="project-list">{projects.slice(0, 4).map((p) => <div className="project-row" key={p.id}><div className="project-icon teal"><Boxes size={18}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.location}</span><code>{p.active ? "Proyecto activo" : "Espacio registrado"}</code></div><span className="status-pill">{p.active ? "Activo" : "Registrado"}</span></div>)}{!projects.length && <div className="empty-state">Aún no hay proyectos registrados en este dispositivo.</div>}</div>
              </section>
              <section className="panel health-panel">
                <div className="panel-head"><div><h2>Estado de plataforma</h2><p>Estado conocido de los componentes</p></div><Gauge size={18} className="muted-icon"/></div>
                <div className="health-list">
                  <HealthRow label="Núcleo local" value="Validado en Termux" tone="good"/>
                  <HealthRow label="Agent Bridge" value={bridgeStatus.connected ? "Conectado en local" : "Desconectado"} tone={bridgeStatus.connected ? "good" : "warn"}/>
                  <HealthRow label="Relay local" value="Experimental" tone="warn"/>
                  <HealthRow label="Consola web" value="API local solo lectura" tone="good"/>
                  <HealthRow label="ChatGPT Companion" value="Pendiente" tone="muted"/>
                </div>
              </section>
            </div>
            <section className="panel activity-panel"><div className="panel-head"><div><h2>Últimos hitos</h2><p>Registro documental; no es telemetría en vivo</p></div><button className="text-btn" onClick={() => openSection("activity")}>Ver actividad <span>↗</span></button></div><EventList events={liveEvents} connected={bridgeStatus.connected}/></section>
          </>}

          {section === "workspace" && <section className="ide-shell">
            <div className="ide-toolbar"><div className="ide-breadcrumb"><Folder size={15}/> {activeProject ? activeProject.name.toUpperCase() : "SIN PROYECTO"} <span>/</span> <strong>{workspaceFile?.path ?? workspacePath}</strong></div><div className="ide-actions"><span className="readonly-pill"><LockKeyhole size={12}/> SOLO LECTURA</span><button className="icon-btn" onClick={() => setTreeOpen(!treeOpen)} title="Mostrar u ocultar explorador"><PanelLeftClose size={16}/></button><button className="icon-btn" onClick={() => setTerminalOpen(!terminalOpen)} title="Mostrar u ocultar terminal"><PanelBottomClose size={16}/></button></div></div>
            <div className="ide-main">
              {treeOpen && <aside className="file-tree"><div className="tree-title">EXPLORADOR <button className="tree-refresh" onClick={refresh} aria-label="Actualizar archivos"><RefreshCw size={12}/></button></div><div className="tree-root"><Folder size={14}/> {activeProject ? activeProject.name.toUpperCase() : "SIN PROYECTO"}</div>
                {activeProject ? <>
                  {workspacePath !== "." && <button className="file-item" onClick={() => { setWorkspacePath(workspacePath.split("/").slice(0,-1).join("/") || "."); setWorkspaceFile(null); }}>↰ ..</button>}
                  {workspaceEntries.map((entry) => <button key={entry.name} className={`file-item ${workspaceFile?.path === (workspacePath === "." ? entry.name : workspacePath + "/" + entry.name) ? "selected" : ""}`} onClick={() => entry.type === "directory" ? (setWorkspacePath(workspacePath === "." ? entry.name : workspacePath + "/" + entry.name), setWorkspaceFile(null)) : void openWorkspaceFile(entry)}>{entry.type === "directory" ? <Folder size={14}/> : <FileCode2 size={14}/>}<span>{entry.name}</span></button>)}
                  <div className="tree-foot">{workspaceLoading ? "CARGANDO…" : workspaceEntries.length + " ELEMENTOS · SOLO LECTURA"}</div>
                </> : <div className="empty-state">{projectsLoading ? "Cargando proyectos…" : "Registra una carpeta desde Termux para explorar sus archivos reales."}</div>}
              </aside>}
              <div className="editor-area">
                <div className="editor-tabs"><div className="editor-tab"><FileCode2 size={13}/>{workspaceFile?.path ?? "Sin archivo seleccionado"}<span>SOLO LECTURA</span></div><div className="editor-switch"><button className={editorTab === "code" ? "active" : ""} onClick={() => setEditorTab("code")}>Código</button><button className={editorTab === "preview" ? "active" : ""} onClick={() => setEditorTab("preview")}>Detalles</button></div></div>
                {workspaceError && <div className="workspace-error">{workspaceError}</div>}
                {editorTab === "code" ? <div className="code-view"><div className="line-numbers">{(workspaceFile?.content ?? "").split("\n").map((_, i) => <span key={i}>{i + 1}</span>)}</div><pre><code>{workspaceFile?.content ?? ""}</code></pre></div> : <div className="file-details"><div className="file-detail-icon"><FileCode2 size={26}/></div><h3>{workspaceFile?.path ?? "Sin archivo seleccionado"}</h3><p>{workspaceFile ? "Archivo real del proyecto seleccionado. Vista de solo lectura." : "Selecciona un archivo de un proyecto registrado para visualizarlo."}</p><div><span>Tamaño</span><b>{workspaceFile ? workspaceFile.size + " bytes" : "—"}</b></div><div><span>SHA-256</span><b>{workspaceFile ? workspaceFile.sha256.slice(0,16) + "…" : "—"}</b></div><div><span>Acceso</span><b>Solo lectura</b></div></div>}
                <div className="editor-status"><span><GitBranch size={12}/> {activeProject ? activeProject.name : "SIN PROYECTO"}</span><span>UTF-8</span><span>LF</span><span>{workspaceFile ? "ARCHIVO REAL" : "SIN ARCHIVO"}</span></div>
              </div>
            </div>
            {terminalOpen && <div className="ide-terminal"><div className="terminal-heading"><div><TerminalSquare size={14}/> TERMINAL DEL OPERADOR</div><button className="text-btn" onClick={() => openSection("terminal")}>Abrir terminal completa ↗</button><button className="icon-btn" onClick={() => setTerminalOpen(false)} aria-label="Ocultar terminal"><X size={14}/></button></div><div className="terminal-preview"><p><b>uma@workspace</b><span>:</span>~$ <em>status</em></p><div>Núcleo local: <i>{bridgeStatus.connected ? "conectado" : "desconectado"}</i></div><div>Lectura de archivos: <i>{bridgeStatus.connected ? "activa · solo lectura" : "modo demostración"}</i></div><div>Escritura y shell web: <i>deshabilitadas</i></div></div></div>}
            <div className="ide-disclaimer"><CircleHelp size={14}/> {activeProject ? "Archivos reales de " + activeProject.name + ". Se excluyen rutas protegidas, enlaces simbólicos y archivos mayores de 256 KiB. El navegador solo tiene lectura." : "No hay proyecto activo. Registra una carpeta desde Termux y vuelve a cargar la consola."}</div>
          </section>}

          {section === "projects" && <section className="panel full-panel"><div className="panel-head"><div><h2>Espacios de trabajo</h2><p>Proyectos registrados localmente, cada uno con su propia raíz de archivos.</p></div><span className="status-pill">{projects.length} registrados</span></div>
            <div className="project-search"><Search size={15}/><input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Buscar proyecto o ubicación…"/></div>
            {projectsError && <div className="workspace-error">{projectsError}</div>}
            {projectsLoading ? <div className="empty-state">Consultando el registro local…</div> : filteredProjects.map((p) => <div className="project-row expanded" key={p.id}><div className="project-icon teal"><FolderGit2 size={19}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.location}</span><code>{p.id}</code></div><button className={p.active ? "status-pill" : "project-select"} onClick={() => void activateProject(p)}>{p.active ? "ACTIVO" : "Abrir proyecto"}</button></div>)}
            {!projectsLoading && filteredProjects.length === 0 && <div className="empty-state">{projects.length ? "No hay proyectos que coincidan con la búsqueda." : "No hay proyectos registrados. Usa el comando de Termux mostrado abajo."}</div>}
            <div className="notice"><FolderGit2 size={17}/><span>Para registrar un proyecto, usa en Termux: <code>bash uma.sh projects add "Nombre" "/ruta/de/la/carpeta"</code>. La web no puede añadir rutas arbitrarias; solo puede seleccionar proyectos registrados por el operador.</span></div>
            <div className="notice"><ShieldCheck size={17}/><span>El explorador es de solo lectura. Se bloquean rutas secretas, enlaces simbólicos, archivos binarios y archivos superiores a 256 KiB.</span></div><div className="notice"><CircleHelp size={17}/><span>Importante: el Agent Bridge sigue limitado a la carpeta que se indicó al iniciarlo. Cambiar el proyecto aquí cambia el explorador y la carpeta inicial de nuevas terminales; no amplía automáticamente los permisos del agente.</span></div>
          </section>}          {section === "git" && <GitPanel projectId={activeProjectId} projectName={activeProject?.name || ""} refreshKey={refreshKey}/>}

          {section === "agents" && <section className="panel full-panel"><div className="panel-head"><div><h2>Centro de agentes</h2><p>Agentes independientes con capacidades y permisos explícitos.</p></div><span className="status-pill">1 perfil de referencia</span></div><div className="agent-card"><div className="agent-avatar"><Bot size={23}/></div><div className="agent-info"><strong>UMA Agent Runtime</strong><span>Motor experimental v4 · ejecución local</span><div className="tag-row"><i>LECTURA</i><i>ESCRITURA CON APROBACIÓN</i><i>PROCESOS CONTROLADOS</i></div></div><span className={bridgeStatus.connected ? "online-label" : "offline-label"}>{bridgeStatus.connected ? "CONECTADO" : "NO VINCULADO"}</span></div><div className="capability-grid"><Capability icon={<FileText/>} title="Archivos" text="Listar, leer, buscar y modificar con controles locales."/><Capability icon={<TerminalSquare/>} title="Procesos" text="Ejecución local acotada; no es un sandbox."/><Capability icon={<ShieldCheck/>} title="Aprobaciones" text="Las operaciones sensibles requieren aprobación local."/></div><div className="notice"><CircleHelp size={17}/> {bridgeStatus.connected ? "Conexión real de solo lectura activa. La consola no puede aprobar operaciones ni ejecutar comandos." : bridgeError}</div><div className="live-job-list"><h3>Trabajos recientes del dispositivo</h3>{bridgeStatus.connected && liveJobs.length ? liveJobs.map((job) => <div className="live-job" key={job.id}><div><strong>{job.title}</strong><small>{job.completed_count}/{job.step_count} pasos · {job.id.slice(0, 10)}</small></div><span className={job.approval_required ? "job-waiting" : "job-status"}>{job.approval_required ? "REQUIERE APROBACIÓN" : job.status.toUpperCase()}</span></div>) : <p>{bridgeStatus.connected ? "No hay trabajos recientes." : "Los trabajos aparecerán aquí cuando el puente local esté conectado."}</p>}</div></section>}

          {section === "terminal" && <TerminalView projectId={activeProjectId || undefined} onExit={() => openSection("overview")}/>}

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
  workspace: "Explora archivos reales de cualquiera de tus proyectos registrados, sin mezclarlos.",
  projects: "Registra y cambia entre espacios de trabajo locales independientes.",
  git: "Consulta ramas, cambios, diferencias e historial de tus repositorios locales.",
  agents: "Consulta las capacidades del motor local y sus límites de seguridad.",
  terminal: "Terminal local interactiva a pantalla completa. Los comandos se ejecutan en este dispositivo.",
  activity: "Historial de validaciones, operaciones y eventos de la plataforma.",
  security: "Permisos, aprobaciones y protección de tus dispositivos."
};

type GitChange = { code: string; path: string };
type GitStatus = { branch: string; ahead: number; behind: number; clean: boolean; changes: GitChange[]; change_count: number };
type GitCommit = { hash: string; message: string; time: number };

function GitPanel({projectId, projectName, refreshKey}:{projectId:string;projectName:string;refreshKey:number}) {
  const [status, setStatus] = useState<GitStatus | null>(null);
  const [branches, setBranches] = useState<{local:string[];remote:string[]}>({local:[],remote:[]});
  const [commits, setCommits] = useState<GitCommit[]>([]);
  const [selectedPath, setSelectedPath] = useState("");
  const [diff, setDiff] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const load = async () => {
    if (!projectId) { setStatus(null); setError("Registra y selecciona un proyecto para consultar Git."); return; }
    setLoading(true);
    try {
      const query = "?project_id=" + encodeURIComponent(projectId);
      const [a,b,c] = await Promise.all([
        fetch("/api/git/status"+query,{cache:"no-store"}),
        fetch("/api/git/branches"+query,{cache:"no-store"}),
        fetch("/api/git/history"+query,{cache:"no-store"})
      ]);
      if (!a.ok || !b.ok || !c.ok) throw new Error("Este proyecto no es un repositorio Git válido o no está disponible.");
      const [state, branchData, history] = await Promise.all([a.json(),b.json(),c.json()]);
      setStatus(state); setBranches(branchData); setCommits(history.commits || []);
      setError("");
    } catch (reason) {
      setStatus(null);
      setError(reason instanceof Error ? reason.message : "No se pudo consultar Git.");
    } finally { setLoading(false); }
  };
  useEffect(() => { void load(); }, [projectId, refreshKey]);
  const openDiff = async (path:string) => {
    setSelectedPath(path); setDiff("");
    try {
      const query = "?project_id="+encodeURIComponent(projectId)+"&path="+encodeURIComponent(path);
      const response = await fetch("/api/git/diff"+query,{cache:"no-store"});
      if (!response.ok) throw new Error("No se pudo abrir esta diferencia.");
      const data = await response.json(); setDiff(data.diff || "(Sin diferencias de texto; puede ser un archivo nuevo o binario.)");
    } catch (reason) { setDiff(reason instanceof Error ? reason.message : "Error al consultar diff."); }
  };
  return <section className="panel full-panel">
    <div className="panel-head"><div><h2>Git / GitHub</h2><p>{projectName || "Sin proyecto seleccionado"} · consulta local del repositorio</p></div><button className="text-btn" onClick={() => void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
    {error && <div className="workspace-error">{error}</div>}
    {status && <>
      <div className="stats-grid">
        <Stat icon={<GitBranch/>} label="Rama actual" value={status.branch} note={branches.local.length+" ramas locales"} tone="teal"/>
        <Stat icon={<CheckCircle2/>} label="Árbol de trabajo" value={status.clean?"LIMPIO":"CAMBIOS"} note={status.change_count+" archivos modificados"} tone={status.clean?"green":"amber"}/>
        <Stat icon={<CloudUpload/>} label="Sincronización" value={status.ahead+"/"+status.behind} note="adelante / detrás de origin" tone="indigo"/>
      </div>
      <div className="overview-grid">
        <section className="panel"><div className="panel-head"><div><h2>Cambios detectados</h2><p>Estado Git · sin contenido sensible</p></div></div>
          {status.changes.length ? status.changes.map((item,index)=><button className="file-item" key={item.path+index} onClick={()=>void openDiff(item.path)}><FileText size={14}/><span>{item.code} · {item.path}</span></button>) : <div className="empty-state">No hay cambios pendientes en el repositorio.</div>}
          {selectedPath && <><div className="tree-title">DIFF · {selectedPath}</div><pre className="code-view" style={{maxHeight:320,overflow:"auto",whiteSpace:"pre-wrap"}}>{diff || "Cargando diferencia…"}</pre></>}
        </section>
        <section className="panel"><div className="panel-head"><div><h2>Ramas</h2><p>Locales y remotas</p></div></div>
          <strong>LOCALES</strong>{branches.local.map(name=><div className="project-row" key={name}><GitBranch size={14}/><span>{name}</span>{name===status.branch&&<span className="status-pill">ACTIVA</span>}</div>)}
          <strong>REMOTAS</strong>{branches.remote.map(name=><div className="project-row" key={name}><GitBranch size={14}/><span>{name}</span></div>)}
        </section>
      </div>
      <section className="panel"><div className="panel-head"><div><h2>Historial reciente</h2><p>Últimos commits locales</p></div></div>
        {commits.map(item=><div className="project-row" key={item.hash}><code>{item.hash}</code><span>{item.message}</span><time>{new Date(item.time*1000).toLocaleDateString("es-HN")}</time></div>)}
        {!commits.length&&<div className="empty-state">Todavía no hay commits.</div>}
      </section>
    </>}
    <div className="notice"><ShieldCheck size={16}/><span>La consola solo consulta Git. Preparar archivos, crear commits, cambiar ramas, descargar cambios y publicar al remoto se hace desde Termux con confirmación explícita. No se ejecutan operaciones Git al abrir esta pantalla.</span></div>
    <div className="notice"><TerminalSquare size={16}/><span>CLI: <code>bash uma.sh git status ID</code> · <code>branches ID</code> · <code>diff ID archivo</code> · <code>history ID</code> · <code>stage ID archivo</code> · <code>commit ID mensaje</code> · <code>pull ID</code> · <code>push ID</code>.</span></div>
  </section>;
}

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
