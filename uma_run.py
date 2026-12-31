"""Project-aware task runner for UMA.

Discovers common project entry points and executes an explicitly selected task.
Commands are always argv lists (never shell=True); installs are never implicit.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from uma_projects import ProjectRegistry, ProjectError

MAX_MANIFEST_BYTES = 1024 * 1024
MAX_TASKS = 100
_NAME = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


class RunError(RuntimeError):
    pass


def _open_root(root):
    """Open an accessible project root without requiring access to Android's /.

    Parent symlinks are rejected by comparing the lexical absolute path with
    its canonical path; O_NOFOLLOW protects the final directory component.
    The opened descriptor is then checked to be a directory.
    """
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise RunError("Este sistema no ofrece lectura segura de proyectos")
    absolute = os.path.abspath(os.fspath(root))
    try:
        canonical = os.path.realpath(absolute)
        # Android exposes an intentional /data/data -> /data/user/0 alias.
        # Permit only that exact platform alias; reject all project-controlled
        # symlinked roots and parents.
        android_alias = absolute.startswith("/data/data/") and canonical == (
            "/data/user/0/" + absolute[len("/data/data/"):]
        )
        if canonical != absolute and not android_alias:
            raise RunError("No se permiten enlaces simbólicos en la ruta raíz del proyecto")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(canonical, flags)
        import stat
        info = os.fstat(fd)
        if not stat.S_ISDIR(info.st_mode):
            os.close(fd)
            raise RunError("La raíz del proyecto no es un directorio")
        return fd
    except RunError:
        raise
    except OSError:
        raise RunError("No se pudo abrir la raíz del proyecto de forma segura") from None


def _read_small(root_fd, relative, optional=True):
    parts = relative.split("/")
    if not parts or any(part in ("", ".", "..") or part.startswith(".") for part in parts):
        raise RunError("Ruta de manifiesto no válida")
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    current = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=current)
            os.close(current)
            current = nxt
        try:
            fd = os.open(parts[-1], flags, dir_fd=current)
        except FileNotFoundError:
            if optional:
                return None
            raise RunError("No existe el archivo solicitado")
        try:
            info = os.fstat(fd)
            import stat
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_MANIFEST_BYTES:
                raise RunError("El manifiesto no es un archivo regular pequeño")
            chunks, total = [], 0
            while total <= MAX_MANIFEST_BYTES:
                chunk = os.read(fd, min(65536, MAX_MANIFEST_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > MAX_MANIFEST_BYTES:
                raise RunError("El manifiesto supera el límite de tamaño")
            return b"".join(chunks)
        finally:
            os.close(fd)
    except RunError:
        raise
    except OSError:
        if optional:
            # A missing optional manifest is normal; unsafe paths are not.
            raise RunError("No se pudo leer un manifiesto de forma segura") from None
        raise RunError("No se pudo leer el archivo de forma segura") from None
    finally:
        os.close(current)


def _exists(root_fd, relative):
    if not isinstance(relative, str) or not _NAME.fullmatch(relative) or relative.startswith("."):
        raise RunError("Nombre de archivo no válido")
    try:
        info = os.stat(relative, dir_fd=root_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    import stat
    if stat.S_ISLNK(info.st_mode):
        raise RunError("No se permiten enlaces simbólicos en manifiestos de proyecto")
    return stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)


def _json_manifest(root_fd, relative):
    raw = _read_small(root_fd, relative, optional=True)
    if raw is None:
        return None
    try:
        value = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise RunError("El manifiesto %s no contiene JSON válido" % relative) from None
    if not isinstance(value, dict):
        raise RunError("El manifiesto %s debe ser un objeto JSON" % relative)
    return value


def _manager(root_fd):
    if _exists(root_fd, "pnpm-lock.yaml"):
        return "pnpm"
    if _exists(root_fd, "yarn.lock"):
        return "yarn"
    if _exists(root_fd, "bun.lock") or _exists(root_fd, "bun.lockb"):
        return "bun"
    return "npm"


def discover(root):
    root = Path(os.path.abspath(os.fspath(root)))
    root_fd = _open_root(root)
    tasks = []
    detected = []
    try:
        package = _json_manifest(root_fd, "package.json")
        if package is not None:
            detected.append("node")
            scripts = package.get("scripts", {})
            if isinstance(scripts, dict):
                manager = _manager(root_fd)
                for name in sorted(scripts):
                    if isinstance(name, str) and _NAME.fullmatch(name):
                        tasks.append({"id": "node:" + name, "label": "Node.js · " + name,
                                      "kind": "node", "script": name, "manager": manager})
        pyproject = _exists(root_fd, "pyproject.toml")
        requirements = _exists(root_fd, "requirements.txt")
        python_entry = next((name for name in ("main.py", "app.py", "run.py") if _exists(root_fd, name)), None)
        if pyproject or requirements or python_entry:
            detected.append("python")
            if python_entry:
                tasks.append({"id": "python:run", "label": "Python · ejecutar " + python_entry,
                              "kind": "python", "entry": python_entry})
            if pyproject or requirements or _exists(root_fd, "tests"):
                tasks.append({"id": "python:test", "label": "Python · pruebas unittest",
                              "kind": "python-test"})
        if _exists(root_fd, "go.mod"):
            detected.append("go")
            tasks.extend([
                {"id": "go:run", "label": "Go · ejecutar", "kind": "fixed", "argv": ["go", "run", "."]},
                {"id": "go:test", "label": "Go · pruebas", "kind": "fixed", "argv": ["go", "test", "./..."]},
                {"id": "go:build", "label": "Go · compilar", "kind": "fixed", "argv": ["go", "build", "./..."]},
            ])
        if _exists(root_fd, "Cargo.toml"):
            detected.append("rust")
            tasks.extend([
                {"id": "cargo:run", "label": "Rust · ejecutar", "kind": "fixed", "argv": ["cargo", "run"]},
                {"id": "cargo:test", "label": "Rust · pruebas", "kind": "fixed", "argv": ["cargo", "test"]},
                {"id": "cargo:build", "label": "Rust · compilar", "kind": "fixed", "argv": ["cargo", "build"]},
            ])
        if _exists(root_fd, "go.mod") is False and _exists(root_fd, "pom.xml"):
            detected.append("maven")
            tasks.extend([
                {"id": "maven:test", "label": "Maven · pruebas", "kind": "fixed", "argv": ["mvn", "test"]},
                {"id": "maven:package", "label": "Maven · empaquetar", "kind": "fixed", "argv": ["mvn", "package"]},
            ])
        if _exists(root_fd, "build.gradle") or _exists(root_fd, "build.gradle.kts") or _exists(root_fd, "settings.gradle") or _exists(root_fd, "settings.gradle.kts"):
            detected.append("gradle")
            wrapper = "./gradlew" if _exists(root_fd, "gradlew") else "gradle"
            tasks.extend([
                {"id": "gradle:test", "label": "Gradle · pruebas", "kind": "fixed", "argv": [wrapper, "test"]},
                {"id": "gradle:build", "label": "Gradle · compilar", "kind": "fixed", "argv": [wrapper, "build"]},
            ])
        if _exists(root_fd, "CMakeLists.txt"):
            detected.append("cmake")
            tasks.extend([
                {"id": "cmake:configure", "label": "CMake · configurar", "kind": "fixed",
                 "argv": ["cmake", "-S", ".", "-B", "build"]},
                {"id": "cmake:build", "label": "CMake · compilar", "kind": "fixed",
                 "argv": ["cmake", "--build", "build"]},
            ])
        if _exists(root_fd, "Package.swift"):
            detected.append("swift")
            tasks.extend([
                {"id": "swift:test", "label": "Swift · pruebas", "kind": "fixed", "argv": ["swift", "test"]},
                {"id": "swift:build", "label": "Swift · compilar", "kind": "fixed", "argv": ["swift", "build"]},
            ])
        if _exists(root_fd, "composer.json"):
            detected.append("php")
            composer = _json_manifest(root_fd, "composer.json")
            scripts = composer.get("scripts", {}) if composer else {}
            if isinstance(scripts, dict):
                for name in sorted(scripts):
                    if isinstance(name, str) and _NAME.fullmatch(name):
                        tasks.append({"id": "composer:" + name, "label": "Composer · " + name,
                                      "kind": "composer", "script": name})
        if _exists(root_fd, "Makefile"):
            detected.append("make")
            raw = _read_small(root_fd, "Makefile")
            targets = []
            for line in raw.decode("utf-8", "replace").splitlines():
                match = re.match(r"^([A-Za-z0-9_.-]+):(?!=)", line)
                if match and match.group(1) in ("build", "test", "run", "install", "clean"):
                    targets.append(match.group(1))
            for name in sorted(set(targets)):
                tasks.append({"id": "make:" + name, "label": "Make · " + name,
                              "kind": "fixed", "argv": ["make", name]})
        return {"types": sorted(set(detected)), "tasks": tasks[:MAX_TASKS]}
    finally:
        os.close(root_fd)


def _build_argv(root, task, extra):
    kind = task["kind"]
    if kind == "node":
        manager = task["manager"]
        executable = shutil.which(manager)
        if not executable:
            raise RunError("Falta %s. UMA no instala gestores automáticamente." % manager)
        argv = [executable, "run", task["script"]]
    elif kind == "composer":
        executable = shutil.which("composer")
        if not executable:
            raise RunError("Falta Composer. Instálalo explícitamente antes de ejecutar.")
        argv = [executable, "run-script", task["script"]]
    elif kind == "python":
        argv = [sys.executable, task["entry"]]
    elif kind == "python-test":
        argv = [sys.executable, "-m", "unittest", "discover", "-v"]
    else:
        base = task["argv"]
        executable = shutil.which(base[0]) if not base[0].startswith("./") else None
        if base[0].startswith("./"):
            wrapper = root / base[0][2:]
            if not wrapper.is_file() or wrapper.is_symlink():
                raise RunError("No existe un wrapper Gradle seguro y regular")
            executable = str(wrapper)
        if not executable:
            raise RunError("Falta la herramienta %s; UMA no instala dependencias automáticamente." % base[0])
        argv = [executable] + base[1:]
    if extra:
        argv.extend(extra)
    return argv


def _project(registry, project_id):
    try:
        item = registry.get(project_id)
    except ProjectError as exc:
        raise RunError(str(exc)) from None
    root = Path(os.path.abspath(os.fspath(item["path"])))
    root_fd = _open_root(root)
    os.close(root_fd)
    return item, root


def _terminate_process_tree(process, grace_seconds=2):
    """Stop a project task and its POSIX descendants without leaving orphaned builds."""
    import signal
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except OSError:
            try: process.terminate()
            except OSError: pass
    else:
        try: process.terminate()
        except OSError: pass
    deadline = time.monotonic() + grace_seconds
    wait_timed_out = False
    try:
        process.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        wait_timed_out = True
    remaining = max(0.0, deadline - time.monotonic())
    if remaining:
        time.sleep(remaining)
    if os.name == "posix":
        try: os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        except OSError:
            try: process.kill()
            except OSError: pass
    else:
        try: process.kill()
        except OSError: pass
    if wait_timed_out:
        try: process.wait(timeout=2)
        except subprocess.TimeoutExpired: pass

def _run_task_process(argv, cwd, timeout):
    options = {"cwd": str(cwd), "shell": False}
    if os.name == "posix":
        options["start_new_session"] = True
    elif os.name == "nt":
        options["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    process = subprocess.Popen(argv, **options)
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_process_tree(process)
        raise
    except KeyboardInterrupt:
        _terminate_process_tree(process)
        raise

def main(argv=None):
    parser = argparse.ArgumentParser(description="UMA Project Runner: detecta y ejecuta tareas de proyectos")
    parser.add_argument("--state", default=os.environ.get("UMA_STATE", str(Path.home() / ".uma")))
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("inspect", "tasks"):
        item = sub.add_parser(action)
        item.add_argument("project_id")
        item.add_argument("--json", action="store_true")
    run = sub.add_parser("run")
    run.add_argument("project_id")
    run.add_argument("task")
    run.add_argument("--timeout", type=int, default=600)
    run.add_argument("extra", nargs=argparse.REMAINDER)
    execute = sub.add_parser("exec")
    execute.add_argument("project_id")
    execute.add_argument("--timeout", type=int, default=600)
    execute.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        registry = ProjectRegistry(args.state)
        item, root = _project(registry, args.project_id)
        if args.action == "exec":
            command = args.command[1:] if args.command[:1] == ["--"] else args.command
            if not command or len(command) > 64 or any(not isinstance(x, str) or len(x) > 4096 for x in command):
                raise RunError("Usa exec ID -- programa argumento1 argumento2; no se admite shell")
            if not 1 <= args.timeout <= 3600:
                raise RunError("El tiempo límite debe estar entre 1 y 3600 segundos")
            argv_out = command
            timeout = args.timeout
        else:
            data = discover(root)
            if args.action in ("inspect", "tasks"):
                result = {"project": item["name"], "id": item["id"], "types": data["types"], "tasks": data["tasks"]}
                if args.json:
                    print(json.dumps(result, ensure_ascii=False, indent=2))
                else:
                    print("%s [%s]" % (item["name"], item["id"]))
                    print("Tipos: " + (", ".join(data["types"]) if data["types"] else "sin tipo reconocido"))
                    for task in data["tasks"]:
                        print("  %-24s %s" % (task["id"], task["label"]))
                    if not data["tasks"]:
                        print("No se detectaron tareas automáticas.")
                return 0
            if not 1 <= args.timeout <= 3600:
                raise RunError("El tiempo límite debe estar entre 1 y 3600 segundos")
            task = next((row for row in data["tasks"] if row["id"] == args.task), None)
            if task is None:
                raise RunError("Tarea desconocida. Ejecuta 'uma.sh tasks ID' para ver las opciones.")
            extra = args.extra[1:] if args.extra[:1] == ["--"] else args.extra
            argv_out = _build_argv(root, task, extra)
            timeout = args.timeout
        print("UMA ejecutando en %s: %s" % (item["name"], " ".join(argv_out)))
        print("La ejecución usa los permisos locales del usuario; no es un sandbox.")
        try:
            return _run_task_process(argv_out, root, timeout)
        except subprocess.TimeoutExpired:
            print("UMA: tiempo límite agotado; el proceso fue detenido.", file=sys.stderr)
            return 124
        except KeyboardInterrupt:
            print("\nUMA: ejecución interrumpida por el operador.", file=sys.stderr)
            return 130
    except (RunError, ProjectError, OSError, ValueError) as exc:
        print("UMA:", str(exc)[:240], file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
