#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="${UMA_STATE:-$HOME/.uma}"
usage() {
  cat <<'EOF'
UMA Web — consola local del dispositivo
  bash uma-web.sh install   Comprueba recursos locales.
  bash uma-web.sh build     Valida recursos y módulos Python.
  bash uma-web.sh dev       Inicia http://127.0.0.1:4174.
  bash uma-web.sh stop-api  Detiene la consola/API.
No requiere Node.js, Vercel ni conexión a Internet.
EOF
}
case "${1:-help}" in
  install)
    for f in web/console/index.html web/console/app.js web/console/styles.css; do
      [ -s "$ROOT/$f" ] || { echo "Falta recurso: $f" >&2; exit 1; }
    done
    echo "Consola UMA lista; no hay dependencias externas."
    ;;
  build)
    for f in web/console/index.html web/console/app.js web/console/styles.css; do
      [ -s "$ROOT/$f" ] || { echo "Falta recurso: $f" >&2; exit 1; }
    done
    python -m py_compile "$ROOT/uma_console.py" "$ROOT/uma_terminal.py" "$ROOT/agent_runtime.py"
    echo "Recursos y módulos locales validados."
    ;;
  dev)
    bash "$ROOT/uma.sh" console-start
    if ! python - <<'PY'
import time, urllib.request
url = "http://127.0.0.1:4174/api/diagnostics?limit=1"
deadline = time.monotonic() + 12
last = "sin respuesta"
while time.monotonic() < deadline:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            if response.status == 200:
                print("API local lista.")
                break
            last = "HTTP %s" % response.status
    except Exception as exc:
        last = str(exc)
    time.sleep(.4)
else:
    print("La consola no respondió: %s" % last)
    raise SystemExit(1)
PY
    then
      tail -40 "$STATE/console.log" 2>/dev/null || true
      exit 1
    fi
    echo "Abre en Brave: http://127.0.0.1:4174"
    echo "Mantén Termux abierto durante la prueba."
    ;;
  stop-api) bash "$ROOT/uma.sh" console-stop ;;
  help|-h|--help) usage ;;
  *) usage >&2; exit 2 ;;
esac
