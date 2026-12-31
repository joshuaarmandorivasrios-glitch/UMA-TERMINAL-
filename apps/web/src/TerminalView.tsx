import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
import {
  Maximize2, Minimize2, Square, TerminalSquare, Wifi, WifiOff,
  Plus, X, Pencil, RefreshCw, CircleDot, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, Trash2
} from "lucide-react";

type Session = { id: string; title: string; status: string; created: number; updated: number; project_id?: string | null; project_name?: string | null };
type SessionList = { sessions: Session[]; active_limit: number };

async function api(path: string, method = "GET", body?: unknown) {
  const response = await fetch(path, {
    method, cache: "no-store",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "La terminal local no respondió.");
  return data;
}

const initialOutput = "UMA Terminal — consola local del operador\r\nLos comandos se ejecutan en este dispositivo, dentro del proyecto autorizado.\r\n\r\n";
const MAX_SESSION_BUFFER = 180000;

export default function TerminalView({ onExit, projectId }: { onExit: () => void; projectId?: string }) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeId, setActiveId] = useState("");
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [ctrlMode, setCtrlMode] = useState(false);
  const ctrlModeRef = useRef(false);
  const hostRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const activeIdRef = useRef("");
  const cursorRef = useRef<Record<string, number>>({});
  const buffersRef = useRef<Record<string, string>>({});
  const bootPromiseRef = useRef<Promise<Session[]> | null>(null);

  const active = useMemo(() => sessions.find((item) => item.id === activeId) || null, [sessions, activeId]);
  const runningCount = sessions.filter((item) => item.status === "running").length;
  activeIdRef.current = activeId;

  const refresh = useCallback(async () => {
    const data = await api("/api/terminal/sessions") as SessionList;
    setSessions(data.sessions || []);
    return data.sessions || [];
  }, []);

  const send = useCallback(async (value: string, sessionId?: string) => {
    const id = sessionId || activeIdRef.current;
    if (!id || !value) return;
    try {
      await api("/api/terminal/input", "POST", { id, data: value });
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo enviar la entrada.");
    }
  }, []);

  const createSession = useCallback(async () => {
    setBusy(true);
    try {
      const terminal = termRef.current;
      const cols = terminal?.cols || 100;
      const rows = terminal?.rows || 28;
      const next = await api("/api/terminal/sessions", "POST", { rows, cols, project_id: projectId }) as Session;
      buffersRef.current[next.id] = initialOutput;
      cursorRef.current[next.id] = 0;
      setSessions((current) => [next, ...current.filter((item) => item.id !== next.id)].slice(0, 20));
      setActiveId(next.id);
      setConnected(true);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo crear la sesión.");
    } finally {
      setBusy(false);
    }
  }, [projectId]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || termRef.current) return;
    const terminal = new Terminal({
      cursorBlink: true,
      convertEol: false,
      scrollback: 5000,
      fontSize: 12,
      fontFamily: "'DM Mono', 'Cascadia Code', monospace",
      lineHeight: 1.25,
      allowTransparency: false,
      theme: {
        background: "#071116",
        foreground: "#d8e9e4",
        cursor: "#79e0cb",
        cursorAccent: "#071116",
        selectionBackground: "#285d5a",
        black: "#102027",
        red: "#ef8585",
        green: "#8bd8ad",
        yellow: "#e7c17c",
        blue: "#8eabed",
        magenta: "#c5a1df",
        cyan: "#78d9d1",
        white: "#d8e9e4",
        brightBlack: "#71868a",
        brightRed: "#ff9b9b",
        brightGreen: "#a5edbf",
        brightYellow: "#f4d69b",
        brightBlue: "#a9c0ff",
        brightMagenta: "#d7b6f0",
        brightCyan: "#9bf0e7",
        brightWhite: "#ffffff"
      }
    });
    const fit = new FitAddon();
    terminal.loadAddon(fit);
    terminal.open(host);
    termRef.current = terminal;
    fitRef.current = fit;
    const dataSubscription = terminal.onData((data) => {
      if (ctrlModeRef.current && data.length === 1 && /^[a-z]$/i.test(data)) {
        ctrlModeRef.current = false;
        setCtrlMode(false);
        void send(String.fromCharCode(data.toUpperCase().charCodeAt(0) - 64));
      } else {
        void send(data);
      }
    });
    const resizeSubscription = terminal.onResize(({ rows, cols }) => {
      const id = activeIdRef.current;
      if (id) void api("/api/terminal/resize", "POST", { id, rows, cols }).catch((reason) => {
        setError(reason instanceof Error ? reason.message : "No se pudo ajustar el tamaño de la terminal.");
      });
    });
    const resize = () => {
      try { fit.fit(); } catch { /* El contenedor puede estar oculto durante una transición. */ }
    };
    const observer = new ResizeObserver(resize);
    observer.observe(host);
    window.addEventListener("orientationchange", resize);
    window.addEventListener("resize", resize);
    requestAnimationFrame(resize);
    return () => {
      observer.disconnect();
      window.removeEventListener("orientationchange", resize);
      window.removeEventListener("resize", resize);
      dataSubscription.dispose();
      resizeSubscription.dispose();
      terminal.dispose();
      termRef.current = null;
      fitRef.current = null;
    };
  }, [send]);

  useEffect(() => {
    let alive = true;
    if (!bootPromiseRef.current) {
      bootPromiseRef.current = (async () => {
        const data = await api("/api/terminal/sessions") as SessionList;
        const rows = data.sessions || [];
        if (rows.some((item) => item.status === "running")) return rows;
        const terminal = termRef.current;
        const next = await api("/api/terminal/sessions", "POST", {
          rows: terminal?.rows || 28, cols: terminal?.cols || 100, project_id: projectId
        }) as Session;
        return [next, ...rows.filter((item) => item.id !== next.id)].slice(0, 20);
      })();
    }
    bootPromiseRef.current.then((rows) => {
      if (!alive) return;
      setSessions(rows);
      const existing = rows.find((item) => item.status === "running");
      if (existing) {
        setActiveId(existing.id);
        setConnected(true);
      } else {
        setActiveId("");
        setConnected(false);
      }
      rows.forEach((item) => {
        if (item.status === "running" && buffersRef.current[item.id] === undefined) {
          buffersRef.current[item.id] = "";
          cursorRef.current[item.id] = 0;
        }
      });
      setError("");
    }).catch((reason) => {
      if (alive) setError(reason instanceof Error ? reason.message : "No se pudo iniciar la terminal.");
    });
    return () => { alive = false; };
  }, [projectId]);

  useEffect(() => {
    const terminal = termRef.current;
    if (!terminal) return;
    terminal.reset();
    const previous = buffersRef.current[activeId] || "";
    if (previous) terminal.write(previous);
    requestAnimationFrame(() => {
      try { fitRef.current?.fit(); } catch { /* Contenedor temporalmente oculto. */ }
    });
  }, [activeId]);

  useEffect(() => {
    if (!active || active.status !== "running") {
      setConnected(false);
      return;
    }
    setConnected(true);
    let alive = true;
    let pending = false;
    const poll = async () => {
      if (pending) return;
      pending = true;
      try {
        const cursor = cursorRef.current[active.id] || 0;
        const data = await api("/api/terminal/read?id=" + encodeURIComponent(active.id) + "&after=" + cursor);
        if (!alive) return;
        if (data.truncated) {
          const notice = "\r\n[UMA] La salida anterior se limitó para proteger la memoria.\r\n";
          buffersRef.current[active.id] = notice;
          termRef.current?.write(notice);
        }
        if (data.data) {
          const binary = atob(data.data);
          const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
          const decoded = new TextDecoder().decode(bytes);
          buffersRef.current[active.id] = ((buffersRef.current[active.id] || "") + decoded).slice(-MAX_SESSION_BUFFER);
          termRef.current?.write(decoded);
        }
        cursorRef.current[active.id] = data.offset;
        if (data.status !== "running") {
          setSessions((current) => current.map((item) => item.id === active.id ? { ...item, status: data.status } : item));
          setConnected(false);
        }
        setError("");
      } catch (reason) {
        if (alive) setError(reason instanceof Error ? reason.message : "Se perdió la conexión con la sesión.");
      } finally {
        pending = false;
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 180);
    return () => { alive = false; window.clearInterval(timer); };
  }, [active?.id, active?.status]);

  const stop = async () => {
    if (!active) return;
    setBusy(true);
    try {
      const result = await api("/api/terminal/stop", "POST", { id: active.id });
      setSessions((current) => current.map((item) => item.id === active.id ? { ...item, status: result.status } : item));
      setConnected(false);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo detener la sesión.");
    } finally {
      setBusy(false);
    }
  };

  const rename = async () => {
    if (!active) return;
    const title = window.prompt("Nombre para esta terminal:", active.title);
    if (title === null) return;
    setBusy(true);
    try {
      const result = await api("/api/terminal/rename", "POST", { id: active.id, title });
      setSessions((current) => current.map((item) => item.id === active.id ? { ...item, title: result.title } : item));
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo cambiar el nombre.");
    } finally {
      setBusy(false);
    }
  };

  const close = async (session: Session) => {
    if (!window.confirm("¿Cerrar " + session.title + "? Se detendrán sus procesos.")) return;
    setBusy(true);
    try {
      await api("/api/terminal/close", "POST", { id: session.id });
      setSessions((current) => current.map((item) => item.id === session.id ? { ...item, status: "closed" } : item));
      if (activeId === session.id) {
        const next = sessions.find((item) => item.id !== session.id && item.status === "running");
        if (next) setActiveId(next.id);
        else setConnected(false);
      }
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo cerrar la sesión.");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (session: Session) => {
    if (!window.confirm("¿Borrar definitivamente " + session.title + "? Se detendrá si sigue activa y se eliminará su historial local.")) return;
    setBusy(true);
    try {
      await api("/api/terminal/delete", "POST", { id: session.id });
      const remaining = sessions.filter((item) => item.id !== session.id);
      setSessions(remaining);
      if (activeId === session.id) {
        const next = remaining.find((item) => item.status === "running") || remaining[0];
        setActiveId(next?.id || "");
        setConnected(next?.status === "running");
      }
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo borrar la sesión.");
    } finally {
      setBusy(false);
    }
  };

  const refreshSessions = async () => {
    setRefreshing(true);
    try { await refresh(); setError(""); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "No se pudo actualizar la lista."); }
    finally { setRefreshing(false); }
  };

  const toggleCtrl = () => {
    setCtrlMode((current) => {
      ctrlModeRef.current = !current;
      return !current;
    });
    termRef.current?.focus();
  };

  const sendKey = (value: string) => {
    if (ctrlMode && value.length === 1 && /^[a-z]$/i.test(value)) {
      void send(String.fromCharCode(value.toUpperCase().charCodeAt(0) - 64));
    } else {
      void send(value);
    }
    setCtrlMode(false);
    termRef.current?.focus();
  };

  return <section className={"terminal-full " + (expanded ? "terminal-expanded" : "")}>
    <header className="terminal-full-head">
      <div className="terminal-brand"><TerminalSquare size={18}/><div><strong>UMA TERMINAL</strong><span>{active ? active.title + " · " + (active.project_name || "UMA") + " · " + active.id.slice(0, 8) : "GESTOR DE SESIONES"}</span></div></div>
      <div className="terminal-controls">
        <span className={connected ? "terminal-live" : "terminal-offline"}>{connected ? <Wifi size={14}/> : <WifiOff size={14}/>} {connected ? runningCount + " SESIÓN(ES) ACTIVA(S)" : "SIN SESIÓN ACTIVA"}</span>
        <button className="terminal-icon-btn" onClick={() => setExpanded(!expanded)} title={expanded ? "Salir de pantalla completa" : "Ampliar terminal"}>{expanded ? <Minimize2 size={16}/> : <Maximize2 size={16}/>}</button>
        {active && <button className="terminal-icon-btn" onClick={() => void rename()} disabled={busy} title="Renombrar sesión"><Pencil size={15}/></button>}
        <button className="terminal-icon-btn" onClick={() => void refreshSessions()} disabled={refreshing} title="Actualizar sesiones"><RefreshCw size={15}/></button>
        <button className="terminal-start" onClick={() => void createSession()} disabled={busy || runningCount >= 3}><Plus size={14}/> Nueva terminal</button>
        {active?.status === "running" && <button className="terminal-stop" onClick={() => void stop()} disabled={busy}><Square size={13}/> Detener</button>}
        <button className="terminal-exit" onClick={onExit}>Volver al panel</button>
      </div>
    </header>

    <nav className="terminal-tabs" aria-label="Sesiones de terminal">
      <div className="terminal-tabs-scroll">
        {sessions.map((item) => <div key={item.id} className={"terminal-tab " + (activeId === item.id ? "selected" : "")}>
          <button className="terminal-tab-select" onClick={() => setActiveId(item.id)} title={item.title}>
            <CircleDot size={11} className={item.status === "running" ? "tab-running" : "tab-stopped"}/>
            <span>{item.title}</span>
          </button>
          <button className="terminal-tab-close" onClick={() => void close(item)} title="Cerrar sesión"><X size={12}/></button>\n          <button className="terminal-tab-close" onClick={() => void remove(item)} title="Borrar sesión e historial" disabled={busy}><Trash2 size={12}/></button>
        </div>)}
      </div>
      <button className="terminal-refresh" onClick={() => void refreshSessions()} disabled={refreshing} title="Actualizar sesiones"><RefreshCw size={14}/></button>
    </nav>

    <div className="terminal-xterm-shell">
      <div className="terminal-xterm-toolbar">
        <span>{active ? (active.project_name || "Proyecto autorizado") : "Sin sesión seleccionada"}</span>
        <span>{active?.status === "running" ? "PTY · ANSI · INTERACTIVA" : "SESIÓN DETENIDA"}</span>
      </div>
      <div className="terminal-xterm-host" ref={hostRef} onClick={() => termRef.current?.focus()} />
      <div className="terminal-mobile-keys" aria-label="Teclas rápidas de terminal">
        <button className={ctrlMode ? "key-active" : ""} onClick={toggleCtrl}>Ctrl</button>
        <button onClick={() => sendKey("\u001b")}>Esc</button>
        <button onClick={() => sendKey("\t")}>Tab</button>
        <button onClick={() => sendKey("\u001b[A")}><ArrowUp size={14}/></button>
        <button onClick={() => sendKey("\u001b[B")}><ArrowDown size={14}/></button>
        <button onClick={() => sendKey("\u001b[D")}><ArrowLeft size={14}/></button>
        <button onClick={() => sendKey("\u001b[C")}><ArrowRight size={14}/></button>
        <button onClick={() => sendKey("\u0003")}>^C</button>
        <button onClick={() => sendKey("\u0004")}>^D</button>
        <button onClick={() => sendKey("\u000c")}>^L</button>
      </div>
    </div>
    {error && <div className="terminal-error" role="status">{error}</div>}
    <footer className="terminal-full-foot"><span>PTY LOCAL · SIN EXPOSICIÓN PÚBLICA</span><span>La terminal usa los permisos de tu usuario Android/Linux; revisa los comandos antes de ejecutarlos.</span></footer>
  </section>;
}
