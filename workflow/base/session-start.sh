# Session start: read-only practice and framework registry status. Run with `sh` (exported without the executable bit).
#
# The project's `.claude/settings.json` hook keeps one stable line that only initialises the practice submodule and
# calls this file, so what the hook does updates with the practice tag instead of being copied into every project.
# It runs code from the pinned, reviewed practice tag: the same trust as `Makefile.practice`, which make already runs.
# Read-only apart from `git submodule update --init` (which the hook does before calling this).
#
#   sh @agents/workflow/base/session-start.sh [project dir]
#
# The project dir is where the project's Makefile includes Makefile.practice (default: the current directory); a
# hook at the git root of a repository that holds the project below it passes that dir.
cd "${1:-.}" 2>/dev/null || { echo "practice: no project at ${1}"; exit 0; }
command -v make >/dev/null 2>&1 || { echo 'practice: status unavailable: no make on this machine'; echo 'framework: SKIPPED'; exit 0; }
make -s practice-status 2>/dev/null || { echo 'practice: status unavailable: run make practice-update'; echo 'framework: SKIPPED'; }
# Read-only local capacity; use the project's existing recurring pass for the same command.
make -s lane-status 2>/dev/null || echo 'lane-status: unavailable; inspect before opening a lane'
exit 0
