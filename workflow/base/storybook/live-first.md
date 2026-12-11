# Storybook: HMR first, frozen interactive review only by exception

**Mandatory for product Storybooks.** One project owns one private
Storybook dev server, one current catalog and one source-controlled stage.
Ordinary editing of stories, fixtures, component source, CSS, locale strings,
references and already-mounted assets must NOT rebuild a Docker image or
compile a full static Storybook for routine work. Use the existing live HMR
server. Export a standalone static artifact only on a separate explicit
request for review or publication. Ordinary QA, evidence collection and
stage transitions do not require an export, restart or second server.
Check the current catalog, types and targeted interactions on the running
workbench. Trace ordinary checks through wrappers, Makefiles, package
scripts, lifecycle hooks and local skills. Remove direct and nested exports
from those paths and keep the explicit export command separate. Never weaken source/installed dependency, access, a11y,
tenant or rollback acceptance to reduce disk writes.

[One workbench](README.md) · [Stable IDs and review links](structure.md) ·
[Build host](../host/build-host.md)

## Separate live, review evidence, frozen exception and image receiving

1. **Live source refresh:** the owning integration checkout receives the
   clean reviewed commit. Verify its actual source mounts, current image,
   frozen package/runtime fingerprint, live process and index. For existing
   mounted story/component/fixture edits, let HMR update the SAME private
   workbench. Verify the new story in an actual browser or MCP view.
   No Docker image build, no static Storybook compile, no new private server.
   A healthy old index or image tag does not prove the updated source arrived.
2. **Live review evidence, the DEFAULT even at ordinary milestones:**
   review the current private HMR source, record exact Git revision,
   current catalog/index ID digest, selected story IDs and required browser,
   axe, phone/desktop, reference/Compare screenshots with a clear review
   receipt. The URL points at the CURRENT moving development server; it is
   explicitly NOT an immutable interactive snapshot. Do not run Storybook
   build or make a new Docker image to prepare the next design review.
3. **Immutable interactive review, RARE EXCEPTION:** only on a separate explicit request for a
   standalone review or publication artifact. Record why a reviewer must revisit the exact navigable interactive
   state AFTER the main-backed live source has moved and a source-pinned
   evidence bundle is inadequate. Freeze one clean commit, verify actual
   dependencies/assets and current+previous image, budget a bounded
   static build as a separate admitted change, and append exactly one
   private review-<full-source-sha> artifact. Never overwrite, repoint
   or delete a still-open historical review. A routine new story,
   design reference or milestone is NOT an automatic exception.
4. **Dependency image receiving:** separate maintenance when a lockfile,
   runtime version, binary, dependency package, native module, Dockerfile
   or embedded source contract actually changed. Follow native host-window
   capacity, frozen install, current+one previous and source/installed
   version checks before changing the ONE dev server.

An ephemeral static compilation using an already accepted Docker image
is NOT the same action as rebuilding the Docker image. Both consume CPU,
memory and cache, but neither is needed for ordinary HMR edits. A launcher
whose normal story-up target unconditionally calls a static publisher or
docker compose build is NOT a live refresh command: split it into an HMR
development target and a separately named explicit review-publish target.

## Source-change trigger matrix

| Change | Fast default | When to restart | Image/static artifact? |
|---|---|---|---|
| Existing story, fixture, page source, CSS, copy, localization in a verified read-only live mount | HMR; check live index and actual affected render | No | Neither |
| New/moved/renamed/removed CSF/story file, group or source importer | Preserve stable story IDs; source-sync; verify index and actual dynamic import | One bounded dev-process restart if its importer map does not reload | Neither by default |
| Storybook config, manager, addon config, aliases, staticDirs | Check effective config and path/mount mapping; run staticDirs probe | Supervised config watcher restarts the child; re-create the SAME service only for an approved mount change | No new image unless an embedded runtime/dependency changed |
| New design reference/image/font or other asset | Use a pinned tracked source read-only mount or independently verified materialized asset; inspect live bytes and content type | HMR or one config watcher restart | No image just for art. If asset exists ONLY inside old immutable image, fix the reviewed source mount or explicitly qualify an image transition |
| UI package source with unchanged frozen workspace/lock | Verify mounted source, HMR and focused tests | Not ordinarily | Neither |
| Lockfile, workspace package declaration, Node, pinned Playwright browser, native module, addon or Docker base change | Frozen install/security/startup test and source-qualified new immutable dependency image | One planned current+previous transition | Yes image; static review only under a separate explicit export request |
| Normal design approval, walkthrough or milestone while current source is served | Live private HMR review; signed source/index/story IDs and screenshots/Compare as evidence | Existing dev server unchanged | Neither: NO default static build |
| Owner explicitly requests a standalone artifact for review or publication | Record the reason, explicit immutable source+image and reviewer/retention window | Existing dev server unchanged | RARE admitted exception: ONE static artifact; never an implicit story-up step |
| Stage 3 or production release | Follow normal synthetic/production ownership, auth and ingress gates | As explicitly approved by the release plan | Separate actual deployment; HMR/static review cannot replace it |

