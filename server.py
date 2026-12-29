"""UMA: servidor MCP (Streamable HTTP o stdio) y panel. Sin dependencias.
python server.py PROYECTO [--stdio]      (stdio usa UMA_TOKEN)"""
import inspect, json, os, shlex, sys, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from core import Core, Denied, digest

VERSIONS = ("2025-03-26", "2025-06-18", "2025-11-25")
WEB = Path(__file__).parent / "web"
TOOLS = {}
CORES = {}
SETS = {}
FAILS = []

def tool(name, fn, readonly=False):
    TOOLS[name] = (fn, readonly)

def build(c):
    TOOLS.clear()
    for n, f in [("filesystem_list", c.list), ("filesystem_read", c.read), ("filesystem_search", c.search),
                 ("terminal_get_output", c.output), ("terminal_list_sessions", c.sessions), ("nova_inspect", c.nova)]:
        tool(n, f, True)
    for n, f in [("filesystem_write", c.write), ("filesystem_delete", c.delete), ("filesystem_create_directory", c.mkdir),
                 ("terminal_execute", c.execute), ("terminal_stop_process", c.stop)]:
        tool(n, f)
    tool("filesystem_copy", lambda who, src, dst: c.transfer(who, src, dst))
    tool("filesystem_move", lambda who, src, dst: c.transfer(who, src, dst, True))
    for op in ("status", "diff", "log", "branches"):
        tool("git_" + op, lambda who, op=op: c.git(who, op), True)
    for op in ("push", "pull"):
        tool("git_" + op, lambda who, op=op: c.git(who, op))
    tool("git_branch_create", lambda who, name: c.git(who, "branch_create", name))
    tool("git_commit", lambda who, message, paths: c.git(who, "commit", message, paths))
    return dict(TOOLS)

TYPES = {"argv": "array", "paths": "array", "timeout": "integer"}

def describe(name):
    fn, ro = TOOLS[name]
    params = [p for p in inspect.signature(fn).parameters.values() if p.name not in ("who", "move", "op")]
    props = {p.name: {"type": TYPES.get(p.name, "string"), **({"items": {"type": "string"}} if TYPES.get(p.name) == "array" else {})} for p in params}
    return {"name": name, "description": name.replace("_", " ") + ". Las operaciones sensibles piden aprobación humana: repite la llamada igual.",
            "inputSchema": {"type": "object", "properties": {**props, "project": {"type": "string"}}, "additionalProperties": False,
                            "required": [p.name for p in params if p.default is p.empty]},
            "annotations": {"readOnlyHint": ro}}

