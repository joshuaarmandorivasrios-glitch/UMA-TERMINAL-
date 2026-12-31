#!/usr/bin/env bash
# Vista previa local de UMA para Android/Termux. No necesita Vercel.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB="$ROOT/apps/web"
STATE="${UMA_STATE:-$HOME/.uma}"

usage() {
  cat <<'EOF'
UMA Web — vista previa local

  bash uma-web.sh install   Instala dependencias bloqueadas por package-lock.
  bash uma-web.sh build     Comprueba TypeScript y genera apps/web/dist.
  bash uma-web.sh dev       Abre vista de desarrollo en http://127.0.0.1:5173.
  bash uma-web.sh stop-api  Detiene solo la consola/API local de UMA.

La API local usa http://127.0.0.1:4174. La vista Vite reenvia /api al backend.
No abre puertos LAN ni Internet.
EOF
}

need_node() {
  if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
    echo "Falta Node.js/npm. En Termux instala el paquete oficial con:"
    echo "  pkg install nodejs-lts"
    return 1
  fi
  node --version
  npm --version
}

case "${1:-help}" in
  install)
    need_node
    cd "$WEB"
    npm ci
    ;;
  build)
    need_node
    cd "$WEB"
    if [ ! -d node_modules ]; then npm ci; fi
    npm run build
    ;;
  dev)
    need_node
    cd "$WEB"
    if [ ! -d node_modules ]; then npm ci; fi
    if [ ! -f dist/index.html ]; then npm run build; fi
    bash "$ROOT/uma.sh" console-start
    if ! python - <<'PY'
import time
import urllib.error
import urllib.request

url = "http://127.0.0.1:4174/api/diagnostics?limit=1"
deadline = time.monotonic() + 15
last_error = "sin respuesta"
while time.monotonic() < deadline:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            if response.status == 200:
                print("API local lista.")
                break
            last_error = "HTTP %s" % response.status
    except Exception as exc:
        last_error = str(exc)
    time.sleep(0.5)
else:
    print("La consola/API no respondió a tiempo: %s" % last_error)
    raise SystemExit(1)
PY
    then
      echo "Registro de consola:"
      tail -40 "$STATE/console.log" 2>/dev/null || true
      exit 1
    fi
    echo
    echo "UMA Web local: http://127.0.0.1:5173"
    echo "API UMA local: http://127.0.0.1:4174"
    echo "Deja esta sesión abierta mientras usas Brave. Ctrl+C detiene Vite."
    exec npm run dev -- --host 127.0.0.1
    ;;
  stop-api)
    bash "$ROOT/uma.sh" console-stop
    ;;
  help|-h|--help)
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
