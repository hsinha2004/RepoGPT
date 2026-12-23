#!/usr/bin/env bash
# ==============================================================================
# RepoGPT — deploy one version on this server (§17.1, §17.2)
# Pulls the images, restarts the containers (a few seconds without service), waits until the
# API is ready, and goes back to the previous version when it does not get ready.
# Usage: ./deploy/deploy.sh <tag>
# ==============================================================================

set -euo pipefail

cd "$(dirname "$0")/.."

TAG="${1:-latest}"
PREV_TAG="$(cat .current_tag 2>/dev/null || true)"

compose() {
  docker compose -f docker-compose.yml -f docker-compose.prod.yml "$@"
}

start() {
  export IMAGE_TAG="$1"
  compose up -d --remove-orphans
}

# Asked inside the container: with a domain, Caddy answers http://localhost with a redirect or nothing.
wait_until_ready() {
  for i in $(seq 1 60); do
    echo "Health check attempt $i/60..."
    if compose exec -T api curl -fsS -o /dev/null http://localhost:8000/api/v1/health/ready; then
      return 0
    fi
    sleep 2
  done
  return 1
}

if [ ! -f .env ]; then
  echo "Error: .env file missing in $(pwd)." >&2
  exit 1
fi
chmod 600 .env

echo "[1/3] Pulling the images of ${TAG}..."
IMAGE_TAG="${TAG}" compose pull

echo "[2/3] Starting the containers..."
if start "${TAG}" && wait_until_ready; then
  echo "[3/3] RepoGPT ${TAG} is ready."
  echo "${TAG}" > .current_tag
  docker image prune -f
  exit 0
fi

echo "RepoGPT ${TAG} did not get ready. Last log lines:" >&2
compose logs --tail 100 api >&2 || true

if [ -n "${PREV_TAG}" ] && [ "${PREV_TAG}" != "${TAG}" ]; then
  echo "Going back to ${PREV_TAG}..." >&2
  if start "${PREV_TAG}" && wait_until_ready; then
    echo "${PREV_TAG} is running again." >&2
  else
    echo "${PREV_TAG} did not get ready either. RepoGPT is down." >&2
  fi
fi
exit 1
