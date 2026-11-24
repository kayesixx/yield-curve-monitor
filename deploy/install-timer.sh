#!/usr/bin/env bash
# Install the daily systemd user timer. Remove with:
#   systemctl --user disable --now ycm.timer && rm ~/.config/systemd/user/ycm.{service,timer}
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p ~/.config/systemd/user
cp "$here/ycm.service" "$here/ycm.timer" ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ycm.timer
systemctl --user list-timers ycm.timer --no-pager
