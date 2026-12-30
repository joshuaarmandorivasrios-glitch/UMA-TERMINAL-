import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Maximize2, Minimize2, Play, Square, TerminalSquare, Wifi, WifiOff,
  Plus, X, Pencil, RefreshCw, CircleDot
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

const initialOutput = "UMA Terminal — consola local del operador\nLos comandos se ejecutan en este dispositivo, dentro del proyecto UMA.\n\n";

export default function TerminalView({ onExit, projectId }: { onExit: () => void; projectId?: string }) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeId, setActiveId] = useState("");
  const [outputs, setOutputs] = useState<Record<string, string>>({});
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const outputRef = useRef<HTMLPreElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const cursorRef = useRef<Record<string, number>>({});
  const historyRef = useRef<Record<string, string[]>>({});
  const historyIndexRef = useRef<Record<string, number>>({});
  const bootPromiseRef = useRef<Promise<Session[]> | null>(null);

  const active = useMemo(() => sessions.find((item) => item.id === activeId) || null, [sessions, activeId]);
  const runningCount = sessions.filter((item) => item.status === "running").length;

  const refresh = useCallback(async () => {
    const data = await api("/api/terminal/sessions") as SessionList;
    setSessions(data.sessions || []);
    return data.sessions || [];
  }, []);

  const createSession = useCallback(async () => {
    setBusy(true);
    try {
      const next = await api("/api/terminal/sessions", "POST", { rows: 28, cols: 100, project_id: projectId }) as Session;
      setSessions((current) => [next, ...current.filter((item) => item.id !== next.id)].slice(0, 20));
      setActiveId(next.id);
      setOutputs((current) => ({ ...current, [next.id]: initialOutput }));
      cursorRef.current[next.id] = 0;
      setConnected(true);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo crear la sesión.");
    } finally {
      setBusy(false);
    }
  }, [projectId]);

  useEffect(() => {
    let alive = true;
    if (!bootPromiseRef.current) {
      bootPromiseRef.current = (async () => {
        const data = await api("/api/terminal/sessions") as SessionList;
        const rows = data.sessions || [];
        if (rows.some((item) => item.status === "running")) return rows;
        const next = await api("/api/terminal/sessions", "POST", { rows: 28, cols: 100, project_id: projectId }) as Session;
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
      setOutputs((current) => {
        const next = { ...current };
        rows.forEach((item) => {
          if (item.status === "running" && next[item.id] === undefined) next[item.id] = initialOutput;
        });
        return next;
      });
      setError("");
    }).catch((reason) => {
      if (alive) setError(reason instanceof Error ? reason.message : "No se pudo iniciar la terminal.");
    });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (!active || active.status !== "running") {
      setConnected(false);
      return;
    }
    setConnected(true);
    let alive = true;
    const poll = async () => {
      try {
        const cursor = cursorRef.current[active.id] || 0;
        const data = await api("/api/terminal/read?id=" + encodeURIComponent(active.id) + "&after=" + cursor);
        if (!alive) return;
        if (data.truncated) {
          setOutputs((current) => ({ ...current, [active.id]: (current[active.id] || initialOutput) + "\n[UMA] La salida anterior se limitó para proteger la memoria.\n" }));
        }
        if (data.data) {
          const binary = atob(data.data);
          const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
          const decoded = new TextDecoder().decode(bytes);
          setOutputs((current) => ({ ...current, [active.id]: ((current[active.id] || initialOutput) + decoded).slice(-180000) }));
        }
        cursorRef.current[active.id] = data.offset;
        if (data.status !== "running") {
          setSessions((current) => current.map((item) => item.id === active.id ? { ...item, status: data.status } : item));
          setConnected(false);
        }
        setError("");
      } catch (reason) {
        if (alive) setError(reason instanceof Error ? reason.message : "Se perdió la conexión con la sesión.");
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 250);
    return () => { alive = false; window.clearInterval(timer); };
  }, [active?.id, active?.status]);

  useEffect(() => {
    if (outputRef.current) outputRef.current.scrollTop = outputRef.current.scrollHeight;
  }, [outputs, activeId]);

  useEffect(() => {
    if (active?.status === "running") inputRef.current?.focus();
  }, [active?.id, active?.status]);

  const send = async (value: string) => {
    if (!active || active.status !== "running" || !value) return;
    try {
      await api("/api/terminal/input", "POST", { id: active.id, data: value });
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo enviar la entrada.");
    }
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!active) return;
    const command = inputs[active.id] || "";
    setInputs((current) => ({ ...current, [active.id]: "" }));
    if (command.trim()) {
      const previous = historyRef.current[active.id] || [];
      historyRef.current[active.id] = [command, ...previous.filter((item) => item !== command)].slice(0, 80);
      historyIndexRef.current[active.id] = -1;
    }
    await send(command + "\r");
  };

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

  const refreshSessions = async () => {
    setRefreshing(true);
    try { await refresh(); setError(""); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "No se pudo actualizar la lista."); }
    finally { setRefreshing(false); }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (!active) return;
    const list = historyRef.current[active.id] || [];
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      const current = historyIndexRef.current[active.id] ?? -1;
      const next = event.key === "ArrowUp" ? Math.min(current + 1, list.length - 1) : Math.max(current - 1, -1);
      historyIndexRef.current[active.id] = next;
      setInputs((state) => ({ ...state, [active.id]: next < 0 ? "" : list[next] }));
    } else if (event.key === "Tab") {
      event.preventDefault();
      void send("\t");
    } else if (event.key === "c" && event.ctrlKey) {
      event.preventDefault();
      void send("\u0003");
    } else if (event.key === "d" && event.ctrlKey) {
      event.preventDefault();
      void send("\u0004");
    } else if (event.key === "l" && event.ctrlKey) {
      event.preventDefault();
      void send("\u000c");
    }
  };

  return <section className={"terminal-full " + (expanded ? "terminal-expanded" : "")}>
    <header className="terminal-full-head">
      <div className="terminal-brand"><TerminalSquare size={18}/><div><strong>UMA TERMINAL</strong><span>{active ? active.title + " · " + (active.project_name || "UMA") + " · " + active.id.slice(0, 8) : "GESTOR DE SESIONES"}</span></div></div>
      <div className="terminal-controls">
        <span className={connected ? "terminal-live" : "terminal-offline"}>{connected ? <Wifi size={14}/> : <WifiOff size={14}/>} {connected ? runningCount + " SESIÓN(ES) ACTIVA(S)" : "SIN SESIÓN ACTIVA"}</span>
        <button className="terminal-icon-btn" onClick={() => setExpanded(!expanded)} title={expanded ? "Salir de pantalla completa" : "Ampliar terminal"}>{expanded ? <Minimize2 size={16}/> : <Maximize2 size={16}/>}</button>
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
          <button className="terminal-tab-close" onClick={() => void close(item)} title="Cerrar sesión" disabled={busy}><X size={12}/></button>
        </div>)}
      </div>
      <button className="terminal-refresh" onClick={() => void refreshSessions()} disabled={refreshing} title="Actualizar sesiones"><RefreshCw size={14}/></button>
    </nav>

    <div className="terminal-context"><span>DIRECTORIO</span><code>{active?.project_name || "raíz del proyecto UMA"}</code><span>PROCESOS</span><code>{runningCount} / 3 activos</code><span>ACCESO</span><code>operador local · no disponible para agentes</code></div>
    {error && <div className="terminal-error">{error}</div>}
    <div className="terminal-screen" onClick={() => inputRef.current?.focus()}>
      <div className="terminal-screen-bar"><span><i/><i/><i/></span><b>{active ? active.title : "sin sesión seleccionada"} · pseudo-terminal POSIX</b><small>{active?.status === "running" ? "EN EJECUCIÓN" : active?.status === "interrupted" ? "INTERRUMPIDA" : active?.status === "closed" ? "CERRADA" : "DETENIDA"}</small></div>
      <pre className="terminal-output-live" ref={outputRef}>{outputs[activeId] || (active?.status === "interrupted" ? "Esta sesión fue interrumpida al apagarse la consola. Su metadato se recuperó; crea una terminal nueva para continuar.\n" : initialOutput)}</pre>
      <form className="terminal-input-line" onSubmit={submit}>
        <label htmlFor="uma-terminal-input"><b>›</b></label>
        <input ref={inputRef} id="uma-terminal-input" value={activeId ? inputs[activeId] || "" : ""} onChange={(event) => activeId && setInputs((current) => ({ ...current, [activeId]: event.target.value }))} onKeyDown={handleKeyDown} disabled={!connected || active?.status !== "running"} autoComplete="off" autoCapitalize="off" spellCheck={false} placeholder={connected ? "Escribe un comando…" : "Selecciona una sesión activa o crea una nueva"} />
        <button type="submit" disabled={!connected || active?.status !== "running" || !(inputs[activeId] || "").trim()}>Enviar</button>
      </form>
    </div>
    <footer className="terminal-full-foot"><span>Hasta 3 PTY · pestañas independientes · historial ↑/↓ por sesión · Ctrl+C interrumpe</span><span>{connected ? "SESIÓN LOCAL CONECTADA" : "METADATOS DE SESIÓN GUARDADOS"}</span></footer>
  </section>;
}