New/moved story imports may require a process restart because importer
maps are compiled at startup; an index listing the new story is insufficient
if its module fails at render. The canonical storybook-dev.mjs already
restarts its ONE child when the Storybook config tree changes and preserves
ordinary source HMR. Reuse it, do not start a second listener or restart a
healthy container on every source commit.

An asset baked into an immutable image does not magically appear through
HMR. Review and pin one live read-only source/mount path or a deterministic
Git-revision materialization for the actual asset bytes. Refuse a stale mount
or incomplete input; never use an unqualified latest-image fallback.

## Source, validation and private security

- The stage table names the single actual owner checkout, update command,
  loopback port, private preview, index, image ID and source mounts. A lane
  can contribute source, but its own Storybook container is not a review.
  Verify source HEAD, fresh origin/main, clean/approved changes and mounted
  source bytes before saying the updated story is available.
- A regular batch runs focused story plays, relevant type/axe/locale/width
  checks and a real browser/MCP readout of the affected stories. Close
  browser/test workers; no resident browser per task. Stable story IDs and
  old review URLs stay valid after regrouping.
- New CSF files/config run the catalog/importer and staticDirs correctness
  checks after ONE supervised restart. Preserve all old IDs and compare
  old/new index entries, one rendered story per touched group and the
  original single private preview.
- For an ordinary owner review or milestone, use the SAME live private
  Storybook, record its exact served Git revision/index digest/story IDs,
  source-bound screenshots/Compare/a11y and a review decision. This
  evidence bundle has immutable inputs, although the live URL is a
  moving development preview; label it honestly.
- Only an APPROVED frozen-interactive exception uses the already
  accepted dependency image, if every source asset can be
  deterministically mounted read-only or materialized from the exact
  Git commit. Record why screenshots and source evidence were
  insufficient. Bound temporary disk, memory, CPU, network/provider/
  secret access and native host capacity. An incompatible source/build
  recipe REFUSES the shortcut instead of silently rebuilding an image
  or changing a prior review URL.
- Private preview and immutable review preserve their existing auth/401,
  noindex, Host/Origin and tenant boundaries. Static Storybook is not a
  public CRM/customer release or a production-candidate substitute.

## Physical capacity, retirement and release proof

Measure Docker writable layer, image/BuildKit references, static review
archive and source scratch on THEIR actual separate filesystems. Bytes
free on a different mount and Docker logical reclaimable totals do not
satisfy a /var native host-window floor. Each explicit build reports
source revision, frozen dependency image, native window budget, physical
start/min/end and reviewed current+previous rollback. HMR-only work
normally writes ZERO new image and ZERO static review.

Keep the current and first previous immutable dependency images while
the release line needs them. Keep every frozen review-<sha> until its
specific review is marked closed. Retire only source-owned obsolete
images by exact tag/full ID and true Docker consumer/BuildKit checks;
delete no unique user data or volume by treating it as cache. Review
archive removal requires proof no open link depends on it. Never run
unscoped Docker/BuildKit prune or add a timer to make HMR appear healthy.

Each owner reports after a batch: actual served source and catalog ID
parity; ONE running workbench; focused browser/axe results; count of
HMR updates; count and SHA of deliberately published static reviews;
new immutable image count and need; exact cache/archive footprint on
the correct mounts; and current+one previous custody.

## Acceptance and adoption

First verify one ordinary source edit changes the live render without
a new static artifact, Docker image or second process. Then verify one
new/moved story with a bounded dev restart and preserved story IDs.
Prove an ordinary reviewer milestone stays on the SAME HMR server
with a signed source/index/screenshot evidence bundle and ZERO static
builds. Inspect the full command chain and confirm no nested build ran. Keep existing previously published immutable review URLs.
Qualify a separate explicit frozen-interactive exception only where
source evidence cannot preserve the required reviewer interaction.
Finally test one REAL dependency-change case that refuses HMR-only
currency and requires the reviewed immutable image transition.
Check physical resource differences and private security in all cases.

Publish this canonical rule with the ordinary Practice release. Product
owners update their vendored practice and split their existing launch
targets; reading a new version alone does not mutate a product's
Makefile, source mounts, package lock or running Storybook.
