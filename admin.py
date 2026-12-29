"""add NOMBRE NIVEL | revoke NOMBRE | pending | approve ID | stop | resume"""
import os, sys
from core import Core

core = Core("/nonexistent-root", os.environ.get("UMA_STATE", os.path.expanduser("~/.uma")))
cmd, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
if cmd == "panel":
    import secrets
    from core import digest
    t = secrets.token_urlsafe(32)
    (core.state / "panel.hash").write_text(digest(t))
    print("Clave del panel:", t)
    sys.exit()
if cmd == "add": print("Token (se muestra una vez):", core.add_client(*args))
elif cmd == "revoke": core.revoke(*args)
elif cmd == "pending":
    for f in (core.state / "pending").iterdir(): print(f.name, f.read_text())
elif cmd == "approve": core.approve(*args)
elif cmd == "stop": (core.state / "STOP").touch()
elif cmd == "resume": (core.state / "STOP").unlink(missing_ok=True)
else: print(__doc__)
