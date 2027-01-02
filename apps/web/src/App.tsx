import { Component, useEffect, useMemo, useState } from "react";
import type { ErrorInfo, ReactNode } from "react";
import TerminalView from "./TerminalView";
import {
  Activity, Bot, Boxes, Bug, CheckCircle2, ChevronDown, CircleHelp, Command, CloudUpload, Copy,
  Cpu, FileCode2, FileText, Folder, FolderGit2, Gauge, GitBranch, HardDrive,
  LayoutDashboard, Menu, Monitor, Network, Plus, Radio, RefreshCw, Search,
  Settings2, ShieldCheck, Smartphone, TerminalSquare, Wifi, X, PanelLeftClose,
  PanelBottomClose, Sparkles, Clock3, Zap, LockKeyhole, Code2
} from "lucide-react";

declare global {
  interface Window {
    UMA?: { requestApproval?: (jobId: string) => void; getLocalToken?: () => string };
  }
}

type Section = "overview" | "workspace" | "projects" | "git" | "tools" | "agents" | "jobs" | "terminal" | "activity" | "security" | "diagnostics";
const nav: { id: Section; label: string; icon: typeof LayoutDashboard; group: string }[] = [
  { id: "overview", label: "Resumen", icon: LayoutDashboard, group: "PLATAFORMA" },
  { id: "workspace", label: "Espacio de código", icon: Code2, group: "PLATAFORMA" },
  { id: "projects", label: "Proyectos", icon: FolderGit2, group: "PLATAFORMA" },
  { id: "git", label: "Git / GitHub", icon: GitBranch, group: "PLATAFORMA" },
  { id: "tools", label: "Herramientas", icon: Command, group: "PLATAFORMA" },
  { id: "agents", label: "Agentes", icon: Bot, group: "AUTOMATIZACIÓN" },
  { id: "jobs", label: "Trabajos", icon: Boxes, group: "AUTOMATIZACIÓN" },
  { id: "terminal", label: "Terminal", icon: TerminalSquare, group: "AUTOMATIZACIÓN" },
  { id: "activity", label: "Actividad", icon: Activity, group: "SISTEMA" },
  { id: "security", label: "Seguridad", icon: ShieldCheck, group: "SISTEMA" },
  { id: "diagnostics", label: "Diagnóstico", icon: Bug, group: "SISTEMA" }
];

type LiveJob = { id: string; title: string; status: string; created: number | null; updated: number | null; step_count: number; completed_count: number; approval_required: boolean };
type LiveEvent = { time: number | null; job_id: string; type: string; detail: { op?: string; index?: number; steps?: number } };
type WorkspaceEntry = { name: string; type: "file" | "directory"; size: number | null; modified: number | null; readable: boolean };
type Project = { id: string; name: string; location: string; created: number; active: boolean };
type WorkspaceFile = { path: string; content: string; size: number; sha256: string };
type WorkspaceVersion = { id: string; path: string; operation: "overwrite" | "delete"; created: number; size: number; sha256: string; integrity: "ok" | "failed" };
type WorkspaceRecoveryEntry = { id: string; path: string | null; operation: "overwrite" | "delete" | "legacy"; created: number; size: number; sha256: string; integrity: "ok" | "failed"; current_state: "present" | "deleted" | "unavailable" | "unassociated" };
type WorkspaceStorageHealth = { storage_available: boolean; indexed_blobs_current_project: number; missing_or_nonregular_indexed: number; orphan_regular_files: number; orphan_bytes: number; unsafe_entries: number; cleanup: string };
type WorkspaceRetentionPreview = {
  dry_run: boolean; deletion_enabled: boolean; candidate_count: number; candidate_bytes: number;
  protected_count: number; protected_bytes: number; candidates_truncated: boolean;
  candidates: Array<{id:string;path:string;operation:"overwrite"|"delete";created:number;age_days:number;size:number;sha256:string}>;
  excluded: {legacy_or_unassociated:number;missing_or_nonregular:number;integrity_failed:number;younger_than_threshold:number};
  policy: {keep_latest_per_path:number;older_than_days:number;cutoff_timestamp:number};
};
type HostTelemetry = { platform: string; architecture: string; cpu_count: number | null; load_average: number[] | null; memory: { total_bytes: number | null; available_bytes: number | null }; disk_home: { total_bytes: number | null; free_bytes: number | null }; uptime_seconds: number | null; sampled_at: number; source: string };

