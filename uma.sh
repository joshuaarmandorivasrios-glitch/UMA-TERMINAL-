#!/usr/bin/env bash
# bash uma.sh setup | start RUTA [nombre=RUTA] | stop | restart | status | backup | restore COPIA | test
cd "$(dirname "$0")"; S="${UMA_STATE:-$HOME/.uma}"; mkdir -p -m 700 "$S"
running() { [ -f "$S/server.pid" ] && kill -0 "$(cat "$S/server.pid")" 2>/dev/null; }
start() { running && { echo "Ya está encendido"; return; }
  [ $# -gt 0 ] || { echo "Indica la carpeta del proyecto"; return 1; }
  printf '%s\n' "$@" > "$S/args"; nohup python server.py "$@" > "$S/server.log" 2>&1 & echo $! > "$S/server.pid"; sleep 1; cat "$S/server.log"; }
stop() { running && kill "$(cat "$S/server.pid")"; rm -f "$S/server.pid"; echo "Detenido"; }
c="$1"; shift
case "$c" in
 setup) command -v python >/dev/null && command -v git >/dev/null || { echo "Falta python o git"; exit 1; }
   [ -f "$S/clients.json" ] && { echo "Ya configurado; no cambio las claves"; exit 0; }
   for a in "chatgpt 2" "claude 2" "nova 0"; do echo "$a"; python admin.py add $a; done; python admin.py panel;;
 start) start "$@";;
 stop) stop;;
 restart) stop; mapfile -t A < "$S/args"; sleep 1; start "${A[@]}";;
 status) running && echo "Encendido" || echo "Apagado";;
 backup) f="$HOME/uma-backup-$(date +%Y%m%d-%H%M%S).tar.gz"; (umask 077; tar czf "$f" -C "$S" .) && sha256sum "$f" > "$f.sha256" && echo "$f";;
 restore) running && { echo "Primero: bash uma.sh stop"; exit 1; }; sha256sum -c "$1.sha256" && tar xzf "$1" -C "$S";;
 test) python test_core.py && python test_mcp.py;;
 *) sed -n 2p uma.sh;;
esac
