#!/usr/bin/env bash
# UMA local services and operator tools. State is private to this Termux user.
cd "$(dirname "$0")" || exit 1
S="${UMA_STATE:-$HOME/.uma}"
if [ -L "$S" ]; then
  echo "La carpeta de estado UMA no puede ser un enlace simbólico." >&2
  exit 1
fi
mkdir -p -m 700 "$S"
[ -d "$S" ] && [ ! -L "$S" ] || { echo "La carpeta de estado UMA no es segura." >&2; exit 1; }

pid_matches() {
  local file="$1" script="$2" pid args
  [ -f "$file" ] || return 1
  pid="$(cat "$file" 2>/dev/null)"
  [[ "$pid" =~ ^[0-9]+$ ]] || { rm -f "$file"; return 1; }
  if [ -r "/proc/$pid/cmdline" ]; then
    args="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)"
  else
    args="$(ps -p "$pid" -o args= 2>/dev/null || true)"
  fi
  case "$args" in
    *"$script"*) return 0 ;;
    *) rm -f "$file"; return 1 ;;
  esac
}

stop_pid() {
  local file="$1" script="$2" pid
  if pid_matches "$file" "$script"; then
    pid="$(cat "$file")"
    kill "$pid" 2>/dev/null || true
    for _ in 1 2 3 4 5; do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.2
    done
  fi
  rm -f "$file"
}

running() { pid_matches "$S/server.pid" "server.py"; }
agent_running() { pid_matches "$S/agent.pid" "agent_bridge.py"; }
console_running() { pid_matches "$S/console.pid" "uma_console.py"; }