export default function App() {
  const [section, setSection] = useState<Section>("overview");
  const [menuOpen, setMenuOpen] = useState(false);
  const [treeOpen, setTreeOpen] = useState(true);
  const [terminalOpen, setTerminalOpen] = useState(true);
  const [clock, setClock] = useState(new Date());
  const [lastSync, setLastSync] = useState(new Date());
  const [refreshKey, setRefreshKey] = useState(0);
  const [bridgeStatus, setBridgeStatus] = useState<{ connected: boolean; name?: string; version?: string }>({ connected: false });
  const [consoleApiReachable, setConsoleApiReachable] = useState(false);
  const [hostTelemetry, setHostTelemetry] = useState<HostTelemetry | null>(null);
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
  const [workspaceDraft, setWorkspaceDraft] = useState("");
  const [workspaceDirty, setWorkspaceDirty] = useState(false);
  const [workspaceSaveMessage, setWorkspaceSaveMessage] = useState("");
  const [pendingWorkspaceJobId, setPendingWorkspaceJobId] = useState("");
  const [pendingWorkspacePath, setPendingWorkspacePath] = useState("");
  const [pendingWorkspaceProjectId, setPendingWorkspaceProjectId] = useState("");
  const [pendingWorkspaceAction, setPendingWorkspaceAction] = useState<"save" | "restore">("save");
  const [workspaceLoading, setWorkspaceLoading] = useState(false);
  const [workspaceError, setWorkspaceError] = useState("");
  const [workspaceHistory, setWorkspaceHistory] = useState<WorkspaceVersion[]>([]);
  const [workspaceHistoryLoading, setWorkspaceHistoryLoading] = useState(false);
  const [workspaceHistoryError, setWorkspaceHistoryError] = useState("");
  const [workspaceRecovery, setWorkspaceRecovery] = useState<WorkspaceRecoveryEntry[]>([]);
  const [workspaceRecoveryLoading, setWorkspaceRecoveryLoading] = useState(false);
  const [workspaceRecoveryError, setWorkspaceRecoveryError] = useState("");
  const [workspaceRecoveryOffset, setWorkspaceRecoveryOffset] = useState(0);
  const [workspaceRecoveryNext, setWorkspaceRecoveryNext] = useState<number | null>(null);
  const [workspaceRecoveryCount, setWorkspaceRecoveryCount] = useState(0);
  const [workspaceRecoveryHealth, setWorkspaceRecoveryHealth] = useState<WorkspaceStorageHealth | null>(null);
  const [workspaceRetentionPreview, setWorkspaceRetentionPreview] = useState<WorkspaceRetentionPreview | null>(null);
  const [workspaceRetentionLoading, setWorkspaceRetentionLoading] = useState(false);
  const [workspaceRetentionError, setWorkspaceRetentionError] = useState("");
  const [retentionKeepLatest, setRetentionKeepLatest] = useState(5);
  const [retentionOlderThanDays, setRetentionOlderThanDays] = useState(30);
  const [editorTab, setEditorTab] = useState<"code" | "preview">("code");
  const [filter, setFilter] = useState("");
  const [query, setQuery] = useState("");
  const [noticeVisible, setNoticeVisible] = useState(true);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const rawFetch = window.fetch.bind(window);
    const reportCooldown = new Map<string, number>();
    const localToken = window.UMA?.getLocalToken?.() || "";
    const report = (source: string, kind: string, message: string, stack = "", route = window.location.pathname) => {
      const key = [source, kind, route, message].join("|");
      const now = Date.now();
      const previous = reportCooldown.get(key) || 0;
      if (now - previous < 60000) return;
      reportCooldown.set(key, now);
      if (reportCooldown.size > 120) {
        for (const [entry, time] of reportCooldown) {
          if (now - time >= 60000) reportCooldown.delete(entry);
        }
        if (reportCooldown.size > 120) reportCooldown.delete(reportCooldown.keys().next().value!);
      }
      void rawFetch("/api/diagnostics/report", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...(localToken ? { "X-UMA-Local-Token": localToken } : {}) },
        body: JSON.stringify({ source, kind, message, stack, route })
      }).catch(() => undefined);
    };
    const trackedFetch: typeof window.fetch = async (input, init) => {
      const rawUrl = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      const method = (init?.method || (typeof input !== "string" && !(input instanceof URL) ? input.method : "GET")).toUpperCase();
      const isAppApi = rawUrl.startsWith("/api/") || rawUrl.startsWith(window.location.origin + "/api/");
      const isReport = rawUrl.includes("/api/diagnostics/report");
      const route = rawUrl.startsWith("http") ? new URL(rawUrl).pathname : rawUrl.split("?")[0];
      try {
        let requestInit = init;
        if (isAppApi && localToken) {
          const headers = new Headers(init?.headers || (typeof input !== "string" && !(input instanceof URL) ? input.headers : undefined));
          headers.set("X-UMA-Local-Token", localToken);
          requestInit = { ...init, headers };
        }
        const response = await rawFetch(input, requestInit);
        if (isAppApi && !isReport && !response.ok) {
          const failure = await response.clone().json().catch(() => ({})) as {diagnostic_id?:string;error?:string};
          // Los HTTP 5xx ya se registran en el backend y devuelven su ID.
          // Evita duplicar el mismo incidente desde el navegador.
          if (!failure.diagnostic_id) {
            const detail = failure.error ? " · " + String(failure.error).slice(0,180) : "";
            report("api", "HTTP_" + response.status, "Solicitud API fallida: " + method + " " + route + " · HTTP " + response.status + detail, "");
          }
        }
        return response;
      } catch (error) {
        if (isAppApi && !isReport) {
          report("api", "NetworkError", "No se pudo completar " + method + " " + route + ": " + (error instanceof Error ? error.message : String(error)), error instanceof Error ? error.stack || "" : "");
        }
        throw error;
      }
    };
    const onError = (event: Event) => {
      const target = event.target;
      if (target && target !== window && target instanceof Element) {
        const element = target as HTMLImageElement | HTMLScriptElement | HTMLLinkElement;
        const sourceUrl = "src" in element ? String(element.src || "") : "href" in element ? String(element.href || "") : "";
        const resourcePath = sourceUrl ? new URL(sourceUrl, window.location.href).pathname : window.location.pathname;
        report("resource", "ResourceLoadError", "No se pudo cargar un recurso de la interfaz: " + resourcePath, "");
        return;
      }
      if (event instanceof ErrorEvent) {
        report("browser", event.error?.name || "Error", event.message || "Error JavaScript no identificado", event.error?.stack || "");
      }
    };
    const onRejection = (event: PromiseRejectionEvent) => {
      const reason = event.reason;
      report("browser", reason instanceof Error ? reason.name : "UnhandledRejection",
        reason instanceof Error ? reason.message : String(reason), reason instanceof Error ? reason.stack || "" : "");
    };
    const originalConsoleError = console.error.bind(console);
    const onConsoleError = (...args: unknown[]) => {
      originalConsoleError(...args);
      const error = args.find((value): value is Error => value instanceof Error);
      if (error) report("console", error.name || "ConsoleError", error.message || "Error registrado en consola", error.stack || "");
    };
    window.fetch = trackedFetch;
    console.error = onConsoleError;
    window.addEventListener("error", onError, true);
    window.addEventListener("unhandledrejection", onRejection);
    return () => {
      if (window.fetch === trackedFetch) window.fetch = rawFetch;
      if (console.error === onConsoleError) console.error = originalConsoleError;
      window.removeEventListener("error", onError, true);
      window.removeEventListener("unhandledrejection", onRejection);
    };
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    let active = true;
    const loadTelemetry = async () => {
      try {
        const response = await fetch("/api/telemetry", { cache: "no-store" });
        if (!response.ok) throw new Error("telemetría local no disponible");
        const value = await response.json() as HostTelemetry;
        if (active && value && value.source === "local-host") setHostTelemetry(value);
      } catch {
        if (active) setHostTelemetry(null);
      }
    };
    void loadTelemetry();
    const timer = window.setInterval(() => void loadTelemetry(), 15000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  useEffect(() => {
    let active = true;
    let pending = false;
    const sync = async () => {
      if (pending) return;
      pending = true;
      try {
        const [statusResult, jobsResult, eventsResult] = await Promise.allSettled([
          fetch("/api/status", { cache: "no-store" }),
          fetch("/api/jobs?limit=12", { cache: "no-store" }),
          fetch("/api/events?limit=30", { cache: "no-store" })
        ]);
        if (!active) return;
        setConsoleApiReachable(statusResult.status === "fulfilled" && statusResult.value.ok);
        if (statusResult.status !== "fulfilled" || !statusResult.value.ok) {
          let detail = statusResult.status === "rejected" ? String(statusResult.reason) :
            "HTTP " + statusResult.value.status;
          if (statusResult.status === "fulfilled") {
            const failure = await statusResult.value.clone().json().catch(() => ({})) as {error?:string};
            if (failure.error) detail += " · " + String(failure.error).slice(0,180);
          }
          throw new Error("No se pudo consultar el estado local: " + detail);
        }
        let statusData: { connected: boolean; name?: string; version?: string; error?: string };
        try {
          statusData = await statusResult.value.json();
          if (!statusData || typeof statusData.connected !== "boolean") throw new Error("respuesta inválida");
        } catch {
          throw new Error("La API local devolvió un estado no válido.");
        }
        if (!active) return;
        setBridgeStatus(statusData);
        const degraded: string[] = [];
        if (jobsResult.status === "fulfilled" && jobsResult.value.ok) {
          try {
            const jobsData = await jobsResult.value.json();
            if (active) setLiveJobs(Array.isArray(jobsData.jobs) ? jobsData.jobs : []);
          } catch {
            degraded.push("trabajos");
          }
        } else {
          degraded.push("trabajos");
        }
        if (eventsResult.status === "fulfilled" && eventsResult.value.ok) {
          try {
            const eventsData = await eventsResult.value.json();
            if (active) setLiveEvents(Array.isArray(eventsData.events) ? eventsData.events : []);
          } catch {
            degraded.push("actividad");
          }
        } else {
          degraded.push("actividad");
        }
        setBridgeError(!statusData.connected
          ? (statusData.error || "Agent Bridge apagado o sin token local válido.")
          : degraded.length ? "Conexión activa; no se pudieron consultar: " + degraded.join(" y ") + "." : "");
        setLastSync(new Date());
      } catch (error) {
        if (!active) return;
        setBridgeStatus({ connected: false });
        setBridgeError(error instanceof Error ? error.message : "No se pudo conectar con los servicios locales.");
      } finally {
        pending = false;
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
      setWorkspaceDraft("");
      setWorkspaceDirty(false);
      setWorkspaceSaveMessage("");
      setWorkspaceError("");
      setWorkspaceHistory([]);
      setWorkspaceHistoryError("");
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

  async function loadWorkspaceFile(relative: string) {
    if (!activeProjectId) throw new Error("No hay un proyecto activo.");
    const response = await fetch("/api/workspace/read?project_id=" + encodeURIComponent(activeProjectId) + "&path=" + encodeURIComponent(relative), { cache: "no-store" });
    const data = await response.json().catch(() => ({})) as WorkspaceFile & {error?:string};
    if (!response.ok) throw new Error(data.error || "No se pudo leer el archivo.");
    setWorkspaceFile(data);
    setWorkspaceHistory([]);
    setWorkspaceHistoryError("");
    setWorkspaceDraft(data.content);
    setWorkspaceDirty(false);
    setWorkspaceSaveMessage("");
  }

  async function openWorkspaceFile(entry: WorkspaceEntry) {
    if (!entry.readable) {
      setWorkspaceError("Este archivo supera el límite de lectura o no es compatible.");
      return;
    }
    setWorkspaceLoading(true);
    setWorkspaceError("");
    try {
      const relative = workspacePath === "." ? entry.name : workspacePath + "/" + entry.name;
      await loadWorkspaceFile(relative);
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : "Error al leer el archivo.");
    } finally {
      setWorkspaceLoading(false);
    }
  }

  async function loadWorkspaceHistory(relative: string) {
    if (!activeProjectId) throw new Error("No hay un proyecto activo.");
    setWorkspaceHistoryLoading(true);
    setWorkspaceHistoryError("");
    try {
      const query = "?project_id=" + encodeURIComponent(activeProjectId) + "&path=" + encodeURIComponent(relative) + "&limit=20";
      const response = await fetch("/api/workspace/history" + query, { cache: "no-store" });
      const data = await response.json().catch(() => ({})) as { versions?: WorkspaceVersion[]; error?: string };
      if (!response.ok) throw new Error(data.error || "No se pudo consultar el historial.");
      setWorkspaceHistory(Array.isArray(data.versions) ? data.versions : []);
    } catch (error) {
      setWorkspaceHistory([]);
      setWorkspaceHistoryError(error instanceof Error ? error.message : "No se pudo consultar el historial.");
    } finally {
      setWorkspaceHistoryLoading(false);
    }
  }

  async function loadWorkspaceRecovery(offset = 0) {
    if (!activeProjectId) throw new Error("No hay un proyecto activo.");
    setWorkspaceRecoveryLoading(true);
    setWorkspaceRecoveryError("");
    try {
      const query = "?project_id=" + encodeURIComponent(activeProjectId) + "&limit=50&offset=" + offset;
      const response = await fetch("/api/workspace/recovery" + query, { cache: "no-store" });
      const data = await response.json().catch(() => ({})) as {
        versions?: WorkspaceRecoveryEntry[]; count?: number; next_offset?: number | null; storage_health?: WorkspaceStorageHealth; error?: string
      };
      if (!response.ok) throw new Error(data.error || "No se pudo consultar el catálogo de recuperación.");
      setWorkspaceRecovery(Array.isArray(data.versions) ? data.versions : []);
      setWorkspaceRecoveryCount(typeof data.count === "number" ? data.count : 0);
      setWorkspaceRecoveryNext(typeof data.next_offset === "number" ? data.next_offset : null);
      setWorkspaceRecoveryHealth(data.storage_health || null);
      setWorkspaceRecoveryOffset(offset);
    } catch (error) {
      setWorkspaceRecovery([]);
      setWorkspaceRecoveryNext(null);
      setWorkspaceRecoveryHealth(null);
      setWorkspaceRecoveryError(error instanceof Error ? error.message : "Catálogo de recuperación no disponible.");
    } finally {
      setWorkspaceRecoveryLoading(false);
    }
  }

  async function loadWorkspaceRetentionPreview() {
    if (!activeProjectId) throw new Error("No hay un proyecto activo.");
    setWorkspaceRetentionLoading(true);
    setWorkspaceRetentionError("");
    try {
      const query = "?project_id=" + encodeURIComponent(activeProjectId)
        + "&keep_latest_per_path=" + retentionKeepLatest
        + "&older_than_days=" + retentionOlderThanDays;
      const response = await fetch("/api/workspace/retention/preview" + query, { cache: "no-store" });
      const data = await response.json().catch(() => ({})) as WorkspaceRetentionPreview & {error?:string};
      if (!response.ok) throw new Error(data.error || "No se pudo calcular la vista previa de retención.");
      setWorkspaceRetentionPreview(data);
    } catch (error) {
      setWorkspaceRetentionPreview(null);
      setWorkspaceRetentionError(error instanceof Error ? error.message : "Vista previa de retención no disponible.");
    } finally {
      setWorkspaceRetentionLoading(false);
    }
  }

  useEffect(() => {
    setWorkspaceRecovery([]);
    setWorkspaceRecoveryCount(0);
    setWorkspaceRecoveryNext(null);
    setWorkspaceRecoveryHealth(null);
    setWorkspaceRecoveryError("");
    setWorkspaceRetentionPreview(null);
    setWorkspaceRetentionError("");
    if (activeProjectId) void loadWorkspaceRecovery(0);
  }, [activeProjectId]);

  async function requestCatalogRestore(version: WorkspaceRecoveryEntry) {
    if (!version.path || version.integrity !== "ok" || pendingWorkspaceJobId || workspaceDirty || !activeProjectId) return;
    if (version.current_state === "unavailable" || version.current_state === "unassociated") return;
    setWorkspaceLoading(true);
    setWorkspaceError("");
    setWorkspaceSaveMessage("");
    try {
      let expected = "";
      if (version.current_state === "present") {
        if (workspaceFile?.path === version.path) {
          expected = workspaceFile.sha256;
        } else {
          const readResponse = await fetch("/api/workspace/read?project_id=" + encodeURIComponent(activeProjectId) + "&path=" + encodeURIComponent(version.path), { cache: "no-store" });
          const current = await readResponse.json().catch(() => ({})) as { sha256?: string; error?: string };
          if (!readResponse.ok || !current.sha256) throw new Error(current.error || "Abre el archivo y vuelve a intentarlo.");
          expected = current.sha256;
        }
      }
      const response = await fetch("/api/workspace/restore", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_id: activeProjectId, path: version.path,
          backup_id: version.id, expected_sha256: expected })
      });
      const result = await response.json().catch(() => ({})) as { job_id?: string; error?: string };
      if (!response.ok || !result.job_id) throw new Error(result.error || "No se pudo solicitar la recuperación.");
      setPendingWorkspaceJobId(result.job_id);
      setPendingWorkspacePath(version.path);
      setPendingWorkspaceProjectId(activeProjectId);
      setPendingWorkspaceAction("restore");
      setWorkspaceSaveMessage("Recuperación solicitada. Aprueba el trabajo localmente en Termux: bash uma.sh agentctl approve " + result.job_id);
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : "No se pudo solicitar la recuperación.");
    } finally {
      setWorkspaceLoading(false);
    }
  }

  async function requestWorkspaceSave() {
    if (!workspaceFile || !workspaceDirty || pendingWorkspaceJobId || !activeProjectId) return;
    setWorkspaceLoading(true);
    setWorkspaceError("");
    setWorkspaceSaveMessage("");
    try {
      const response = await fetch("/api/workspace/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: activeProjectId,
          path: workspaceFile.path,
          text: workspaceDraft,
          expected_sha256: workspaceFile.sha256
        })
      });
      const result = await response.json().catch(() => ({})) as {job_id?:string;error?:string};
      if (!response.ok || !result.job_id) throw new Error(result.error || "No se pudo crear la solicitud de guardado.");
      setPendingWorkspaceJobId(result.job_id);
      setPendingWorkspacePath(workspaceFile.path);
      setPendingWorkspaceProjectId(activeProjectId);
      setPendingWorkspaceAction("save");
      setWorkspaceSaveMessage("Solicitud creada. Aprueba el trabajo en Termux: bash uma.sh agentctl approve " + result.job_id);
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : "No se pudo solicitar el guardado.");
    } finally {
      setWorkspaceLoading(false);
    }
  }

  async function requestWorkspaceRestore(version: WorkspaceVersion) {
    if (!workspaceFile || workspaceDirty || pendingWorkspaceJobId || !activeProjectId || version.integrity !== "ok") return;
    setWorkspaceLoading(true);
    setWorkspaceError("");
    setWorkspaceSaveMessage("");
    try {
      const response = await fetch("/api/workspace/restore", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: activeProjectId,
          path: workspaceFile.path,
          backup_id: version.id,
          expected_sha256: workspaceFile.sha256
        })
      });
      const result = await response.json().catch(() => ({})) as {job_id?:string;error?:string};
      if (!response.ok || !result.job_id) throw new Error(result.error || "No se pudo solicitar la restauración.");
      setPendingWorkspaceJobId(result.job_id);
      setPendingWorkspacePath(workspaceFile.path);
      setPendingWorkspaceProjectId(activeProjectId);
      setPendingWorkspaceAction("restore");
      setWorkspaceSaveMessage("Restauración solicitada. Revisa el paso y apruébalo localmente en Termux: bash uma.sh agentctl approve " + result.job_id);
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : "No se pudo solicitar la restauración.");
    } finally {
      setWorkspaceLoading(false);
    }
  }

  useEffect(() => {
    if (!pendingWorkspaceJobId) return;
    const job = liveJobs.find((item) => item.id === pendingWorkspaceJobId);
    if (!job) return;
    if (job.status === "completed") {
      const path = pendingWorkspacePath;
      const projectId = pendingWorkspaceProjectId;
      setPendingWorkspaceJobId("");
      setPendingWorkspacePath("");
      setPendingWorkspaceProjectId("");
      if (path && projectId === activeProjectId) {
        const action = pendingWorkspaceAction;
        void loadWorkspaceFile(path).then(() => {
          const parent = path.split("/").slice(0, -1).join("/") || ".";
          setWorkspacePath(parent);
          setWorkspaceSaveMessage(action === "restore" ? "Restauración confirmada por el motor local." : "Guardado confirmado por el motor local.");
          if (action === "restore") {
            void loadWorkspaceHistory(path);
            void loadWorkspaceRecovery(0);
          }
        }).catch((error) => {
          setWorkspaceError(error instanceof Error ? error.message : "No se pudo verificar el archivo guardado.");
        });
      }
    } else if (job.status === "failed" || job.status === "cancelled") {
      const sameProject = pendingWorkspaceProjectId === activeProjectId;
      setPendingWorkspaceJobId("");
      setPendingWorkspacePath("");
      setPendingWorkspaceProjectId("");
      if (sameProject) setWorkspaceSaveMessage("El guardado no se completó. Revisa el trabajo en la sección Trabajos.");
    }
  }, [liveJobs, pendingWorkspaceJobId, pendingWorkspacePath, pendingWorkspaceProjectId, pendingWorkspaceAction, activeProjectId, workspaceFile?.path]);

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
      setWorkspaceDraft("");
      setWorkspaceDirty(false);
      setWorkspaceSaveMessage("");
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
    <ErrorBoundary>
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
                
              </button>
            ))}</nav>
          </div>
        ))}
        <div className="sidebar-bottom">
          <div className="node-card">
            <div className="node-head"><span className="pulse-dot amber"/> NODO LOCAL</div>
            <strong>{bridgeStatus.connected ? "Agent Bridge conectado" : "Esperando conexión"}</strong>
            <small>{bridgeStatus.connected ? `Runtime local v${bridgeStatus.version || "?"} · consola web de solo lectura` : bridgeError}</small>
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

          {notice && <div className="notice" role="status">{notice}</div>}
          {noticeVisible && <div className="notice-banner"><div className="notice-symbol"><Radio size={16}/></div><div><strong>{bridgeStatus.connected ? "Conexión local activa · solo lectura" : "Consola local sin nodo conectado"}</strong><span>{bridgeStatus.connected ? (bridgeError || "Estado, trabajos y eventos consultados desde Agent Bridge. Las aprobaciones sensibles siguen reservadas al operador local.") : bridgeError}</span></div><button className="icon-btn" onClick={() => setNoticeVisible(false)} aria-label="Cerrar aviso"><X size={16}/></button></div>}

          {section === "overview" && <>
            <div className="stats-grid">
              <Stat icon={<FolderGit2/>} label="Proyectos" value={String(projects.length).padStart(2, "0")} note="Espacios registrados localmente" tone="teal"/>
              <Stat icon={<Bot/>} label="Nodos" value={bridgeStatus.connected ? "01" : "00"} note={bridgeStatus.connected ? "Un nodo local conectado" : "Sin runtime conectado"} tone="indigo"/>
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
                  <HealthRow label="Agent Bridge / Runtime" value={bridgeStatus.connected ? "Salud confirmada" : "Sin conexión verificada"} tone={bridgeStatus.connected ? "good" : "warn"}/>
                  <HealthRow label="API de consola" value={consoleApiReachable ? "Respondió en local" : "Sin respuesta verificada"} tone={consoleApiReachable ? "good" : "warn"}/>
                  <HealthRow label="Interfaz web" value="Cargada" tone="good"/>
                  <HealthRow label="Host / arquitectura" value={hostTelemetry ? hostTelemetry.platform + " · " + hostTelemetry.architecture : "Sin telemetría"} tone={hostTelemetry ? "good" : "warn"}/>
                  <HealthRow label="CPU / núcleos lógicos" value={hostTelemetry ? String(hostTelemetry.cpu_count ?? "No disponible") : "No disponible"} tone={hostTelemetry ? "good" : "muted"}/>
                  <HealthRow label="Memoria disponible" value={hostTelemetry?.memory.available_bytes != null ? formatBytes(hostTelemetry.memory.available_bytes) : "No disponible"} tone={hostTelemetry?.memory.available_bytes != null ? "good" : "muted"}/>
                  <HealthRow label="Almacenamiento libre (HOME)" value={hostTelemetry?.disk_home.free_bytes != null ? formatBytes(hostTelemetry.disk_home.free_bytes) : "No disponible"} tone={hostTelemetry?.disk_home.free_bytes != null ? "good" : "muted"}/>
                  <HealthRow label="Relay local" value="Experimental" tone="warn"/>
                  <HealthRow label="ChatGPT Companion" value="Pendiente" tone="muted"/>
                </div>
              </section>
            </div>
            <section className="panel activity-panel"><div className="panel-head"><div><h2>Actividad reciente</h2><p>Eventos reales del Agent Bridge local; sin datos de muestra</p></div><button className="text-btn" onClick={() => openSection("activity")}>Ver actividad <span>↗</span></button></div><EventList events={liveEvents} connected={bridgeStatus.connected}/></section>
          </>}

          {section === "workspace" && <section className="ide-shell">
            <div className="ide-toolbar"><div className="ide-breadcrumb"><Folder size={15}/> {activeProject ? activeProject.name.toUpperCase() : "SIN PROYECTO"} <span>/</span> <strong>{workspaceFile?.path ?? workspacePath}</strong></div><div className="ide-actions"><span className="readonly-pill"><LockKeyhole size={12}/> {pendingWorkspaceJobId ? "APROBACIÓN PENDIENTE" : workspaceDirty ? "CAMBIOS LOCALES" : "EDICIÓN CONTROLADA"}</span><button className="icon-btn" onClick={() => setTreeOpen(!treeOpen)} title="Mostrar u ocultar explorador"><PanelLeftClose size={16}/></button><button className="icon-btn" onClick={() => setTerminalOpen(!terminalOpen)} title="Mostrar u ocultar terminal"><PanelBottomClose size={16}/></button></div></div>
            <div className="ide-main">
              {treeOpen && <aside className="file-tree"><div className="tree-title">EXPLORADOR <button className="tree-refresh" onClick={refresh} aria-label="Actualizar archivos"><RefreshCw size={12}/></button></div><div className="tree-root"><Folder size={14}/> {activeProject ? activeProject.name.toUpperCase() : "SIN PROYECTO"}</div>
                {activeProject ? <>
                  {workspacePath !== "." && <button className="file-item" onClick={() => { setWorkspacePath(workspacePath.split("/").slice(0,-1).join("/") || "."); setWorkspaceFile(null); setWorkspaceDraft(""); setWorkspaceDirty(false); }}>↰ ..</button>}
                  {workspaceEntries.map((entry) => <button key={entry.name} className={`file-item ${workspaceFile?.path === (workspacePath === "." ? entry.name : workspacePath + "/" + entry.name) ? "selected" : ""}`} onClick={() => entry.type === "directory" ? (setWorkspacePath(workspacePath === "." ? entry.name : workspacePath + "/" + entry.name), setWorkspaceFile(null), setWorkspaceDraft(""), setWorkspaceDirty(false)) : void openWorkspaceFile(entry)}>{entry.type === "directory" ? <Folder size={14}/> : <FileCode2 size={14}/>}<span>{entry.name}</span></button>)}
                  <div className="tree-foot">{workspaceLoading ? "CARGANDO…" : workspaceEntries.length + " ELEMENTOS · SOLO LECTURA"}</div>
                </> : <div className="empty-state">{projectsLoading ? "Cargando proyectos…" : "Registra una carpeta desde Termux para explorar sus archivos reales."}</div>}
              </aside>}
              <div className="editor-area">
                <div className="editor-tabs"><div className="editor-tab"><FileCode2 size={13}/>{workspaceFile?.path ?? "Sin archivo seleccionado"}<span>{workspaceDirty ? "MODIFICADO" : "EDICIÓN CONTROLADA"}</span></div><div className="editor-switch"><button className={editorTab === "code" ? "active" : ""} onClick={() => setEditorTab("code")}>Código</button><button className={editorTab === "preview" ? "active" : ""} onClick={() => setEditorTab("preview")}>Detalles</button></div></div>
                {workspaceError && <div className="workspace-error">{workspaceError}</div>}
                {editorTab === "code" ? <div className="code-view editor-code-view"><div className="line-numbers">{(workspaceDraft || "").split("\n").map((_, i) => <span key={i}>{i + 1}</span>)}</div><textarea className="workspace-editor" value={workspaceDraft} onChange={(event) => { setWorkspaceDraft(event.target.value); setWorkspaceDirty(true); }} disabled={!workspaceFile || !!pendingWorkspaceJobId} spellCheck={false} autoCapitalize="off" autoCorrect="off" aria-label="Editor de archivo del proyecto"/></div> : <div className="file-details"><div className="file-detail-icon"><FileCode2 size={26}/></div><h3>{workspaceFile?.path ?? "Sin archivo seleccionado"}</h3><p>{workspaceFile ? "Archivo de texto del proyecto. El guardado se envía como trabajo con aprobación humana y verificación SHA-256." : "Selecciona un archivo de un proyecto registrado para visualizarlo."}</p><div><span>Tamaño original</span><b>{workspaceFile ? workspaceFile.size + " bytes" : "—"}</b></div><div><span>SHA-256 original</span><b>{workspaceFile ? workspaceFile.sha256.slice(0,16) + "…" : "—"}</b></div><div><span>Acceso</span><b>Lectura + guardado aprobado</b></div><div className="workspace-history"><button className="text-btn" onClick={() => void loadWorkspaceRecovery(0)} disabled={!activeProjectId || workspaceRecoveryLoading || !!pendingWorkspaceJobId}><Clock3 size={14}/> {workspaceRecoveryLoading ? "Consultando recuperación…" : "Papelera de versiones del proyecto"}</button>{workspaceRecoveryError && <p className="workspace-error">{workspaceRecoveryError}</p>}{workspaceRecoveryCount > 0 && <p>{workspaceRecoveryCount} versiones registradas en este proyecto · catálogo paginado y verificado</p>}{workspaceRecoveryHealth && <small>Almacén: {workspaceRecoveryHealth.indexed_blobs_current_project} copias indexadas · {workspaceRecoveryHealth.missing_or_nonregular_indexed} ausentes/no regulares · {workspaceRecoveryHealth.orphan_regular_files} huérfanas ({formatBytes(workspaceRecoveryHealth.orphan_bytes)}) · {workspaceRecoveryHealth.unsafe_entries} entradas no regulares. Limpieza automática desactivada.</small>}<div className="workspace-retention">
                  <div className="workspace-retention-head"><strong>Vista previa de retención</strong><span>Solo lectura</span></div>
                  <div className="workspace-retention-controls">
                    <label>Conservar últimas versiones por archivo<input type="number" min="1" max="100" value={retentionKeepLatest} onChange={(event) => setRetentionKeepLatest(Number(event.target.value))}/></label>
                    <label>Antigüedad mínima (días)<input type="number" min="1" max="3650" value={retentionOlderThanDays} onChange={(event) => setRetentionOlderThanDays(Number(event.target.value))}/></label>
                    <button className="text-btn" onClick={() => void loadWorkspaceRetentionPreview()} disabled={!activeProjectId || workspaceRetentionLoading || retentionKeepLatest < 1 || retentionKeepLatest > 100 || retentionOlderThanDays < 1 || retentionOlderThanDays > 3650}>
                      {workspaceRetentionLoading ? "Calculando…" : "Calcular vista previa"}
                    </button>
                  </div>
                  {workspaceRetentionError && <p className="workspace-error">{workspaceRetentionError}</p>}
                  {workspaceRetentionPreview && <div className="workspace-retention-result">
                    <div><b>{workspaceRetentionPreview.candidate_count}</b><small>Candidatas · {formatBytes(workspaceRetentionPreview.candidate_bytes)}</small></div>
                    <div><b>{workspaceRetentionPreview.protected_count}</b><small>Protegidas · {formatBytes(workspaceRetentionPreview.protected_bytes)}</small></div>
                    <div><b>{workspaceRetentionPreview.excluded.integrity_failed}</b><small>Integridad fallida</small></div>
                    <div><b>{workspaceRetentionPreview.excluded.missing_or_nonregular}</b><small>Ausentes/no regulares</small></div>
                    <div><b>{workspaceRetentionPreview.excluded.legacy_or_unassociated}</b><small>Legacy/sin asociación</small></div>
                    <div><b>{workspaceRetentionPreview.excluded.younger_than_threshold}</b><small>Aún recientes</small></div>
                    <p>Política: conservar {workspaceRetentionPreview.policy.keep_latest_per_path} por ruta y revisar solo copias con más de {workspaceRetentionPreview.policy.older_than_days} días.</p>
                    {workspaceRetentionPreview.candidates.length > 0 && <div className="workspace-history-list">{workspaceRetentionPreview.candidates.map((candidate) => <div className="workspace-history-item" key={candidate.id}><span><b>{candidate.path}</b><small>{candidate.operation === "delete" ? "Antes de eliminar" : "Antes de sobrescribir"} · {candidate.age_days} días · {formatBytes(candidate.size)}</small></span><span>SHA verificado</span></div>)}</div>}
                    {workspaceRetentionPreview.candidates_truncated && <small>La lista está limitada a 200 candidatas; el total y los bytes corresponden al conjunto completo.</small>}
                  </div>}
                  <small>Simulación sin cambios: UMA no elimina, mueve ni modifica backups desde esta vista. La limpieza automática permanece desactivada.</small>
                </div>{workspaceRecovery.length > 0 && <div className="workspace-history-list">{workspaceRecovery.map((version) => <div className="workspace-history-item" key={version.id}><span><b>{version.path || "Copia sin ruta asociada"}</b><small>{version.operation === "delete" ? "Antes de eliminar" : version.operation === "legacy" ? "Copia antigua" : "Antes de sobrescribir"} · {new Date(version.created * 1000).toLocaleString("es-HN")} · {version.size} bytes</small></span><span>{version.current_state === "deleted" ? "Archivo eliminado" : version.current_state === "present" ? "Archivo presente" : version.current_state === "unassociated" ? "Sin asociación" : "Ruta no disponible"} · {version.integrity === "ok" ? "SHA verificado" : "Integridad fallida"}</span><button className="text-btn" onClick={() => void requestCatalogRestore(version)} disabled={!version.path || version.integrity !== "ok" || version.current_state === "unavailable" || version.current_state === "unassociated" || (version.current_state === "present" && !workspaceFile && !activeProjectId) || workspaceDirty || !!pendingWorkspaceJobId || workspaceLoading}>Recuperar</button></div>)}</div>}{workspaceRecoveryNext !== null && <button className="text-btn" onClick={() => void loadWorkspaceRecovery(workspaceRecoveryNext)} disabled={workspaceRecoveryLoading}>Cargar más versiones</button>}{!workspaceRecoveryLoading && !workspaceRecoveryError && workspaceRecoveryCount === 0 && <small>No hay versiones registradas para este proyecto.</small>}</div>{workspaceFile && <div className="workspace-history"><button className="text-btn" onClick={() => void loadWorkspaceHistory(workspaceFile.path)} disabled={workspaceHistoryLoading || !!pendingWorkspaceJobId}><Clock3 size={14}/> {workspaceHistoryLoading ? "Consultando historial…" : "Ver historial de versiones"}</button>{workspaceHistoryError && <p className="workspace-error">{workspaceHistoryError}</p>}{workspaceHistory.length > 0 && <div className="workspace-history-list"><p>Copias verificadas · restaurar requiere aprobación local</p>{workspaceHistory.map((version) => <div className="workspace-history-item" key={version.id}><span><b>{version.operation === "delete" ? "Antes de eliminar" : "Antes de sobrescribir"}</b><small>{new Date(version.created * 1000).toLocaleString("es-HN")} · {version.size} bytes</small></span><span title={version.sha256}>{version.integrity === "ok" ? "SHA verificado" : "Integridad fallida"} · {version.sha256.slice(0,10)}…</span><button className="text-btn" onClick={() => void requestWorkspaceRestore(version)} disabled={version.integrity !== "ok" || workspaceDirty || !!pendingWorkspaceJobId || workspaceLoading || !workspaceFile}>Restaurar esta versión</button></div>)}</div>}{!workspaceHistoryLoading && !workspaceHistoryError && workspaceHistory.length === 0 && <small>Sin copias registradas para esta ruta, o todavía no se ha consultado.</small>}</div>}</div>}
                <div className="editor-status"><span><GitBranch size={12}/> {activeProject ? activeProject.name : "SIN PROYECTO"}</span><span>UTF-8</span><span>LF</span><span>{workspaceDirty ? "MODIFICADO" : workspaceFile ? "ARCHIVO REAL" : "SIN ARCHIVO"}</span></div>
                <div className="workspace-save-bar">
                  <span>{workspaceSaveMessage || (workspaceDirty ? "Hay cambios locales sin guardar." : "Los cambios se guardan solo después de aprobación local.")}</span>
                  <button className="text-btn" onClick={() => void requestWorkspaceSave()} disabled={!workspaceFile || !workspaceDirty || !!pendingWorkspaceJobId || workspaceLoading}>
                    {workspaceLoading ? "Procesando…" : pendingWorkspaceJobId ? "Pendiente de aprobación" : "Solicitar guardado"}
                  </button>
                  {workspaceFile && <button className="text-btn" onClick={() => void loadWorkspaceFile(workspaceFile.path)} disabled={workspaceLoading || !!pendingWorkspaceJobId}>Recargar archivo</button>}
                </div>
              </div>
            </div>
            {terminalOpen && <div className="ide-terminal"><div className="terminal-heading"><div><TerminalSquare size={14}/> TERMINAL DEL OPERADOR</div><button className="text-btn" onClick={() => openSection("terminal")}>Abrir terminal completa ↗</button><button className="icon-btn" onClick={() => setTerminalOpen(false)} aria-label="Ocultar terminal"><X size={14}/></button></div><div className="terminal-preview"><p>La terminal interactiva se abre en su propio espacio y ejecuta comandos reales en el dispositivo.</p><button className="text-btn" onClick={() => openSection("terminal")}><TerminalSquare size={14}/> Abrir terminal del operador</button><small>Esta vista previa no simula la salida de una shell.</small></div></div>}
            <div className="ide-disclaimer"><CircleHelp size={14}/> {activeProject ? "Archivos reales de " + activeProject.name + ". UMA verifica que Agent Bridge use esa misma raíz y compara SHA-256 antes de crear un guardado. Cada escritura requiere aprobación humana en Termux; el navegador nunca recibe el token de aprobación." : "No hay proyecto activo. Registra una carpeta desde Termux y vuelve a cargar la consola."}</div>
          </section>}

          {section === "projects" && <section className="panel full-panel"><div className="panel-head"><div><h2>Espacios de trabajo</h2><p>Proyectos registrados localmente, cada uno con su propia raíz de archivos.</p></div><span className="status-pill">{projects.length} registrados</span></div>
            <div className="project-search"><Search size={15}/><input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Buscar proyecto o ubicación…"/></div>
            {projectsError && <div className="workspace-error">{projectsError}</div>}
            {projectsLoading ? <div className="empty-state">Consultando el registro local…</div> : filteredProjects.map((p) => <div className="project-row expanded" key={p.id}><div className="project-icon teal"><FolderGit2 size={19}/></div><div className="project-info"><strong>{p.name}</strong><span>{p.location}</span><code>{p.id}</code></div><button className={p.active ? "status-pill" : "project-select"} onClick={() => void activateProject(p)}>{p.active ? "ACTIVO" : "Abrir proyecto"}</button></div>)}
            {!projectsLoading && filteredProjects.length === 0 && <div className="empty-state">{projects.length ? "No hay proyectos que coincidan con la búsqueda." : "No hay proyectos registrados. Usa el comando del CLI local de UMA mostrado abajo."}</div>}
            <div className="notice"><FolderGit2 size={17}/><span>Para registrar un proyecto, usa el CLI local de UMA: <code>bash uma.sh projects add "Nombre" "/ruta/de/la/carpeta"</code>. La web no puede añadir rutas arbitrarias; solo puede seleccionar proyectos registrados por el operador.</span></div>
            <div className="notice"><ShieldCheck size={17}/><span>El editor permite solicitar guardados de archivos de texto pequeños. Cada cambio crea un trabajo de escritura ligado al hash SHA-256 actual y exige aprobación local en Termux; no se escribe directamente desde el navegador.</span></div><div className="notice"><CircleHelp size={17}/><span>Importante: el Agent Bridge sigue limitado a la carpeta que se indicó al iniciarlo. Cambiar el proyecto aquí cambia el explorador y la carpeta inicial de nuevas terminales; no amplía automáticamente los permisos del agente.</span></div>
          </section>}          {section === "git" && <GitPanel projectId={activeProjectId} projectName={activeProject?.name || ""} refreshKey={refreshKey}/>}
          {section === "tools" && <ToolsPanel/>}

          {section === "agents" && <AgentsPanel bridgeConnected={bridgeStatus.connected} liveJobs={liveJobs} bridgeError={bridgeError}/>}
          {section === "jobs" && <JobsPanel/>}
          {section === "diagnostics" && <DiagnosticsPanel/>}

          {section === "terminal" && <TerminalView projectId={activeProjectId || undefined} onExit={() => openSection("overview")}/>}

          {section === "activity" && <section className="panel full-panel"><div className="panel-head"><div><h2>Actividad y auditoría</h2><p>Eventos reales del Agent Bridge local; sin datos de muestra.</p></div><span className="readonly-pill">{bridgeStatus.connected ? "EVENTOS LOCALES" : "SIN CONEXIÓN"}</span></div><EventList events={liveEvents} connected={bridgeStatus.connected}/></section>}

          {section === "security" && <section className="panel full-panel"><div className="panel-head"><div><h2>Seguridad y permisos</h2><p>Controles obligatorios antes de habilitar operaciones remotas.</p></div><ShieldCheck size={20} className="muted-icon"/></div>{[["Aprobación ligada al hash de la operación exacta","IMPLEMENTADO"],["Validación de rutas y límites por proyecto","IMPLEMENTADO · EN AUDITORÍA"],["Auditoría local encadenada y respaldos","IMPLEMENTADO · EN AUDITORÍA"],["Kill switch local del runtime","IMPLEMENTADO"],["Identidad y revocación de dispositivos","PENDIENTE"],["Relay remoto autenticado","EXPERIMENTAL"]].map(([label,state])=><div className="security-row" key={label}><ShieldCheck size={17}/><span>{label}</span><b>{state}</b></div>)}<div className="notice warning"><ShieldCheck size={17}/> UMA no es un sandbox del sistema operativo. Tanto los comandos aprobados como la terminal interactiva conservan los permisos del usuario y pueden acceder a archivos fuera de la carpeta inicial.</div></section>}

          <footer><span>UMA OPERATIONS STUDIO <b>0.2.1-preview</b></span><span>Vista actualizada: {lastSync.toLocaleTimeString("es-HN", {hour:"2-digit",minute:"2-digit",second:"2-digit"})} · {hostTelemetry ? "TELEMETRÍA LOCAL ACTIVA" : "TELEMETRÍA NO DISPONIBLE"}</span></footer>
        </div>
      </main>
    </div>
    </ErrorBoundary>
  );
}

