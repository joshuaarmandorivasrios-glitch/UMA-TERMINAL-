"""Resolvedor conservador de dependencias desde metadatos locales en caché.

No actualiza índices, no accede a la red y no ejecuta instalaciones ni eliminaciones.
Solo resuelve nombres/relaciones que puede interpretar con seguridad.
"""
from __future__ import annotations

import re
from collections import deque

from uma_package_metadata import query_package_metadata, PackageMetadataError
from uma_version_constraints import evaluate_version_constraint


_PACKAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_.-]{0,159}$")
_DEBIAN_ATOM = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9+.-]*)(?::[A-Za-z0-9-]+)?"
    r"(?:\s*\((<<|<=|=|>=|>>|<|>)\s*([^)]+)\))?$"
)
_SIMPLE_ATOM = re.compile(r"^([A-Za-z0-9][A-Za-z0-9+_.-]*)(?:(<=|>=|=|<|>)?(.+))?$")
_MAX_NODES = 16
_MAX_QUERIES = 20
_MAX_DEPTH = 6
_QUERY_TIMEOUT = 0.8


class PackageResolutionError(ValueError):
    pass


def _split_top_level(value: str, separator: str) -> list[str]:
    parts, start = [], 0
    depth = 0
    for index, char in enumerate(value):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == separator and depth == 0:
            part = value[start:index].strip()
            if part:
                parts.append(part)
            start = index + 1
    tail = value[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _atom(value: str, *, debian: bool) -> dict | None:
    item = value.strip()
    # Do not silently ignore architecture/profile conditions we cannot evaluate.
    if ("[" in item and "]" in item) or ("<" in item and ">" in item):
        return None
    if debian:
        match = _DEBIAN_ATOM.fullmatch(item)
        if not match:
            return None
        return {"name": match.group(1), "constraint": (
            (match.group(2) or "") + (" " + match.group(3).strip() if match.group(3) else "")
        ).strip() or None}
    match = _SIMPLE_ATOM.fullmatch(item)
    if not match:
        return None
    name, operator, version = match.groups()
    constraint = ((operator or "") + (version or "")).strip() or None
    return {"name": name, "constraint": constraint}


def _parse_debian_stanzas(raw: str) -> list[dict]:
    stanzas = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        fields = {}
        current = None
        for line in block.splitlines():
            if line[:1].isspace() and current:
                fields[current] += " " + line.strip()
                continue
            if ":" not in line:
                current = None
                continue
            key, value = line.split(":", 1)
            current = key.strip().lower()
            fields[current] = value.strip()
        if fields:
            stanzas.append(fields)
    return stanzas


def _parse_fields(raw: str) -> dict:
    fields = {}
    for line in raw.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        if key:
            fields.setdefault(key, []).append(value.strip())
    return fields


def _dependency_groups(value: str, *, debian: bool, whitespace: bool = False):
    groups, warnings = [], []
    if value.strip().lower() in ("", "none", "(none)"):
        return [], []
    chunks = value.split() if whitespace else _split_top_level(value, ",")
    for chunk in chunks:
        alternatives_raw = _split_top_level(chunk, "|")
        alternatives = []
        for raw_atom in alternatives_raw:
            parsed = _atom(raw_atom, debian=debian)
            if parsed:
                alternatives.append(parsed)
            else:
                warnings.append("Relación no interpretada: " + raw_atom[:100])
        if alternatives:
            groups.append(alternatives)
    return groups, warnings


def _field_values(fields: dict, key: str) -> list[str]:
    value = fields.get(key)
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _first_field(fields: dict, key: str, default=None):
    values = _field_values(fields, key)
    return values[0] if values else default


def parse_package_metadata(manager_id: str, raw: str, requested: str) -> dict:
    """Normalize only well-known fields; unknown syntax is reported, never guessed."""
    if not isinstance(raw, str) or len(raw) > 48 * 1024:
        raise PackageResolutionError("Metadatos fuera del límite permitido")
    if manager_id in ("apt", "pkg"):
        candidates = _parse_debian_stanzas(raw)
        fields = next((item for item in candidates
                       if item.get("package", "").lower() == requested.lower()), None)
        if fields is None and candidates:
            fields = candidates[0]
        if not fields:
            return {"status": "unparsed", "name": requested, "dependencies": [],
                    "optional_dependencies": [], "conflicts": [], "warnings": ["No se reconoció un bloque de metadatos Debian."]}
        dependency_fields = ("pre-depends", "depends")
        optional_fields = ("recommends", "suggests")
        conflict_fields = ("conflicts", "breaks")
        debian = True
    elif manager_id in ("pacman", "dnf", "yum", "zypper", "apk"):
        fields = _parse_fields(raw)
        debian = False
        if manager_id == "pacman":
            dependency_fields = ("depends on",)
            optional_fields = ("optional deps",)
            conflict_fields = ("conflicts with", "replaces")
        elif manager_id in ("dnf", "yum"):
            dependency_fields = ("requires",)
            optional_fields = ("recommends", "suggests")
            conflict_fields = ("conflicts", "obsoletes")
        elif manager_id == "zypper":
            dependency_fields = ("requires",)
            optional_fields = ("recommends", "suggests")
            conflict_fields = ("conflicts",)
        else:
            return {"status": "unsupported", "name": requested, "dependencies": [],
                    "optional_dependencies": [], "conflicts": [],
                    "warnings": ["El adaptador apk todavía no expone relaciones de dependencias estructuradas."]}
        if not fields:
            return {"status": "unparsed", "name": requested, "dependencies": [],
                    "optional_dependencies": [], "conflicts": [], "warnings": ["No se reconocieron campos de metadatos."]}
    else:
        return {"status": "unsupported", "name": requested, "dependencies": [],
                "optional_dependencies": [], "conflicts": [], "warnings": ["Gestor sin parser de dependencias verificado."]}

    name = (_first_field(fields, "package") or _first_field(fields, "name", requested)).strip()
    version = _first_field(fields, "version")
    architecture = _first_field(fields, "architecture")
    dependencies, optional, conflicts, warnings = [], [], [], []
    for key in dependency_fields:
        for value in _field_values(fields, key):
            groups, issues = _dependency_groups(value, debian=debian,
                                                whitespace=(manager_id == "pacman"))
            dependencies.extend(groups)
            warnings.extend(issues)
    for key in optional_fields:
        for value in _field_values(fields, key):
            if manager_id == "pacman":
                value = value.split(":", 1)[0].strip()
            groups, issues = _dependency_groups(value, debian=debian,
                                                whitespace=(manager_id == "pacman"))
            optional.extend(groups)
            warnings.extend(issues)
    for key in conflict_fields:
        for value in _field_values(fields, key):
            groups, issues = _dependency_groups(value, debian=debian,
                                                whitespace=(manager_id == "pacman"))
            conflicts.extend(atom for group in groups for atom in group)
            warnings.extend(issues)
    return {
        "status": "parsed", "name": name, "version": version,
        "architecture": architecture, "dependencies": dependencies,
        "optional_dependencies": optional, "conflicts": conflicts,
        "warnings": warnings,
    }


def _cycles(nodes: dict, edges: list) -> list:
    adjacency = {}
    for edge in edges:
        adjacency.setdefault(edge["from"], []).append(edge["to"])
    visiting, visited, found = [], set(), []
    def visit(name):
        if name in visiting:
            cycle = visiting[visiting.index(name):] + [name]
            if cycle not in found:
                found.append(cycle)
            return
        if name in visited:
            return
        visiting.append(name)
        for child in adjacency.get(name, []):
            visit(child)
        visiting.pop()
        visited.add(name)
    for name in nodes:
        visit(name)
    return found


def resolve_package_dependencies(manager_id: str, package: str, *, query_fn=None) -> dict:
    """Resolve a bounded local-cache graph; no version solver or package executor is implied."""
    if not isinstance(package, str) or not _PACKAGE.fullmatch(package) or ".." in package:
        raise PackageResolutionError("Identificador de paquete no válido")
    if manager_id not in ("pkg", "apt", "pacman", "dnf", "yum", "zypper", "apk"):
        raise PackageResolutionError("Gestor no admitido para resolver dependencias")
    lookup = query_fn or query_package_metadata
    cache, nodes, edges, unresolved, warnings = {}, {}, [], [], []
    queries = 0

    def fetch(name):
        nonlocal queries
        if name in cache:
            return cache[name]
        if queries >= _MAX_QUERIES:
            return None
        queries += 1
        try:
            result = lookup(manager_id, name, detail=True, timeout=_QUERY_TIMEOUT)
        except PackageMetadataError:
            result = {"status": "error", "output": ""}
        cache[name] = result
        return result

    root_result = fetch(package)
    if not root_result or root_result.get("status") != "found":
        return {
            "schema_version": 1, "status": "root_not_found",
            "manager": manager_id, "root": package, "nodes": [], "edges": [],
            "unresolved": [{"package": package, "reason": "No hay metadatos locales disponibles."}],
            "cycles": [], "declared_conflicts": [], "queries": queries,
            "limits": {"max_nodes": _MAX_NODES, "max_queries": _MAX_QUERIES, "max_depth": _MAX_DEPTH},
            "network_access": False, "execution_enabled": False, "dry_run": True,
        }

    queue = deque([(package, 0)])
    while queue and len(nodes) < _MAX_NODES:
        current, depth = queue.popleft()
        if current in nodes:
            continue
        result = fetch(current)
        if not result or result.get("status") != "found":
            unresolved.append({"package": current, "reason": "Metadatos no disponibles en la caché local."})
            continue
        parsed = parse_package_metadata(manager_id, result.get("output", ""), current)
        if parsed["status"] != "parsed":
            unresolved.append({"package": current, "reason": "Formato de metadatos no compatible."})
            warnings.extend(parsed.get("warnings", []))
            continue
        node = {
            "name": parsed["name"], "version": parsed.get("version"),
            "architecture": parsed.get("architecture"), "depth": depth,
            "required_dependency_count": len(parsed["dependencies"]),
            "optional_dependency_count": len(parsed["optional_dependencies"]),
            "declared_conflicts": [item["name"] for item in parsed["conflicts"]],
        }
        nodes[current] = node
        warnings.extend(parsed["warnings"])
        for group in parsed["dependencies"]:
            if depth >= _MAX_DEPTH:
                unresolved.append({"package": current, "reason": "Límite de profundidad alcanzado."})
                continue
            selected = None
            for candidate in group:
                candidate_name = candidate["name"]
                if candidate_name == current:
                    selected = candidate
                    break
                if candidate_name in nodes:
                    selected = candidate
                    break
                candidate_result = fetch(candidate_name)
                if candidate_result and candidate_result.get("status") == "found":
                    candidate_metadata = parse_package_metadata(
                        manager_id, candidate_result.get("output", ""), candidate_name)
                    constraint_result = evaluate_version_constraint(
                        manager_id,
                        candidate_metadata.get("version") if candidate_metadata.get("status") == "parsed" else None,
                        candidate.get("constraint"))
                    if constraint_result.get("status") == "unsatisfied":
                        warnings.append("Alternativa descartada por versión incompatible: " + candidate_name)
                        continue
                    selected = dict(candidate)
                    selected["_constraint_result"] = constraint_result
                    if candidate_name not in nodes:
                        queue.append((candidate_name, depth + 1))
                    break
            if selected is None:
                unresolved.append({
                    "package": current,
                    "alternatives": [item["name"] for item in group],
                    "reason": "Ninguna alternativa tiene metadatos locales disponibles.",
                })
            else:
                constraint_result = selected.get("_constraint_result") or evaluate_version_constraint(
                    manager_id, None, selected.get("constraint"))
                edges.append({"from": current, "to": selected["name"],
                              "version_constraint": selected.get("constraint"),
                              "constraint_evaluated": constraint_result.get("evaluated", False),
                              "constraint_status": constraint_result.get("status", "unknown"),
                              "candidate_version": constraint_result.get("actual_version")})
        for optional_group in parsed["optional_dependencies"]:
            if optional_group:
                warnings.append("Dependencia opcional no recorrida: " +
                                " | ".join(item["name"] for item in optional_group))
        for conflict in parsed["conflicts"]:
            if conflict["name"] in nodes:
                pass

    if queue:
        unresolved.append({"package": queue[0][0], "reason": "Límite de nodos alcanzado."})
    graph_names = set(nodes)
    declared_conflicts = []
    for source, node in nodes.items():
        for target in node["declared_conflicts"]:
            if target in graph_names:
                declared_conflicts.append({"package": source, "conflicts_with": target,
                                           "present_in_graph": True})
    return {
        "schema_version": 1,
        "status": "complete" if not unresolved and not warnings else "partial",
        "manager": manager_id, "root": package,
        "nodes": list(nodes.values()), "edges": edges,
        "unresolved": unresolved, "cycles": _cycles(nodes, edges),
        "declared_conflicts": declared_conflicts,
        "warnings": warnings[:80], "queries": queries,
        "limits": {"max_nodes": _MAX_NODES, "max_queries": _MAX_QUERIES, "max_depth": _MAX_DEPTH},
        "network_access": False, "repository_validation": "local-cache-only",
        "version_constraints_evaluated": all(edge.get("constraint_status") in ("satisfied", "not_required") for edge in edges),
        "execution_enabled": False, "dry_run": True,
        "note": "Grafo informativo de metadatos locales; las restricciones compatibles se comparan con la versión candidata de caché. La auditoría separada verifica la versión instalada.",
    }
