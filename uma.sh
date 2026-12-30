#!/usr/bin/env bash
# bash uma.sh setup | start RUTA [nombre=RUTA] | agent-start RUTA [PUERTO] | agent-stop | projects list|add|activate|remove | console | stop | restart | status | backup | restore COPIA | test
cd "$(dirname "$0")"; S="${UMA_STATE:-$HOME/.uma}"; mkdir -p -m 700 "$S"
running() { [ -f "$S/server.pid" ] && kill -0 "$(cat "$S/server.pid")" 2>/dev/null; }
start() { running && { echo "Ya está encendido"; return; }
  [ $# -gt 0 ] || { echo "Indica la carpeta del proyecto"; return 1; }
  printf '%s\n' "$@" > "$S/args"; nohup python server.py "$@" > "$S/server.log" 2>&1 & echo $! > "$S/server.pid"; sleep 1; cat "$S/server.log"; }
stop() { running && kill "$(cat "$S/server.pid")"; rm -f "$S/server.pid"; echo "Servidor UMA detenido"; }
agent_running() { [ -f "$S/agent.pid" ] && kill -0 "$(cat "$S/agent.pid")" 2>/dev/null; }
agent_start() {
  [ $# -ge 1 ] || { echo "Indica la carpeta del proyecto"; return 1; }
  agent_running && { echo "Agente UMA ya está encendido"; return 0; }
  nohup env UMA_STATE="$S" python agent_bridge.py "$1" --state "$S" --port "${2:-8766}" > "$S/agent.log" 2>&1 &
  echo $! > "$S/agent.pid"; sleep 1; cat "$S/agent.log"
}
agent_stop() { agent_running && kill "$(cat "$S/agent.pid")"; rm -f "$S/agent.pid"; echo "Puente del agente detenido"; }
c="$1"; shift
case "$c" in
 setup) command -v python >/dev/null && command -v git >/dev/null || { echo "Falta python o git"; exit 1; }
   [ -f "$S/clients.json" ] && { echo "Ya configurado; no cambio las claves"; exit 0; }
   for a in "chatgpt 2" "claude 2" "nova 0"; do echo "$a"; python admin.py add $a; done; python admin.py panel;;
 start) start "$@";;
 stop) stop;;
 restart) stop; mapfile -t A < "$S/args"; sleep 1; start "${A[@]}";;
 agent-start) agent_start "$@";;
 agent-stop) agent_stop;;
 status) running && echo "Servidor UMA: encendido" || echo "Servidor UMA: apagado"
   agent_running && echo "Puente del agente: encendido" || echo "Puente del agente: apagado";;
 backup) f="$HOME/uma-backup-$(date +%Y%m%d-%H%M%S).tar.gz"; (umask 077; tar czf "$f" -C "$S" .) && sha256sum "$f" > "$f.sha256" && echo "$f";;
 restore) running && { echo "Primero: bash uma.sh stop"; exit 1; }; sha256sum -c "$1.sha256" && tar xzf "$1" -C "$S";;
 projects) python uma_projects.py --state "$S" "$@";;
 console) python uma_console.py;;
 test) python -m py_compile uma_console.py uma_terminal.py uma_projects.py test_uma_console.py test_uma_terminal.py test_uma_projects.py relay/uma_relay.py relay_node.py && python test_core.py && python test_mcp.py && python test_agent_runtime.py && python test_agent_bridge.py && python test_uma_projects.py && python test_uma_console.py && python test_uma_terminal.py && python -m unittest discover -s relay -p 'test_uma_relay.py' -v && python test_relay_node.py;;
 *) sed -n 2p uma.sh;;
esac