function formatBytes(value: number): string {
  if (!Number.isFinite(value) || value < 0) return "No disponible";
  if (value < 1024) return value + " B";
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let size = value / 1024;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) { size /= 1024; unit += 1; }
  return size.toFixed(1) + " " + units[unit];
}

const descriptions: Record<Section, string> = {
  overview: "Proyectos, estado del sistema y herramientas de trabajo en un único espacio.",
  workspace: "Explora archivos reales de cualquiera de tus proyectos registrados, sin mezclarlos.",
  projects: "Registra y cambia entre espacios de trabajo locales independientes.",
  git: "Consulta ramas, cambios, diferencias e historial de tus repositorios locales.",
  tools: "Inventario real de herramientas y gestores detectados en el dispositivo.",
  agents: "Consulta las capacidades del motor local y sus límites de seguridad.",
  jobs: "Cola de ejecución, estados, registros y controles de cancelación/reanudación.",
  terminal: "Terminal local interactiva a pantalla completa. Los comandos se ejecutan en este dispositivo.",
  activity: "Historial de validaciones, operaciones y eventos de la plataforma.",
  security: "Permisos, aprobaciones y protección de tus dispositivos.",
  diagnostics: "Identifica errores, guarda un reporte local y copia el diagnóstico para compartirlo."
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

type ErrorBoundaryState = {failed:boolean; diagnosticId:string};
class ErrorBoundary extends Component<{children:ReactNode},ErrorBoundaryState> {
  state:ErrorBoundaryState = {failed:false,diagnosticId:""};
  static getDerivedStateFromError() { return {failed:true,diagnosticId:""}; }
  componentDidCatch(error:Error, info:ErrorInfo) {
    void fetch("/api/diagnostics/report",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({
      source:"react",kind:error.name||"ReactRenderError",message:error.message||"Error al renderizar la interfaz",
      stack:(error.stack||"")+"\\n"+(info.componentStack||""),route:window.location.pathname
    })}).then(async response=>{if(response.ok){const data=await response.json();this.setState({diagnosticId:data.id||""});}}).catch(()=>undefined);
  }
  render() {
    if(this.state.failed) {
      const report="UMA UI ERROR\\nID: "+(this.state.diagnosticId||"reporte en proceso")+"\\nLa interfaz encontró un error de renderizado. Abre Sistema > Diagnóstico cuando la app vuelva a estar disponible.";
      return <div className="diagnostic-crash"><Bug size={30}/><h1>UMA detectó un error</h1><p>La interfaz se detuvo para evitar una pantalla rota.</p><code>{this.state.diagnosticId||"Generando identificador…"}</code><button onClick={()=>void navigator.clipboard.writeText(report)}><Copy size={15}/> Copiar identificador</button><small>Recarga UMA después de copiar el identificador.</small></div>;
    }
    return this.props.children;
  }
}

