#!/bin/bash
# Runs one optional command of the daily refresh, and remembers a failure.
#
#   scripts/optional.sh "<what the failure means>" <command> [args...]
#   scripts/optional.sh --report        # the workflow's last step
#
# An optional command must never stop the run, and must never fail unseen. So
# the first form always exits 0. When the command fails, it notes the time,
# the meaning and the reason, and adds the end of the output to the run's
# summary page. The second form prints those notes and exits 1, which turns
# the run red after the data is pushed, and GitHub emails the owner.
set -uo pipefail
notes="${RUNNER_TEMP:-/tmp}/failed-optional-commands"

if [ "${1:-}" = "--report" ]; then
  if [ ! -s "$notes" ]; then
    echo "Every optional command worked."
    exit 0
  fi
  cat "$notes"
  exit 1
fi

meaning=$1
shift
out=$(mktemp)
trap 'rm -f "$out"' EXIT
"$@" 2>&1 | tee -a fetch.log "$out"
code=${PIPESTATUS[0]}
[ "$code" -eq 0 ] && exit 0

at=$(LC_ALL=C date -u '+%d %b, %H:%M UTC')
# The reason: the last line that states one (our own warning, an exception, an
# npm error, a social draft marked ❌), or else the last line printed. npm ends
# with where its log is, which is not a reason.
why=$(grep -E '^(::(warning|error)::|npm (error|ERR!)|- ❌|([A-Za-z_][A-Za-z0-9_.]*)?(Error|Exception|Timeout)\b)' "$out" \
      | grep -v 'complete log of this run' | tail -1)
[ -n "$why" ] || why=$(grep -v '^[[:space:]]*$' "$out" | tail -1)
why=$(sed -E 's/^::(warning|error)::[[:space:]]*//' <<<"${why:-no output}" | cut -c1-300)

line="$at: $meaning. Why: $why"
echo "::warning::${line//%/%25}"
echo "::error::${line//%/%25}" >> "$notes"
{
  echo "### $at: $meaning"
  echo
  echo "**Why:** $why"
  echo
  echo "The end of the output of \`$*\` (exit code $code):"
  echo
  tail -20 "$out" | sed 's/^/    /'
  echo
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
exit 0
