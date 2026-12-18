#!/bin/bash
# T-0251 ⑤: the fork's weekly sync end to end, run by .github/workflows/frey-sync.yml:
#   bash frey/weekly.sh <out-dir> <agent-catalog checkout>
# On `dev`, with `origin` the fork and the `upstream` remote set: makes the sync commit (frey/sync.sh), checks it —
# models.dev's own validation (`bun validate`, or FREY_SYNC_VALIDATE), the catalog's check_models_facts.py, and
# frey/facts_report.py's verdict — and then either
#   - pushes it straight onto `dev` (a fast-forward: its only parent is `dev`) and closes the open frey-sync/*
#     pull requests ("superseded by <commit>"), or
#   - when something needs a person: pushes it to frey-sync/<date> and opens (or updates) a pull request with the
#     reasons on top, closing the older frey-sync/* ones (the new one carries their changes too).
# Exit 0 in both cases, and when upstream had nothing new; 1 when it could do neither: a conflict outside
# .github/workflows/ (nothing to propose; frey/merge_upstream.sh lists the files) or a push that failed.
# Uses: git, python3 with jsonschema, bun, gh (GH_TOKEN), GITHUB_REPOSITORY; GITHUB_STEP_SUMMARY when set.
set -euo pipefail
out=${1:?usage: weekly.sh <out-dir> <agent-catalog checkout>}
catalog=${2:?usage: weekly.sh <out-dir> <agent-catalog checkout>}
repo=${GITHUB_REPOSITORY:?weekly.sh: GITHUB_REPOSITORY is not set}
validate=${FREY_SYNC_VALIDATE:-bun install --frozen-lockfile && bun validate}
mkdir -p "$out"
branch="frey-sync/$(date -u +%Y-%m-%d)"
summary() { if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then cat "$1" >> "$GITHUB_STEP_SUMMARY"; fi; }
open_syncs() { # "<number> <branch>" for each open frey-sync/* pull request
  gh pr list --repo "$repo" --state open --limit 100 --json number,headRefName \
    --jq '.[] | select(.headRefName | startswith("frey-sync/")) | "\(.number) \(.headRefName)"'
}

git switch -q -C "$branch"
set +e
bash frey/sync.sh "$out"
code=$?
set -e
if [ "$code" = 3 ]; then
  echo "weekly: upstream conflicts with dev outside .github/workflows/ — nothing to propose; a person merges" >&2
  exit 1
fi
if [ ! -f "$out/changed" ] || [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/dev)" ]; then
  if [ "$code" != 0 ]; then echo "weekly: frey/sync.sh failed (exit $code) before making a commit" >&2; exit 1; fi
fi
if [ "$(cat "$out/changed")" = no ]; then
  echo "weekly: nothing new upstream"
  exit 0
fi
touch "$out/verdict" "$out/report.md"
# sync.sh exits 0; 1 when the table does not fit the schema (already a reason in the verdict); anything else
# after the commit was made: the table could not be built from upstream's data.
if [ "$code" != 0 ] && [ "$code" != 1 ]; then
  echo "frey/sync.sh failed (exit $code) after taking upstream: the facts table could not be built (the job log has why)" >> "$out/verdict"
fi
if ! bash -c "$validate" > "$out/validate.log" 2>&1; then
  tail -n 20 "$out/validate.log" >&2
  echo "models.dev's own validation failed (\`$validate\`; the job log has its output)" >> "$out/verdict"
fi
if ! python3 "$catalog/scripts/check_models_facts.py" "$out/after.json" frey/facts-1.schema.json > "$out/check.log" 2>&1; then
  cat "$out/check.log" >&2
  echo "the catalog's check (check_models_facts.py) failed: $(tail -n 1 "$out/check.log")" >> "$out/verdict"
fi
head=$(git rev-parse HEAD)
short=$(git rev-parse --short HEAD)

if [ ! -s "$out/verdict" ]; then
  git push -q origin "HEAD:refs/heads/dev"
  { echo "**Merged into \`dev\` by itself** as \`$short\` (T-0251: nothing needed a person)."; echo
    cat "$out/report.md"; } > "$out/landed.md"
  open_syncs | while read -r number old; do
    gh pr close "$number" --repo "$repo" --delete-branch \
      --comment "Superseded: frey-sync took upstream into \`dev\` by itself as $head, which carries this pull request's changes too."
    echo "weekly: closed #$number ($old)"
  done
  summary "$out/landed.md"
  echo "weekly: dev is now $short"
  exit 0
fi

{ echo "## Why this needs a person"; echo; sed 's/^/- /' "$out/verdict"; echo
  echo "Otherwise frey-sync would have merged this into \`dev\` by itself (T-0251)."; echo
  cat "$out/report.md"; } > "$out/pr.md"
git push -q --force origin "HEAD:refs/heads/$branch"
if gh pr view "$branch" --repo "$repo" --json state --jq .state 2>/dev/null | grep -q OPEN; then
  gh pr edit "$branch" --repo "$repo" --body-file "$out/pr.md" > /dev/null
else
  # --repo: in a fork gh would otherwise pick the parent (upstream) as the base repository.
  gh pr create --repo "$repo" --base dev --head "$branch" \
    --title "Sync upstream models.dev ($(date -u +%Y-%m-%d)): needs a look" --body-file "$out/pr.md" > /dev/null
fi
number=$(gh pr view "$branch" --repo "$repo" --json number --jq .number)
open_syncs | while read -r other old; do
  if [ "$old" = "$branch" ]; then continue; fi
  gh pr close "$other" --repo "$repo" --delete-branch \
    --comment "Superseded by #$number, a newer sync that carries this one's changes too."
  echo "weekly: closed #$other ($old)"
done
summary "$out/pr.md"
echo "weekly: needs a person — #$number"