type ToolItem = {id:string;category:string;installed:boolean;status:"available"|"missing"|"version_unavailable";executable:string|null;version:string|null};
type ToolProfile = {id:string;description:string;ready:boolean;required_count:number;optional_count:number;missing_required:string[];missing_optional:string[]};
type ManagerCompatibility = {schema_version:number;system:string;architecture:string;mutations_enabled:boolean;repository_validation:string;managers:{manager:string;system:string;architecture:string;compatible:boolean;system_compatible:boolean;architecture_recognized:boolean;reason:string;package_repository_verified:boolean}[]};
type ToolInventory = {schema_version:number;platform:{platform_id:string;status:string;pty_backend:string|null;windows_conpty_ready?:boolean};architecture:string;python_version:string;runtime_environment:string;tools:ToolItem[];profiles:ToolProfile[];managers:{id:string;family:string}[];manager_compatibility:ManagerCompatibility;mutations_enabled:boolean;source:string;probe_policy:{timeout_seconds:number;max_parallel_probes:number;shell:boolean;catalog_only:boolean}};
type PackageResolution = {status:string;manager:string;root:string;nodes:{name:string;version?:string|null;architecture?:string|null;depth:number;required_dependency_count:number;optional_dependency_count:number;declared_conflicts:string[]}[];edges:{from:string;to:string;version_constraint?:string|null;constraint_evaluated:boolean;constraint_status?:string;architecture_status?:string;profile_status?:string}[];unresolved:{package:string;alternatives?:string[];reason:string}[];cycles:string[][];declared_conflicts:{package:string;conflicts_with:string;present_in_graph:boolean}[];warnings:string[];queries:number;limits:{max_nodes:number;max_queries:number;max_depth:number};network_access:boolean;execution_enabled:boolean;note?:string};
type PackageMetadata = {manager:string;query:string;status:string;cache_only:boolean;network_access:boolean;detail_requested?:boolean;records:string[];reason:string;truncated?:boolean};
type PackageAudit = {manager:string;root:string;graph_status:string;version_constraints:{from:string;package:string;constraint:string;status:string;evaluated:boolean;satisfied?:boolean|null;actual_version?:string;required_constraint?:string;reason?:string}[];version_constraint_failures:{package:string;status:string;constraint:string}[];version_constraint_unknown:{package:string;status:string;constraint:string}[];version_constraints_evaluated:boolean;installed_packages:{package:string;status:"installed"|"missing"|"unknown";version?:string|null;reason:string}[];installed_count:number;missing_packages:string[];unknown_packages:string[];conflict_checks:{package:string;status:"installed"|"missing"|"unknown";version?:string|null;reason:string}[];declared_conflicts_installed:{package:string;conflicts_with:string;conflicting_package_installed:boolean}[];checks:number;limits:{max_checks:number;timeout_seconds:number};network_access:boolean;execution_enabled:boolean;note:string};

