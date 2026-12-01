# Install the practice git hooks for this clone. Run with sh from the project directory (make practice-githooks).
#
# Git runs only executable hooks, and the practice ships without the executable bit, so this writes a one-line
# wrapper per hook into the repository's hooks folder; the wrapper calls the hook in @agents with sh, so what the
# hooks do moves with the practice tag. A hook already there that is not ours is left alone (call ours from it).
# The wrappers are local to the clone (and shared by its worktrees); a fresh clone runs this once.
hooks=$(git rev-parse --git-path hooks) || exit 1
prefix=$(git rev-parse --show-prefix)
mkdir -p "$hooks"
for name in pre-commit pre-push; do
  file="$hooks/$name"
  if [ -e "$file" ] && ! grep -q 'practice githooks' "$file"; then
    echo "practice: $file is not ours: left alone (call ${prefix}@agents/workflow/base/githooks/$name from it with sh)"
    continue
  fi
  {
    echo '#!/bin/sh'
    echo '# practice githooks: written by make practice-githooks; the hook itself is in @agents'
    echo 'root=$(git rev-parse --show-toplevel)'
    echo "hook=\"\$root/${prefix}@agents/workflow/base/githooks/$name\""
    echo '[ -f "$hook" ] || { echo "practice: @agents is empty here, git hooks skipped (git submodule update --init @agents)"; exit 0; }'
    echo "exec sh \"\$hook\" \"${prefix:-.}\" \"\$@\""
  } > "$file"
  chmod +x "$file"
done
echo "practice: git hooks installed in $hooks (pre-commit, pre-push)"
