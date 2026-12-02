# Publishing a project's own npm packages

How a project releases its own packages to npm without anyone typing a one-time password, the way the framework
releases `@djangocfg/*`. Read it before a project publishes its first package.

**Never** store a person's 2FA seed or generate their one-time codes, and never publish with a token that bypasses
2FA. Both make the account's second factor decorative; npm is also removing direct publish with granular tokens.

## The model

- **npm Trusted Publishing from cloud CI.** npm accepts a publish from a CI job that proves its identity with OIDC
  (GitHub Actions or GitLab CI on cloud runners); no token and no code. A self-hosted build host cannot publish this
  way, so it prepares the release and CI publishes.
- **A public repository publishes.** On a public GitHub repository each version gets SLSA provenance and CI minutes are
  free. A project whose source is private publishes from a public mirror of the package sources (the framework does
  this); a private repository can publish too, without provenance.
- **A release is a tag.** The build host bumps and commits the versions, pushes, and tags `npm-v<version>` (a prefix
  no other workflow uses). The workflow publishes exactly the committed versions that npm does not have yet, so
  re-running a tag publishes nothing.

## The workflow

One file, `.github/workflows/npm-publish.yml` (the framework's mirror carries a working one:
https://github.com/commandoperator/cmdop-djangocfg/blob/main/.github/workflows/npm-publish.yml):

- `on: push: tags: ['npm-v*']`, plus `workflow_dispatch` with a dry-run input;
- `permissions: { contents: read, id-token: write }`; `environment: npm`, limited to `npm-v*` tags in the
  repository settings; `concurrency: npm-publish`;
- Node 22.14 or newer and npm 11.5.1 or newer; the package manager from `packageManager`; a frozen-lockfile install;
- the publish step skips `npm whoami` and any one-time password when it runs under OIDC.

The publisher decides which packages are new at planning time: a package whose built contents equal the published
version keeps its version and is not republished.

## The owner, once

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

## Rollback

Never unpublish. `npm deprecate <package>@<bad> "<reason>"`, move `latest` back with
`npm dist-tag add <package>@<previous> latest`, publish a fixed patch.

## Where the project writes its facts

In its custom layer (`@workflow/custom/README.md`, "Release"): the package list, the repository that publishes, the
tag prefix, who holds the npm owner role.
