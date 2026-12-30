import { useCallback, useEffect, useRef, useState } from "react";
import { Maximize2, Minimize2, Play, Square, TerminalSquare, Wifi, WifiOff } from "lucide-react";

type Session = { id: string; status: string; created: number; updated: number };

async function api(path: string, method = "GET", body?: unknown) {
  const response = await fetch(path, {
    method,
    cache: "no-store",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "La terminal local no respondió.");
  return data;
}

export default function TerminalView({ onExit }: { onExit: () => void }) {
  const [session, setSession] = useState<Session | null>(null);
  const [connected, setConnected] = useState(false);
  const [input, setInput] = useState("");
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const outputRef = useRef<HTMLPreElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const cursorRef = useRef(0);
  const historyRef = useRef<string[]>([]);
  const historyIndex = useRef(-1);

  const append = useCallback((value: string) => {
    const node = outputRef.current;
    if (!node) return;
    const clean = value.replace(/\u001b\[[0-?]*[ -/]*[@-~]/g, "");
    node.textContent = (node.textContent + clean).slice(-180000);
    node.scrollTop = node.scrollHeight;
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const data = await api("/api/terminal/sessions");
        const existing = (data.sessions as Session[]).find((item) => item.status === "running");
        const active = existing || await api("/api/terminal/sessions", "POST", { rows: 28, cols: 90 });
        if (!alive) return;
        setSession(active);
        setConnected(true);
        setError("");
      } catch (reason) {
        if (alive) setError(reason instanceof Error ? reason.message : "No se pudo iniciar la terminal.");
      }
    })();
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (!session || session.status !== "running") return;
    let alive = true;
    const poll = async () => {
      try {
        const data = await api("/api/terminal/read?id=" + encodeURIComponent(session.id) + "&after=" + cursorRef.current);
        if (!alive) return;
        if (data.truncated) append("\n[UMA] La salida más antigua se descartó para proteger la memoria.\n");
        if (data.data) {
          const binary = atob(data.data);
          const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
          append(new TextDecoder().decode(bytes));
        }
        cursorRef.current = data.offset;
        if (data.status !== "running") {
          setSession((current) => current ? { ...current, status: data.status } : current);
          setConnected(false);
        }
      } catch (reason) {
        if (alive) setError(reason instanceof Error ? reason.message : "Se perdió la conexión con la sesión.");
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 250);
    return () => { alive = false; window.clearInterval(timer); };
  }, [session?.id, session?.status, append]);

  useEffect(() => {
    if (session?.status === "running") inputRef.current?.focus();
  }, [session?.id, session?.status]);

  const send = async (value: string) => {
    if (!session || session.status !== "running" || !value) return;
    try {
      await api("/api/terminal/input", "POST", { id: session.id, data: value });
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo enviar la entrada.");
    }
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    const command = input;
    setInput("");
    if (command.trim()) {
      historyRef.current = [command, ...historyRef.current.filter((item) => item !== command)].slice(0, 80);
      historyIndex.current = -1;
    }
    await send(command + "\r");
  };

  const stop = async () => {
    if (!session) return;
    setBusy(true);
    try {
      await api("/api/terminal/stop", "POST", { id: session.id });
      setSession({ ...session, status: "exited" });
      setConnected(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo detener la sesión.");
    } finally {
      setBusy(false);
    }
  };

  const restart = async () => {
    setBusy(true);
    cursorRef.current = 0;
    if (outputRef.current) outputRef.current.textContent = "";
    try {
      const next = await api("/api/terminal/sessions", "POST", { rows: 28, cols: 90 });
      setSession(next);
      setConnected(true);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo reiniciar la terminal.");
    } finally {
      setBusy(false);
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      const list = historyRef.current;
      if (!list.length) return;
      historyIndex.current = event.key === "ArrowUp"
        ? Math.min(historyIndex.current + 1, list.length - 1)
        : Math.max(historyIndex.current - 1, -1);
      setInput(historyIndex.current < 0 ? "" : list[historyIndex.current]);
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
      <div className="terminal-brand"><TerminalSquare size={18}/><div><strong>UMA TERMINAL</strong><span>{session ? "SESIÓN " + session.id.slice(0, 8) : "PREPARANDO SESIÓN"}</span></div></div>
      <div className="terminal-controls">
        <span className={connected ? "terminal-live" : "terminal-offline"}>{connected ? <Wifi size={14}/> : <WifiOff size={14}/>} {connected ? "PTY LOCAL ACTIVO" : "SIN SESIÓN ACTIVA"}</span>
        <button className="terminal-icon-btn" onClick={() => setExpanded(!expanded)} title={expanded ? "Salir de pantalla completa" : "Ampliar terminal"}>{expanded ? <Minimize2 size={16}/> : <Maximize2 size={16}/>}</button>
        {session?.status === "running" ? <button className="terminal-stop" onClick={() => void stop()} disabled={busy}><Square size={13}/> Detener</button> : <button className="terminal-start" onClick={() => void restart()} disabled={busy}><Play size={13}/> Nueva sesión</button>}
        <button className="terminal-exit" onClick={onExit}>Volver al panel</button>
      </div>
    </header>
    <div className="terminal-context"><span>DIRECTORIO</span><code>raíz del proyecto UMA</code><span>PROCESOS</span><code>{session?.status === "running" ? "1 activo" : "0 activos"}</code><span>ACCESO</span><code>operador local · no disponible para agentes</code></div>
    {error && <div className="terminal-error">{error}</div>}
    <div className="terminal-screen" onClick={() => inputRef.current?.focus()}>
      <div className="terminal-screen-bar"><span><i/><i/><i/></span><b>shell interactiva · pseudo-terminal POSIX</b><small>{session?.status === "running" ? "EN EJECUCIÓN" : "DETENIDA"}</small></div>
      <pre className="terminal-output-live" ref={outputRef}>UMA Terminal — consola local del operador{"\n"}Los comandos se ejecutan en este dispositivo, dentro del proyecto UMA.{"\n\n"}</pre>
      <form className="terminal-input-line" onSubmit={submit}>
        <label htmlFor="uma-terminal-input"><b>›</b></label>
        <input ref={inputRef} id="uma-terminal-input" value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={handleKeyDown} disabled={!connected} autoComplete="off" autoCapitalize="off" spellCheck={false} placeholder={connected ? "Escribe un comando…" : "Inicia una nueva sesión para continuar"} />
        <button type="submit" disabled={!connected || !input.trim()}>Enviar</button>
      </form>
    </div>
    <footer className="terminal-full-foot"><span>PTY local · salida en vivo · historial ↑/↓ · Ctrl+C interrumpe · Ctrl+D cierra entrada</span><span>{connected ? "CONECTADA A ESTE DISPOSITIVO" : "ESPERANDO PROCESO"}</span></footer>
  </section>;
}
