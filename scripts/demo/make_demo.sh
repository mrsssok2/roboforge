#!/usr/bin/env bash
# Demo GIF + screenshots of the running stack (read-only: only browses the web UI). ASK=1 adds the Ask scene; the caller
# decides that (GPU lock free, no Gazebo run, bridge running). Output: docs/media/roboforge_demo.gif + docs/media/*.png
set -euo pipefail
cd "$(dirname "$0")/../.."
work=var/demo; rm -rf "$work"; mkdir -p "$work" docs/media
docker run -d --rm --name rf-demo-chrome --network roboforge_default --shm-size 512m zenika/alpine-chrome:latest \
  --no-sandbox --hide-scrollbars --remote-debugging-port=9222 --remote-debugging-address=0.0.0.0 about:blank >/dev/null
trap 'docker stop rf-demo-chrome >/dev/null 2>&1 || true' EXIT
until docker exec rf-demo-chrome wget -qO- http://127.0.0.1:9222/json/version >/dev/null 2>&1; do sleep 1; done
docker run --rm -u "$(id -u):$(id -g)" --network container:rf-demo-chrome -e ASK="${ASK:-0}" -e ASK_Q="${ASK_Q:-}" \
  -e WHATIF_RUN="${WHATIF_RUN:-}" -e WHATIF_FROM="${WHATIF_FROM:-}" -e WHATIF_TO="${WHATIF_TO:-}" \
  -e BASE=http://web:3000 -e OUT=/out -v "$PWD/$work:/out" -v "$PWD/scripts/demo:/s:ro" node:22-bookworm-slim \
  node /s/capture.mjs
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD:/repo" -w /repo roboforge-backend-test \
  python scripts/demo/make_gif.py "$work/frames" docs/media/roboforge_demo.gif 8
for n in 01_dashboard 01b_dashboard_charts 02_project_gurdy4 03_incident_search 04b_similar_incidents 05b_whatif_result 06_ask_answer; do
  [ -f "$work/$n.png" ] && cp "$work/$n.png" "docs/media/$n.png"
done
ls -la docs/media