type PackagePlan = {plan_id:string;status:"blocked"|"review_required";manager:string;action:string;package:string;command_argv:string[];preflight:{id:string;passed:boolean;detail:string}[];repository_validation:string;repository_verification_required:boolean;approval_required:boolean;execution_enabled:boolean;dry_run:boolean;postflight:{status:string};rollback:{supported:boolean;reason:string};warnings:string[]};
function ToolsPanel() {
  const [inventory,setInventory] = useState<ToolInventory|null>(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [packageName,setPackageName] = useState("");
  const [packageManager,setPackageManager] = useState("");
  const [packageAction,setPackageAction] = useState<"install"|"remove">("install");
  const [packagePlan,setPackagePlan] = useState<PackagePlan|null>(null);
  const [packagePlanError,setPackagePlanError] = useState("");
  const [packagePlanLoading,setPackagePlanLoading] = useState(false);
  const [packageMetadata,setPackageMetadata] = useState<PackageMetadata|null>(null);
  const [packageMetadataError,setPackageMetadataError] = useState("");
  const [packageMetadataLoading,setPackageMetadataLoading] = useState(false);
  const [packageMetadataDetail,setPackageMetadataDetail] = useState(false);
  const [packageResolution,setPackageResolution] = useState<PackageResolution|null>(null);
  const [packageResolutionError,setPackageResolutionError] = useState("");
  const [packageResolutionLoading,setPackageResolutionLoading] = useState(false);
  const [packageAudit,setPackageAudit] = useState<PackageAudit|null>(null);
  const [packageAuditError,setPackageAuditError] = useState("");
  const [packageAuditLoading,setPackageAuditLoading] = useState(false);
  const load = async () => {
    setLoading(true);
    try {
      const response = await fetch("/api/tools",{cache:"no-store"});
      if(!response.ok) throw new Error("No se pudo consultar el inventario local (HTTP "+response.status+").");
      const data = await response.json() as ToolInventory;
      setInventory(data);
      setError("");
    } catch(reason) { setError(reason instanceof Error?reason.message:"Error al consultar herramientas."); }
    finally { setLoading(false); }
  };
  useEffect(()=>{void load();},[]);
  const compatibleManagers = inventory?.manager_compatibility.managers.filter(item=>item.compatible) ?? [];
  const selectedManager = packageManager || compatibleManagers[0]?.manager || "";
  const createPackagePlan = async () => {
    setPackagePlanLoading(true); setPackagePlanError(""); setPackagePlan(null);
    try {
      const response = await fetch("/api/packages/plan",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({manager:selectedManager,action:packageAction,package:packageName.trim()})});
      const data = await response.json();
      if(!response.ok) throw new Error(data.error || "No se pudo crear el plan local.");
      setPackagePlan(data as PackagePlan);
    } catch(reason) { setPackagePlanError(reason instanceof Error?reason.message:"Error al preparar el plan."); }
    finally { setPackagePlanLoading(false); }
  };
  const lookupPackageMetadata = async () => {
    setPackageMetadataLoading(true); setPackageMetadataError(""); setPackageMetadata(null);
    try {
      const params = new URLSearchParams({manager:selectedManager,package:packageName.trim(),detail:packageMetadataDetail?"1":"0"});
      const response = await fetch("/api/packages/metadata?"+params.toString(),{cache:"no-store"});
      const data = await response.json() as PackageMetadata & {error?:string};
      if(!response.ok) throw new Error(data.error || "No se pudo consultar el índice local.");
      setPackageMetadata(data);
    } catch(reason) { setPackageMetadataError(reason instanceof Error?reason.message:"Error al consultar metadatos."); }
    finally { setPackageMetadataLoading(false); }
  };
  const resolvePackageGraph = async () => {
    setPackageResolutionLoading(true); setPackageResolutionError(""); setPackageResolution(null);
    try {
      const response = await fetch("/api/packages/resolve",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({manager:selectedManager,package:packageName.trim()})});
      const data = await response.json();
      if(!response.ok) throw new Error(data.error || "No se pudo analizar el grafo local.");
      setPackageResolution(data as PackageResolution);
    } catch(reason) { setPackageResolutionError(reason instanceof Error?reason.message:"Error al analizar dependencias."); }
    finally { setPackageResolutionLoading(false); }
  };
  const auditInstalledPackages = async () => {
    setPackageAuditLoading(true); setPackageAuditError(""); setPackageAudit(null);
    try {
      const response = await fetch("/api/packages/audit",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({manager:selectedManager,package:packageName.trim()})});
      const data = await response.json();
      if(!response.ok) throw new Error(data.error || "No se pudo auditar el estado instalado.");
      setPackageAudit(data as PackageAudit);
    } catch(reason) { setPackageAuditError(reason instanceof Error?reason.message:"Error al auditar paquetes instalados."); }
    finally { setPackageAuditLoading(false); }
  };
  const installed = inventory?.tools.filter(item=>item.installed).length ?? 0;
  const readyProfiles = inventory?.profiles.filter(item=>item.ready).length ?? 0;
  const categoryLabel = (category:string) => ({
    runtime:"Runtime",package:"Paquetes",version_control:"Git",native_build:"Compilación",android:"Android",other:"Otros"
  } as Record<string,string>)[category] || "Otros";
  return <section className="panel full-panel">
    <div className="panel-head"><div><h2>Inventario inteligente del host</h2><p>Versiones, compatibilidad y perfiles de desarrollo detectados localmente.</p></div><button className="text-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
    {error&&<div className="workspace-error">{error}</div>}
    {loading&&!inventory?<div className="empty-state">Inspeccionando herramientas del entorno local…</div>:inventory&&<>
      <div className="stats-grid">
        <Stat icon={<Command/>} label="Herramientas disponibles" value={String(installed).padStart(2,"0")} note={inventory.tools.length+" herramientas inspeccionadas"} tone="teal"/>
        <Stat icon={<CheckCircle2/>} label="Perfiles preparados" value={readyProfiles+"/"+inventory.profiles.length} note="Requisitos obligatorios satisfechos" tone="green"/>
        <Stat icon={<Boxes/>} label="Gestores del sistema" value={String(inventory.managers.length).padStart(2,"0")} note="Detectados, sin cambios" tone="indigo"/>
        <Stat icon={<Cpu/>} label="Entorno de ejecución" value={inventory.runtime_environment.toUpperCase()} note={inventory.architecture+" · Python "+inventory.python_version} tone="amber"/>
      </div>
      <div className="tool-section-head"><div><h3>Perfiles de desarrollo</h3><p>Estado calculado según las herramientas obligatorias y opcionales.</p></div><span className="readonly-pill"><ShieldCheck size={12}/> SOLO LECTURA</span></div>
      <div className="tool-profile-grid">{inventory.profiles.map(profile=><article className="tool-profile-card" key={profile.id}>
        <div className="tool-profile-head"><strong>{profile.id.toUpperCase()}</strong><span className={profile.ready?"status-pill":"offline-label"}>{profile.ready?"LISTO":"INCOMPLETO"}</span></div>
        <p>{profile.description}</p>
        <div className="tool-profile-meta"><span>{profile.required_count} obligatorias</span><span>{profile.optional_count} opcionales</span></div>
        {profile.missing_required.length>0&&<div className="tool-missing"><b>Faltan obligatorias:</b> {profile.missing_required.join(", ")}</div>}
        {profile.missing_optional.length>0&&<div className="tool-optional"><b>Opcionales ausentes:</b> {profile.missing_optional.join(", ")}</div>}
        {profile.ready&&profile.missing_optional.length===0&&<div className="tool-ready"><CheckCircle2 size={13}/> Perfil completo</div>}
      </article>)}</div>
      <div className="tool-section-head"><div><h3>Herramientas detectadas</h3><p>La versión se consulta con argumentos fijos, timeout de {inventory.probe_policy.timeout_seconds}s y máximo {inventory.probe_policy.max_parallel_probes} sondeos simultáneos.</p></div><span className="readonly-pill">HOST LOCAL</span></div>
      <div className="tool-inventory-list">{inventory.tools.map(tool=><div className="tool-inventory-row" key={tool.id}>
        <div className="tool-inventory-icon"><Command size={15}/></div>
        <div className="tool-inventory-copy"><strong>{tool.id}</strong><span>{categoryLabel(tool.category)}{tool.executable?" · "+tool.executable:""}</span></div>
        <div className="tool-inventory-version">{tool.version||"Versión no disponible"}</div>
        <span className={tool.status==="available"?"status-pill":tool.status==="version_unavailable"?"tool-unknown":"offline-label"}>{tool.status==="available"?"DISPONIBLE":tool.status==="version_unavailable"?"SIN VERSIÓN":"NO INSTALADO"}</span>
      </div>)}</div>
      <div className="tool-section-head"><div><h3>Gestores de paquetes</h3><p>Adaptadores encontrados en el host, sin instalar ni actualizar paquetes.</p></div></div>
      {inventory.managers.length?inventory.managers.map(manager=><div className="security-row" key={manager.id}><Boxes size={16}/><span>{manager.id}</span><b>{manager.family}</b></div>):<div className="empty-state">No se detectaron gestores compatibles.</div>}
      <div className="tool-section-head"><div><h3>Compatibilidad del host</h3><p>{inventory.manager_compatibility.system.toUpperCase()} · {inventory.manager_compatibility.architecture} · evaluación local sin cambios.</p></div><span className="readonly-pill">SOLO LECTURA</span></div>
      {inventory.manager_compatibility.managers.length?inventory.manager_compatibility.managers.map(item=><div className="security-row" key={item.manager}><ShieldCheck size={16}/><span>{item.manager}</span><b>{item.compatible?"HOST COMPATIBLE":"REVISIÓN"}</b><small>{item.reason}</small></div>):<div className="empty-state">No hay gestores para evaluar.</div>}
      <div className="package-plan-panel">
        <div className="tool-section-head"><div><h3>Preparar operación de paquete</h3><p>Genera una vista previa local; no instala ni elimina nada.</p></div><span className="readonly-pill">DRY-RUN</span></div>
        <div className="package-plan-form">
          <label>Gestor<select value={selectedManager} onChange={event=>setPackageManager(event.target.value)} disabled={!compatibleManagers.length}><option value="">Sin gestor compatible</option>{compatibleManagers.map(item=><option key={item.manager} value={item.manager}>{item.manager}</option>)}</select></label>
          <label>Operación<select value={packageAction} onChange={event=>setPackageAction(event.target.value as "install"|"remove")}><option value="install">Instalar</option><option value="remove">Quitar</option></select></label>
          <label className="package-name-field">Paquete<input value={packageName} onChange={event=>setPackageName(event.target.value)} maxLength={160} placeholder="Ej. python o git" autoComplete="off" spellCheck={false}/></label>
          <button type="button" onClick={()=>void createPackagePlan()} disabled={packagePlanLoading||!selectedManager||!packageName.trim()}>{packagePlanLoading?"Preparando…":"Generar plan"}</button>
        </div>
        {packagePlanError&&<div className="workspace-error">{packagePlanError}</div>}
        {packagePlan&&<div className="package-plan-result">
          <div className="tool-profile-head"><strong>PLAN {packagePlan.plan_id}</strong><span className={packagePlan.status==="blocked"?"offline-label":"status-pill"}>{packagePlan.status==="blocked"?"BLOQUEADO":"REVISIÓN REQUERIDA"}</span></div>
          <code>{packagePlan.command_argv.length?packagePlan.command_argv.join(" "):"No se generó un comando ejecutable."}</code>
          <div className="package-plan-checks">{packagePlan.preflight.map(check=><div key={check.id}><span>{check.passed?"✓":"!"} {check.id}</span><small>{check.detail}</small></div>)}</div>
          <div className="notice"><ShieldCheck size={15}/><span>Vista previa únicamente. Repositorio sin verificar, aprobación requerida y ejecución deshabilitada. No hay reversión automática prometida.</span></div>
        </div>}
      </div>
      <div className="package-metadata-panel">
        <div className="tool-section-head"><div><h3>Consultar metadatos del paquete</h3><p>Busca en el índice local existente, sin actualizar repositorios ni usar Internet.</p></div><span className="readonly-pill">CACHE LOCAL</span></div>
        <div className="package-metadata-actions">
          <label><input type="checkbox" checked={packageMetadataDetail} onChange={event=>setPackageMetadataDetail(event.target.checked)}/> Mostrar información detallada</label>
          <button type="button" onClick={()=>void lookupPackageMetadata()} disabled={packageMetadataLoading||!selectedManager||!packageName.trim()}>{packageMetadataLoading?"Consultando…":"Consultar índice local"}</button>
          <button type="button" onClick={()=>void resolvePackageGraph()} disabled={packageResolutionLoading||!selectedManager||!packageName.trim()}>{packageResolutionLoading?"Analizando…":"Analizar dependencias"}</button>
          <button type="button" onClick={()=>void auditInstalledPackages()} disabled={packageAuditLoading||!selectedManager||!packageName.trim()}>{packageAuditLoading?"Auditando…":"Auditar instaladas"}</button>
        </div>
        {packageMetadataError&&<div className="workspace-error">{packageMetadataError}</div>}
        {packageResolutionError&&<div className="workspace-error">{packageResolutionError}</div>}
        {packageAuditError&&<div className="workspace-error">{packageAuditError}</div>}
        {packageAudit&&<div className="package-audit-result">
          <div className="tool-profile-head"><strong>ESTADO INSTALADO · {packageAudit.root}</strong><span className={packageAudit.missing_packages.length===0&&packageAudit.unknown_packages.length===0?"status-pill":"offline-label"}>{packageAudit.missing_packages.length===0&&packageAudit.unknown_packages.length===0?"DEPENDENCIAS PRESENTES":"REVISIÓN NECESARIA"}</span></div>
          <div className="package-resolution-stats"><span>{packageAudit.installed_count} instalados</span><span>{packageAudit.missing_packages.length} ausentes</span><span>{packageAudit.unknown_packages.length} desconocidos</span><span>{packageAudit.checks} consultas</span></div>
          <div className="package-audit-list">{packageAudit.installed_packages.map(item=><div key={item.package}><strong>{item.package}</strong><span className={item.status==="installed"?"audit-installed":item.status==="missing"?"audit-missing":"audit-unknown"}>{item.status==="installed"?"INSTALADO":item.status==="missing"?"AUSENTE":"DESCONOCIDO"}</span><small>{item.version||item.reason}</small></div>)}</div>
          {packageAudit.declared_conflicts_installed.length>0&&<div className="package-resolution-warnings"><b>Conflictos declarados instalados</b>{packageAudit.declared_conflicts_installed.map((item,index)=><div key={index}><strong>{item.package} ↔ {item.conflicts_with}</strong></div>)}</div>}
          {packageAudit.conflict_checks.length>0&&<div className="package-resolution-warnings"><b>Comprobación de paquetes en conflicto</b>{packageAudit.conflict_checks.map(item=><small key={item.package}>{item.package}: {item.status}</small>)}</div>}
          {packageAudit.version_constraints.length>0&&<div className="package-resolution-warnings"><b>Restricciones de versión instaladas</b>{packageAudit.version_constraints.map((item,index)=><div key={index}><strong>{item.package}</strong><span> · {item.constraint}</span><small>{item.status==="satisfied"?"CUMPLE":item.status==="unsatisfied"?"NO CUMPLE":item.status==="missing"?"NO INSTALADO":"NO VERIFICABLE"}{item.actual_version?" · instalada "+item.actual_version:""}{item.reason?" · "+item.reason:""}</small></div>)}</div>}
          <div className="notice"><ShieldCheck size={14}/><span>Consulta exacta al gestor local · sin red ni cambios. Se evalúan restricciones cuando existe comparador verificado. Límite: {packageAudit.limits.max_checks} comprobaciones y {packageAudit.limits.timeout_seconds}s por consulta.</span></div>
        </div>}

        {packageResolution&&<div className="package-resolution-result">
          <div className="tool-profile-head"><strong>GRAFO · {packageResolution.root}</strong><span className={packageResolution.status==="complete"?"status-pill":"offline-label"}>{packageResolution.status==="complete"?"ANÁLISIS COMPLETO":"ANÁLISIS PARCIAL"}</span></div>
          <div className="package-resolution-stats"><span>{packageResolution.nodes.length} paquetes</span><span>{packageResolution.edges.length} relaciones</span><span>{packageResolution.unresolved.length} sin resolver</span><span>{packageResolution.queries} consultas locales</span></div>
          <div className="package-resolution-nodes">{packageResolution.nodes.map(node=><div key={node.name}><strong>{node.name}</strong><small>{node.version||"versión no indicada"} · profundidad {node.depth}</small></div>)}</div>
          {packageResolution.edges.length>0&&<div className="package-resolution-edges"><b>Dependencias detectadas</b>{packageResolution.edges.map((edge,index)=><div key={index}><code>{edge.from} → {edge.to}</code><small>{edge.version_constraint?"Versión "+edge.version_constraint+" · "+(edge.constraint_status||"desconocida"):"Sin restricción de versión"}{" · Arquitectura "+(edge.architecture_status||"no requerida")}{" · Perfil "+(edge.profile_status||"no requerido")}</small></div>)}</div>}
          {packageResolution.unresolved.length>0&&<div className="package-resolution-warnings"><b>Dependencias sin resolver</b>{packageResolution.unresolved.map((item,index)=><div key={index}><strong>{item.package}</strong><small>{item.reason}{item.alternatives?.length?" · Alternativas: "+item.alternatives.join(", "):""}</small></div>)}</div>}
          {packageResolution.declared_conflicts.length>0&&<div className="package-resolution-warnings"><b>Conflictos declarados dentro del grafo</b>{packageResolution.declared_conflicts.map((item,index)=><div key={index}><strong>{item.package} ↔ {item.conflicts_with}</strong></div>)}</div>}
          {packageResolution.cycles.length>0&&<div className="package-resolution-warnings"><b>Ciclos detectados</b>{packageResolution.cycles.map((cycle,index)=><div key={index}><code>{cycle.join(" → ")}</code></div>)}</div>}
          {packageResolution.warnings.length>0&&<div className="package-resolution-warnings"><b>Advertencias</b>{packageResolution.warnings.slice(0,8).map((warning,index)=><small key={index}>{warning}</small>)}</div>}
          <div className="notice"><ShieldCheck size={14}/><span>Solo caché local · sin red · sin instalaciones. Se evalúan condiciones de arquitectura conocidas; perfiles de compilación no compatibles quedan como desconocidos. Las restricciones de versión se contrastan con la caché; la lista no representa paquetes instalados. Límites: {packageResolution.limits.max_nodes} nodos, {packageResolution.limits.max_queries} consultas y profundidad {packageResolution.limits.max_depth}.</span></div>
        </div>}
        {packageMetadata&&<div className="package-plan-result">
          <div className="tool-profile-head"><strong>{packageMetadata.manager} · {packageMetadata.query}</strong><span className={packageMetadata.status==="found"?"status-pill":"offline-label"}>{packageMetadata.status.toUpperCase()}</span></div>
          <p>{packageMetadata.reason}</p>
          <div className="package-metadata-records">{packageMetadata.records.length?packageMetadata.records.map((line,index)=><code key={index}>{line}</code>):<span>El índice local no devolvió registros.</span>}</div>
          <div className="notice"><ShieldCheck size={14}/><span>Consulta local de solo lectura · sin red · {packageMetadata.cache_only?"índice en caché":"caché no confirmada"}{packageMetadata.truncated?" · salida limitada":""}.</span></div>
        </div>}
      </div>
      <div className="notice"><ShieldCheck size={16}/><span>Auditoría de solo lectura: no instala, elimina ni actualiza. Los sondeos usan el catálogo fijo de UMA, sin shell y con límite de tiempo. La compatibilidad del host no confirma que cada paquete exista en los repositorios ni que esté verificado para esta arquitectura. La disponibilidad en Termux no significa que el binario esté empaquetado en la APK independiente. PTY Windows sigue pendiente de ConPTY.</span></div>
    </>}
  </section>;
}