start() {
  running && { echo "Servidor UMA ya está encendido"; return 0; }
  [ $# -gt 0 ] || { echo "Indica la carpeta del proyecto"; return 1; }
  printf '%s\n' "$@" > "$S/args"
  nohup env UMA_STATE="$S" python server.py "$@" > "$S/server.log" 2>&1 &
  echo $! > "$S/server.pid"
  sleep 1
  if running; then echo "Servidor UMA iniciado"; else rm -f "$S/server.pid"; tail -30 "$S/server.log"; return 1; fi
}

stop() {
  stop_pid "$S/server.pid" "server.py"
  echo "Servidor UMA detenido"
}

agent_start() {
  [ $# -ge 1 ] || { echo "Indica la carpeta del proyecto"; return 1; }
  local port="${2:-8766}"
  [[ "$port" =~ ^[0-9]+$ ]] && (( port >= 1 && port <= 65535 )) || { echo "Puerto Agent Bridge no válido (1–65535)."; return 1; }
  agent_running && { echo "Agent Bridge ya está encendido"; return 0; }
  printf '%s\n' "$1" "$port" > "$S/agent-args"
  chmod 600 "$S/agent-args"
  nohup env UMA_STATE="$S" python agent_bridge.py "$1" --state "$S" --port "$port" > "$S/agent.log" 2>&1 &
  echo $! > "$S/agent.pid"
  sleep 1
  if agent_running; then
    echo "Agent Bridge iniciado en 127.0.0.1:$port"
  else
    rm -f "$S/agent.pid"
    echo "No se pudo iniciar Agent Bridge:"
    tail -40 "$S/agent.log" 2>/dev/null || true
    return 1
  fi
}

agent_stop() {
  stop_pid "$S/agent.pid" "agent_bridge.py"
  echo "Agent Bridge detenido"
}

agent_restart() {
  local root="" port="8766" pid
  if [ -f "$S/agent-args" ]; then
    mapfile -t A < "$S/agent-args"
    root="${A[0]:-}"
    port="${A[1]:-8766}"
  elif agent_running; then
    pid="$(cat "$S/agent.pid")"
    mapfile -t A < <(python - "$pid" <<'PY'
import sys
from pathlib import Path
pid = sys.argv[1]
try:
    args = [x.decode("utf-8", "replace") for x in Path("/proc/%s/cmdline" % pid).read_bytes().split(b"\\0") if x]
    index = next(i for i, value in enumerate(args) if value.endswith("agent_bridge.py"))
    root = args[index + 1]
    port = args[args.index("--port") + 1] if "--port" in args else "8766"
    print(root)
    print(port)
except Exception:
    raise SystemExit(1)
PY
)
    root="${A[0]:-}"
    port="${A[1]:-8766}"
  fi
  [ -n "$root" ] || { echo "No pude recuperar la raíz original del Agent Bridge; no lo detuve."; return 1; }
  if ! python - "$S" "$port" <<'PY'
import json
import sys
import urllib.request
from pathlib import Path
state, port = sys.argv[1], sys.argv[2]
try:
    from agent_bridge import read_private_token
    token = read_private_token(Path(state) / "agent.token")
    request = urllib.request.Request(
        "http://127.0.0.1:%s/v1/jobs?limit=200" % port,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=4) as response:
        data = json.loads(response.read().decode("utf-8"))
    active = [job for job in data.get("jobs", []) if job.get("status") in ("queued", "running", "approval_required")]
    if active:
        print("No se reinicia: hay %d trabajo(s) activo(s)." % len(active), file=sys.stderr)
        for job in active[:8]:
            print("- %s · %s" % (job.get("id", "?"), job.get("status", "?")), file=sys.stderr)
        raise SystemExit(2)
    print("Cola sin trabajos activos; reinicio seguro.")
except Exception as exc:
    print("No se pudo verificar la cola; no se reinicia: %s" % exc, file=sys.stderr)
    raise SystemExit(1)
PY
  then
    return 1
  fi
  agent_stop
  agent_start "$root" "$port"
}

console_start() {
  console_running && { echo "Consola UMA ya está encendida"; return 0; }
  local agent_url="${UMA_AGENT_URL:-}"
  if [ -z "$agent_url" ] && [ -f "$S/agent-args" ]; then
    mapfile -t A < "$S/agent-args"
    agent_url="http://127.0.0.1:${A[1]:-8766}"
  fi
  agent_url="${agent_url:-http://127.0.0.1:8766}"
  nohup env UMA_STATE="$S" UMA_AGENT_URL="$agent_url" python uma_console.py > "$S/console.log" 2>&1 &
  echo $! > "$S/console.pid"
  sleep 1
  if console_running; then
    echo "Consola UMA iniciada en http://127.0.0.1:4174"
  else
    rm -f "$S/console.pid"
    echo "No se pudo iniciar la consola:"
    tail -40 "$S/console.log" 2>/dev/null || true
    return 1
  fi
}

console_stop() {
  stop_pid "$S/console.pid" "uma_console.py"
  echo "Consola UMA detenida"
}

c="$1"; shift || true
case "$c" in
  setup)
    command -v python >/dev/null && command -v git >/dev/null || { echo "Falta python o git"; exit 1; }
    [ -f "$S/clients.json" ] && { echo "Ya configurado; no cambio las claves"; exit 0; }
    for a in "chatgpt 2" "claude 2" "nova 0"; do echo "$a"; python admin.py add $a; done
    python admin.py panel
    ;;
  start) start "$@" ;;
  stop) stop ;;
  restart)
    stop
    if [ -f "$S/args" ]; then mapfile -t A < "$S/args"; start "${A[@]}"; else echo "No hay argumentos guardados para reiniciar"; exit 1; fi
    ;;
  agent-start) agent_start "$@" ;;
  agent-restart) agent_restart ;;
  agent-stop) agent_stop ;;
  console) python uma_console.py ;;
  console-start) console_start ;;
  console-stop) console_stop ;;
  status)
    running && echo "Servidor UMA: encendido" || echo "Servidor UMA: apagado"
    agent_running && echo "Puente del agente: encendido" || echo "Puente del agente: apagado"
    console_running && echo "Consola web: encendida" || echo "Consola web: apagada"
    ;;
  web|preview) bash "$ROOT/uma-web.sh" "$@" ;;
  projects) python uma_projects.py --state "$S" "$@" ;;
  git) python uma_git.py --state "$S" "$@" ;;
  agents) python uma_agents.py --state "$S" "$@" ;;
  agentctl) python agentctl.py --state "$S" "$@" ;;
  mcp) python uma_mcp.py ;;
  packages) python uma_packages.py "$@" ;;
  linux) python uma_linux_env.py "$@" ;;
  devtools) python uma_devtools.py "$@" ;;
  tasks|inspect|run|exec) python uma_run.py --state "$S" "$c" "$@" ;;
  help|--help|-h)
    cat <<'HELP'
UMA — entorno local de desarrollo y operaciones

SERVICIOS
  start PROYECTO [ARG...]       Inicia el servidor UMA heredado.
  stop | restart                Detiene o reinicia el servidor.
  agent-start PROYECTO [PUERTO] Inicia Agent Bridge solo en loopback.
  agent-stop | agent-restart    Controla Agent Bridge.
  console | console-start       Abre la consola web local.
  console-stop | status         Detiene consola o muestra servicios.
  web install|build|dev         Instala, construye o abre la vista local en Brave.

