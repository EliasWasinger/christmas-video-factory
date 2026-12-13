#!/usr/bin/env bash
# Post a test result as a bot comment that mentions the owner on the "Test results"
# issue, so GitHub emails it (and pushes it to the GitHub mobile app).
# Usage: notify_result.sh <title> <summary-file>   Env: GH_TOKEN, OWNER, RUN_URL, STATUS
set -uo pipefail
TITLE=$1; SUMMARY=${2:-/dev/null}
gh label create test-results --color 0E8A16 --description "Bot posts test results here" --force >/dev/null 2>&1 || true
N=$(gh issue list --label test-results --state open --json number -q '.[0].number')
if [ -z "$N" ]; then
  N=$(gh issue create --title "Test results" --label test-results \
        --body "The bot posts audio/video test results here so GitHub emails them." | grep -oE '[0-9]+$')
fi
{
  echo "@${OWNER} ${STATUS:-done}: **${TITLE}**"
  echo
  echo '```'
  grep -E "^\[(audio|audio-test|render|youtube DRY_RUN)" "$SUMMARY" | head -15
  echo '```'
  echo "Run and downloads (artifacts): ${RUN_URL}"
} > comment.md
gh issue comment "$N" --body-file comment.md
