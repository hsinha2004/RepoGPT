#!/usr/bin/env bash
# ==============================================================================
# RepoGPT — backup of MongoDB, ChromaDB and the stored repositories (§17.2)
# Keeps 7 days. Cron example, daily at 02:00:
#   0 2 * * * /opt/repogpt/deploy/backup.sh >> /var/log/repogpt_backup.log 2>&1
# Settings: BACKUP_DIR (default /var/backups/repogpt), BACKUP_S3_BUCKET (optional).
# ==============================================================================

set -euo pipefail

cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would rewrite /data

BACKUP_ROOT="${BACKUP_DIR:-/var/backups/repogpt}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
TARGET="${BACKUP_ROOT}/${TIMESTAMP}"
# Only complete backups get the final name.
WORK="${TARGET}.incomplete"

umask 077
mkdir -p "${WORK}"
echo "RepoGPT backup ${TIMESTAMP}"

chroma="$(docker compose ps -aq chroma)"
api="$(docker compose ps -aq api)"
if [ -z "${chroma}" ] || [ -z "${api}" ]; then
  echo "Error: the chroma or api container does not exist. Is RepoGPT running in $(pwd)?" >&2
  exit 1
fi

# The volumes of a container as a tar archive, whatever Docker calls them.
archive() {
  docker run --rm --volumes-from "$1:ro" redis:7-alpine tar -czf - -C /data .
}

echo "[1/3] MongoDB..."
# The container knows its own administrator login.
docker compose exec -T mongo sh -c 'mongodump --quiet --archive --gzip --authenticationDatabase admin --db "$MONGODB_DB" \
  --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD"' \
  > "${WORK}/mongodb_${TIMESTAMP}.gz"

echo "[2/3] ChromaDB..."
# Frozen for the copy, so that no half-written file is saved.
trap 'docker unpause "${chroma}" >/dev/null 2>&1 || true' EXIT
docker pause "${chroma}" >/dev/null
archive "${chroma}" > "${WORK}/chroma_${TIMESTAMP}.tar.gz"
docker unpause "${chroma}" >/dev/null

echo "[3/3] Repositories..."
archive "${api}" > "${WORK}/repos_${TIMESTAMP}.tar.gz"

mv "${WORK}" "${TARGET}"
du -h "${TARGET}"/*

# Only folders that this script names.
find "${BACKUP_ROOT}" -mindepth 1 -maxdepth 1 -type d -name '20[0-9][0-9]*_*' -mtime +7 -exec rm -rf {} +

BUCKET="${BACKUP_S3_BUCKET:-$(sed -n 's/^BACKUP_S3_BUCKET=\([^ #]*\).*/\1/p' .env 2>/dev/null || true)}"
if [ -n "${BUCKET}" ]; then
  aws s3 sync "${TARGET}" "s3://${BUCKET}/repogpt/${TIMESTAMP}/"
fi

echo "Backup complete: ${TARGET}"
