#!/bin/sh
# usage: fs-recv-backup.sh <dir-under-~/backups> <prefix>   (sshd forced command; client sends: ssh peer "<ts> <sha256>" < file.db.gz)
# Forced command for the peer's backup key (authorized_keys: restrict,command="~/bin/fs-recv-backup.sh <dir> <prefix>").
# Reads a .db.gz on stdin, checks sha256 + gzip + SQLite integrity, stores <prefix>_<ts>.db.gz, keeps newest 24.
set -e
DIR="$HOME/backups/$1"; PFX="$2"; set -- $SSH_ORIGINAL_COMMAND; TS=$(echo "$1" | tr -cd '0-9-'); SHA="$2"
mkdir -p "$DIR"; TMP=$(mktemp -d); cat > "$TMP/in.gz"
[ "$(sha256sum "$TMP/in.gz" | cut -d' ' -f1)" = "$SHA" ] || { echo "FAIL sha"; rm -rf "$TMP"; exit 1; }
gunzip -t "$TMP/in.gz" && gunzip -c "$TMP/in.gz" > "$TMP/in.db"
R=$(python3 -c "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute('PRAGMA integrity_check').fetchone()[0])" "$TMP/in.db")
[ "$R" = ok ] || { echo "FAIL integrity $R"; rm -rf "$TMP"; exit 1; }
mv "$TMP/in.gz" "$DIR/${PFX}_$TS.db.gz"; rm -rf "$TMP"
ls -1t "$DIR"/${PFX}_*.db.gz | tail -n +25 | xargs -r rm -f
echo "OK $DIR/${PFX}_$TS.db.gz $(ls "$DIR"/${PFX}_*.db.gz | wc -l) kept"