def rpc(client, m):
    who = client["name"]
    if not isinstance(m, dict) or "id" not in m:
        return None
    method, p = m.get("method"), m.get("params") or {}
    ok = lambda r: {"jsonrpc": "2.0", "id": m["id"], "result": r}
    err = lambda code, t: {"jsonrpc": "2.0", "id": m["id"], "error": {"code": code, "message": t}}
    if method == "initialize":
        v = p.get("protocolVersion")
        return ok({"protocolVersion": v if v in VERSIONS else "2025-06-18", "capabilities": {"tools": {}},
                   "serverInfo": {"name": "UMA", "version": "2.0"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [describe(n) for n in TOOLS]})
    if method != "tools/call":
        return err(-32601, "método no soportado")
    name, args = p.get("name"), p.get("arguments") or {}
    if name not in TOOLS:
        return err(-32602, "herramienta desconocida")
    schema = describe(name)["inputSchema"]
    args = dict(args)
    project = args.pop("project", "principal")
    if project not in SETS or project not in client.get("projects", ["principal"]):
        return err(-32602, "proyecto no autorizado")
    kinds = {"string": str, "array": list, "integer": int}
    if set(args) - set(schema["properties"]) or set(schema["required"]) - set(args) or any(
            type(v) is not kinds[schema["properties"][k]["type"]] for k, v in args.items()):
        return err(-32602, "argumentos no válidos")
    try:
        result, bad = SETS[project][name][0](who, **args), False
    except (Denied, OSError, ValueError) as e:
        result, bad = str(e), True
    text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
    return ok({"content": [{"type": "text", "text": text}], "isError": bad})

def tasks(core):
    f = core.state / "tasks.json"
    return json.loads(f.read_text()) if f.exists() else {}

def save_tasks(core, t):
    (core.state / "tasks.json").write_text(json.dumps(t))

LOCK = threading.Lock()

def tick(cores, now):
    core = cores["principal"]
    with LOCK:
        t = tasks(core)
        for i, j in t.items():
            if now >= j["next"] and not core.stopped():
                j["next"] = now + j["minutes"] * 60
                save_tasks(core, t)  # antes de ejecutar: un reinicio no la repite
                try:
                    j["last"] = cores[j.get("project", "principal")].execute("humano", j["argv"])
                except (Denied, OSError, KeyError) as e:
                    j["last"] = str(e)
        save_tasks(core, t)

def human(core, a, d):
    """Acciones del panel local, hechas por la persona."""
    if a == "run": return core.execute("humano", shlex.split(d["value"]), 3600, d.get("cwd", "."))
    if a == "output": return core.output("humano", d["value"])
    if a == "mkdir": return core.mkdir("humano", d["value"])
    if a in ("mv", "cp"): return core.transfer("humano", d["value"], d["to"], a == "mv")
    if a == "rm": return core.delete("humano", d["value"])
    if a == "ls": return core.list("humano", d["value"])
    if a == "read": return core.read("humano", d["value"])
    if a == "save": return core.write("humano", d["value"], d["text"], d.get("sha256", ""))
    with LOCK:
        t = tasks(core)
        if a == "task_add":
            argv, m = shlex.split(d["value"]), int(d["minutes"])
            if not argv or m < 1: raise ValueError("tarea no válida")
            t[str(time.time_ns())] = {"argv": argv, "minutes": m, "next": 0, "project": d.get("project", "principal")}
        elif a == "task_del": del t[d["value"]]
        else: raise ValueError("acción desconocida")
        save_tasks(core, t)
    return "ok"

def handler(core):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def send(self, code, body=b"", kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def admin(self):
            f = core.state / "panel.hash"
            remote = any(self.headers.get(h) for h in ("X-Forwarded-For", "Cf-Connecting-Ip", "Forwarded"))
            local = self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")
            return local and not remote and f.exists() and digest(self.headers.get("X-Admin", "")) == f.read_text()

        def do_GET(self):
            pages = {"/": "uma.html", "/panel": "panel.html"}
            if self.path in pages:
                return self.send(200, (WEB / pages[self.path]).read_bytes(), "text/html")
            if self.path != "/api/state":
                return self.send(405)
            if not self.admin():
                return self.send(401)
            audit = core.state / "audit.jsonl"
            self.send(200, {"stopped": core.stopped(), "tasks": tasks(core), "project": str(core.root), "projects": list(CORES), "tools": list(TOOLS),
                "agents": list(core.clients().values()),
                "pending": {f.name: json.loads(f.read_text()) for f in (core.state / "pending").iterdir()},
                "processes": [{"id": i, "agent": p["who"], "argv": p["argv"], "os_pid": p["proc"].pid, "seconds": int(time.time() - p["start"]), "exit": p["proc"].poll()} for c in CORES.values() for i, p in list(c.procs.items())],
                "audit": audit.read_text().splitlines()[-50:] if audit.exists() else []})

        def do_POST(self):
            origin = self.headers.get("Origin")
            if origin and origin.split("//")[-1].split(":")[0] not in ("127.0.0.1", "localhost"):
                return self.send(403)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 2_000_000:
                    return self.send(413)
                body = json.loads(self.rfile.read(size))
                if self.path == "/api/action":
                    if not self.admin():
                        return self.send(401)
                    a, v = body["action"], str(body.get("value", ""))
                    if a == "approve": core.approve(v)
                    elif a == "reject": (core.state / "pending" / Path(v).name).unlink()
                    elif a == "revoke": core.revoke(v)
                    elif a == "stop": (core.state / "STOP").touch()
                    elif a == "resume": (core.state / "STOP").unlink(missing_ok=True)
                    elif a == "kill":
                        for c in CORES.values():
                            if v in c.procs: c._kill(c.procs[v]["proc"])
                    else:
                        try:
                            return self.send(200, {"result": human(CORES[body.get("project", "principal")], a, body)})
                        except (Denied, OSError, ValueError, KeyError) as e:
                            return self.send(200, {"error": str(e)})
                    return self.send(200, {"ok": True})
                if self.path != "/mcp":
                    return self.send(401)
                FAILS[:] = [t for t in FAILS if time.time() - t < 60]
                if len(FAILS) >= 20:
                    return self.send(429)
                client = core.auth(self.headers.get("Authorization", "").removeprefix("Bearer "))
                if not client:
                    FAILS.append(time.time())
                    return self.send(401)
                reply = rpc(client, body)
                self.send(200, reply) if reply else self.send(202)
            except (ValueError, KeyError, OSError):
                self.send(400)
    return H

if __name__ == "__main__":
    state = os.environ.get("UMA_STATE", os.path.expanduser("~/.uma"))
    for a in sys.argv[1:]:
        if a != "--stdio":
            name, _, path = a.rpartition("=")
            CORES[name or "principal"] = Core(path, state)
            SETS[name or "principal"] = build(CORES[name or "principal"])
    core = CORES["principal"]
    if "--stdio" in sys.argv:
        for line in sys.stdin:
            client = core.auth(os.environ.get("UMA_TOKEN", ""))
            if not client:
                sys.exit("token no válido")
            reply = rpc(client, json.loads(line))
            if reply:
                print(json.dumps(reply), flush=True)
    else:
        port = int(os.environ.get("PORT", 8000))
        print(f"Panel: http://127.0.0.1:{port}/panel", flush=True)
        def loop():
            while True:
                try:
                    tick(CORES, time.time())
                except Exception as e:
                    print("planificador:", e, file=sys.stderr, flush=True)
                time.sleep(5)
        threading.Thread(target=loop, daemon=True).start()
        ThreadingHTTPServer(("127.0.0.1", port), handler(core)).serve_forever()
