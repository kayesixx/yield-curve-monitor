#!/usr/bin/env bash
# Commit and push the daily run's outputs (charts, findings, report) so the
# README on GitHub stays current. Called by ycm.service after `ycm run`.
set -euo pipefail
cd "$(dirname "$0")/.."
paths=(README.md docs reports)
# A run that silently fell back to cached data must not go unnoticed.
if journalctl --user -u ycm.service --since today 2>/dev/null | grep -q 'Download of .* failed'; then
  "$HOME/.local/bin/job-alert" ycm-fred-download || true
fi
git diff --quiet -- "${paths[@]}" && { echo "publish: nothing changed"; exit 0; }
asof=$(grep -o 'Data as of [0-9]* [A-Za-z]* [0-9]*' README.md | head -1 | sed 's/Data as of //')
git add -- "${paths[@]}"
git commit -q -m "Daily refresh: data as of ${asof:-$(date +%F)}"
git -c credential.helper='!'"$HOME"'/.local/bin/gh auth git-credential' push -q origin main
echo "publish: pushed ${asof:-today}"
