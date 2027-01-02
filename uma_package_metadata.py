"""Consultas de metadatos desde índices locales existentes.

Los adaptadores son listas argv fijas. No se refrescan repositorios ni se accede
a la red; el resultado se etiqueta como dato externo no confiable.
"""
from __future__ import annotations

import re
import shutil
import subprocess

_QUERY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_.:@-]{0,159}$")
_MAX_OUTPUT = 48 * 1024
_MAX_LINES = 80
_MAX_LINE_LENGTH = 500
_DEFAULT_TIMEOUT = 2.5

_ADAPTERS = {
    "pkg": ("apt-cache", ("search",), ("show",)),
    "apt": ("apt-cache", ("search",), ("show",)),
    "pacman": ("pacman", ("-Ss",), ("-Si",)),
    "dnf": ("dnf", ("--cacheonly", "repoquery", "--available", "--info"),
            ("--cacheonly", "repoquery", "--available", "--info")),
    "yum": ("yum", ("--cacheonly", "search"), ("--cacheonly", "info")),
    "apk": ("apk", ("--no-network", "search", "-v"), ("--no-network", "search", "-v")),
    "zypper": ("zypper", ("--no-refresh", "search", "--details"),
               ("--no-refresh", "info")),
}


class PackageMetadataError(ValueError):
    pass


def _argv(manager_id: str, query: str, detail: bool):
    adapter = _ADAPTERS.get(manager_id) if isinstance(manager_id, str) else None
    if adapter is None:
        return None
    executable, search_args, detail_args = adapter
    return [executable, *(detail_args if detail else search_args), query]


def _bounded_lines(raw: bytes):
    decoded = raw[:_MAX_OUTPUT].decode("utf-8", "replace")
    lines = [line[:_MAX_LINE_LENGTH] for line in decoded.splitlines()[:_MAX_LINES] if line.strip()]
    output = "\n".join(lines)
    truncated = len(raw) > _MAX_OUTPUT or len(decoded.splitlines()) > _MAX_LINES
    return lines, output, truncated


def query_package_metadata(manager_id: str, query: str, *, detail: bool = False,
                           timeout: float = _DEFAULT_TIMEOUT) -> dict:
    """Query an existing local index; errors are distinct from an empty search."""
    if not isinstance(manager_id, str) or not manager_id or len(manager_id) > 32:
        raise PackageMetadataError("Gestor no válido")
    if not isinstance(query, str) or not _QUERY.fullmatch(query) or ".." in query:
        raise PackageMetadataError("Identificador de paquete no válido")
    if type(detail) is not bool:
        raise PackageMetadataError("Modo de consulta no válido")
    if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
            or timeout <= 0 or timeout > 5):
        raise PackageMetadataError("Tiempo de consulta fuera del límite permitido")

    argv = _argv(manager_id, query, detail)
    if argv is None:
        return {
            "schema_version": 2, "manager": manager_id, "query": query,
            "status": "unsupported", "adapter": None, "source": "none",
            "cache_only": True, "network_access": False, "records": [], "output": "",
            "reason": "UMA no tiene un adaptador local verificado para este gestor.",
        }
    executable = shutil.which(argv[0])
    if not executable:
        return {
            "schema_version": 2, "manager": manager_id, "query": query,
            "status": "unavailable", "adapter": manager_id, "source": "local-cache",
            "cache_only": True, "network_access": False, "records": [], "output": "",
            "reason": "No se encontró la herramienta local de consulta de índices.",
        }
    command = [executable, *argv[1:]]
    try:
        completed = subprocess.run(
            command, shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=float(timeout), check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "schema_version": 2, "manager": manager_id, "query": query,
            "status": "timeout", "adapter": manager_id, "source": "local-cache",
            "cache_only": True, "network_access": False, "records": [], "output": "",
            "reason": "La consulta local superó el límite de tiempo.",
        }
    except OSError as exc:
        return {
            "schema_version": 2, "manager": manager_id, "query": query,
            "status": "error", "adapter": manager_id, "source": "local-cache",
            "cache_only": True, "network_access": False, "records": [], "output": "",
            "reason": "No se pudo ejecutar la consulta local (" + type(exc).__name__ + ").",
        }

    stdout = completed.stdout if isinstance(completed.stdout, bytes) else b""
    stderr = completed.stderr if isinstance(completed.stderr, bytes) else b""
    records, output, truncated = _bounded_lines(stdout)
    if completed.returncode != 0:
        status = "error"
        reason = "El gestor devolvió un error; no se interpreta como paquete ausente."
    elif output:
        status = "found"
        reason = "Resultados obtenidos del índice local disponible."
    else:
        status = "not_found"
        reason = "No se encontraron resultados en el índice local disponible."
    return {
        "schema_version": 2, "manager": manager_id, "query": query,
        "status": status, "adapter": manager_id, "source": "local-cache",
        "cache_only": True, "network_access": False,
        "detail_requested": detail, "return_code": int(completed.returncode),
        "records": records, "output": output, "truncated": truncated,
        "stderr_present": bool(stderr), "reason": reason,
    }
