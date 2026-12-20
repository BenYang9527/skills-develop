#!/usr/bin/env bash
# Prepare project files. Semantic merging and completion checks belong to the Skill.
set -euo pipefail

api=true
data=true
accept_legacy=false
mutation_skill=""
target=""
for option in "$@"; do
  case "$option" in
    --has-api=*) api="${option#*=}" ;;
    --has-db=*) data="${option#*=}" ;;
    --accept-migrations) accept_legacy=true ;;
    --mutation-skill=*) mutation_skill="${option#*=}"
      [[ -n "$mutation_skill" ]] || { echo '[ERROR] Missing mutation skill directory.' >&2; exit 2; } ;;
    --*) printf '[ERROR] Unknown option: %s\n' "$option" >&2; exit 2 ;;
    *)
      if [[ -n "$target" ]]; then printf '%s\n' '[ERROR] Supply one project directory.' >&2; exit 2; fi
      target="$option"
      ;;
  esac
done
for value in "$api" "$data"; do
  case "$value" in true|false) ;; *) printf '%s\n' '[ERROR] Capability flags must be true or false.' >&2; exit 2 ;; esac
done
target="${target:-$PWD}"
if [[ ! -d "$target" || ! -r "$target" || ! -x "$target" ]]; then
  printf '[ERROR] Project directory is unavailable: %s\n' "$target" >&2; exit 2
fi
target="$(cd "$target" && pwd -P)"
skill="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
for folder in project workflows/product workflows/development; do
  [[ -d "$skill/assets/$folder" ]] || { printf '[ERROR] Missing asset directory: %s\n' "$folder" >&2; exit 2; }
done

# Do not follow directory links while writing the selected project.
safe_parent() {
  local relative="$1" cursor="$target" part
  while [[ "$relative" == */* ]]; do
    part="${relative%%/*}"; relative="${relative#*/}"; cursor="$cursor/$part"
    if [[ -L "$cursor" || ( -e "$cursor" && ! -d "$cursor" ) ]]; then
      printf '[ERROR] Destination parent needs review: %s\n' "$cursor" >&2; return 1
    fi
  done
}
for path in .harness/docs/entry .harness/plans/entry .harness/templates/product/entry .harness/templates/development/entry; do
  safe_parent "$path" || exit 2
done

# Shared by preflight and material lookup so flat legacy names cannot bypass approval.
flat_legacy_names() {
  case "$1" in
    docs/data/database.md) printf '%s' 'database.md' ;;
    docs/contracts/api-standards.md) printf '%s' 'api-standards.md' ;;
    docs/devops/local-dev.md) printf '%s' 'development.md env.md local-dev.md' ;;
    docs/devops/release.md) printf '%s' 'deployment.md release.md' ;;
  esac
}

legacy=false
if [[ -e "$target/.harness/docs/testing/unit-tests.md" || -L "$target/.harness/docs/testing/unit-tests.md" ]]; then
  echo '[MERGE] Preserve testing/unit-tests.md until its rules and links are migrated to TDD, Verification and Integration Test.'
fi
for path in harness .harness/agents.md .harness/context .harness/tasks .harness/docs/sqls .harness/docs/apis .harness/docs/runtime .harness/docs/devops/development.md .harness/docs/devops/env.md .harness/docs/devops/deployment.md .harness/docs/devops/test-env-deploy.md .harness/docs/unittest .harness/docs/integration_test .harness/docs/relationship.md .harness/plans/_template .harness/plans/_dev-template .harness/plans/_product-template .harness/templates/product/01-requirements.md .harness/templates/product/02-acceptance-criteria.md .harness/docs/product-state ARCHITECTURE.md; do
  if [[ -e "$target/$path" || -L "$target/$path" ]]; then
    legacy=true; printf '[MERGE] Existing layout retained: %s\n' "$path"
  fi
done
for relative in docs/data/database.md docs/contracts/api-standards.md docs/devops/local-dev.md docs/devops/release.md; do
  for name in $(flat_legacy_names "$relative"); do
    path=".harness/docs/$name"
    if [[ -e "$target/$path" || -L "$target/$path" ]]; then
      legacy=true; printf '[MERGE] Existing layout retained: %s\n' "$path"
    fi
  done
done
if [[ "$legacy" == true && "$accept_legacy" != true ]]; then
  printf '%s\n' '[CONFIRM] Review the layout migration before preparing new paths. No files changed.'
  printf '%s\n' 'After approval, rerun with --accept-migrations. Existing content will remain until explicitly merged.'
  exit 3
fi

