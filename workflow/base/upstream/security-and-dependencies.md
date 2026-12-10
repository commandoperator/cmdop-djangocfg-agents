# Security and dependency maintenance

Keeping dependencies current and safe: continuous maintenance, package families, first-party publication. Part of [framework-updates.md](framework-updates.md).

## Continuous security and dependency maintenance (mandatory)

Current supported stable releases, not a permanently frozen version number,
are the target. Security maintenance is part of delivery, not a separate
backlog. At session start/resume, check the last verified review in the
existing owning maintenance plan; before an affected release and after a
credible advisory, recheck the relevant dependencies and runtime.

- **Daily:** review new official security advisories and fixed releases for
  the stacks in use. An applicable security fix is priority work; do not
  wait for the weekly pass or an unrelated feature release.
- **At least every seven days:** verify supported release lines and EOL,
  latest stable compatible versions, exact lock and installed versions,
  direct and transitive dependency findings, yanked artifacts, base-image
  digests, runtime interpreters and operating-system maintenance. Include
  Python/Django/DRF, Node/Next.js/React and any other actual project stack,
  not dependencies a project does not use. Use the existing owner review
  and monitoring cycle; no duplicate scheduler, service or task board.
- **Evidence:** use authoritative release notes, security advisories and
  registry metadata, plus the project's established lock/installed
  dependency and image audit tools (for example pip-audit, pnpm audit or
  the appropriate language/image scanner). Read [Django supported releases](https://www.djangoproject.com/download/),
  [Python version status](https://devguide.python.org/versions/),
  [Next.js support policy](https://nextjs.org/support-policy) and upstream
  release/security feeds. For a host, use its distribution/vendor security
  notices and package manager. A current package tag, a static-code scan,
  a lock alone or a successful timer does not prove an installed runtime
  is patched. Keep private package names, credentials, and raw evidence
  out of public reports and unapproved external scanners.
- **Act:** prefer the newest non-yanked, supported stable compatible
  release. Qualify the actual coupled dependency set; a minimum supported
  framework version must not admit incompatible or vulnerable companions.
  Fix applicable security issues first. Use small owned updates, exact
  frozen locks, verified registry artifacts, builds/tests, and compatible
  rollback. Never run blind mass upgrades, force-fix a dependency tree,
  silently suppress findings or bypass existing admission/security gates.
  Incompatible major upgrades or upstream constraints belong in a bounded
  owning plan with evidence and a migration strategy.
- **Record:** observed versions, sources and coverage, advisory IDs and
  applicability, fixed target, actual installed/release/rollback proof,
  owner, unresolved findings and last/next due dates in the existing
  plan or checkpoint. A failed or unavailable check is UNKNOWN, not
  green. Keep no-change results compact; do not create a second updates
  directory or a report for every dependency. The canonical package
  owner qualifies and publishes reusable fixes; consumer owners take
  them in their existing stages.

Host owners also follow [build-host maintenance](../host/build-host.md#security-maintenance-on-the-host)
and the existing [lane and resource lifecycle](../teamwork/lane-lifecycle.md#lifecycle-and-retirement).
Review resource hygiene at entry/exit, weekly and after large batches;
over-budget worktrees or disk pressure must advance qualified retirement,
never authorize deletion of unique data or rollback resources.

## Linked TLS release floors before expensive receiving

A distribution package version, Python's linked TLS, a cryptography wheel's
bundled TLS, and Node's linked TLS are independent observations. Verify
the applicable reviewed floor for **each** inside the exact pinned
candidate runtime before committing to a cold build; repeat on the final
installed image and retain the readback. The floor and supported release
line come from the owning advisory and image plan, not a static universal
number. A linked version passing its floor does not establish provenance,
support status or the distribution's backported patch level.

Do not compare `ssl.OPENSSL_VERSION_INFO[:3]` as a semantic version.
Python may report the actual stable OpenSSL 3.5.10 as the legacy tuple
`(3, 5, 0, 10, 0)`; slicing it yields a false 3.5.0. Use the full
`ssl.OPENSSL_VERSION` release banner, and fail closed on an unknown,
forked, prerelease or unsupported decorated version. Use the read-only
[stable release comparator](../tools/tls-version-floor.py) from the
pinned Practice. Its adjacent [fixtures](../tools/tls-version-floor.test.py)
exercise exact patched, old, malformed and independent bundled versions.

For example, for a reviewed **Debian 13** candidate using the particular
3.5.10 floor, run the following in that candidate (or pass observations
from its actual interpreter to the pinned comparator). The paths and
versions are examples of one accepted baseline, not defaults for other
platforms or future security advisories:

```sh
set -eu
gate=@workflow/base/tools/tls-version-floor.py
linked=$(python -c 'import ssl; print(ssl.OPENSSL_VERSION)')
python3 "$gate" --format openssl-banner --minimum 3.5.10 --observed "$linked"

# Distribution patch revision is not a semantic triplet.
package=$(dpkg-query -W -f='${Version}' libssl3t64)
dpkg --compare-versions "$package" ge '3.5.10-1~deb13u1'

# Only for a runtime that uses the separately bundled cryptography backend.
crypto=$(python -c 'import cryptography; print(cryptography.__version__)')
bundled=$(python -c 'from cryptography.hazmat.backends.openssl.backend import backend; print(backend.openssl_version_text())')
python3 "$gate" --format stable-version --minimum 51.0.1 --observed "$crypto"
python3 "$gate" --format openssl-banner --minimum 4.1.1 --observed "$bundled"

# Probe the actual Node runtime, separately from Python and Debian packages.
node_version=$(node -p 'process.versions.node')
node_tls=$(node -p 'process.versions.openssl')
python3 "$gate" --format stable-version --minimum 22.24.0 --observed "$node_version"
python3 "$gate" --format stable-version --minimum 3.5.10 --observed "$node_tls"
```

Where the Node-only image has no Python, collect its two observations
inside the exact image and run the pinned comparator on the owning build
host. Do not substitute host Python/Node versions for image values. Use
the distribution's own version comparator for its package revisions
(including epoch and backports); a numeric TLS release floor cannot
replace it. A vendor-decorated runtime version outside this comparator's
strict format needs a separately reviewed vendor-specific gate, not
suffix stripping. Missing required observations or a refused fixture
hold the build. Qualify the cheap version predicate against an actual
patched candidate plus known old/fork/prerelease negatives before the
expensive writer. Reuse retained exact candidate images when already
qualified; do not rebuild solely to correct a false-negative test.

## Independent package-family updates

Normally `make update` selects the latest eligible versions of both
families. If one first-party family is intentionally held by its owning
plan while the other is independently admitted, use
`make update DJANGOCFG_PY=keep` (retain exact locked Python) or the
existing `make update DJANGOCFG_NPM=keep` (retain npm).
Record the retained family/version and reason in the owning plan.
Keep the real Python/frontend directories and runtime mapping. Do not
pretend a family is absent to avoid its checks.

The keep-Python mode requires one unambiguous existing registry-backed
django-cfg lock record. It does not select a newer PyPI release, run a
Python solver, or rewrite the Python lock. The changed npm family still
undergoes its complete synchronized registry, age and integrity checks.
Both families remain in the plan and post-lock/runtime verification;
the same owned no-cache build, frozen install and installed-version
gates apply. This is not a downgrade, a local-source exemption, a new
deployment or feature approval. Ordinary status still reports latest
versions, including the intentionally held family.

## First-party package publication admission

For the independently published Django-CFG PyPI and synchronized
`@djangocfg/*` npm release families, allow a frozen Integration update
when the **last required exact registry artifact has been published for
at least 5 minutes** and the complete selected family is independently
verified. Check the actual registry timestamps; do not start a new five-minute
timer when an agent sees the release notice. At eligibility, proceed with the
normal update immediately. If indexing or an artifact check is still pending,
record that actual blocker and recheck the existing release, not another
arbitrary sleep. This replaces the earlier ten-minute first-party floor;
it is not permission to shorten a third-party supply-chain
quarantine or an independently required incident/security hold.

The existing updater checks the exact selected version, publication time,
non-yanked Python wheel and source archive SHA-256, every synchronized
core package and selected independent widget's SHA-512 integrity and
artifact reachability before lock mutation. Unknown, missing, future,
changed or partially visible metadata holds; a timestamp alone never
qualifies a release. No source-only version or latest tag alone is enough.
Keep the exact immutable release and registry evidence in the owning plan,
and preserve package-manager integrity/frozen-lock checks on installation.
The published-package gate, first-consumer runtime acceptance and product
deployment approval are three different gates.

An existing package-manager minimum-release-age policy for unrelated
dependencies stays intact. When necessary, an exact first-party
name/version exception to that policy requires the above qualified
registry receipt and reviewed frozen graph, never a wildcard, disabling
integrity, changing registry, or globally lowering age protection.
A project that starts using another member of the synchronized `@djangocfg/*` family (layouts, analytics,
realtime) takes it at the admitted core version through the updater, which writes the exact `name@version`
exception for each new member from the same admission receipt; that is the same family, not a new dependency
class. The updater refuses names outside the first-party families and never adds a scope or wildcard entry.
(CRM, 2026-12-09: four members added at 2.1.709 this way; a one-day age wait never converges on a core released
several times a day.)
Source-only work may proceed before eligibility; no dependency activation
or production admission follows from time alone.

A project test that guards this exception (for example an age-exception
policy test) reads the admitted exact versions from the reviewed lock and
its receipt, never from a constant edited by hand for each Core release. A
hand-edited constant fails every new Core and invites widening it to a
pattern. (CMDOP Web, Core 2.1.694, 2026-12-07: the first receiver run
stopped on such a constant.)
