import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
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

const demoProjects = [
  { name: "UMA", detail: "Plataforma de operaciones", branch: "feat/uma-hybrid-platform-foundation", status: "En desarrollo", color: "teal" },
  { name: "NOVA-ALERT-1", detail: "Inteligencia artificial propia", branch: "Repositorio independiente", status: "Separado", color: "indigo" },
  { name: "RIW 3D Studio", detail: "Entorno creativo 3D", branch: "Proyecto independiente", status: "Separado", color: "cyan" }
];

const codeFiles = [
  { name: "README.md", icon: "text", path: "UMA / README.md", language: "markdown", code: "# UMA — Operations Platform\n\nPlataforma local y multiplataforma para administrar proyectos, terminales y agentes.\n\n## Arquitectura\n- Core local: procesos, archivos, permisos y trabajos.\n- Relay: transporte autenticado entre consola y nodos.\n- Web: panel de control y observabilidad.\n\n## Estado\nLa interfaz de trabajo está en evolución. La ejecución real permanece en el dispositivo local." },
  { name: "agent_runtime.py", icon: "code", path: "UMA / agent_runtime.py", language: "python", code: "class AgentRuntime:\n    \"\"\"Ejecutor local de trabajos UMA.\"\"\"\n\n    def __init__(self, workspace, state_dir):\n        self.workspace = workspace\n        self.state_dir = state_dir\n        self.events = []\n\n    def validate_step(self, step):\n        # Cada operación se valida antes de ejecutarse.\n        if not isinstance(step, dict):\n            raise ValueError(\"Paso inválido\")\n        return step.get(\"op\") in ALLOWED_OPS\n\n    def submit(self, job):\n        # Las operaciones sensibles esperan aprobación local.\n        return self.queue_job(job)" },
  { name: "uma_relay.py", icon: "code", path: "UMA / relay / uma_relay.py", language: "python", code: "class RelayStore:\n    \"\"\"Cola autenticada; el relay no ejecuta comandos.\"\"\"\n\n    def queue(self, device_id, payload):\n        self.validate_payload(payload)\n        command_id = secrets.token_hex(12)\n        self.db.execute(\n            \"INSERT INTO commands(id, device_id, payload, status)\"\n            \" VALUES(?,?,?,?)\",\n            (command_id, device_id, safe_json(payload), \"queued\"),\n        )\n        return {\"id\": command_id, \"status\": \"queued\"}" },
  { name: "HYBRID_ARCHITECTURE.md", icon: "text", path: "UMA / docs / HYBRID_ARCHITECTURE.md", language: "markdown", code: "# Arquitectura híbrida\n\n## Plano de ejecución\nEl core se ejecuta en el dispositivo del usuario.\n\n## Plano de control\nLa consola consulta el relay autenticado.\n\n## Seguridad\n- Tokens separados por rol.\n- Aprobaciones ligadas a la operación exacta.\n- Revocación y auditoría.\n- Sin puertos locales expuestos." }
];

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
  const [activeFile, setActiveFile] = useState(codeFiles[1].name);
  const [editorTab, setEditorTab] = useState<"code" | "preview">("code");
  const [filter, setFilter] = useState("");
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("Vista de demostración: no hay un nodo conectado a esta consola.");
  const [noticeVisible, setNoticeVisible] = useState(true);

  useEffect(() => {
    const timer = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const title = nav.find((item) => item.id === section)?.label ?? "Resumen";
  const time = useMemo(() => clock.toLocaleTimeString("es-HN", { hour: "2-digit", minute: "2-digit" }), [clock]);
  const selectedFile = codeFiles.find((file) => file.name === activeFile) ?? codeFiles[0];
  const filteredProjects = demoProjects.filter((p) => (p.name + p.detail + p.branch).toLowerCase().includes(filter.toLowerCase()));

  function refresh() {
    setLastSync(new Date());
    setNotice("Vista actualizada. Los datos siguen siendo demostrativos; el relay no está conectado a esta consola.");
    setNoticeVisible(true);
  }

  function openSection(next: Section) {
    setSection(next);
    setMenuOpen(false);
  }

  return (
    <div className="shell">
      <aside className={\`sidebar \${menuOpen ? "open" : ""}\`}>
        <div className="brand">
          <div className="brand-mark"><Command size={21} /></div>
          <div><strong>UMA</strong><span>OPERATIONS STUDIO</span></div>
          <button className="icon-btn mobile-close" onClick={() => setMenuOpen(false)} aria-label="Cerrar menú"><X size={18}/></button>
        </div>
        <div className="workspace-label">ESPACIO DE TRABAJO</div>
        <button className="workspace-switch"><span className="workspace-dot"/> Personal <ChevronDown size={15}/></button>
        {["PLATAFORMA", "AUTOMATIZACIÓN", "SISTEMA"].map((group) => (
          <div className="nav-group" key={group}>
            <div className="nav-label">{group}</div>
            <nav>{nav.filter((item) => item.group === group).map(({ id, label, icon: Icon }) => (
              <button key={id} className={\`nav-item \${section === id ? "active" : ""}\`} onClick={() => openSection(id)}>
                <Icon size={17}/><span>{label}</span>
                {id === "agents" && <i className="nav-count">01</i>}
              </button>
            ))}</nav>
          </div>
        ))}
        <div className="sidebar-bottom">
          <div className="node-card">
            <div className="node-head"><span className="pulse-dot amber"/> NODO LOCAL</div>
            <strong>Esperando conexión</strong>
            <small>Relay no vinculado a esta interfaz</small>
            <div className="node-footer"><span>Android / Desktop</span><span className="offline">OFFLINE</span></div>
          </div>
          <div className="user-row"><div className="avatar">A</div><div><strong>Administrador</strong><small>Control del dispositivo</small></div><ChevronDown size={15}/></div>
        </div>
      </aside>

      {menuOpen && <button className="scrim" onClick={() => setMenuOpen(false)} aria-label="Cerrar menú"/>}
      <main className="main">
        <header className="topbar">
          <div className="crumb"><button className="icon-btn menu-toggle" onClick={() => setMenuOpen(true)} aria-label="Abrir menú"><Menu size={20}/></button><span>UMA</span><b>/</b><strong>{title}</strong></div>
          <div className="top-actions"><div className="connection"><span className="pulse-dot amber"/> PREVIEW LOCAL</div><button className="icon-btn" onClick={refresh} title="Actualizar vista"><RefreshCw size={17}/></button><div className="clock">{time}</div></div>
        </header>

        <div className="content">
          <div className="page-heading">
            <div><div className="eyebrow">UMA OPERATIONS PLATFORM <span>•</span> WORKSPACE PREVIEW</div><h1>{section === "overview" ? "Tu centro de operaciones" : title}</h1><p>{descriptions[section]}</p></div>
            <button className="primary-btn" onClick={() => openSection("workspace")}><Code2 size={16}/> Abrir espacio de código</button>
          </div>

          {noticeVisible && <div className="notice-banner"><div className="notice-symbol"><Radio size={16}/></div><div><strong>Modo de demostración controlado</strong><span>{notice}</span></div><button className="icon-btn" onClick={() => setNoticeVisible(false)} aria-label="Cerrar aviso"><X size={16}/></button></div>}

          {section === "overview" && <>
            <div className="stats-grid">
              <Stat icon={<FolderGit2/>} label="Proyectos" value="03" note="Espacios independientes" tone="teal"/>
              <Stat icon={<Bot/>} label="Agentes" value="01" note="Runtime local experimental" tone="indigo"/>
              <Stat icon={<Activity/>} label="Pruebas locales" value="32/32" note="Última validación Termux" tone="green"/>
              <Stat icon={<ShieldCheck/>} label="Protección" value="ACTIVA" note="Aprobaciones locales" tone="amber"/>
            </div>
            <div className="overview-grid">
              <section className="panel project-panel">
                <div className="panel-head"><div><h2>Proyectos recientes</h2><p>Repositorios y espacios independientes</p></div><button className="text-btn" onClick={() => openSection("projects")}>Explorar <span>↗</span></button></div>
                <div className="project-list">{demoProjects.map((p) => <div className="project-row" key={p.name}><div className={\`project-icon \${p.color}\`}><Boxes size={18}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.detail}</span><code>{p.branch}</code></div><span className="status-pill">{p.status}</span></div>)}</div>
              </section>
              <section className="panel health-panel">
                <div className="panel-head"><div><h2>Estado de plataforma</h2><p>Estado conocido de los componentes</p></div><Gauge size={18} className="muted-icon"/></div>
                <div className="health-list">
                  <HealthRow label="Núcleo local" value="Validado en Termux" tone="good"/>
                  <HealthRow label="Agent Bridge" value="Pruebas aprobadas" tone="good"/>
                  <HealthRow label="Relay local" value="Experimental" tone="warn"/>
                  <HealthRow label="Consola web" value="Vista previa" tone="info"/>
                  <HealthRow label="ChatGPT Companion" value="Pendiente" tone="muted"/>
                </div>
              </section>
            </div>
            <section className="panel activity-panel"><div className="panel-head"><div><h2>Últimos hitos</h2><p>Registro documental; no es telemetría en vivo</p></div><button className="text-btn" onClick={() => openSection("activity")}>Ver actividad <span>↗</span></button></div><EventList/></section>
          </>}

          {section === "workspace" && <section className="ide-shell">
            <div className="ide-toolbar"><div className="ide-breadcrumb"><Folder size={15}/> UMA <span>/</span> <strong>{selectedFile.path.split(" / ").slice(1).join(" / ")}</strong></div><div className="ide-actions"><span className="readonly-pill"><LockKeyhole size={12}/> SOLO LECTURA · PREVIEW</span><button className="icon-btn" onClick={() => setTreeOpen(!treeOpen)} title="Mostrar u ocultar explorador"><PanelLeftClose size={16}/></button><button className="icon-btn" onClick={() => setTerminalOpen(!terminalOpen)} title="Mostrar u ocultar terminal"><PanelBottomClose size={16}/></button></div></div>
            <div className="ide-main">
              {treeOpen && <aside className="file-tree"><div className="tree-title">EXPLORADOR <Search size={13}/></div><div className="tree-root"><ChevronDown size={13}/> <Folder size={14}/> UMA</div>{codeFiles.map((file) => <button key={file.name} className={\`file-item \${activeFile === file.name ? "selected" : ""}\`} onClick={() => setActiveFile(file.name)}>{file.icon === "code" ? <FileCode2 size={14}/> : <FileText size={14}/>}<span>{file.name}</span></button>)}<div className="tree-foot">4 ARCHIVOS DE MUESTRA</div></aside>}
              <div className="editor-area">
                <div className="editor-tabs"><div className="editor-tab"><FileCode2 size={13}/>{selectedFile.name}<span>×</span></div><div className="editor-switch"><button className={editorTab === "code" ? "active" : ""} onClick={() => setEditorTab("code")}>Código</button><button className={editorTab === "preview" ? "active" : ""} onClick={() => setEditorTab("preview")}>Detalles</button></div></div>
                {editorTab === "code" ? <div className="code-view"><div className="line-numbers">{selectedFile.code.split("\n").map((_, i) => <span key={i}>{i + 1}</span>)}</div><pre><code>{selectedFile.code}</code></pre></div> : <div className="file-details"><div className="file-detail-icon"><FileCode2 size={26}/></div><h3>{selectedFile.name}</h3><p>Archivo de muestra para visualizar la experiencia del editor UMA.</p><div><span>Lenguaje</span><b>{selectedFile.language}</b></div><div><span>Ruta</span><b>{selectedFile.path}</b></div><div><span>Acceso</span><b>Solo lectura · datos estáticos</b></div></div>}
                <div className="editor-status"><span><GitBranch size={12}/> feat/uma-hybrid-platform-foundation</span><span>{selectedFile.language.toUpperCase()}</span><span>UTF-8</span><span>LF</span><span>Vista previa</span></div>
              </div>
            </div>
            {terminalOpen && <div className="ide-terminal"><div className="terminal-heading"><div><TerminalSquare size={14}/> TERMINAL INTEGRADA</div><span>NO CONECTADA</span><button className="icon-btn" onClick={() => setTerminalOpen(false)} aria-label="Ocultar terminal"><X size={14}/></button></div><div className="terminal-preview"><p><b>uma@workspace</b><span>:</span>~$ <em>status</em></p><div>Núcleo local: <i>validado en Termux</i></div><div>Relay: <i>experimental · no vinculado</i></div><div>Shell web: <i>deshabilitada por seguridad</i></div><p className="terminal-prompt"><b>uma@workspace</b><span>:</span>~$ <u/></p></div></div>}
            <div className="ide-disclaimer"><CircleHelp size={14}/> El editor muestra fragmentos de referencia; todavía no lee ni modifica los archivos de tu teléfono. La terminal web no ejecuta comandos.</div>
          </section>}

          {section === "projects" && <section className="panel full-panel"><div className="panel-head"><div><h2>Espacios de trabajo</h2><p>Proyectos separados, con repositorios y permisos independientes.</p></div><span className="status-pill">3 referencias</span></div><div className="project-search"><Search size={15}/><input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Buscar proyecto, descripción o rama…"/></div>{filteredProjects.map(p => <div className="project-row expanded" key={p.name}><div className={\`project-icon \${p.color}\`}><FolderGit2 size={19}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.detail}</span><code>{p.branch}</code></div><span className="status-pill">{p.status}</span></div>)}{filteredProjects.length === 0 && <div className="empty-state">No hay proyectos que coincidan con la búsqueda.</div>}</section>}

          {section === "agents" && <section className="panel full-panel"><div className="panel-head"><div><h2>Centro de agentes</h2><p>Agentes independientes con capacidades y permisos explícitos.</p></div><span className="status-pill">1 perfil de referencia</span></div><div className="agent-card"><div className="agent-avatar"><Bot size={23}/></div><div className="agent-info"><strong>UMA Agent Runtime</strong><span>Motor experimental v4 · ejecución local</span><div className="tag-row"><i>LECTURA</i><i>ESCRITURA CON APROBACIÓN</i><i>PROCESOS CONTROLADOS</i></div></div><span className="offline-label">NO VINCULADO</span></div><div className="capability-grid"><Capability icon={<FileText/>} title="Archivos" text="Listar, leer, buscar y modificar con controles locales."/><Capability icon={<TerminalSquare/>} title="Procesos" text="Ejecución local acotada; no es un sandbox."/><Capability icon={<ShieldCheck/>} title="Aprobaciones" text="Las operaciones sensibles requieren aprobación local."/></div><div className="notice"><CircleHelp size={17}/> Este panel todavía no consume el estado del Agent Bridge. No envía trabajos al teléfono.</div></section>}

          {section === "terminal" && <section className="terminal-page"><div className="terminal-page-head"><div><h2>Terminal de dispositivo</h2><p>La ejecución ocurre en tu Android o computadora, nunca en el navegador.</p></div><span className="offline-label">NODO DESCONECTADO</span></div><div className="terminal-window"><div className="terminal-top"><div><i/><i/><i/></div><span>uma-shell · local node</span><span className="terminal-readonly">SIN SESIÓN</span></div><div className="terminal-body"><p className="terminal-muted">UMA Shell · vista informativa</p><p><b>uma@device</b>:<span>~</span>$ <em>uma status</em></p><div className="terminal-output">Núcleo local: <span>validado</span><br/>Agent Bridge: <span>experimental</span><br/>Relay remoto: <span>no configurado</span><br/>Sesión PTY web: <span>no disponible</span><br/>Ejecución desde navegador: <span>deshabilitada</span></div><p><b>uma@device</b>:<span>~</span>$ <i className="cursor"/></p></div></div><div className="notice warning"><ShieldCheck size={16}/> La conexión de terminal requiere un canal autenticado, aislamiento de procesos y aprobación local. Esta vista no es una shell ejecutable.</div></section>}

          {section === "activity" && <section className="panel full-panel"><div className="panel-head"><div><h2>Actividad y auditoría</h2><p>Hitos de desarrollo documentados; la fuente de eventos en vivo aún no está conectada.</p></div><span className="readonly-pill">DATOS DOCUMENTALES</span></div><EventList/></section>}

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
  terminal: "Estado de la terminal y de los nodos que ejecutan el trabajo local.",
  activity: "Historial de validaciones, operaciones y eventos de la plataforma.",
  security: "Permisos, aprobaciones y protección de tus dispositivos."
};

function Stat({icon,label,value,note,tone}:{icon:ReactNode;label:string;value:string;note:string;tone:string}) {
  return <div className="stat-card"><div className={\`stat-icon \${tone}\`}>{icon}</div><div className="stat-copy"><span>{label}</span><strong>{value}</strong><small>{note}</small></div></div>;
}
function HealthRow({label,value,tone}:{label:string;value:string;tone:string}) {
  return <div className="health-row"><span><i className={tone}/>{label}</span><b>{value}</b></div>;
}
function EventList() {
  return <div className="event-list">{demoEvents.map((event) => <div className="event-row" key={event.time}><time>{event.time}</time><i className={event.tone}/><div><strong>{event.kind}</strong><span>{event.detail}</span></div><span className="event-origin">REGISTRO LOCAL</span></div>)}</div>;
}
function Capability({icon,title,text}:{icon:ReactNode;title:string;text:string}) {
  return <div className="capability"><div>{icon}</div><strong>{title}</strong><span>{text}</span></div>;
}