# The standard Workflow is owned by the Skill; project chapters remain intact.
workflow_bounds() {
  awk '
    {
      line = $0
      sub(/^[ \t]*/, "", line)
      if (fence != "") {
        if ($0 ~ /^## 二、/ || $0 ~ /^## 三、/) uncertain = 1
        closing = line
        gsub(fence, "", closing)
        if (substr(line, 1, width) == marker && closing ~ /^[ \t]*$/) fence = ""
        next
      }
      if (line ~ /^```/ || line ~ /^~~~/) {
        fence = substr(line, 1, 1)
        match(line, /^`+|^~+/)
        width = RLENGTH; marker = substr(line, 1, width)
        next
      }
    }
    /^## 二、/ {
      start = NR; starts++
      if ($0 !~ /^## 二、(Workflow|SOP)([[:space:]（(]|$)/) uncertain = 1
    }
    /^## 三、/ { finish = NR; finishes++ }
    END {
      if (uncertain || fence != "" || starts != 1 || finishes != 1 || start >= finish) exit 1
      print start, finish
    }
  ' "$1"
}
# The installed grill-with-docs delegates to both of these skills.
missing=()
for name in grill-with-docs grilling domain-modeling; do
  found=false
  for base in "$target" "$HOME"; do
    for dir in .agents .claude .codex; do
      path="$base/$dir/skills/$name/SKILL.md"
      if [[ -f "$path" && -r "$path" && -s "$path" ]]; then found=true; break 2; fi
    done
  done
  if [[ "$found" != true ]]; then missing+=("$name"); fi
