#!/usr/bin/env bash
# What was written since the finale began, by file.
# Usage: bash scan/count.sh [base-ref]      (default: the finale-start tag)
# Counts added and deleted lines per file and nets them, leaving out generated
# and vendored paths so the number is one you can defend rather than one that
# flatters you.
set -e
BASE="${1:-finale-start}"
cd "$(git rev-parse --show-toplevel)"

if ! git rev-parse --verify --quiet "$BASE" >/dev/null; then
  echo "No ref called '$BASE'."
  echo "On the morning of the finale, before writing anything:"
  echo "    git tag -a finale-start -m 'Finale begins'"
  exit 1
fi

echo "New lines since $BASE, by file"
echo "----------------------------------------------------------"
git diff --numstat "$BASE"..HEAD \
  | grep -vE '(package-lock|\.lock|node_modules|/build/|\.dart_tool|i18n\.json)' \
  | awk '{ printf "%7d  +%-6d -%-6d  %s\n", $1-$2, $1, $2, $3; add+=$1; del+=$2; n++ }
         END { if (n) printf "\n%7d net   +%d  -%d  across %d files\n", add-del, add, del, n;
               else print "\n(no changes yet)" }'

echo
echo "Commits: $(git log --oneline "$BASE"..HEAD | wc -l | tr -d ' ')"
if [ "$(git log --oneline "$BASE"..HEAD | wc -l | tr -d ' ')" != "0" ]; then
  echo "First:   $(git log --reverse --format='%ad  %s' --date=format:'%H:%M' "$BASE"..HEAD | head -1)"
  echo "Last:    $(git log --format='%ad  %s' --date=format:'%H:%M' -1)"
fi
