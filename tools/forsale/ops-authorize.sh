#!/bin/sh
# usage: ops-authorize.sh <dir-under-~/backups> <prefix> < peer_pubkey.pub
# Adds the peer's backup key with restrict + forced command. Never removes other keys. Run ON the server with the .pub file piped in.
set -e
D="$1"; P="$2"; K=$(head -1 | tr -d '\r'); B64=$(echo "$K" | awk '{print $2}')
case "$K" in ssh-ed25519\ AAAA*) ;; *) echo "refusing: not an ed25519 pubkey line"; exit 1;; esac
[ ${#B64} -ge 60 ] || { echo "refusing: key too short"; exit 1; }
mkdir -p ~/.ssh && touch ~/.ssh/authorized_keys && cp ~/.ssh/authorized_keys ~/.ssh/authorized_keys.bak.$(date +%s)
grep -qF "$B64" ~/.ssh/authorized_keys && { echo "already present"; exit 0; }
printf '\nrestrict,command="/home/kayhan/forsale/fs-recv-backup.sh %s %s" %s\n' "$D" "$P" "$K" >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys; echo authorized-$P
