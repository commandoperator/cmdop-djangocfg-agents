---
name: upstream-a-lesson
description: Move a lesson learned in one project into the shared practice or framework so every project gets it - decide that it is general, write it product-neutral in the framework source, release, then drop the project's local copy. Use when a rule, trap or workaround in a project's custom layer would be copied by a second project. Not for project facts (they stay in custom) and not for taking a release (practice-update).
---

# Upstream a lesson

Read: [product work returns upstream](../../upstream/work-returns-upstream.md) and
[framework updates](../../upstream/framework-updates.md) (proposing a change).

## Steps

1. **Is it general?** A second project would copy it, and it holds without the product's name, hosts, paths or
   people. If not, it stays in the project's custom layer.
2. **Find its one place** in the framework source: the practice base (workflow, design flow), the shared rules
   (Django or frontend), or the framework code with a test. Merge with what is there; delete what it makes false.
3. **Write it neutral**: no product, host, path or person; links only inside the base or the same kind, or
   absolute URLs (the export refuses private names and links that break in a project).
4. **Changelog**: a line under `[Unreleased]` with its own `### Added/Changed/Fixed` heading.
5. **Release**: in the maintainer checkout, `make practice-release BUMP=patch|minor|major` (practice only), or the
   framework release for code. A product session without that checkout sends the change as a merge request to the
   framework source or as a message to the framework session.
6. **Close the loop**: the proposing project takes the release (practice-update) and removes its local override or
   workaround in the same commit; tell the other active projects which version to take.

## Done when

The lesson is in the released practice or framework, the project's local copy is gone, and the release is named
to the other projects.
