#!/usr/bin/env bash
set -euo pipefail

BACKUP_CRON_SCHEDULE="${BACKUP_CRON_SCHEDULE:-0 3 * * *}"
TZ="${TZ:-UTC}"

export TZ

echo "[backup] schedule: ${BACKUP_CRON_SCHEDULE} (TZ=${TZ})"

cat > /tmp/backup.crontab <<EOF
CRON_TZ=${TZ}
${BACKUP_CRON_SCHEDULE} /usr/local/bin/backup.sh
EOF

exec /usr/local/bin/supercronic /tmp/backup.crontab
