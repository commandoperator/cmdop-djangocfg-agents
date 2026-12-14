# Install the practice git hooks for this clone, or check them. Run with sh from the project directory.
# practice-update installs them itself (practice.mjs sync and Makefile.practice); PRACTICE_GITHOOKS=0 opts out.
#
#   sh @workflow/base/githooks/install.sh           install (idempotent), then verify; exit 0 only when verified
#   sh @workflow/base/githooks/install.sh --check   read-only: exit 0 installed, 1 broken, 3 missing
#
# Git runs only executable hooks, and the practice ships without the executable bit, so this writes a one-line
# wrapper per hook into the repository's hooks folder; the wrapper calls the hook in @agents with sh, so what the
# hooks do moves with the practice tag. A hook already there that is not ours is left alone, and passes only when
# it calls ours. The wrappers are local to the clone (and shared by its worktrees).
# A hooks folder that cannot be written, or a core.hooksPath outside this repository (typically copied from another
# machine), is an error, never "installed": the gates would silently stop running.
mode=install
[ "$1" = "--check" ] && mode=check

hooks=$(git rev-parse --git-path hooks) || exit 1
prefix=$(git rev-parse --show-prefix)
top=$(git rev-parse --show-toplevel) || exit 1

broken() { echo "practice: git hooks BROKEN: $1" >&2; exit 1; }

custom=$(git config --get core.hooksPath)
if [ -n "$custom" ]; then
  case "$custom" in
    /*) abs=$custom ;;
    *) abs="$top/$custom" ;;
  esac
  case "$abs" in
    "$top"/*) ;;
    *) broken "core.hooksPath is $custom, outside this repository (git config --unset core.hooksPath restores the default)" ;;
  esac
fi

# The wrapper's content is the contract: one hook per name, pointing at this project's @agents.
wrapper() {
  echo '#!/bin/sh'
  echo '# practice githooks: written by make practice-githooks; the hook itself is in @agents'
  echo 'root=$(git rev-parse --show-toplevel)'
  echo "hook=\"\$root/${prefix}@agents/workflow/base/githooks/$1\""
  echo '[ -f "$hook" ] || { echo "practice: @agents is empty here, git hooks skipped (git submodule update --init @agents)"; exit 0; }'
  echo "exec sh \"\$hook\" \"${prefix:-.}\" \"\$@\""
}

# 0 ours and current, 2 a foreign hook that calls ours, 3 missing, 1 anything else (message on stdout).
state() {
  file="$hooks/$1"
  [ -e "$file" ] || { echo "$file missing"; return 3; }
  if grep -q 'practice githooks' "$file"; then
    [ "$(cat "$file")" = "$(wrapper "$1")" ] || { echo "$file is an older or foreign practice wrapper"; return 1; }
  elif grep -q "@agents/workflow/base/githooks/$1" "$file"; then
    [ -x "$file" ] || { echo "$file is not executable"; return 1; }
    return 2
  else
    echo "$file is not ours and does not call ${prefix}@agents/workflow/base/githooks/$1"; return 1
  fi
  [ -x "$file" ] || { echo "$file is not executable"; return 1; }
  [ -f "$top/${prefix}@agents/workflow/base/githooks/$1" ] || { echo "${prefix}@agents/workflow/base/githooks/$1 is missing (git submodule update --init @agents)"; return 1; }
  return 0
}

if [ "$mode" = check ]; then
  [ -n "$custom" ] && [ ! -d "$abs" ] && { echo "practice: git hooks MISSING: core.hooksPath $custom does not exist (run make practice-update)" >&2; exit 3; }
  missing=0
  for name in pre-commit pre-push; do
    why=$(state "$name"); rc=$?
    case $rc in
      0|2) ;;
      3) missing=1 ;;
      *) broken "$why" ;;
    esac
  done
  [ "$missing" = 0 ] || { echo "practice: git hooks MISSING in $hooks (run make practice-update)" >&2; exit 3; }
  echo "practice: git hooks installed in $hooks (pre-commit, pre-push -> ${prefix}@agents)"
  exit 0
fi

[ -n "$custom" ] && [ ! -d "$abs" ] && echo "practice: core.hooksPath $custom does not exist yet; creating it inside the repository"
mkdir -p "$hooks" || broken "cannot create $hooks"
for name in pre-commit pre-push; do
  file="$hooks/$name"
  why=$(state "$name"); rc=$?
  [ "$rc" = 0 ] || [ "$rc" = 2 ] && continue
  if [ -e "$file" ] && ! grep -q 'practice githooks' "$file"; then
    broken "$why (call it from your hook with sh)"
  fi
  wrapper "$name" > "$file" || broken "cannot write $file"
  chmod +x "$file" || broken "cannot make $file executable"
done
exec sh "$0" --check
