#!/usr/bin/env bash
# The gate: one command, the same for every runner.
#   bash control/gate.sh                  this folder as it is now
#   bash control/gate.sh --commit <hash>  reviewers: exactly that commit, in a throwaway copy
set -uo pipefail
MAIN_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export MAIN_ROOT
work="$MAIN_ROOT" fail=0
if [ "${1:-}" = "--commit" ]; then
  commit="${2:?give the commit hash}"
  git -C "$MAIN_ROOT" cat-file -e "$commit^{commit}" 2>/dev/null || { echo "not a commit: $commit"; echo "GATE: RED"; exit 2; }
  work="$(mktemp -d "${TMPDIR:-/tmp}/triple-point.XXXXXX")"
  trap 'rm -rf "$work"' EXIT
  git -C "$MAIN_ROOT" archive "$commit" | tar -x -C "$work"
  echo "checking commit $commit in a throwaway copy"
fi
echo "== checks"
if [ -f "$work/control/checks.sh" ]; then (cd "$work" && bash control/checks.sh) || fail=1
else echo "control/checks.sh is missing"; fail=1; fi
echo "== board"
python3 "$MAIN_ROOT/control/board.py" check --no-write || fail=1
if [ "$fail" -eq 0 ]; then echo "GATE: GREEN"; else echo "GATE: RED"; fi
exit "$fail"
