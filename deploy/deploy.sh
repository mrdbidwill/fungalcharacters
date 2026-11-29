#!/bin/bash
# Deploy the code from this Mac to the VPS and restart the site. Claude runs this.
# Usage: deploy/deploy.sh            (code update)
#        deploy/deploy.sh --restore DUMP.sql   (first launch: load a copy of the local database)
set -euo pipefail
cd "$(dirname "$0")/.."
. deploy/server.env   # DEPLOY_HOST and DEPLOY_KEY; not in git
HOST=$DEPLOY_HOST
SSH="ssh -i $DEPLOY_KEY -o BatchMode=yes"
COMPOSE="docker compose -f docker-compose.prod.yml"
# macOS's rsync (openrsync) has no --chmod; standard permissions are set on the server after copying.
rsync -az --delete -e "$SSH" \
  --exclude .git --exclude .env --exclude secrets --exclude uploads --exclude server.env --exclude node_modules --exclude __pycache__ --exclude staticfiles \
  ./ $HOST:/home/fc/app/
$SSH $HOST 'cd /home/fc/app && find . \( -path ./.env -o -path ./secrets \) -prune -o -type d -exec chmod 755 {} + -o -type f -exec chmod 644 {} + && chmod +x deploy/*.sh && chmod 600 .env'

if [ "${1:-}" = "--restore" ]; then
  DUMP="$2"
  $SSH $HOST "cd /home/fc/app && $COMPOSE up -d --wait db"   # waits until the database is healthy
  $SSH $HOST "cd /home/fc/app && $COMPOSE exec -T db psql -v ON_ERROR_STOP=1 -q -U fungalcharacters -d fungalcharacters" < "$DUMP"
fi
# A restart would make a description in progress fail, so wait for it to finish (up to 6 minutes, then stop).
BUSY='from characters.models import PhotoJob as P; print("busy", P.objects.filter(status__in=["queued", "running"]).count())'
for attempt in $(seq 1 24); do
  left=$(echo "$BUSY" | $SSH $HOST "cd /home/fc/app && if $COMPOSE ps --status running --services | grep -qx web; then $COMPOSE exec -T web python manage.py shell; else echo busy 0; fi" 2>/dev/null | grep -o 'busy [0-9]*' || true)
  [ "$left" = "busy 0" ] && break
  [ "$attempt" = 24 ] && { echo "A photo description is still running (or could not be checked): not restarting. Run again later."; exit 1; }
  echo "Waiting for a photo description to finish..."; sleep 15
done
$SSH $HOST "cd /home/fc/app && $COMPOSE up -d --build && $COMPOSE ps"
