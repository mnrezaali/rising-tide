#!/usr/bin/env bash
# Example pull-deploy. Replace the placeholders before use.
# The server pulls from GitHub with a read-only deploy key.
# GitHub never holds a key to the server.
set -euo pipefail

REPO_DIR="${REPO_DIR:-/opt/repos/YOUR_APP}"
BRANCH="${BRANCH:-main}"
GIT_SSH_KEY="${GIT_SSH_KEY:-/root/.ssh/YOUR_APP_DEPLOY_KEY}"
PUBLISH_SRC="${PUBLISH_SRC:-${REPO_DIR}/site/}"
PUBLISH_DEST="${PUBLISH_DEST:-/var/www/YOUR_APP/}"
LOG_FILE="${LOG_FILE:-/var/log/pull-deploy-YOUR_APP.log}"

export GIT_SSH_COMMAND="ssh -i ${GIT_SSH_KEY} -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"

log() { echo "$(date -Is) $*" | tee -a "$LOG_FILE"; }

if [[ ! -d "${REPO_DIR}/.git" ]]; then
  log "ERROR: ${REPO_DIR} is not a git repository"
  exit 1
fi

cd "$REPO_DIR"
git fetch origin "$BRANCH"
LOCAL="$(git rev-parse HEAD)"
REMOTE="$(git rev-parse "origin/${BRANCH}")"
if [[ "$LOCAL" == "$REMOTE" ]]; then
  log "No change (${LOCAL}). Idempotent exit."
  exit 0
fi

log "Updating ${LOCAL} -> ${REMOTE}"
git reset --hard "origin/${BRANCH}"

if [[ -d "$PUBLISH_SRC" ]]; then
  rsync -a "${PUBLISH_SRC}" "${PUBLISH_DEST}"
  log "Published ${PUBLISH_SRC} to ${PUBLISH_DEST}"
else
  log "WARNING: ${PUBLISH_SRC} not found; skipped publish"
fi
log "Done"
