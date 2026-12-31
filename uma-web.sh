#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="${UMA_STATE:-$HOME/.uma}"
WEB="$ROOT/apps/web"

usage() {
  cat <<'EOF'
UMA Web — Operations Studio local
  bash uma-web.sh install   Instala dependencias fijadas por package-lock.
  bash uma-web.sh build     Compila React/TypeScript y valida el backend.
  bash uma-web.sh dev       Inicia API local y Vite en loopback.
  bash uma-web.sh stop-api  Detiene la API local.
Vista: http://127.0.0.1:5173 · API: http://127.0.0.1:4174
No requiere Vercel ni un servidor remoto. Mantén Termux abierto.
EOF
}

require_node() {
  command -v node >/dev/null 2>&1 || { echo "Falta Node.js. Instálalo en Termux antes de continuar." >&2; exit 1; }
  command -v npm >/dev/null 2>&1 || { echo "Falta npm." >&2; exit 1; }
}

wait_api() {
  python - <<'PY'
import time, urllib.request
url = "http://127.0.0.1:4174/api/diagnostics?limit=1"
deadline = time.monotonic() + 15
last = "sin respuesta"
while time.monotonic() < deadline:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            if response.status == 200:
                print("API local lista en 127.0.0.1:4174.")
                break
            last = "HTTP %s" % response.status
    except Exception as exc:
        last = type(exc).__name__
    time.sleep(.4)
else:
    print("La API local no respondió: %s" % last)
    raise SystemExit(1)
PY
}

case "${1:-help}" in
  install)
    require_node
    [ -f "$WEB/package-lock.json" ] || { echo "No se encontró package-lock.json." >&2; exit 1; }
    (cd "$WEB" && npm ci --no-audit --no-fund)
    echo "Dependencias de Operations Studio instaladas según package-lock.json."
    ;;
  build)
    require_node
    [ -x "$WEB/node_modules/.bin/vite" ] || { echo "Primero ejecuta: bash uma-web.sh install" >&2; exit 1; }
    (cd "$WEB" && npm run build)
    python -m py_compile "$ROOT/uma_console.py" "$ROOT/uma_terminal.py" "$ROOT/agent_runtime.py"
    echo "Build de Operations Studio y módulos centrales validada."
    ;;
  dev)
    require_node
    [ -x "$WEB/node_modules/.bin/vite" ] || { echo "Primero ejecuta: bash uma-web.sh install" >&2; exit 1; }
    bash "$ROOT/uma.sh" console-start
    if ! wait_api; then
      tail -40 "$STATE/console.log" 2>/dev/null || true
      exit 1
    fi
    echo "Abre en Brave: http://127.0.0.1:5173"
    echo "API local: http://127.0.0.1:4174"
    echo "Vite queda enlazado solo a loopback. Pulsa Ctrl+C para detener la vista."
    cd "$WEB"
    exec npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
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
