#!/usr/bin/env bash
# Consistent snapshot backup: sqlite .backup (safe against concurrent writers,
# unlike copying the file) + uploads + report template. Keeps the last $KEEP.
#
#   scripts/backup.sh                 # -> backups/YYYYmmdd-HHMMSS/
#   KEEP=30 scripts/backup.sh
#
# Cron example (daily 02:00):
#   0 2 * * * /Users/taylor/Desktop/study_demo/scripts/backup.sh >> /tmp/tsm-backup.log 2>&1
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB="${TSM_DB:-$ROOT/instance/tsm.db}"
KEEP="${KEEP:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="$ROOT/backups/$STAMP"

if [[ ! -f "$DB" ]]; then
  echo "no database at $DB - nothing to back up" >&2
  exit 1
fi

mkdir -p "$DEST"
sqlite3 "$DB" ".backup '$DEST/tsm.db'"

for dir in uploads assets; do
  [[ -d "$ROOT/$dir" ]] && cp -R "$ROOT/$dir" "$DEST/$dir"
done

# integrity check the snapshot before pruning anything
CHECK="$(sqlite3 "$DEST/tsm.db" 'PRAGMA integrity_check;')"
if [[ "$CHECK" != "ok" ]]; then
  echo "integrity_check failed: $CHECK" >&2
  exit 1
fi

# bash 3.2 (macOS default) has no mapfile; keep it portable. Backup directory
# names are timestamps, so word splitting is safe here.
PRUNED=0
for old in $(ls -1dt "$ROOT"/backups/*/ 2>/dev/null | tail -n +$((KEEP + 1))); do
  rm -rf "$old"
  PRUNED=$((PRUNED + 1))
done
[[ $PRUNED -gt 0 ]] && echo "pruned $PRUNED old backup(s)"

SIZE="$(du -sh "$DEST" | cut -f1)"
echo "backup ok -> $DEST ($SIZE, integrity=$CHECK)"
