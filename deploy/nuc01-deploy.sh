#!/usr/bin/env bash
# Pull-based deploy for nuc01, run from cron every few minutes:
#
#   2-59/5 * * * * /home/jarmstrong/flashalerter/deploy/nuc01-deploy.sh >> /home/jarmstrong/flashalerter-deploy.log 2>&1
#
# When origin/master has a commit that isn't deployed yet and its GitHub "test"
# check passed, fast-forward this checkout to it, build the image and tag it
# nomadicj/flashalerter:<sha> and :beta. The flashalerter cron job
# (make deploy = docker-compose up) picks up :beta on its next run.
#
# Nothing from GitHub can reach this machine: it only reads the public repo
# and the public check-runs API (no token needed).
#
# Roll back by re-tagging an older image, e.g.
#   docker tag nomadicj/flashalerter:<old sha> nomadicj/flashalerter:beta
# (the next merge to master deploys over it again).
set -euo pipefail

REPO=nomadicj/flashalerter
IMAGE=nomadicj/flashalerter
CHECKOUT="$(cd "$(dirname "$0")/.." && pwd)"
CHECK_NAME=test
KEEP_IMAGES=5

log() { echo "$(date '+%F %T') $*"; }

exec 9>/tmp/flashalerter-deploy.lock
flock -n 9 || exit 0

cd "$CHECKOUT"
git fetch -q origin master
target=$(git rev-parse origin/master)
short=$(git rev-parse --short=7 "$target")

beta_id=$(docker image inspect -f '{{.Id}}' "$IMAGE:beta" 2>/dev/null || true)
target_id=$(docker image inspect -f '{{.Id}}' "$IMAGE:$short" 2>/dev/null || true)
if [[ "$(git rev-parse HEAD)" == "$target" && -n "$target_id" && "$target_id" == "$beta_id" ]]; then
    exit 0  # already deployed
fi

# Only deploy commits whose CI passed. Pending: try again next run.
conclusion=$(curl -fsS --max-time 20 -H 'Accept: application/vnd.github+json' \
    "https://api.github.com/repos/$REPO/commits/$target/check-runs?check_name=$CHECK_NAME" |
    python3 -c '
import json, sys
runs = json.load(sys.stdin).get("check_runs", [])
if not runs:
    print("missing")
else:
    latest = max(runs, key=lambda r: r.get("started_at") or "")
    print(latest["conclusion"] or latest["status"])
') || { log "could not read CI status for $short; will retry"; exit 0; }

case "$conclusion" in
    success) ;;
    queued|in_progress|pending|missing) exit 0 ;;
    *)
        # log a failed commit once, not every run
        marker="/tmp/flashalerter-deploy-failed-$short"
        [[ -e "$marker" ]] || { log "not deploying $short: CI check '$CHECK_NAME' is $conclusion"; touch "$marker"; }
        exit 0 ;;
esac

if ! git merge -q --ff-only "$target" 2>/dev/null; then
    log "not deploying $short: $CHECKOUT has local changes or has diverged from master; fix it by hand"
    exit 1
fi

log "deploying $short"
docker build -q -t "$IMAGE:$short" . >/dev/null
docker tag "$IMAGE:$short" "$IMAGE:beta"
log "deployed $short as $IMAGE:beta"

# keep the newest few commit-tagged images for rollback
docker images "$IMAGE" --format '{{.Tag}}' |
    grep -E '^[0-9a-f]{7}$' | tail -n +$((KEEP_IMAGES + 1)) |
    while read -r old; do
        [[ "$(docker image inspect -f '{{.Id}}' "$IMAGE:$old")" == "$(docker image inspect -f '{{.Id}}' "$IMAGE:beta")" ]] && continue
        docker rmi -f "$IMAGE:$old" >/dev/null && log "removed old image $IMAGE:$old"
    done
