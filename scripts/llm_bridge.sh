#!/usr/bin/env bash
# RoboForge LLM bridge on the WSL host (design 8.1): start | stop | status. Plain python3, standard library only.
# stop kills ONLY the pid in var/llm_bridge.pid, after checking that pid really runs bridge.py (no pattern kills).
set -euo pipefail
cd "$(dirname "$0")/.."
PIDF=var/llm_bridge.pid
mkdir -p var
running() { [ -f "$PIDF" ] && ps -o cmd= -p "$(cat "$PIDF")" 2>/dev/null | grep -q "roboforge/llm/bridge.py"; }
case "${1:-status}" in
  start)
    if running; then echo "already running (pid $(cat "$PIDF"))"; exit 0; fi
    nohup python3 backend/roboforge/llm/bridge.py >> var/llm_bridge.out 2>&1 &
    echo $! > "$PIDF"; sleep 1
    running && echo "started (pid $(cat "$PIDF")) on 127.0.0.1:${ROBOFORGE_BRIDGE_PORT:-8765}" || { echo "failed, see var/llm_bridge.out"; exit 1; } ;;
  stop)
    if running; then kill "$(cat "$PIDF")"; rm -f "$PIDF"; echo stopped; else echo "not running"; rm -f "$PIDF"; fi ;;
  status)
    if running; then echo "running (pid $(cat "$PIDF"))"; curl -s -m 3 "http://127.0.0.1:${ROBOFORGE_BRIDGE_PORT:-8765}/health"; echo; else echo "not running"; fi
    bash scripts/gpu_lock.sh status ;;
  *) echo "usage: $0 start | stop | status"; exit 2 ;;
esac
