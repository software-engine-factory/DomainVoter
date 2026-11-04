#!/bin/sh
# usage: ops-setup.sh <A|B> <peer_ip>  (run as kayhan with sudo). Idempotent.
set -e
M="$1"; PEER="$2"; cd ~/forsale
[ "$M" = A ] && SVCS="cf gd" || SVCS="cf dns gd"
sudo systemctl enable --now docker containerd >/dev/null 2>&1 || sudo systemctl enable --now docker
[ -f ~/.ssh/fs_backup ] || ssh-keygen -q -t ed25519 -N "" -C "fs-backup-$M" -f ~/.ssh/fs_backup
mkdir -p ~/backups/cf-check ~/backups/dns-check
echo "*/10 * * * * kayhan /home/kayhan/forsale/fs-backup.sh $PEER >> /home/kayhan/forsale/data/backup.cron.log 2>&1" | sudo tee /etc/cron.d/fs-backup >/dev/null
echo "*/5 * * * * root /home/kayhan/forsale/fs-watchdog.sh \"$SVCS\" >> /home/kayhan/forsale/data/watchdog.cron.log 2>&1" | sudo tee /etc/cron.d/fs-watchdog >/dev/null
sudo chmod 644 /etc/cron.d/fs-backup /etc/cron.d/fs-watchdog
echo "docker: $(systemctl is-enabled docker)"; echo "PUBKEY $(cat ~/.ssh/fs_backup.pub)"
