"""Platform capability boundary for UMA local execution.

POSIX PTY is implemented. Windows ConPTY remains an explicit future adapter.
"""
from __future__ import annotations
import os
import sys
from dataclasses import asdict, dataclass

class PlatformCapabilityError(RuntimeError):
    """Requested host capability has no implemented backend."""

@dataclass(frozen=True)
class PlatformCapabilities:
    platform_id: str
    family: str
    path_flavor: str
    native_pty: bool
    pty_backend: str | None
    process_groups: bool
    windows_conpty_ready: bool
    status: str

def detect_platform() -> PlatformCapabilities:
    """Return conservative capabilities for the current Python host."""
    if os.name == "nt":
        return PlatformCapabilities("windows", "windows", "windows", False, None, False, False, "windows-adapter-planned")
    if os.name == "posix":
        is_android = (sys.platform.startswith("android") or bool(os.environ.get("ANDROID_ROOT"))
                      or "com.termux" in os.environ.get("PREFIX", ""))
        return PlatformCapabilities("android-termux" if is_android else "posix", "posix", "posix",
                                    True, "posix-pty", True, False, "supported")
    return PlatformCapabilities(sys.platform or "unknown", "unknown", "native", False, None, False, False, "unsupported")

def capabilities_dict() -> dict:
    """JSON-safe capability report for diagnostics and future clients."""
    return asdict(detect_platform())

def require_pty_backend() -> str:
    """Return the implemented PTY backend or fail with an actionable message."""
    info = detect_platform()
    if info.pty_backend:
        return info.pty_backend
    if info.platform_id == "windows":
        raise PlatformCapabilityError("Windows está detectado, pero el adaptador ConPTY aún no está implementado.")
    raise PlatformCapabilityError("Este sistema no dispone de un backend PTY compatible con UMA.")
