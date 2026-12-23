#!/usr/bin/env bash
# ==============================================================================
# RepoGPT — restore a backup made by deploy/backup.sh (§17.2)
# Replaces the current data of MongoDB, ChromaDB and the stored repositories.
# Usage: ./deploy/restore.sh /var/backups/repogpt/YYYYMMDD_HHMMSS
# ==============================================================================

set -euo pipefail

BACKUP="${1:-}"
if [ -z "${BACKUP}" ] || [ ! -d "${BACKUP}" ]; then
  echo "Usage: $0 /var/backups/repogpt/YYYYMMDD_HHMMSS" >&2
  exit 1
fi
BACKUP="$(cd "${BACKUP}" && pwd)"
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would rewrite /data

one() {
  local found
  found="$(find "${BACKUP}" -maxdepth 1 -name "$1" | head -n 1)"
  if [ -z "${found}" ]; then
    echo "Error: ${BACKUP} has no $1. Nothing was changed." >&2
    exit 1
  fi
  echo "${found}"
}

# Everything is checked before the first change.
mongo_file="$(one 'mongodb_*.gz')"
chroma_file="$(one 'chroma_*.tar.gz')"
repos_file="$(one 'repos_*.tar.gz')"
for file in "${mongo_file}" "${chroma_file}" "${repos_file}"; do
  gzip -t "${file}" || { echo "Error: ${file} is damaged. Nothing was changed." >&2; exit 1; }
done
chroma="$(docker compose ps -aq chroma)"
api="$(docker compose ps -aq api)"
if [ -z "${chroma}" ] || [ -z "${api}" ]; then
  echo "Error: the containers do not exist yet. Run ./deploy/deploy.sh first." >&2
  exit 1
fi

echo "This deletes the current data of RepoGPT in $(pwd) and puts back ${BACKUP}."
read -r -p "Continue? [y/N] " confirm
if [[ ! "${confirm}" =~ ^[Yy]$ ]]; then
  echo "Nothing was changed."
  exit 0
fi

# Replaces the content of the container's /data volume.
unpack() {
  docker run --rm -i --volumes-from "$1" redis:7-alpine \
    sh -c 'find /data -mindepth 1 -delete && tar -xzf - -C /data' < "$2"
}

# Nothing may write while the data is replaced.
docker compose stop api worker chroma

echo "[1/3] MongoDB..."
docker compose exec -T mongo sh -c 'mongorestore --quiet --drop --archive --gzip --authenticationDatabase admin --nsInclude "$MONGODB_DB.*" \
  --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD"' < "${mongo_file}"

echo "[2/3] ChromaDB..."
unpack "${chroma}" "${chroma_file}"

echo "[3/3] Repositories..."
unpack "${api}" "${repos_file}"

# Cached answers and waiting jobs belong to the data that was just replaced.
docker compose exec -T redis sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli flushall' >/dev/null

docker compose start chroma api worker
for _ in $(seq 1 60); do
  if docker compose exec -T api curl -fsS -o /dev/null http://localhost:8000/api/v1/health/ready 2>/dev/null; then
    echo "Restore complete. RepoGPT is ready."
    exit 0
  fi
  sleep 2
done
echo "The data is restored, but RepoGPT is not ready. See: docker compose logs api" >&2
exit 1