type AgentInfo = {id:string;name:string;kind:string;description:string;capabilities:string[];configured:boolean;status:string};
function AgentsPanel({bridgeConnected,liveJobs,bridgeError}:{bridgeConnected:boolean;liveJobs:LiveJob[];bridgeError:string}) {
  const [agents,setAgents] = useState<AgentInfo[]>([]);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const load = async () => {
    setLoading(true);
    try {
      const response = await fetch("/api/agents",{cache:"no-store"});
      if(!response.ok) { const failure=await response.clone().json().catch(()=>({})) as {diagnostic_id?:string}; throw new Error("No se pudo consultar el catálogo local de agentes (HTTP "+response.status+")"+(failure.diagnostic_id?" · "+failure.diagnostic_id:"")+"."); }
      const data = await response.json();
      setAgents(Array.isArray(data.agents)?data.agents:[]);
      setError("");
    } catch(reason) { setError(reason instanceof Error?reason.message:"Error al consultar agentes."); }
    finally { setLoading(false); }
  };
  useEffect(()=>{void load();},[]);
  const statusLabel = (status:string) => status==="connected"?"CONECTADO":status==="adapter_ready"?"ADAPTADOR DETECTADO":"NO CONFIGURADO";
  return <section className="panel full-panel">
    <div className="panel-head"><div><h2>Centro de agentes</h2><p>Perfiles separados, adaptadores locales y capacidades explícitas.</p></div><button className="text-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
    {error&&<div className="workspace-error">{error}</div>}
    <div className="agent-adapter-grid">
      {agents.map(agent=><article className="agent-adapter-card" key={agent.id}>
        <div className="agent-adapter-head"><div className="agent-avatar"><Bot size={20}/></div><span className={agent.status==="connected"?"online-label":agent.status==="adapter_ready"?"status-pill":"offline-label"}>{statusLabel(agent.status)}</span></div>
        <strong>{agent.name}</strong><p>{agent.description}</p>
        <div className="tag-row">{agent.capabilities.map(cap=><i key={cap}>{cap.replaceAll("_"," ").toUpperCase()}</i>)}</div>
        <small>{agent.kind==="internal"?"Adaptador interno UMA":agent.configured?"Ejecutable local detectado; aún no se inicia conversación automáticamente.":"Configurable desde Termux, sin guardar claves en UMA."}</small>
      </article>)}
    </div>
    <div className="notice"><ShieldCheck size={16}/><span>Los perfiles son independientes. UMA no comparte conversaciones, tokens ni permisos entre agentes. La detección del ejecutable no significa que exista una sesión autenticada ni que el agente esté listo para conversar.</span></div>
    <div className="notice"><TerminalSquare size={16}/><span>Configurar desde el CLI local de UMA: <code>bash uma.sh agents list</code> · <code>bash uma.sh agents set nova /ruta/al/ejecutable</code> · <code>bash uma.sh agents set claude claude</code> · <code>bash uma.sh agents set codex codex</code> · <code>bash uma.sh agents remove ID</code>.</span></div>
    <div className="capability-grid"><Capability icon={<FileText/>} title="Archivos" text="Operaciones del Runtime local con rutas protegidas."/><Capability icon={<TerminalSquare/>} title="Procesos" text="Procesos acotados; no se considera un sandbox."/><Capability icon={<ShieldCheck/>} title="Aprobaciones" text="Solo el operador local puede aprobar acciones sensibles."/></div>
    <div className="live-job-list"><h3>Trabajos recientes del dispositivo</h3>{bridgeConnected&&liveJobs.length?liveJobs.map(job=><div className="live-job" key={job.id}><div><strong>{job.title}</strong><small>{job.completed_count}/{job.step_count} pasos · {job.id.slice(0,10)}</small></div><span className={job.approval_required?"job-waiting":"job-status"}>{job.approval_required?"REQUIERE APROBACIÓN":job.status.toUpperCase()}</span></div>):<p>{bridgeConnected?"No hay trabajos recientes.":bridgeError}</p>}</div>
  </section>;
}


