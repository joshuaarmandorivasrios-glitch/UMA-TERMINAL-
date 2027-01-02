"""Comparación conservadora de versiones para restricciones de paquetes."""
from __future__ import annotations

import re

_CONSTRAINT = re.compile(r"^\\s*(<<|>>|<=|>=|=|==|<|>)\\s*([A-Za-z0-9.+:~^_\\-]+)\\s*$")
_ALLOWED_VERSION = re.compile(r"^[A-Za-z0-9.+:~^_\\-]{1,160}$")


class VersionConstraintError(ValueError):
    pass


def _debian_parts(value: str):
    epoch = 0
    if ":" in value:
        prefix, value = value.split(":", 1)
        if not prefix.isdigit():
            raise VersionConstraintError("Época Debian no válida")
        epoch = int(prefix)
    if "-" in value:
        upstream, revision = value.rsplit("-", 1)
    else:
        upstream, revision = value, "0"
    if not upstream or not revision:
        raise VersionConstraintError("Versión Debian incompleta")
    return epoch, upstream, revision


def _debian_order(char: str) -> int:
    if char == "~":
        return -1
    if not char:
        return 0
    if char.isalpha():
        return ord(char)
    return ord(char) + 256


def _verrevcmp(left: str, right: str) -> int:
    i = j = 0
    while i < len(left) or j < len(right):
        while ((i < len(left) and not left[i].isdigit())
               or (j < len(right) and not right[j].isdigit())):
            a = _debian_order(left[i] if i < len(left) and not left[i].isdigit() else "")
            b = _debian_order(right[j] if j < len(right) and not right[j].isdigit() else "")
            if a != b:
                return -1 if a < b else 1
            if i < len(left) and not left[i].isdigit():
                i += 1
            if j < len(right) and not right[j].isdigit():
                j += 1
        while i < len(left) and left[i] == "0":
            i += 1
        while j < len(right) and right[j] == "0":
            j += 1
        first_i, first_j = i, j
        while i < len(left) and left[i].isdigit():
            i += 1
        while j < len(right) and right[j].isdigit():
            j += 1
        length_i, length_j = i - first_i, j - first_j
        if length_i != length_j:
            return -1 if length_i < length_j else 1
        a, b = left[first_i:i], right[first_j:j]
        if a != b:
            return -1 if a < b else 1
    return 0


def compare_debian(left: str, right: str) -> int:
    if not _ALLOWED_VERSION.fullmatch(left or "") or not _ALLOWED_VERSION.fullmatch(right or ""):
        raise VersionConstraintError("Formato de versión Debian no admitido")
    le, lu, lr = _debian_parts(left)
    re_, ru, rr = _debian_parts(right)
    if le != re_:
        return -1 if le < re_ else 1
    upstream = _verrevcmp(lu, ru)
    return upstream if upstream else _verrevcmp(lr, rr)


def _rpm_segments(value: str):
    if not _ALLOWED_VERSION.fullmatch(value or ""):
        raise VersionConstraintError("Formato de versión RPM no admitido")
    return value


def compare_rpm(left: str, right: str) -> int:
    """RPM-style segment ordering: numeric segments, alpha segments, tilde and caret."""
    a, b = _rpm_segments(left), _rpm_segments(right)
    i = j = 0
    while i < len(a) or j < len(b):
        if i < len(a) and a[i] == "~" or j < len(b) and b[j] == "~":
            if i >= len(a) or a[i] != "~":
                return 1
            if j >= len(b) or b[j] != "~":
                return -1
            i += 1; j += 1
            continue
        if i < len(a) and a[i] == "^" or j < len(b) and b[j] == "^":
            if i >= len(a):
                return -1
            if j >= len(b):
                return 1
            if a[i] != "^":
                return 1
            if b[j] != "^":
                return -1
            i += 1; j += 1
            continue
        while i < len(a) and not a[i].isalnum() and a[i] not in "~^":
            i += 1
        while j < len(b) and not b[j].isalnum() and b[j] not in "~^":
            j += 1
        if i >= len(a) or j >= len(b):
            break
        numeric_a, numeric_b = a[i].isdigit(), b[j].isdigit()
        if numeric_a != numeric_b:
            return 1 if numeric_a else -1
        start_i, start_j = i, j
        while i < len(a) and a[i].isalnum() and a[i].isdigit() == numeric_a:
            i += 1
        while j < len(b) and b[j].isalnum() and b[j].isdigit() == numeric_b:
            j += 1
        seg_a, seg_b = a[start_i:i], b[start_j:j]
        if numeric_a:
            seg_a, seg_b = seg_a.lstrip("0") or "0", seg_b.lstrip("0") or "0"
            if len(seg_a) != len(seg_b):
                return 1 if len(seg_a) > len(seg_b) else -1
        if seg_a != seg_b:
            return 1 if seg_a > seg_b else -1
    if i >= len(a) and j >= len(b):
        return 0
    if i >= len(a):
        return -1 if b[j:] and b[j] not in "^" else 1
    return 1 if a[i:] and a[i] == "^" else -1


def evaluate_version_constraint(manager_id: str, actual: str | None,
                                constraint: str | None) -> dict:
    if not constraint:
        return {"status": "not_required", "evaluated": True, "satisfied": None}
    if not isinstance(actual, str) or not actual.strip():
        return {"status": "unknown", "evaluated": False, "satisfied": None,
                "reason": "No hay versión instalada verificable."}
    match = _CONSTRAINT.fullmatch(constraint)
    if not match:
        return {"status": "unknown", "evaluated": False, "satisfied": None,
                "reason": "La expresión de versión no tiene un formato admitido."}
    operator, required = match.groups()
    if manager_id in ("apt", "pkg"):
        comparator = compare_debian
    elif manager_id in ("pacman", "dnf", "yum", "zypper"):
        comparator = compare_rpm
    else:
        return {"status": "unknown", "evaluated": False, "satisfied": None,
                "reason": "No existe comparador verificado para este gestor."}
    try:
        relation = comparator(actual.strip(), required)
    except VersionConstraintError as exc:
        return {"status": "unknown", "evaluated": False, "satisfied": None,
                "reason": str(exc)}
    op = {"<<": "<", ">>": ">", "==": "="}.get(operator, operator)
    satisfied = {
        "<": relation < 0, "<=": relation <= 0, "=": relation == 0,
        ">=": relation >= 0, ">": relation > 0,
    }[op]
    return {"status": "satisfied" if satisfied else "unsatisfied",
            "evaluated": True, "satisfied": satisfied,
            "actual_version": actual.strip(), "required_constraint": constraint}


__all__ = ["VersionConstraintError", "compare_debian", "compare_rpm",
           "evaluate_version_constraint"]