PROYECTOS Y DESARROLLO
  projects list                 Lista proyectos registrados.
  projects add NOMBRE RUTA      Registra un proyecto local.
  projects activate ID          Selecciona proyecto activo.
  inspect ID                    Detecta lenguajes y herramientas del proyecto.
  tasks ID                      Muestra tareas disponibles para ese proyecto.
  run ID TAREA [-- ARG...]      Ejecuta una tarea detectada (Python, Node, Go,
                                Rust, Maven, Gradle, CMake, Swift, Composer, Make).
  exec [--timeout SEG] ID -- PROGRAMA [ARG...]  Ejecuta argv explícitos, sin shell.
  git COMANDO ID [VALORES...]   Consulta o administra Git con confirmaciones.
  packages detect|search|...    Gestiona paquetes del host; cambios requieren --yes.
  linux list|search|...         Entornos Linux rootless opcionales en Android.
  devtools list|doctor|...      Diagnostica perfiles de herramientas.

AGENTES Y SEGURIDAD
  agents ...                    Catálogo local de agentes.
  agentctl list|queue|audit     Trabajos, cola e integridad de auditoría.
  agentctl approve ID           Aprueba una operación exacta como operador.
  agentctl schedule ...         Automatizaciones locales con aprobación.
  doctor                        Diagnóstico local del núcleo.
  backup | restore ARCHIVO      Respaldo y restauración verificados.
  mcp                           Adaptador local de herramientas.

Las tareas de proyecto se ejecutan con permisos del usuario local; no son un
sandbox. UMA no instala paquetes ni ejecuta tareas detectadas sin que elijas
explícitamente la operación.
HELP
    ;;
  backup)
    if running || agent_running || console_running; then
      echo "Por seguridad, detén primero el servidor, Agent Bridge y la consola antes de respaldar."
      exit 1
    fi
    f="$HOME/uma-backup-$(date +%Y%m%d-%H%M%S).tar.gz"
    (umask 077; tar czf "$f" -C "$S" . && sha256sum "$f" > "$f.sha256") && echo "$f"
    ;;
  restore)
    running && { echo "Primero: bash uma.sh stop"; exit 1; }
    console_running && { echo "Primero: bash uma.sh console-stop"; exit 1; }
    agent_running && { echo "Primero: bash uma.sh agent-stop"; exit 1; }
    python uma_backup.py "$1" --state "$S"
    ;;
  doctor) python uma_doctor.py --state "$S" ;;
  test)
    bash -n uma.sh && bash -n uma-web.sh &&
    python -m py_compile uma_run.py test_uma_run.py agent_bridge.py test_agent_bridge.py uma_devtools.py test_uma_devtools.py uma_linux_env.py test_uma_linux_env.py uma_packages.py test_uma_packages.py uma_backup.py test_uma_backup.py agent_runtime.py agent_bridge.py agentctl.py uma_platform.py test_uma_platform.py uma_audit.py test_uma_audit.py uma_mcp.py test_uma_mcp.py uma_scheduler.py test_uma_scheduler.py test_agent_runtime.py test_agent_bridge.py uma_console.py uma_doctor.py test_uma_doctor.py uma_terminal.py uma_projects.py uma_git.py uma_agents.py uma_diagnostics.py test_uma_agents.py test_uma_diagnostics.py test_uma_console.py test_uma_terminal.py test_uma_projects.py test_uma_git.py relay/uma_relay.py relay_node.py &&
    python test_uma_run.py && python test_uma_devtools.py && python test_uma_linux_env.py && python test_uma_packages.py && python test_uma_backup.py && python test_core.py && python test_mcp.py && python test_agent_runtime.py &&
    python test_agent_bridge.py && python test_uma_projects.py && python test_uma_git.py && python test_uma_agents.py && python test_uma_diagnostics.py &&
    python test_uma_console.py && python test_uma_doctor.py && python test_uma_terminal.py &&
    python -m unittest discover -s relay -p 'test_uma_relay.py' -v && python test_relay_node.py && python test_uma_platform.py && python test_uma_audit.py && python test_uma_mcp.py && python test_uma_scheduler.py
    ;;
  *) sed -n '2p' uma.sh ;;
esac
