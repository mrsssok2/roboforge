#!/usr/bin/env bash
# Ask RoboForge eval (S5 dev / S7 held-out). Runs the working tree in the backend test image (same image as the
# tests), CPU parts under nice 19, the LLM as ONE bridge batch (lock once, model loaded, stop + release at the end).
#   scripts/run_rag_eval.sh retrieval eval/dev/rag_questions_dev.jsonl
#   scripts/run_rag_eval.sh dev eval/dev/rag_questions_dev.jsonl var/eval/dev_<date>
# held-out: only at S7 with the user's go (ROBOFORGE_HELDOUT_STAGE=S7); this script does not read the set itself.
set -euo pipefail
cd "$(dirname "$0")/.."
mode=$1 questions=$2 out=${3:-}
lock=$(bash scripts/gpu_lock.sh status)
if [ "$mode" != retrieval ]; then
  [ -n "$(git status --porcelain)" ] && { echo "refused: commit first (working tree not clean)"; exit 1; }
  [ "$lock" = free ] || { echo "refused: GPU $lock"; exit 1; }
  if ps -eo cmd | grep -E "gz sim|gzserver|ign gazebo" | grep -vq grep; then echo "refused: a Gazebo run is active"; exit 1; fi
  # no `| grep -q` under pipefail: grep exits at the first match and the writer's SIGPIPE fails the pipe (RF-INC-0007)
  bridge=$(scripts/llm_bridge.sh status)
  [[ $bridge == running* ]] || { echo "refused: start the bridge (scripts/llm_bridge.sh start)"; exit 1; }
fi
extra=()
[ "$mode" = heldout ] && extra=(--pins eval/heldout/PINS --frozen config/rag.frozen)
[ -n "$out" ] && mkdir -p "$out" && extra+=(--out "/repo/$out")
[ -n "${SEEDS:-}" ] && extra+=(--seeds "$SEEDS")   # e.g. SEEDS=1,2,3: all seeds in one GPU-lock batch
docker run --rm -u "$(id -u):$(id -g)" --memory 1g --network roboforge_default --env-file .env \
  -e HOME=/tmp -e PYTHONPATH=/repo/backend -e ROBOFORGE_CONFIG_DIR=/repo/config -e ROBOFORGE_MODEL_DIR=/models \
  -e ROBOFORGE_EMBED_THREADS=2 -e POSTGRES_HOST=db -e ROBOFORGE_LLM_BRIDGE_URL=http://host.docker.internal:8765 \
  -e ROBOFORGE_HELDOUT_STAGE="${ROBOFORGE_HELDOUT_STAGE:-}" \
  -v "$PWD:/repo" -v roboforge_models:/models -w /repo roboforge-backend-test \
  nice -n 19 python -m roboforge.rag.evalrun "$mode" "/repo/$questions" "${extra[@]}"
