"""Auditoría local de dependencias frente al estado instalado del host.

Solo consulta el estado exacto de paquetes mediante adaptadores fijos.
No instala, elimina, actualiza, refresca índices ni accede a la red.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess

from uma_package_resolver import resolve_package_dependencies, PackageResolutionError
from uma_version_constraints import evaluate_version_constraint

_PACKAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_.:@-]{0,159}$")
_MAX_OUTPUT = 4096
_TIMEOUT = 1.0
_MAX_CHECKS = 32

# Adaptadores por gestor; no se interpolan comandos ni se usa shell.
_ADAPTERS = {
    "apt": ("dpkg-query", ("-W", "-f=${binary:Package}\t${Version}\t${Architecture}", "{package}")),
    "pkg": ("dpkg-query", ("-W", "-f=${binary:Package}\t${Version}\t${Architecture}", "{package}")),
    "pacman": ("pacman", ("-Q", "{package}")),
    "dnf": ("rpm", ("-q", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{ARCH}", "{package}")),
    "yum": ("rpm", ("-q", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{ARCH}", "{package}")),
    "zypper": ("rpm", ("-q", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{ARCH}", "{package}")),
    "apk": ("apk", ("info", "-e", "{package}")),
    "brew": ("brew", ("list", "--versions", "{package}")),
}


class PackageAuditError(ValueError):
    pass


def _command(manager_id: str, package: str):
    adapter = _ADAPTERS.get(manager_id)
    if adapter is None:
        return None
    executable, template = adapter
    return [executable, *(part.replace("{package}", package) for part in template)]


def query_installed_package(manager_id: str, package: str, *, timeout: float = _TIMEOUT) -> dict:
    """Return installed/missing/unknown without changing the host."""
    if not isinstance(package, str) or not _PACKAGE.fullmatch(package) or ".." in package:
        raise PackageAuditError("Identificador de paquete no válido")
    if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
            or timeout <= 0 or timeout > 3):
        raise PackageAuditError("Tiempo de consulta fuera del límite permitido")
    argv = _command(manager_id, package)
    if argv is None:
        return {"status": "unknown", "package": package, "version": None,
                "reason": "Gestor sin adaptador de estado instalado verificado."}
    executable = shutil.which(argv[0])
    if not executable:
        return {"status": "unknown", "package": package, "version": None,
                "reason": "No está disponible la herramienta de consulta local."}
    try:
        result = subprocess.run(
            [executable, *argv[1:]], shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=float(timeout),
            env={**os.environ, "LC_ALL": "C", "LANG": "C"}, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "unknown", "package": package, "version": None,
                "reason": "La consulta del estado instalado superó el tiempo límite."}
    except OSError as exc:
        return {"status": "unknown", "package": package, "version": None,
                "reason": "No se pudo consultar el estado local (" + type(exc).__name__ + ")."}
    raw = result.stdout[:_MAX_OUTPUT].decode("utf-8", "replace").strip()
    error_text = result.stderr[:_MAX_OUTPUT].decode("utf-8", "replace").lower()
    if result.returncode != 0:
        combined = error_text + " " + raw.lower()
        missing_markers = (
            "not installed", "no packages found", "package not found",
            "package was not found", "is not installed", "no such keg",
            "no such package", "was not found",
        )
        if any(marker in combined for marker in missing_markers):
            return {"status": "missing", "package": package, "version": None,
                    "reason": "El gestor confirma que el paquete no está instalado."}
        return {"status": "unknown", "package": package, "version": None,
                "reason": "El gestor devolvió un error que no permite confirmar si falta el paquete."}
    if not raw:
        return {"status": "unknown", "package": package, "version": None,
                "reason": "El gestor no devolvió datos suficientes para confirmar el estado."}
    first = raw.splitlines()[0][:500]
    fields = first.split("\t")
    if len(fields) >= 2:
        name, version = fields[0].strip(), fields[1].strip()
    else:
        tokens = first.split()
        name = tokens[0] if tokens else package
        version = tokens[1] if len(tokens) > 1 else None
    return {"status": "installed", "package": package, "reported_name": name[:160],
            "version": (version[:160] if version else None),
            "reason": "El gestor reporta el paquete instalado."}


def audit_package_dependencies(manager_id: str, package: str, *,
                               resolver_fn=None, installed_query_fn=None) -> dict:
    """Compare the bounded metadata graph with exact installed-state queries."""
    if not isinstance(package, str) or not _PACKAGE.fullmatch(package) or ".." in package:
        raise PackageAuditError("Identificador de paquete no válido")
    if manager_id not in _ADAPTERS:
        raise PackageAuditError("Gestor sin adaptador de auditoría admitido")
    resolve = resolver_fn or resolve_package_dependencies
    query = installed_query_fn or query_installed_package
    try:
        graph = resolve(manager_id, package)
    except PackageResolutionError as exc:
        raise PackageAuditError(str(exc)) from None
    nodes = graph.get("nodes", [])
    dependency_names = []
    conflict_names = []
    for node in nodes:
        name = node.get("name")
        if isinstance(name, str) and _PACKAGE.fullmatch(name) and name not in dependency_names:
            dependency_names.append(name)
        for conflict_name in node.get("declared_conflicts", []):
            if (isinstance(conflict_name, str) and _PACKAGE.fullmatch(conflict_name)
                    and conflict_name not in dependency_names and conflict_name not in conflict_names):
                conflict_names.append(conflict_name)
    names = (dependency_names + conflict_names)[:_MAX_CHECKS]
    checks, results = 0, []
    for name in names:
        checks += 1
        try:
            result = query(manager_id, name, timeout=_TIMEOUT)
        except TypeError:
            result = query(manager_id, name)
        status = result.get("status", "unknown")
        if status not in ("installed", "missing", "unknown"):
            status = "unknown"
        results.append({
            "package": name, "status": status,
            "version": result.get("version"),
            "reason": str(result.get("reason", ""))[:240],
        })
    by_name = {item["package"]: item for item in results}
    node_results = [by_name[name] for name in dependency_names if name in by_name]
    conflict_results = [by_name[name] for name in conflict_names if name in by_name]
    missing = [item["package"] for item in node_results if item["status"] == "missing"]
    unknown = [item["package"] for item in node_results if item["status"] == "unknown"]
    conflicts = []
    for node in nodes:
        source = node.get("name")
        for target in node.get("declared_conflicts", []):
            state = by_name.get(target, {})
            if state.get("status") == "installed":
                conflicts.append({"package": source, "conflicts_with": target,
                                  "conflicting_package_installed": True})
    version_constraints = []
    for edge in graph.get("edges", []):
        constraint = edge.get("version_constraint")
        if not constraint:
            continue
        installed = by_name.get(edge.get("to"), {})
        if installed.get("status") == "missing":
            evaluation = {"status": "missing", "evaluated": False, "satisfied": False,
                          "reason": "La dependencia no está instalada."}
        elif installed.get("status") != "installed":
            evaluation = {"status": "unknown", "evaluated": False, "satisfied": None,
                          "reason": "No se pudo verificar la versión instalada."}
        else:
            evaluation = evaluate_version_constraint(
                manager_id, installed.get("version"), constraint)
        version_constraints.append({
            "from": edge.get("from"), "package": edge.get("to"),
            "constraint": constraint, **evaluation,
        })
    version_failures = [item for item in version_constraints
                        if item.get("status") in ("unsatisfied", "missing")]
    version_unknown = [item for item in version_constraints
                       if item.get("status") == "unknown"]
    return {
        "schema_version": 1, "manager": manager_id, "root": package,
        "graph_status": graph.get("status", "unknown"),
        "graph": graph, "installed_packages": node_results,
        "installed_count": sum(item["status"] == "installed" for item in node_results),
        "missing_packages": missing, "unknown_packages": unknown,
        "conflict_checks": conflict_results,
        "declared_conflicts_installed": conflicts,
        "checks": checks, "limits": {"max_checks": _MAX_CHECKS,
                                     "timeout_seconds": _TIMEOUT},
        "version_constraints": version_constraints,
        "version_constraint_failures": version_failures,
        "version_constraint_unknown": version_unknown,
        "version_constraints_evaluated": all(item.get("evaluated", False) for item in version_constraints),
        "network_access": False, "execution_enabled": False, "dry_run": True,
        "note": "Compara restricciones de versión cuando el gestor tiene un comparador verificado; formatos o versiones no compatibles quedan como desconocidos.",
    }