type QueueInfo = {counts:Record<string,number>;active:number;max_active:number;max_workers:number};
function JobsPanel() {
  const [jobs,setJobs] = useState<LiveJob[]>([]);
  const [events,setEvents] = useState<LiveEvent[]>([]);
  const [queue,setQueue] = useState<QueueInfo>({counts:{},active:0,max_active:100,max_workers:2});
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState("");
  const [confirmJob,setConfirmJob] = useState<LiveJob|null>(null);
  const load = async () => {
    try {
      const [jobsResponse,queueResponse,eventsResponse] = await Promise.all([
        fetch("/api/jobs?limit=50",{cache:"no-store"}),
        fetch("/api/queue",{cache:"no-store"}),
        fetch("/api/events?limit=100",{cache:"no-store"})
      ]);
      if(!jobsResponse.ok || !queueResponse.ok || !eventsResponse.ok) throw new Error("No se pudo consultar el motor local de trabajos.");
      const [jobsData,queueData,eventData] = await Promise.all([jobsResponse.json(),queueResponse.json(),eventsResponse.json()]);
      setJobs(Array.isArray(jobsData.jobs)?jobsData.jobs:[]);
      setQueue(queueData);
      setEvents(Array.isArray(eventData.events)?eventData.events:[]);
      setError("");
    } catch(reason) {
      setError(reason instanceof Error?reason.message:"Error al consultar trabajos.");
    } finally { setLoading(false); }
  };
  useEffect(()=>{void load();const timer=window.setInterval(()=>void load(),5000);return()=>window.clearInterval(timer);},[]);
  const cancel = (job:LiveJob) => setConfirmJob(job);
  const confirmCancel = async () => {
    if(!confirmJob || busy) return;
    const job=confirmJob;
    setBusy(job.id);
    try {
      const response=await fetch("/api/jobs/"+encodeURIComponent(job.id)+"/cancel",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
      if(!response.ok) throw new Error("El motor no pudo cancelar el trabajo.");
      setConfirmJob(null);
      await load();
    } catch(reason) {setError(reason instanceof Error?reason.message:"No se pudo cancelar el trabajo.");}
    finally {setBusy("");}
  };
  const count=(key:string)=>queue.counts[key]||0;
  const label=(status:string)=>status==="approval_required"?"REQUIERE APROBACIÓN":status==="completed"?"COMPLETADO":status==="running"?"EN EJECUCIÓN":status==="queued"?"EN COLA":status==="failed"?"FALLÓ":status==="cancelled"?"CANCELADO":status.toUpperCase();
  return <section className="panel full-panel">
    <div className="panel-head"><div><h2>Motor de trabajos</h2><p>Cola acotada, ejecución concurrente, registros por trabajo y controles del operador.</p></div><button className="text-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
    <div className="job-queue-stats">
      <div><strong>{count("queued")}</strong><span>EN COLA</span></div>
      <div><strong>{count("running")}</strong><span>EJECUTANDO</span></div>
      <div><strong>{count("approval_required")}</strong><span>APROBACIÓN</span></div>
      <div><strong>{queue.active}/{queue.max_active}</strong><span>CAPACIDAD ACTIVA</span></div>
      <div><strong>{queue.max_workers}</strong><span>TRABAJADORES MÁX.</span></div>
    </div>
    {error&&<div className="workspace-error">{error}</div>}
    {loading&&!jobs.length?<div className="empty-state">Consultando trabajos locales…</div>:jobs.length?jobs.map(job=>{
      const logs=events.filter(event=>event.job_id===job.id).slice(-4).reverse();
      const canCancel=["queued","running","approval_required"].includes(job.status);
      const canResume=["failed","cancelled"].includes(job.status);
      return <article className="job-card" key={job.id}>
        <div className="job-card-head"><div><strong>{job.title}</strong><small>{job.id} · {job.completed_count}/{job.step_count} pasos · {job.updated?new Date(job.updated*1000).toLocaleString("es-HN"):"—"}</small></div><span className={"job-state "+job.status}>{label(job.status)}</span></div>
        <div className="job-progress"><i style={{width:Math.min(100,job.step_count?job.completed_count/job.step_count*100:0)+"%"}}/></div>
        <div className="job-card-actions">
          {canCancel&&<button className="text-btn" disabled={busy===job.id} onClick={()=>void cancel(job)}>{busy===job.id?"Cancelando…":"Cancelar trabajo"}</button>}
          {canResume&&<span className="job-resume-hint">Reanudar desde Termux: <code>bash uma.sh agentctl resume {job.id}</code></span>}
          {job.approval_required&&window.UMA?.requestApproval&&<button className="text-btn" disabled={busy===job.id} onClick={()=>window.UMA?.requestApproval?.(job.id)}>Revisar operación y aprobar una vez</button>}
          {job.approval_required&&!window.UMA?.requestApproval&&<span className="job-resume-hint">La aprobación exacta requiere confirmación local desde el dispositivo operador.</span>}
        </div>
        {logs.length>0&&<div className="job-log-list">{logs.map((event,index)=><div key={event.type+"-"+event.time+"-"+index}><time>{event.time?new Date(event.time*1000).toLocaleTimeString("es-HN"):"—"}</time><span>{event.type}</span><small>{event.detail.op||""}{typeof event.detail.index==="number"?" · paso "+(event.detail.index+1):""}</small></div>)}</div>}
      </article>;
    }):<div className="empty-state">No hay trabajos recientes en el motor local.</div>}
    {confirmJob&&<div className="uma-dialog-backdrop" onMouseDown={(event)=>{if(event.target===event.currentTarget&&!busy)setConfirmJob(null);}}>
      <section className="uma-dialog" role="dialog" aria-modal="true" aria-labelledby="job-cancel-title">
        <div className="uma-dialog-mark"><ShieldCheck size={18}/></div>
        <h2 id="job-cancel-title">Cancelar trabajo</h2>
        <p>¿Quieres solicitar la cancelación de <strong>{confirmJob.title}</strong>? El motor detendrá el trabajo de forma cooperativa cuando sea posible.</p>
        <div className="uma-dialog-actions"><button className="uma-dialog-secondary" onClick={()=>setConfirmJob(null)} disabled={!!busy}>Volver</button><button className="uma-dialog-danger" onClick={()=>void confirmCancel()} disabled={!!busy}>{busy?"Cancelando…":"Sí, cancelar"}</button></div>
      </section>
    </div>}
    <div className="notice"><ShieldCheck size={16}/><span>La consola puede solicitar cancelación. Las operaciones sensibles requieren revisar el paso exacto y confirmar una aprobación humana de un solo uso en el dispositivo operador.</span></div>
    <div className="notice"><TerminalSquare size={16}/><span>CLI: <code>bash uma.sh agentctl list</code> · <code>queue</code> · <code>show ID</code> · <code>events</code> · <code>cancel ID</code> · <code>resume ID</code> · <code>approve ID</code>.</span></div>
  </section>;
}

type Diagnostic = {id:string;time:number;updated:number;source:string;kind:string;message:string;stack:string;route:string;fingerprint:string;count:number;status:string};
function DiagnosticsPanel() {
  const [items,setItems] = useState<Diagnostic[]>([]);
  const [total,setTotal] = useState(0);
  const [loading,setLoading] = useState(true);
  const [message,setMessage] = useState("");
  const load = async () => {
    setLoading(true);
    try {
      const response=await fetch("/api/diagnostics?limit=50",{cache:"no-store"});
      if(!response.ok) throw new Error("No se pudo leer el registro local de errores.");
      const data=await response.json();setItems(data.reports||[]);setTotal(data.total||0);setMessage("");
    } catch(reason) {setMessage(reason instanceof Error?reason.message:"Error al consultar diagnósticos.");}
    finally {setLoading(false);}
  };
  useEffect(()=>{void load();const timer=window.setInterval(()=>void load(),10000);return()=>window.clearInterval(timer);},[]);
  const copy = async (item:Diagnostic) => {
    const text=["IDENTIFICADOR: "+item.id,"FECHA: "+new Date(item.time*1000).toISOString(),"ORIGEN: "+item.source,"TIPO: "+item.kind,"RUTA: "+item.route,"MENSAJE:",item.message,"TRAZA:",item.stack||"(sin stack)","HUELLA: "+item.fingerprint,"REPETICIONES: "+item.count].join("\n");
    try {await navigator.clipboard.writeText(text);setMessage("Diagnóstico "+item.id+" copiado.");}
    catch {setMessage("El navegador no permitió copiar. Selecciona el texto del reporte manualmente.");}
  };
  const manual = async () => {
    try {
      const response=await fetch("/api/diagnostics/report",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({source:"manual",kind:"Reporte solicitado",message:"El usuario solicita registrar un diagnóstico manual.",route:window.location.pathname})});
      if(!response.ok) throw new Error("No se pudo crear el reporte manual.");
      await load();
    } catch(reason) {setMessage(reason instanceof Error?reason.message:"No se pudo crear el reporte.");}
  };
  const selfTest = () => {
    const error = new Error("Prueba controlada del capturador de errores de UMA. No representa un fallo real.");
    error.name = "UMADiagnosticSelfTest";
    window.dispatchEvent(new ErrorEvent("error", {message:error.message,error}));
    setMessage("Prueba de captura enviada. El identificador aparecerá en el registro local.");
    window.setTimeout(()=>void load(),300);
  };
  return <section className="panel full-panel">
    <div className="panel-head"><div><h2>Identificador de errores</h2><p>Registro temporal local para compartir fallos y corregirlos sin adivinar.</p></div><div className="diagnostic-actions"><button className="text-btn" onClick={selfTest}><Bug size={14}/> Probar captura</button><button className="text-btn" onClick={()=>void manual()}><Plus size={14}/> Reportar problema</button><button className="text-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div></div>
    <div className="diagnostic-summary"><div><strong>{total}</strong><span>REPORTES GUARDADOS</span></div><div><strong>200</strong><span>LÍMITE LOCAL</span></div><div><strong>LOCAL</strong><span>NO SE ENVÍA A INTERNET</span></div></div>
    <div className="notice"><Bug size={16}/><span>UMA captura errores JavaScript, promesas rechazadas, fallos HTTP/API y de red, recursos que no cargan, errores React y respuestas backend 5xx. Genera IDs locales, aplica redacción de credenciales y conserva hasta 200 reportes. No registra deliberadamente contraseñas ni contenido de terminal.</span></div>
    {message&&<div className="notice">{message}</div>}
    {loading&&!items.length?<div className="empty-state">Cargando diagnósticos…</div>:items.length?items.map(item=><article className="diagnostic-card" key={item.id}>
      <div className="diagnostic-card-head"><div><strong>{item.id}</strong><span>{new Date(item.time*1000).toLocaleString("es-HN")} · {item.source} · {item.kind}</span></div><button className="text-btn copy-diagnostic" onClick={()=>void copy(item)}><Copy size={14}/> Copiar reporte</button></div>
      <p>{item.message}</p><small>{item.route||"/"} · {item.count} repetición(es)</small>
      {item.stack&&<details><summary>Ver traza técnica</summary><pre>{item.stack}</pre></details>}
    </article>):<div className="empty-state">No se han registrado errores. Si algo falla, aparecerá aquí con su identificador.</div>}
    <div className="notice warning"><ShieldCheck size={16}/><span>El registro es temporal y local. Antes de compartir un reporte, revísalo para confirmar que no contiene información privada. Puedes copiarlo y pegarlo aquí para que lo investiguemos.</span></div>
  </section>;
}

