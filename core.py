"""Núcleo de UMA: permisos, archivos, procesos, Git. Solo librería estándar (POSIX)."""
import hashlib, json, os, resource, secrets, shutil, signal, subprocess, tempfile, threading, time
from pathlib import Path

SECRET = (".env", ".pem", ".key", "id_rsa", "id_ed25519", "credentials", ".netrc", ".npmrc")
MAX = 1_000_000
digest = lambda s: hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()

class Denied(Exception):
    pass

class Core:
    def __init__(self, root, state):
        self.root, self.state = Path(root).resolve(), Path(state).resolve()
        if self.state.is_relative_to(self.root):
            raise ValueError("El estado debe estar fuera del proyecto")
        for d in ("pending", "approved", "out", "backup"):
            (self.state / d).mkdir(parents=True, exist_ok=True, mode=0o700)
        self.procs, self.calls, self.lock = {}, {}, threading.Lock()

    # Clientes
    def clients(self):
        f = self.state / "clients.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def add_client(self, name, level, *projects):
        if name == "humano":
            raise Denied("nombre reservado")
        token = secrets.token_urlsafe(32)
        c = {k: v for k, v in self.clients().items() if v["name"] != name}
        c[digest(token)] = {"name": name, "level": min(int(level), 2), "projects": list(projects) or ["principal"],
                            "exp": time.time() + 86400 * int(os.environ.get("UMA_TOKEN_DAYS", "90"))}
        (self.state / "clients.json").write_text(json.dumps(c))
        return token

    def revoke(self, name):
        c = {k: v for k, v in self.clients().items() if v["name"] != name}
        (self.state / "clients.json").write_text(json.dumps(c))

    def auth(self, token):
        c = self.clients().get(digest(token))
        return c if c and c.get("exp", 0) > time.time() else None

    # Política
    def stopped(self):
        return (self.state / "STOP").exists()

    def check(self, who, level, action, args):
        c = next((v for v in self.clients().values() if v["name"] == who and v.get("exp", 0) > time.time()), None)
        if who == "humano":  # solo lo usa el panel autenticado
            c = {"level": 3}
        now = time.time()
        recent = [t for t in self.calls.get(who, []) if now - t < 60]
        self.calls[who] = recent + [now]
        key = digest(json.dumps([str(self.root), who, action, args], sort_keys=True))[:16]
        def log(result):
            with open(self.state / "audit.jsonl", "a") as f:
                f.write(json.dumps({"t": now, "client": who, "action": action, "id": key, "result": result}) + "\n")
        error = ("parada de emergencia activa" if self.stopped() else
                 "cliente revocado" if not c else
                 "demasiadas llamadas" if len(recent) >= 60 and who != "humano" else
                 "nivel insuficiente" if level > c["level"] else None)
        if not error and level >= 2 and who != "humano":
            ok = self.state / "approved" / key
            try:
                fresh = now - ok.stat().st_mtime < 600
                ok.unlink()  # un solo uso
            except FileNotFoundError:
                fresh = False
            if not fresh:
                (self.state / "pending" / key).write_text(json.dumps([who, action, args, str(self.root)], indent=1, ensure_ascii=False))
                error = f"requiere aprobación {key}; tras aprobarla repite la misma llamada"
        log(error or "permitido")
        if error:
            raise Denied(error)

    def approve(self, key):
        p = self.state / "pending" / Path(key).name
        p.rename(self.state / "approved" / p.name)
        os.utime(self.state / "approved" / p.name)

    # Archivos
    def path(self, path):
        p = (self.root / path).resolve()
        if not p.is_relative_to(self.root):
            raise Denied("ruta fuera del proyecto")
        for part in p.relative_to(self.root).parts:
            low = part.lower()
            if low == ".git" or low.startswith(".env") or low.endswith(SECRET):
                raise Denied("ruta protegida")
        return p

    def list(self, who, path="."):
        self.check(who, 0, "list", [path])
        return sorted(x.name + ("/" if x.is_dir() else "") for x in self.path(path).iterdir())

    def read(self, who, path):
        self.check(who, 0, "read", [path])
        p = self.path(path)
        if p.stat().st_size > MAX:
            raise Denied("archivo demasiado grande")
        data = p.read_bytes()
        if b"\0" in data:
            raise Denied("archivo binario")
        return {"sha256": digest(data), "text": data.decode("utf-8", "replace")}

    def write(self, who, path, text, expected_sha256=""):
        p = self.path(path)
        if len(text) > MAX:
            raise Denied("contenido demasiado grande")
        with self.lock:
            exists = p.exists()
            if exists and digest(p.read_bytes()) != expected_sha256:
                raise Denied("el archivo cambió o falta expected_sha256: léelo de nuevo")
            self.check(who, 2 if exists else 1, "write", [path, text, expected_sha256])
            p.parent.mkdir(parents=True, exist_ok=True)
            if exists:
                shutil.copy2(p, self.state / "backup" / f"{time.time_ns()}-{p.name}")
            fd, tmp = tempfile.mkstemp(dir=p.parent)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.chmod(tmp, p.stat().st_mode if exists else 0o644)
            os.replace(tmp, p)
        return "guardado"

    def delete(self, who, path):
        p = self.path(path)
        if not p.is_file():
            raise Denied("solo se borran archivos")
        self.check(who, 2, "delete", [path, digest(p.read_bytes())])
        shutil.move(p, self.state / "backup" / f"{time.time_ns()}-{p.name}")
        return "movido a copias de seguridad"

    def search(self, who, text):
        self.check(who, 0, "search", [text])
        hits = []
        for base, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".venv")]
            for name in files:
                f = Path(base, name)
                try:
                    p = self.path(f.relative_to(self.root))
                    if p.stat().st_size <= MAX:
                        for n, line in enumerate(p.read_text().splitlines(), 1):
                            if text in line:
                                hits.append(f"{f.relative_to(self.root)}:{n}: {line[:200]}")
                except (Denied, OSError, UnicodeError):
                    pass
                if len(hits) >= 100:
                    return hits[:100]
        return hits

    def mkdir(self, who, path):
        p = self.path(path)
        self.check(who, 1, "mkdir", [path])
        p.mkdir(parents=True, exist_ok=True)
        return "creada"

    def transfer(self, who, src, dst, move=False):
        a, b = self.path(src), self.path(dst)
        if not a.is_file() or b.exists():
            raise Denied("el origen debe ser un archivo y el destino no existir")
        self.check(who, 2 if move else 1, "move" if move else "copy", [src, dst, digest(a.read_bytes())])
        b.parent.mkdir(parents=True, exist_ok=True)
        (shutil.move if move else shutil.copy2)(a, b)
        return "hecho"

    # Procesos: lista de argumentos, sin shell, siempre con aprobación
    def execute(self, who, argv, timeout=300, cwd="."):
        if not argv or not all(isinstance(a, str) for a in argv):
            raise Denied("argv no válido")
        timeout = max(1, min(int(timeout), 3600))
        self.check(who, 2, "execute", [argv, timeout, cwd])
        where = self.path(cwd)
        with self.lock:
            for i, p in self.procs.items():
                if p["who"] == who and p["argv"] == argv and p["cwd"] == where and p["proc"].poll() is None:
                    return i
            if sum(p["proc"].poll() is None for p in self.procs.values()) >= 8:
                raise Denied("demasiados procesos activos")
            pid = secrets.token_hex(6)
            env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "PREFIX", "TMPDIR") if k in os.environ}
            mem = int(os.environ.get("UMA_MEM_MB", "0")) * 1_048_576
            def limit():
                resource.setrlimit(resource.RLIMIT_FSIZE, (100_000_000, 100_000_000))
                resource.setrlimit(resource.RLIMIT_CPU, (timeout, timeout))
                if mem:
                    resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            with open(self.state / "out" / pid, "wb") as out, open(self.state / "out" / (pid + ".err"), "wb") as err:
                proc = subprocess.Popen(argv, cwd=where, env=env, stdin=subprocess.DEVNULL,
                    stdout=out, stderr=err, start_new_session=True, preexec_fn=limit)
            self.procs[pid] = {"who": who, "argv": argv, "proc": proc, "cwd": where, "start": time.time()}
        threading.Thread(target=self._watch, args=(proc, timeout), daemon=True).start()
        return pid

    def _watch(self, proc, timeout):
        end = time.time() + timeout
        while proc.poll() is None and time.time() < end and not self.stopped():
            time.sleep(0.2)
        self._kill(proc)

    def _kill(self, proc):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def _own(self, who, pid):
        p = self.procs.get(pid)
        if not p or p["who"] != who:
            raise Denied("proceso no encontrado")
        return p

    def output(self, who, pid):
        self.check(who, 0, "output", [pid])
        proc = self._own(who, pid)["proc"]
        code = proc.poll()  # antes de leer, para no perder el final
        def tail(name):
            with open(self.state / "out" / name, "rb") as f:
                f.seek(max(0, f.seek(0, 2) - 30000))
                return f.read().decode("utf-8", "replace")
        return {"exit_code": code, "output": tail(pid), "stderr": tail(pid + ".err")}

    def sessions(self, who):
        self.check(who, 0, "sessions", [])
        return [{"id": i, "argv": p["argv"], "exit_code": p["proc"].poll()}
                for i, p in self.procs.items() if p["who"] == who]

    def stop(self, who, pid):
        self.check(who, 0, "stop", [pid])
        self._kill(self._own(who, pid)["proc"])
        return "detenido"

    # Git
    def git(self, who, op, message="", paths=()):
        safe = {"status": ["status", "--short", "--branch"],
                "diff": ["diff", "--no-ext-diff", "--no-textconv", "--", ".", ":(exclude,icase,glob)**/.env*",
                         *[f":(exclude,icase,glob)**/*{s}" for s in SECRET]],
                "log": ["log", "--oneline", "-20"]}
        if op in safe:
            cmds, level = [safe[op]], 0
        elif op == "commit" and paths and message:
            files = [str(self.path(p).relative_to(self.root)) for p in paths]
            cmds, level = [["add", "--", *files], ["commit", "-m", message, "--", *files]], 2
        elif op == "branches":
            cmds, level = [["branch", "-a"]], 0
        elif op == "branch_create" and message and not message.startswith("-"):
            cmds, level = [["branch", message]], 1
        elif op == "pull":
            cmds, level = [["pull", "--ff-only"]], 2
        elif op == "push":
            cmds, level = [["push"]], 2
        else:
            raise Denied("operación Git no válida")
        head = self._git(["rev-parse", "HEAD"]) if level else ""
        self.check(who, level, "git " + op, [message, list(paths), head])
        return "".join(self._git(c) for c in cmds)[-30000:]

    def _git(self, args):
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *args],
            cwd=self.root, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        return r.stdout + r.stderr

    # Adaptador NOVA (solo lectura; entrenar pasa por execute)
    def nova(self, who):
        self.check(who, 0, "nova", [])
        kinds = {"tests": "test_*.py", "checkpoints": "*.pt", "safetensors": "*.safetensors",
                 "datasets": "*.jsonl", "workflows": ".github/workflows/*.yml", "docs": "*.md"}
        return {k: [f"{f.relative_to(self.root)} ({f.stat().st_size} B)" for f in sorted(self.root.rglob(g))
                    if f.is_file() and f.resolve().is_relative_to(self.root)][:40] for k, g in kinds.items()}
