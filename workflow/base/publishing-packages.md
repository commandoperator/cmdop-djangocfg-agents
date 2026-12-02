# Publishing a project's own packages (npm and PyPI)

How a project releases its own packages to npm or PyPI without anyone typing a one-time password and without a
stored token, the way the framework releases `@djangocfg/*` and `django-cfg`. Read it before a project publishes its
first package.

**Never** store a person's 2FA seed or generate their one-time codes, and never publish with a token that bypasses
2FA. Both make the account's second factor decorative. npm is removing direct publish with granular tokens; on PyPI a
long-lived API token on a build host is the thing Trusted Publishing replaces.

## The model (both registries)

- **Trusted Publishing from cloud CI.** npm and PyPI accept a publish from a CI job that proves its identity with OIDC
  (GitHub Actions; npm also GitLab CI on cloud runners); no token and no code. A self-hosted build host cannot
  publish this way, so it prepares the release and CI publishes.
- **A public repository publishes.** On a public GitHub repository each version gets provenance (npm: SLSA
  provenance; PyPI: a Sigstore attestation per file) and CI minutes are free. A project whose source is private
  publishes from a public mirror of the package sources (the framework does this).
- **A release is a tag.** The build host bumps and commits the version, pushes, and tags the repository that
  publishes: `npm-v<version>` for npm, `pypi-v<version>` for PyPI (prefixes no other workflow uses). The workflow
  publishes only what the registry does not have yet, so re-running a tag publishes nothing. A tag is never moved
  or reused; a failed run is re-run, a bad release is followed by a fixed patch.
- **One workflow file per registry, publishing rights in one job.** The job that publishes gets the OIDC token
  (`id-token: write`) and a GitHub environment limited to the release tags; nothing else does.

## npm

### The workflow

One file, `.github/workflows/npm-publish.yml` (the framework's mirror carries a working one:
https://github.com/commandoperator/cmdop-djangocfg/blob/main/.github/workflows/npm-publish.yml):

- `on: push: tags: ['npm-v*']`, plus `workflow_dispatch` with a dry-run input;
- `permissions: { contents: read, id-token: write }`; `environment: npm`, limited to `npm-v*` tags in the
  repository settings; `concurrency: npm-publish`;
- Node 22.14 or newer and npm 11.5.1 or newer; the package manager from `packageManager`; a frozen-lockfile install;
- the publish step skips `npm whoami` and any one-time password when it runs under OIDC.

The publisher decides which packages are new at planning time: a package whose built contents equal the published
version keeps its version and is not republished.

### The owner, once

1. `npm install -g npm@11` (`npm trust` needs 11.15 or newer).
2. In the repository: the environment `npm` limited to `npm-v*` tags; rules that protect `main` and the `npm-v*` tags
   (whoever can push them can publish).
3. Right before the first CI release (an unused trust expires after two days): `npm trust github <package> --repo
   <owner/repo> --file npm-publish.yml --env npm --allow-publish --yes` for each package, two seconds apart (a script
   loops over the project's package list; one 2FA covers a few minutes).
4. The first CI release must really publish a new version (a tag whose versions already exist proves nothing).
5. Then each package to "require 2FA and disallow tokens" (`npm access set mfa=publish <package>`; npm asks for a
   browser sign-in per package). From then on CI is the only way to publish.
6. A brand-new package is published once by hand, then gets its trust.

After that the owner's 2FA is needed only for a new package, a rollback and access settings.

### Rollback

Never unpublish. `npm deprecate <package>@<bad> "<reason>"`, move `latest` back with
`npm dist-tag add <package>@<previous> latest`, publish a fixed patch.

## PyPI

### What CI builds

CI builds the wheel and sdist itself from the tagged commit; the build host never uploads. The tagged tree must
therefore be a buildable project (a `pyproject.toml` at the root or in a known directory, with the package beside
it). When the publishing repository is a generated mirror, the release tool proves before tagging that the mirror
builds the same wheel as the build host's checked build (every member and METADATA equal), and the sdist includes
are anchored to the root (`/README.md`, not `README.md`, which would match every README in the tree). Publishing
artifacts committed to the repository or attached by the build host is the worse choice: the repository grows with
every release, and attaching needs a GitHub token on the host.

### The workflow

One file, `.github/workflows/pypi-publish.yml` (the framework's mirror carries a working one:
https://github.com/commandoperator/cmdop-djangocfg/blob/main/.github/workflows/pypi-publish.yml), two jobs:

- `on: push: tags: ['pypi-v*']`, plus `workflow_dispatch` with a dry-run input (default on);
  workflow `permissions: { contents: read }`; `concurrency: pypi-publish`;
- job `build`, no environment and no OIDC token, so a manual dry run works from `main`: check that the tag names the
  version in `pyproject.toml` (and the package's `__version__`), `python -m build`, check the file names, the sdist
  top-level entries, `Metadata-Version` (PyPI rejects metadata newer than it knows) and `twine check --strict`,
  install the wheel and import it, ask `https://pypi.org/pypi/<project>/<version>/json` whether the version exists
  (200: skip, 404: publish, anything else: fail), upload the files as a workflow artifact;
- job `publish`, `needs: build`, only on a `pypi-v*` tag whose version PyPI lacks and not on a dry run:
  `environment: pypi` (limited to `pypi-v*` tags), `permissions: { contents: read, id-token: write }`, download the
  artifact, `pypa/gh-action-pypi-publish` pinned to a release commit, `attestations: true`. Not `skip-existing`: a
  version that exists is skipped by the check, visibly.

### The owner, once

1. In the repository: the environment `pypi` limited to `pypi-v*` tags; rules that protect `main` and the `pypi-v*`
   tags.
2. On pypi.org, the project → Manage → Publishing → GitHub: repository owner, repository name, workflow file name
   (`pypi-publish.yml`), environment (`pypi`). An existing project needs no token for this, only the owner's sign-in.
   A project that does not exist yet can be created by its first trusted publish ("pending publisher").
3. The first CI release must really publish a new version.
4. Then delete the project's API tokens on pypi.org and on the build host. From then on CI is the only way to publish.

### Rollback

Never delete a release: PyPI never accepts a deleted file name again. Yank the bad version (the project → the
release → Options → Yank, with a reason), publish a fixed patch.

## Release by tag, step by step

1. Write the release notes and bump the version (one commit).
2. Build and check locally what CI will build; check the registry does not have the version.
3. Push the source; when a mirror publishes, regenerate and push it, and for PyPI prove the mirror builds the same
   wheel.
4. Tag the publishing repository `npm-v<version>` or `pypi-v<version>` at the pushed commit, push the tag, read it
   back. A tag that already points to that commit is done; one that points elsewhere is a stop, never a move.
5. Watch the workflow run; check the registry page shows the version with its provenance or attestations.
6. A failed run: fix the cause, re-run the same workflow run (or a new patch if the fix changes the package).

## Where the project writes its facts

In its custom layer (`@workflow/custom/README.md`, "Release"): the package list, the repository that publishes, the
tag prefixes, who holds the npm owner role and the PyPI owner role, and the release command.