done
if [[ ${#missing[@]} -gt 0 ]]; then
  printf '[BLOCK] Missing clarification skills: %s. Install them from mattpocock/skills before retrying.\n' "${missing[*]}" >&2
  exit 2
fi

# No keyword list can identify every project approval. Permit additions,
# but require reconciliation before replacing any existing instruction.
workflow_text() {
  awk -v first="$2" -v last="$3" '
    NR >= first && NR < last && NF && !/^\|[ |:-]+$/ { print }
  ' "$1"
}
check_workflow() (
  local entry="$target/AGENTS.md" source="$skill/assets/agents.md" bounds start end dir
  [[ -f "$entry" && ! -L "$entry" ]] || return 0
  bounds="$(workflow_bounds "$entry")" || return 0  # refresh_entry retains ambiguous files
  dir="$(mktemp -d)"
  trap 'rm -rf "$dir"' EXIT
  read -r start end <<< "$bounds"
  workflow_text "$entry" "$start" "$end" > "$dir/old"
  bounds="$(workflow_bounds "$source")"
  read -r start end <<< "$bounds"
  workflow_text "$source" "$start" "$end" > "$dir/new"
  diff -ub "$dir/old" "$dir/new" > "$dir/changes" || [[ $? == 1 ]]
  if tail -n +3 "$dir/changes" | grep '^-' > /dev/null; then
    cat "$dir/changes" >&2
    printf '%s\n' '[MERGE] Workflow would remove or change existing text. Review the diff, move project rules to chapter III and reconcile the isolated candidate. No project files changed.' >&2
    return 3
  fi
)
check_workflow

copy_missing() {
  local source="$1" relative="$2" destination="$target/$2"
  safe_parent "$relative" || return 2
  if [[ -e "$destination" || -L "$destination" ]]; then
    printf '[KEEP] %s\n' "$relative"; return 0
  fi
  mkdir -p "$(dirname "$destination")"
  cp "$source" "$destination"
  printf '[ADD] %s\n' "$relative"
}

# Map only for locating existing material; this script never removes old project files.
legacy_context() {
  local path="$1"
  path="${path#docs/}"
  case "$path" in
    contracts/*) path="apis/${path#contracts/}" ;;
    data/*) path="sqls/${path#data/}" ;;
    devops/*) path="runtime/${path#devops/}" ;;
    testing/integration-test.md) path="integration_test/integration_test.md" ;;
    testing/*) path="unittest/${path#testing/}" ;;
    dependencies.md) path="relationship.md" ;;
  esac
  printf '%s' "$path"
}
while IFS= read -r -d '' source; do
  relative="${source#"$skill/assets/project/"}"
  case "$relative" in
    docs/contracts/*) [[ "$api" == false ]] && continue ;;
    docs/data/*) [[ "$data" == false ]] && continue ;;
  esac
  old="$(legacy_context "$relative")"
  old_found=false
  for candidate in "$target/.harness/docs/$old" "$target/harness/$old" "$target/.harness/context/${relative#docs/}"; do
    [[ "$candidate" != "$target/.harness/$relative" ]] || continue
    if [[ -e "$candidate" || -L "$candidate" ]]; then old_found=true; fi
  done
  case "$relative" in
    agent-roles.md) [[ ! -e "$target/.harness/agents.md" && ! -L "$target/.harness/agents.md" ]] || old_found=true ;;
    docs/architecture.md) [[ ! -e "$target/ARCHITECTURE.md" && ! -L "$target/ARCHITECTURE.md" ]] || old_found=true ;;
    docs/devops/local-dev.md)
      for name in development.md env.md; do
        [[ ! -e "$target/.harness/docs/devops/$name" && ! -L "$target/.harness/docs/devops/$name" ]] || old_found=true
      done ;;
    docs/devops/release.md) [[ ! -e "$target/.harness/docs/devops/deployment.md" && ! -L "$target/.harness/docs/devops/deployment.md" ]] || old_found=true ;;
  esac
  flat_names="$(flat_legacy_names "$relative")"
  for name in $flat_names; do
    for base in "$target/.harness/docs" "$target/harness"; do
      [[ ! -e "$base/$name" && ! -L "$base/$name" ]] || old_found=true
    done
  done
  if [[ "$old_found" == true ]]; then
    printf '[MERGE] Populate .harness/%s from existing project material; no blank replacement copied.\n' "$relative"
    continue
  fi
  copy_missing "$source" ".harness/$relative"
done < <(find "$skill/assets/project" -type f ! -name '.DS_Store' -print0)

mkdir -p "$target/.harness/plans"
for kind in product development; do
  while IFS= read -r -d '' source; do
    relative="${source#"$skill/assets/workflows/$kind/"}"
    output=".harness/templates/$kind/$relative"
    safe_parent "$output" || exit 2
    destination="$target/$output"
    if [[ -L "$destination" || ( -e "$destination" && ! -f "$destination" ) ]]; then
      printf '[MERGE] Template destination retained: %s\n' "$output"; continue
    fi
    mkdir -p "$(dirname "$destination")"
    if [[ ! -f "$destination" ]] || ! cmp -s "$source" "$destination"; then
      cp "$source" "$destination"; printf '[TEMPLATE] %s\n' "$output"
    fi
  done < <(find "$skill/assets/workflows/$kind" -type f ! -name '.DS_Store' -print0)
done

legacy_feature="$target/.harness/templates/product/acceptance.feature"
if [[ -e "$legacy_feature" || -L "$legacy_feature" ]]; then
  printf '%s\n' '[KEEP] 旧 acceptance.feature 模板原件保留；同步新 Workflow 后，新产品任务复制时跳过。'
fi

refresh_entry() (
  local entry="$target/AGENTS.md" source="$skill/assets/agents.md"
  local old_bounds source_bounds old_start old_end source_start source_end scratch
  if [[ ! -e "$entry" && ! -L "$entry" ]]; then
    copy_missing "$source" AGENTS.md; return
  fi
  if [[ -L "$entry" || ! -f "$entry" ]]; then
    printf '%s\n' '[MERGE] AGENTS.md retained; resolve its file type before merging.'; return
  fi
  if ! old_bounds="$(workflow_bounds "$entry")"; then
    printf '%s\n' '[MERGE] AGENTS.md retained; merge project rules into the source template before retrying.'; return
  fi
  source_bounds="$(workflow_bounds "$source")" || {
    printf '%s\n' '[ERROR] Source Workflow chapter boundaries are invalid.' >&2; return 2
  }
  read -r old_start old_end <<< "$old_bounds"
  read -r source_start source_end <<< "$source_bounds"
  scratch="$(mktemp -d "$target/.harness/entry-refresh.XXXXXX")"
  trap 'rm -rf "$scratch"' EXIT
  cp -p "$entry" "$scratch/AGENTS.md"
  {
    head -n "$((old_start - 1))" "$entry"
    sed -n "${source_start},$((source_end - 1))p" "$source"
    tail -n "+$old_end" "$entry"
  } > "$scratch/AGENTS.md"
  if cmp -s "$entry" "$scratch/AGENTS.md"; then
    printf '%s\n' '[KEEP] AGENTS.md; source Workflow is intact.'
  else
    mv "$scratch/AGENTS.md" "$entry"
    printf '%s\n' '[WORKFLOW] AGENTS.md chapter II restored from source; other chapters retained.'
  fi
)
refresh_entry
if [[ ! -e "$target/CLAUDE.md" && ! -L "$target/CLAUDE.md" ]]; then
  ln -s AGENTS.md "$target/CLAUDE.md"
  printf '%s\n' '[LINK] CLAUDE.md -> AGENTS.md'
else
  printf '%s\n' '[KEEP] CLAUDE.md; verify its connection to the current project rules.'
fi
if [[ -f "$skill/scripts/setup_hooks.sh" ]]; then
  bash "$skill/scripts/setup_hooks.sh" "$target"
fi
if [[ -n "$mutation_skill" ]]; then
  python3 "$skill/scripts/setup_mutation.py" "$target" "$mutation_skill"
fi
printf '%s\n' '[PREPARED] Assets prepared; project integration has not yet been verified.'
printf '%s\n' '[NEXT] Merge project facts, configure native agents and checks, verify their effects, then report COMPLETE or INCOMPLETE with remaining gaps.'