function Stat({icon,label,value,note,tone}:{icon:ReactNode;label:string;value:string;note:string;tone:string}) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><div className="stat-copy"><span>{label}</span><strong>{value}</strong><small>{note}</small></div></div>;
}
function HealthRow({label,value,tone}:{label:string;value:string;tone:string}) {
  return <div className="health-row"><span><i className={tone}/>{label}</span><b>{value}</b></div>;
}
function EventList({events,connected}:{events:LiveEvent[];connected:boolean}) {
  if (!connected) return <div className="empty-state">Sin conexión al Agent Bridge. No se muestran eventos inventados ni datos de demostración.</div>;
  return <div className="event-list">{events.length ? events.map((event,index) => <div className="event-row" key={`${event.job_id}-${event.time}-${index}`}><time>{event.time ? new Date(event.time * 1000).toLocaleTimeString("es-HN", {hour:"2-digit",minute:"2-digit",second:"2-digit"}) : "—"}</time><i className={event.type.includes("completed") ? "success" : event.type.includes("approval") ? "warn" : "info"}/><div><strong>{event.type}</strong><span>{[event.detail.op, typeof event.detail.index === "number" ? `paso ${event.detail.index + 1}` : ""].filter(Boolean).join(" · ") || "Evento del Agent Bridge"}</span></div><span className="event-origin">AGENT BRIDGE</span></div>) : <div className="empty-state">No hay eventos reales recientes en el nodo.</div>}</div>;
}
function Capability({icon,title,text}:{icon:ReactNode;title:string;text:string}) {
  return <div className="capability"><div>{icon}</div><strong>{title}</strong><span>{text}</span></div>;
}
