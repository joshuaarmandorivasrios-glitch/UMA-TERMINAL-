"""Consulta de metadatos de paquetes desde índices locales ya disponibles.

No actualiza repositorios, no descarga índices y nunca instala ni elimina paquetes.
Solo usa adaptadores explícitos con opciones cache-only/no-refresh.
"""
from __future__ import annotations

import re
import shutil
import subprocess


_QUERY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_.:@-]{0,159}$")
_MAX_OUTPUT = 48 * 1024
_DEFAULT_TIMEOUT = 2.5

# El primer elemento es el ejecutable fijo; no se usa el path del usuario ni shell.
_ADAPTERS = {
    "pkg": ("apt-cache", "search", "show"),
    "apt": ("apt-cache", "search", "show"),
    "pacman": ("pacman", "-Ss", "-Si"),
    "dnf": ("dnf", "repoquery --cacheonly --available --info", "repoquery --cacheonly --available --info"),
    "yum": ("yum", "--cacheonly info", "--cacheonly info"),
    "apk": ("apk", "search -v", "search -v"),
    "zypper": ("zypper", "--no-refresh search --details", "--no-refresh search --details"),
}


class PackageMetadataError(ValueError):
    pass


def _argv(manager_id: str, query: str, detail: bool):
    adapter = _ADAPTERS.get(manager_id)
    if adapter is None:
        return None
    executable, search_args, detail_args = adapter
    args = (detail_args if detail else search_args).split(" ")
    return [executable] + args + [query]


def query_package_metadata(manager_id: str, query: str, *, detail: bool = False,
                           timeout: float = _DEFAULT_TIMEOUT) -> dict:
    """Query only local package indexes; unsupported managers return an explicit status."""
    if not isinstance(query, str) or not _QUERY.fullmatch(query) or ".." in query:
        raise PackageMetadataError("Identificador de paquete no válido")
    if type(detail) is not bool:
        raise PackageMetadataError("Modo de consulta no válido")
    if not isinstance(timeout, (int, float)) or timeout <= 0 or timeout > 5:
        raise PackageMetadataError("Tiempo de consulta fuera del límite permitido")
    argv = _argv(manager_id, query, detail)
    if argv is None:
        return {
            "schema_version": 1, "manager": manager_id, "query": query,
            "status": "unsupported", "cache_only": True, "network_access": False,
            "records": [], "output": "",
            "reason": "UMA aún no tiene un adaptador local verificado para este gestor.",
        }
    executable = shutil.which(argv[0])
    if not executable:
        return {
            "schema_version": 1, "manager": manager_id, "query": query,
            "status": "unavailable", "cache_only": True, "network_access": False,
            "records": [], "output": "",
            "reason": "No se encontró la herramienta local de consulta de índices.",
        }
    command = [executable] + argv[1:]
    try:
        completed = subprocess.run(
            command, shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=float(timeout), check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "schema_version": 1, "manager": manager_id, "query": query,
            "status": "timeout", "cache_only": True, "network_access": False,
            "records": [], "output": "",
            "reason": "La consulta local superó el límite de tiempo.",
        }
    except OSError as exc:
        return {
            "schema_version": 1, "manager": manager_id, "query": query,
            "status": "error", "cache_only": True, "network_access": False,
            "records": [], "output": "",
            "reason": "No se pudo ejecutar la consulta local (" + type(exc).__name__ + ").",
        }
    raw = completed.stdout[:_MAX_OUTPUT].decode("utf-8", "replace")
    # El texto de repositorio se trata como dato no confiable y se limita por línea.
    lines = [line[:500] for line in raw.splitlines()[:80] if line.strip()]
    output = "\n".join(lines)
    truncated = len(completed.stdout) > _MAX_OUTPUT or len(raw.splitlines()) > 80
    status = "found" if completed.returncode == 0 and bool(output) else "not_found"
    return {
        "schema_version": 1, "manager": manager_id, "query": query,
        "status": status, "cache_only": True, "network_access": False,
        "detail_requested": detail, "return_code": int(completed.returncode),
        "records": lines, "output": output, "truncated": truncated,
        "reason": ("Resultados obtenidos del índice local disponible." if status == "found"
                   else "No se encontraron resultados en el índice local disponible."),
    }
