#!/bin/sh
# Commit whatever is new in record/ and push it. Used by the daily GitHub job.
set -e
python src/summary.py || echo "summary failed"   # never stops a decision from being published
git add record
git diff --cached --quiet && { echo "nothing new"; exit 0; }
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -q -m "$1"
for i in 1 2 3; do
  git pull -q --rebase origin main && git push -q origin HEAD:main && exit 0
  sleep 5
done
exit 1
