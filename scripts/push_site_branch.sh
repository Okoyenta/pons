#!/usr/bin/env bash
# Push the prepared sites file as a branch and link its pull request (spec 009, contracts/workflows.md "site-prepare").
# In the site-prepare workflow only: SITE_NAME (checked by scripts/site_prepare.py: letters, digits and - only), GH_TOKEN,
# and the commit message in $RUNNER_TEMP/message.
set -euo pipefail

branch="sites/${SITE_NAME// /}-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git switch --quiet --create "$branch"
git add environments/prod/sites.yml
git commit --quiet --cleanup=verbatim --file "$RUNNER_TEMP/message"
# shellcheck disable=SC2016 # Git's own shell fills in the token, so that it is in no command line.
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f' \
  push --quiet "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY.git" "$branch"
{
  echo "### Open the pull request"
  echo
  echo "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/compare/main...$branch?expand=1"
  echo
  cat "$RUNNER_TEMP/message"
} >> "$GITHUB_STEP_SUMMARY"
