#!/usr/bin/env node
// The shared workflow base and shared rules, vendored read-only into a project.
//
//   manifest [--base <dir>] [--rules <dir>] --version <v> [--django-cfg <v>]   maintainer: write <base>/manifest.json
//   sync [--base <dir>] [--rules <dir>] --kind <frontend|django|frontend=<dir>,django=<dir>> [--project .] [--link]
//                                                        vendor into @workflow/base and @rules/shared, write the lock
//                                                        and the generated @workflow/INDEX.md (base first, then custom).
//                                                        --link: the base is the project's @agents submodule;
//                                                        @workflow/base becomes a relative link into it (kinds stay
//                                                        copies: dev containers mount only the kind's folder)
//                                                        --skills claude,agents: relative links to the practice
//                                                        skills in .claude/skills and/or .agents/skills (needs --link)
//   materialize [--project .] [--design]                 create project-owned starter files from the installed base
//                                                        sync also installs the git hooks (githooks/install.sh)
//   check [--project .]                                  fail on a local edit, a missing or extra file, a stale lock,
//                                                        a stale INDEX.md, root instructions that do not link it, or
//                                                        broken git hooks (missing ones too, outside CI)
//   status [--project .] [--latest <url|file>]           read-only: is the lock behind the latest practice release?
//                                                        and are the git hooks installed for the current @agents?
//   relink [--project .] [--files <list>] [--check]      rewrite the project's own mentions and links of base pages
//                                                        that moved (base/moves.tsv); --check only lists the files.
//                                                        --files: NUL-separated `git ls-files -z` made on the host
//                                                        (Node in a dev image has no git); without it, git here
//
// <rules> holds django/ and frontend/ (public: rules/shared, private: the rules source).
// --base defaults to this script's folder, --rules to the rules beside it.
// Only Markdown is vendored from the rules. Node >= 22, no dependencies.
import { createHash } from 'node:crypto';
import { execFileSync, spawnSync } from 'node:child_process';
import { chmodSync, cpSync, existsSync, linkSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, readlinkSync, renameSync, rmdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const KINDS = ['django', 'frontend'];
const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: { base: { type: 'string' }, rules: { type: 'string' }, version: { type: 'string' }, kind: { type: 'string' }, project: { type: 'string', default: '.' }, latest: { type: 'string' }, 'latest-version': { type: 'string' }, 'django-cfg': { type: 'string' }, link: { type: 'boolean' }, skills: { type: 'string' },
    design: { type: 'boolean' }, preflight: { type: 'boolean' }, 'require-root-link': { type: 'boolean' },
    'staged-deletions': { type: 'string' }, 'previous-manifest': { type: 'string' }, 'expected-version': { type: 'string' },
    transaction: { type: 'string' }, 'stage-list': { type: 'string' }, tracked: { type: 'string' },
    check: { type: 'boolean' }, files: { type: 'string' },
  },
});
// The latest practice release: the manifest on the practice repository's main branch.
const LATEST = 'https://raw.githubusercontent.com/commandoperator/cmdop-djangocfg-agents/main/workflow/base/manifest.json';
const INDEX = join('@workflow', 'INDEX.md');
const ROOT_DOCS = ['CLAUDE.md', 'AGENTS.md'];
// The practice repository as a git submodule at the project root (@agents), on a release tag; @workflow/base links into it.
const PRACTICE = '@agents';
const LINK = join('..', '@agents', 'workflow', 'base');
// Where each agent family looks for project skills.
const SKILL_DIRS = { claude: join('.claude', 'skills'), agents: join('.agents', 'skills') };

// The practice git hooks (githooks/install.sh): installed by every sync, reported by check and status, so a project
// gets them whether or not it includes Makefile.practice. PRACTICE_GITHOOKS=0 opts out. Node in a dev image has no
// git: then the host side (Makefile.practice) installs and checks them.
// Returns { state: 'ok' | 'missing' | 'broken' | 'nogit' | 'norepo' | 'off' | 'absent', text }.
function githooks(project, check) {
  if (process.env.PRACTICE_GITHOOKS === '0') return { state: 'off', text: 'practice: git hooks skipped (PRACTICE_GITHOOKS=0)' };
  const script = join(project, '@workflow', 'base', 'githooks', 'install.sh');
  if (!existsSync(script)) return { state: 'absent', text: '' };
  if (spawnSync('git', ['--version'], { stdio: 'ignore' }).status !== 0 || spawnSync('sh', ['-c', 'exit 0'], { stdio: 'ignore' }).status !== 0) {
    return { state: 'nogit', text: 'practice: no git in this runtime; make practice-update installs the git hooks on the host' };
  }
  if (spawnSync('git', ['-C', project, 'rev-parse', '--git-dir'], { stdio: 'ignore' }).status !== 0) {
    return { state: 'norepo', text: 'practice: not a git checkout: no git hooks' };
  }
  const r = spawnSync('sh', [script, ...(check ? ['--check'] : [])], { cwd: project, encoding: 'utf8' });
  const text = ((r.stdout ?? '') + (r.stderr ?? '')).trim();
  return { state: r.status === 0 ? 'ok' : r.status === 3 ? 'missing' : 'broken', text };
}
// The default project section reproduces released INDEX files through v3.4.123.
function releasedIndexText(version, kinds, linked, portableProject = false) {
  const rules = Object.entries(kinds).map(([k, rel]) => `- \`${rel}/\` — shared ${k} rules (read-only)`).join('\n');
  // Each kind's own rules sit beside its shared folder (frontend/@rules/custom next to frontend/@rules/shared).
  const custom = Object.entries(kinds).map(([k, rel]) => `- \`${join(dirname(rel), 'custom')}/\` — this project's own ${k} rules${portableProject ? ', when present' : ''}`).join('\n');
  const projectLinks = portableProject ? `- [Project root](../) — follow AGENTS.md or CLAUDE.md to the owning board and active plan. Where provided, \`@dev/README.md\` names the board and \`@dev/CLAUDE.md\` gives its contract.
- [Project workflow directory](./) — read the applicable guides in \`custom/\` when present, starting with its README if provided (hosts, ports, brand, data, gates and release steps).` : `- [../@dev/README.md](../@dev/README.md) — the board: tracks, states, Next actions (contract in \`@dev/CLAUDE.md\`)
- [custom/README.md](custom/README.md) — hosts, ports, brand, data, gates, release steps`;
  return `<!-- Generated by practice.mjs sync (${version}); do not edit: it is rewritten on every update. -->
# Workflow index

Read in this order. The shared layer comes from the Django-CFG practice release ${version}; the custom layer is this
project's own.

## 1. Shared (read-only here; change it upstream)

- [base/brief.md](base/brief.md) — start here: how framework, practice and project fit, and the stance
- [base/README.md](base/README.md) — the development cycle, build host, Storybook first, plans
- [base/working-rules.md](base/working-rules.md) — which rule wins, commits, statuses, reports, lessons, parallel sessions
- [base/multi-agent-lanes.md](base/multi-agent-lanes.md) — three-worktree budget, claims, recurring read-only audit and coordination
- [base/contributing-upstream.md](base/contributing-upstream.md) — public Issues/PRs for external Python/npm contributions
- [base/concurrency.md](base/concurrency.md) — lock the resource, not the workflow: classes, budgets, per-stage locks, paid calls
- [base/publishing-packages.md](base/publishing-packages.md) — publishing a project's own npm and PyPI packages: Trusted Publishing from CI, a release is a tag, no OTP, no token
- [base/design/README.md](base/design/README.md) — the design flow
- [base/framework-updates.md](base/framework-updates.md) — taking a release, proposing a change
- [base/skills/README.md](base/skills/README.md) — skills: playbooks for common tasks (read the page when your tool has no skills)
${linked ? `- [../@agents/AGENTS.md](../@agents/AGENTS.md) — the practice repository itself (git submodule \`@agents\` at tag v${version}); search there, \`base\` links into it\n` : ''}${rules}

## 2. This project (edit freely)

${projectLinks}
${custom}
- ${portableProject ? 'the design folder named by the project, when applicable' : 'the design folder named in custom/README.md'} (brief, guides, references)

## How the two combine

1. Custom adds the project's facts and links base pages; it never copies them.
2. A departure from a base rule is written in custom as an override: the rule, what instead, why, the owner's decision
   and date.
3. A general improvement goes upstream to the practice, not into custom.
4. On a conflict, custom wins for the project's own facts; for process, base wins unless an override says otherwise.

## Staying current

\`make practice-status\` says whether newer practice and framework versions are out (a session-start hook runs it); \`make practice-update\`
takes it; \`make practice-check\` proves the shared layer is untouched and this index is current.
`;
}
// Since the foldered release the base pages live in folders (start, teamwork, host, release, storybook, design, upstream,
// integrations); moves.tsv maps each old path to its new one.
const FOLDERED_SHARED = `- [base/start/brief.md](base/start/brief.md) — start here: how framework, practice and project fit, and the stance
- [base/README.md](base/README.md) — the map of the practice by folder, and the development cycle
- [base/teamwork/working-rules.md](base/teamwork/working-rules.md) — which rule wins, commits, statuses, reports, lessons, parallel sessions
- [base/teamwork/lanes.md](base/teamwork/lanes.md) — three-worktree budget, claims, recurring read-only audit and coordination
- [base/teamwork/concurrency.md](base/teamwork/concurrency.md) — lock the resource, not the workflow: classes, budgets, per-stage locks, paid calls
- [base/host/build-host.md](base/host/build-host.md) — all work on the build host: previews, the heavy-write window, disk
- [base/release/stages.md](base/release/stages.md) — the way to production: one environment per stage, promotion by commit
- [base/upstream/contributing.md](base/upstream/contributing.md) — public Issues/PRs for external Python/npm contributions
- [base/upstream/publishing-packages.md](base/upstream/publishing-packages.md) — publishing a project's own npm and PyPI packages: Trusted Publishing from CI, a release is a tag, no OTP, no token
- [base/design/README.md](base/design/README.md) — the design flow
- [base/upstream/framework-updates.md](base/upstream/framework-updates.md) — taking a release, proposing a change
- [base/skills/README.md](base/skills/README.md) — skills: playbooks for common tasks (read the page when your tool has no skills)`;
// A release is foldered when its manifest carries the foldered brief; the version number does not decide it.
const foldered = (files) => Boolean(files && files['base/start/brief.md']);
/** Current entry page for releases with a transaction-aware installer. */
function indexText(version, kinds, linked, files) {
  const text = releasedIndexText(version, kinds, linked, true);
  if (!foldered(files)) return text;
  return text.replace(/^- \[base\/brief\.md\][\s\S]*?^- \[base\/skills\/README\.md\].*$/m, () => FOLDERED_SHARED);
}
// Older releases must still render their own format, whether we verify an
// existing INDEX without a digest or explicitly install one of those versions.
function legacyIndexText(version, kinds, linked) {
  const [major, minor, patch] = version.split('.').map(Number);
  const before = (floorMinor, floorPatch) => major < 3 ||
    (major === 3 && (minor < floorMinor || (minor === floorMinor && patch < floorPatch)));
  const links = [];
  if (before(4, 69)) links.push('base/multi-agent-lanes.md', 'base/contributing-upstream.md');
  if (before(4, 12)) links.push('base/concurrency.md');
  if (before(4, 14)) links.push('base/publishing-packages.md');
  if (before(4, 0)) links.push('base/skills/README.md');
  let text = releasedIndexText(version, kinds, linked).split('\n')
    .filter(line => !links.some(link => line.startsWith('- [' + link + ']')))
    .join('\n');
  if (!before(4, 14) && before(4, 17)) {
    text = text.replace(/^- \[base\/publishing-packages\.md\].*$/m,
      "- [base/npm-packages.md](base/npm-packages.md) — publishing a project's own npm packages: Trusted Publishing from CI, a release is a tag, no OTP");
  }
  if (before(4, 19)) text = text.replace('newer practice and framework versions are out', 'a newer practice is out');
  return text;
}
function projectionIndexText(version, kinds, linked, files) {
  const [major, minor, patch] = version.split('.').map(Number);
  // These versions previously used the full released format on direct sync.
  if (major < 3) return releasedIndexText(version, kinds, linked);
  if (major === 3 && (minor < 4 || (minor === 4 && patch <= 123))) {
    return legacyIndexText(version, kinds, linked);
  }
  return indexText(version, kinds, linked, files);
}
const cmd = positionals[0];

// Pages of the base that moved: base/moves.tsv, "old<TAB>new<TAB>why" under workflow/base, # comments.
function loadMoves(base) {
  const file = join(base, 'moves.tsv');
  const moves = new Map();
  if (!existsSync(file)) return moves;
  for (const line of readFileSync(file, 'utf8').split('\n')) {
    if (!line.trim() || line.startsWith('#')) continue;
    const [from, to] = line.split('\t');
    if (from && to) moves.set(from, to);
  }
  return moves;
}
// The project's own tracked text files that still name a moved page as base/<old> (a relative link through
// @workflow/base or @agents/workflow/base, or a plain mention). The vendored layers and the INDEX are not the
// project's own and are skipped. Returns [file, rewritten text] pairs, or null when the files cannot be listed.
function staleMentions(project, base, listFile) {
  const moves = loadMoves(base);
  if (!moves.size) return [];
  let files;
  try {
    // A large project lists megabytes of paths: give git room instead of the 1 MiB default.
    const raw = listFile ? readFileSync(listFile, 'utf8')
      : execFileSync('git', ['-C', project, 'ls-files', '-z'], { encoding: 'utf8', maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'ignore'] });
    files = raw.split('\0').filter(Boolean);
  } catch {
    return null;
  }
  // A link pinned to a tag or commit (blob/<ref>/..., raw/<ref>/...) names the old page on purpose: keep it.
  const pinned = (text, at) => /\/(blob|tree|raw)\/[^/\s]+\/[^\s)]*$/.test(text.slice(Math.max(0, at - 300), at));
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  // A file ends at a name boundary; a folder entry (old ends with /) ends at its slash.
  const olds = [...moves.keys()].sort((a, b) => b.length - a.length)
    .map((o) => esc(o) + (o.endsWith('/') ? '' : '(?![\\w.-])'));
  const re = new RegExp('(?<![\\w-])(base/)(' + olds.join('|') + ')', 'g');
  // Evidence and closed plans are records of what ran then: their paths stay as they were.
  const own = (f) => !/(^|\/)(@agents|node_modules|@rules\/shared|evidence|completed|archive)\//.test(f) &&
    !f.startsWith('@workflow/base/') &&
    f !== INDEX.split(sep).join('/') && !/(^|\/)CHANGELOG\.md$/.test(f) &&
    /(\.(md|mdx|json|mjs|cjs|js|ts|tsx|py|sh|txt|ya?ml|toml)|(^|\/)Makefile[^/]*)$/.test(f);
  const out = [];
  for (const f of files.filter(own)) {
    const p = join(project, f);
    const st = lstatSync(p, { throwIfNoEntry: false });
    if (!st?.isFile() || st.size > 2e6) continue;
    const text = readFileSync(p, 'utf8');
    const next = text.replace(re, (m, b, o, at) => (pinned(text, at) ? m : b + moves.get(o)));
    if (next !== text) out.push([f, next]);
  }
  return out;
}
function relinkNote(project) {
  const stale = staleMentions(project, join(project, '@workflow', 'base'));
  if (stale === null) console.log('practice: note: moved-page links not checked here (no git); run make practice-relink CHECK=1 on the host');
  else if (stale.length) console.log(`practice: note: ${stale.length} file(s) of this project name base pages that moved; ` +
    'run make practice-relink (or practice.mjs relink) and review the diff');
}

const sha = (file) => createHash('sha256').update(readFileSync(file)).digest('hex');
const posix = (p) => p.split(sep).join('/');
function walk(dir, keep = () => true) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir, { withFileTypes: true, recursive: true })
    .filter((e) => e.isFile() && e.name !== '.DS_Store')
    .map((e) => posix(relative(dir, join(e.parentPath, e.name))))
    .filter(keep)
    .sort();
}
const isMd = (f) => f.endsWith('.md');
const fail = (msg) => { console.error(`practice: ${msg}`); process.exit(1); };
const need = (v, name) => v ?? fail(`--${name} is required`);
// --kind frontend | django | frontend=<dir>,django=<dir> (dirs relative to --project).
const DEFAULT_RULES = join('@rules', 'shared');
function parseKinds(spec) {
  const kinds = {};
  for (const part of spec.split(',')) {
    const [kind, dir, ...extra] = part.split('=');
    if (!KINDS.includes(kind) || kinds[kind] || extra.length || dir === '') fail(`--kind takes ${KINDS.join(' or ')}, optionally =<dir>, each once`);
    kinds[kind] = dir ?? DEFAULT_RULES;
  }
  if (new Set(Object.values(kinds)).size !== Object.keys(kinds).length) fail('each kind needs its own rules folder');
  return kinds;
}
// Defaults: this script's folder is the base; the rules sit beside it in a release
// (workflow/base -> rules/shared) or in the source (@workflow/base -> @rules).
const HERE = dirname(fileURLToPath(import.meta.url));
const baseDir = () => resolve(values.base ?? HERE);
function rulesDir() {
  if (values.rules) return resolve(values.rules);
  for (const dir of [join(baseDir(), '..', '..', 'rules', 'shared'), join(baseDir(), '..', '..', '@rules')]) {
    if (KINDS.some((k) => existsSync(join(dir, k)))) return resolve(dir);
  }
  return fail('--rules is required (no rules/shared or @rules with django/ or frontend/ beside the base)');
}

function build(base, rules) {
  const files = {};
  for (const f of walk(base, (f) => f !== 'manifest.json')) files[`base/${f}`] = sha(join(base, f));
  for (const kind of KINDS) for (const f of walk(join(rules, kind), isMd)) files[`rules/${kind}/${f}`] = sha(join(rules, kind, f));
  return files;
}

function entry(path) {
  return lstatSync(path, { throwIfNoEntry: false });
}

function directory(path) {
  const info = entry(path);
  if (info && !info.isDirectory()) throw new Error('unsafe directory: ' + path);
  return info;
}

function plainFile(path) {
  const info = entry(path);
  if (info && !info.isFile()) throw new Error('unsafe file: ' + path);
  return info;
}

function tree(path) {
  if (!directory(path)) return [];
  const entries = readdirSync(path, { withFileTypes: true, recursive: true });
  for (const item of entries) {
    if (!item.isDirectory() && !item.isFile()) {
      throw new Error('unexpected symlink or special file: ' + join(item.parentPath, item.name));
    }
  }
  return entries;
}

// Only shared, published Practice trees pass through here. They are Git 100644
// files or 100755 executables, never project secrets. A checkout's physical
// 0600/0700 can differ from its public Git mode; cpSync faithfully copies it.
// Normalize the staged public tree before rename, without touching the source
// submodule, existing project-owned files, or private recovery folders.
function publicStageModes(path) {
  const info = entry(path);
  if (info?.isDirectory()) {
    for (const name of readdirSync(path)) publicStageModes(join(path, name));
    chmodSync(path, 0o755);
  } else if (info?.isFile()) {
    chmodSync(path, info.mode & 0o111 ? 0o755 : 0o644);
  } else {
    throw new Error('unexpected staged public entry: ' + path);
  }
}

function validateDestinations(project, paths, reserved) {
  const overlaps = (a, b) => a === b || a.startsWith(b + sep) || b.startsWith(a + sep);
  for (const [i, path] of paths.entries()) {
    const rel = relative(project, path);
    if (!rel || rel === '..' || rel.startsWith('..' + sep) ||
        paths.slice(i + 1).some(other => overlaps(path, other)) ||
        reserved.some(other => overlaps(path, other))) {
      throw new Error('overlapping or unsafe sync destination: ' + path);
    }
    for (let parent = dirname(path); parent !== project; parent = dirname(parent)) directory(parent);
  }
}

function skillNames(manifest) {
  return Object.keys(manifest?.files ?? {}).flatMap(key => {
    const match = /^base\/skills\/([^/]+)\/SKILL\.md$/.exec(key);
    return match ? [match[1]] : [];
  });
}

function installedManifest(project, base, lock) {
  if (!/^\d+\.\d+\.\d+$/.test(lock.version ?? '')) throw new Error('invalid installed release version');
  const installed = join(base, 'manifest.json');
  let raw;
  if (values['previous-manifest']) {
    plainFile(values['previous-manifest']);
    raw = readFileSync(values['previous-manifest']);
  } else if (lock.source === 'submodule') {
    if (plainFile(installed) && sha(installed) === lock.manifest) raw = readFileSync(installed);
    else raw = execFileSync('git', ['-C', join(project, PRACTICE), 'show', 'v' + lock.version + ':workflow/base/manifest.json']);
  } else {
    plainFile(installed);
    raw = readFileSync(installed);
  }
  if (createHash('sha256').update(raw).digest('hex') !== lock.manifest) {
    throw new Error('previous manifest differs from lock');
  }
  const manifest = JSON.parse(raw);
  if (manifest.version !== lock.version) throw new Error('previous manifest version differs from lock');
  return manifest;
}

function syncPlan(project, base, rules, kinds, linked, skillTargets) {
  const basePath = join(project, '@workflow', 'base');
  const lockPath = join(project, '@workflow', 'practice.lock');
  const indexPath = join(project, INDEX);
  const rulePaths = Object.values(kinds).map(rel => resolve(project, rel));
  const skillDirs = Object.values(SKILL_DIRS).map(rel => join(project, rel));
  const linkedSource = join(project, PRACTICE, 'workflow', 'base');
  if (linked && base !== linkedSource && !values.preflight) {
    throw new Error('--link syncs from ' + PRACTICE + '/workflow/base');
  }
  validateDestinations(project, [basePath, lockPath, indexPath, ...rulePaths, ...skillDirs], [
    base, rules, join(project, PRACTICE), join(project, '.git'), join(project, '.practice-update'),
  ]);
  const baseInfo = entry(basePath);
  if (baseInfo?.isSymbolicLink()) {
    if (readlinkSync(basePath) !== LINK) throw new Error('unexpected base symlink');
  } else {
    directory(basePath);
  }
  skillDirs.forEach(directory);
  const hasLock = plainFile(lockPath);
  const hasIndex = plainFile(indexPath);
  const rootLinked = ROOT_DOCS.some(f => existsSync(join(project, f)) &&
    readFileSync(join(project, f), 'utf8').includes('@workflow/INDEX.md'));
  if (values['require-root-link'] && !rootLinked) {
    throw new Error('link @workflow/INDEX.md from ' + ROOT_DOCS.join(' or ') + ' before updating');
  }

  // Reject special files even if the manifest walker would have ignored them.
  const manifestPath = join(base, 'manifest.json');
  if (linked && base === linkedSource) directory(join(project, PRACTICE));
  directory(dirname(base));
  directory(rules);
  tree(base);
  KINDS.forEach(kind => tree(join(rules, kind)));
  plainFile(manifestPath);
  const incoming = JSON.parse(readFileSync(manifestPath, 'utf8'));
  const { version, django_cfg } = incoming;
  if (!/^\d+\.\d+\.\d+$/.test(version ?? '') ||
      (values['expected-version'] && values['expected-version'] !== version)) {
    throw new Error('invalid source manifest version or release tag mismatch');
  }
  const actual = build(base, rules);
  if (!incoming.files || Object.keys(actual).length !== Object.keys(incoming.files).length ||
      Object.entries(actual).some(([key, hash]) => incoming.files[key] !== hash)) {
    throw new Error('source manifest does not match source files');
  }

  const oldLock = hasLock ? JSON.parse(readFileSync(lockPath, 'utf8')) : null;
  if (oldLock && Boolean(oldLock.source === 'submodule') !== Boolean(baseInfo?.isSymbolicLink())) {
    throw new Error('installed base does not match the lock source');
  }
  const previous = oldLock && installedManifest(project, basePath, oldLock);
  const oldKinds = oldLock?.kinds ?? (oldLock?.kind ? { [oldLock.kind]: DEFAULT_RULES } : {});
  const removed = values['staged-deletions'] && new Set(readFileSync(values['staged-deletions'], 'utf8').split('\0'));
  const keepStagedDeletion = path => {
    if (removed?.has(relative(project, path))) throw new Error('staged deletion of an installed path: ' + relative(project, path));
  };
  if (oldLock) [basePath, indexPath, lockPath].forEach(keepStagedDeletion);
  const index = projectionIndexText(version, kinds, linked, incoming.files);
  if (hasIndex) {
    const text = readFileSync(indexPath, 'utf8');
    const unchanged = oldLock?.index ?
      sha(indexPath) === oldLock.index :
      text === (oldLock ? legacyIndexText(oldLock.version, oldKinds, oldLock.source === 'submodule') : index);
    if (!unchanged) throw new Error('local or unrecognized ' + INDEX + '; preserve it before sync');
  }

  for (const [kind, rel] of Object.entries(kinds)) {
    const dest = resolve(project, rel);
    if (removed?.size && previous && oldKinds[kind] === rel) {
      const prefix = 'rules/' + kind + '/';
      for (const key of Object.keys(previous.files)) {
        if (key.startsWith(prefix)) keepStagedDeletion(join(dest, key.slice(prefix.length)));
      }
    }
    for (const item of tree(dest).filter(item => item.isFile())) {
      const abs = join(item.parentPath, item.name);
      const file = posix(relative(dest, abs));
      const key = 'rules/' + kind + '/' + file;
      const expected = oldKinds[kind] !== undefined && resolve(project, oldKinds[kind]) === dest && previous ?
        previous.files[key] : incoming.files[key];
      if (sha(abs) !== expected) throw new Error('local or unrecognized file ' + join(rel, file) + '; preserve it before sync');
    }
  }
  const manifestHash = sha(manifestPath);
  if (baseInfo?.isDirectory()) {
    for (const item of tree(basePath).filter(item => item.isFile())) {
      const abs = join(item.parentPath, item.name);
      const file = posix(relative(basePath, abs));
      const expected = file === 'manifest.json' ? oldLock?.manifest ?? manifestHash :
        (previous ?? incoming).files['base/' + file];
      if (sha(abs) !== expected) throw new Error('local or unrecognized base file ' + file + '; preserve it before sync');
    }
  }

  const changes = [];
  const add = (dest, write, { skill = false } = {}) => changes.push({ dest, write, skill });
  add(basePath, linked ? path => symlinkSync(LINK, path, 'dir') :
    path => {
      cpSync(base, path, { recursive: true, filter: src => src.split(sep).at(-1) !== '.DS_Store' });
      publicStageModes(path);
    });
  for (const [kind, rel] of Object.entries(kinds)) {
    add(resolve(project, rel), path => {
      mkdirSync(path);
      for (const file of Object.keys(actual).filter(key => key.startsWith('rules/' + kind + '/'))) {
        const source = file.slice('rules/'.length);
        const dest = join(path, source.slice(kind.length + 1));
        mkdirSync(dirname(dest), { recursive: true });
        cpSync(join(rules, source), dest);
      }
      publicStageModes(path);
    });
  }
  for (const [target, rel] of Object.entries(SKILL_DIRS)) {
    const dir = join(project, rel);
    const oldNames = (oldLock?.skills ?? []).includes(target) ? skillNames(previous) : [];
    const newNames = skillTargets.includes(target) ? skillNames(incoming) : [];
    for (const name of new Set([...oldNames, ...newNames])) {
      const path = join(dir, name);
      if (oldNames.includes(name) && newNames.includes(name)) keepStagedDeletion(path);
      const current = entry(path);
      const link = relative(dir, join(linkedSource, 'skills', name));
      const managed = current?.isSymbolicLink() && readlinkSync(path) === link;
      if (current && !managed) {
        if (newNames.includes(name)) console.log('skills: ' + join(rel, name) + ' is the project’s own: left as it is');
        continue;
      }
      if (newNames.includes(name)) add(path, staged => symlinkSync(link, staged, 'dir'), { skill: true });
      else if (managed) add(path, null, { skill: true });
    }
  }
  const lock = {
    version, ...(django_cfg ? { django_cfg } : {}), ...(linked ? { source: 'submodule' } : {}),
    kinds, ...(skillTargets.length ? { skills: skillTargets } : {}), manifest: manifestHash,
    index: createHash('sha256').update(index).digest('hex'),
  };
  add(indexPath, path => {
    writeFileSync(path, index);
    publicStageModes(path);
  });
  add(lockPath, path => {
    writeFileSync(path, JSON.stringify(lock, null, 2) + '\n');
    publicStageModes(path);
  });
  return { changes, rootLinked, version };
}

function transactionPath(project, path) {
  const expected = join(project, '.practice-update', 'projection');
  if (resolve(path) !== expected || !directory(dirname(expected))) throw new Error('invalid practice recovery path');
  return expected;
}

function restoreProjection(project, work) {
  const journalPath = join(work, 'journal.json');
  if (!plainFile(journalPath)) return;
  const { moves, parents } = JSON.parse(readFileSync(journalPath, 'utf8'));
  const paths = moves.map(move => resolve(project, move.path));
  // A one-shot work folder is a direct child of project; reserving its
  // parent would falsely reject every destination and prevent rollback.
  // Persistent recovery instead reserves the whole private state directory.
  const privateState = dirname(work) === project ? work : dirname(work);
  validateDestinations(project, paths, [join(project, '.git'), join(project, PRACTICE), privateState]);
  for (const [i, move] of Array.from(moves.entries()).reverse()) {
    const dest = paths[i];
    const backup = join(work, 'before', String(i));
    const staged = join(work, 'after', String(i));
    if (entry(backup) || (move.write && !move.existed && !entry(staged))) {
      if (entry(dest)) {
        if (entry(staged)) throw new Error('destination changed during rollback: ' + dest);
        renameSync(dest, staged);
      }
      if (entry(backup)) renameSync(backup, dest);
    }
  }
  for (const parent of parents) {
    const dir = resolve(project, parent);
    if (dir === project || !paths.some(path => path.startsWith(dir + sep) && dir.startsWith(project + sep))) {
      throw new Error('invalid recovery parent: ' + dir);
    }
    if (directory(dir) && readdirSync(dir).length === 0) rmdirSync(dir);
  }
  rmSync(journalPath);
}

function writeStageList(project, changes) {
  const tracked = new Set(readFileSync(values.tracked, 'utf8').split('\0'));
  const paths = changes.flatMap(({ dest, write, skill }) => {
    const path = relative(project, dest);
    return write || !skill || tracked.has(path) ? [path] : [];
  });
  writeFileSync(values['stage-list'], paths.map(path => path + '\0').join(''));
}

function applyProjection(project, changes) {
  mkdirSync(project, { recursive: true });
  const recovery = values.transaction && transactionPath(project, values.transaction);
  const work = recovery ?? mkdtempSync(join(project, '.practice-projection-'));
  let created = !recovery;
  let preserve = false;
  try {
    if (recovery) {
      mkdirSync(work);
      created = true;
    }
    mkdirSync(join(work, 'after'));
    mkdirSync(join(work, 'before'));
    const parents = new Set();
    const moves = changes.map(({ dest, write }, i) => {
      if (write) write(join(work, 'after', String(i)));
      for (let parent = dirname(dest); parent !== project && !entry(parent); parent = dirname(parent)) {
        parents.add(relative(project, parent));
      }
      return { path: relative(project, dest), existed: Boolean(entry(dest)), write: Boolean(write) };
    });
    const journal = join(work, 'journal.json');
    writeFileSync(journal + '.tmp', JSON.stringify({
      moves, parents: [...parents].sort((a, b) => b.split(sep).length - a.split(sep).length),
    }));
    renameSync(journal + '.tmp', journal);
    // Only missing public projection parents are made traversable. Existing
    // project directories (including private state) retain their modes.
    for (const parent of [...parents].sort((a, b) => a.split(sep).length - b.split(sep).length)) {
      const dir = resolve(project, parent);
      mkdirSync(dir, { recursive: true });
      chmodSync(dir, 0o755);
    }
    for (const [i, { dest, write }] of changes.entries()) {
      mkdirSync(dirname(dest), { recursive: true });
      if (moves[i].existed) renameSync(dest, join(work, 'before', String(i)));
      if (write) renameSync(join(work, 'after', String(i)), dest);
    }
  } catch (error) {
    if (created) {
      try {
        restoreProjection(project, work);
      } catch (rollback) {
        preserve = true;
        throw new Error(error.message + '; recovery files kept at ' + work + ': ' + rollback.message);
      }
    }
    if (recovery && created) rmSync(work, { recursive: true });
    throw error;
  } finally {
    if (!recovery && !preserve) rmSync(work, { recursive: true });
  }
}

// Keep setup examples verbatim, including indented code, fenced blocks and
// inline code spans. Only ordinary inline Markdown link destinations are rebased.
function mapTemplateProse(text, rewrite) {
  const blocks = text.split(/(^ {0,3}(?:`{3,}|~{3,})[^\n]*(?:\n|$)|^(?: {4}|\t)[^\n]*(?:\n|$))/m);
  let fence = null;
  return blocks.map((block, index) => {
    if (index % 2 === 0) return fence ? block : rewrite(block);
    const marker = /^ {0,3}(`{3,}|~{3,})([^\n]*)/.exec(block);
    if (marker && !fence) fence = marker[1];
    else if (marker && marker[1].startsWith(fence) && !marker[2].trim()) fence = null;
    return block;
  }).join('');
}

// Templates are authored against the release tree. Look up copied targets in the
// same map as their sources; a shared document or uncopied example stays in base.
function templateLinks(text, source, dest, destinations, base) {
  const token = /(?<!`)(`+)(?!`)[\s\S]*?(?<!`)\1(?!`)|\]\(([^\s()]+)(?=[\s)])/g;
  return mapTemplateProse(text, prose => prose.replace(token, (original, code, href) => {
    if (code || /^(?:[a-z][a-z\d+.-]*:|\/|#|\?)/i.test(href) || /[<>]/.test(href)) return original;
    const [, path, suffix] = /^([^?#]*)(.*)$/.exec(href);
    const target = resolve(dirname(source), path);
    const fromBase = relative(base, target);
    if (fromBase === '..' || fromBase.startsWith('..' + sep)) {
      throw new Error('template link leaves the shared base: ' + href + ' in ' + source);
    }
    const installed = destinations.get(target) ?? target;
    if (installed === resolve(dirname(dest), path)) return original;
    const rebased = posix(relative(dirname(dest), installed)) || '.';
    return '](' + rebased + (path.endsWith('/') ? '/' : '') + suffix;
  }));
}

function materialize(project, design) {
  const base = join(project, '@workflow', 'base');
  const templates = join(base, 'custom-template');
  directory(join(project, '@workflow'));
  if (entry(base)?.isSymbolicLink() && readlinkSync(base) !== LINK) throw new Error('unexpected base symlink');
  if (!directory(templates)) throw new Error('no installed custom-template: run practice-update first');
  const files = [];
  const destinations = new Map();
  for (const item of tree(templates)) {
    const source = join(item.parentPath, item.name);
    const name = posix(relative(templates, source));
    let dest;
    if (name === 'dev/CLAUDE.template.md') dest = join(project, '@dev', 'CLAUDE.md');
    else if (name === 'dev' || name.startsWith('dev/')) dest = join(project, '@dev', name.slice(4));
    else if (design && (name === 'design' || name.startsWith('design/'))) dest = join(project, '@design', name.slice(7));
    else if (!name.includes('/') && isMd(name) && item.isFile()) dest = join(project, '@workflow', 'custom', name);
    else continue;
    destinations.set(source, dest);
    if (item.isFile()) files.push({ source, dest });
  }
  if (!files.length) throw new Error('no project templates in ' + templates);
  validateDestinations(project, files.map(file => file.dest), [base, join(project, PRACTICE)]);
  const matches = (dest, bytes) => {
    if (!plainFile(dest)) return false;
    if (!readFileSync(dest).equals(bytes)) throw new Error('existing project file differs: ' + dest);
    return true;
  };
  // Read and check every destination before creating any project-owned files.
  const pending = [];
  for (const { source, dest } of files) {
    let bytes = readFileSync(source);
    if (isMd(source)) bytes = Buffer.from(templateLinks(bytes.toString('utf8'), source, dest, destinations, base));
    if (!matches(dest, bytes)) pending.push({ dest, bytes });
  }
  for (const { dest, bytes } of pending) {
    const parent = dirname(dest);
    mkdirSync(parent, { recursive: true });
    const work = mkdtempSync(join(parent, '.practice-template-'));
    try {
      const staged = join(work, 'file');
      writeFileSync(staged, bytes);
      publicStageModes(staged);
      // A complete file becomes visible in one operation, without replacing a
      // concurrent writer. A retry accepts completed files and fills missing ones.
      try { linkSync(staged, dest); }
      catch (error) { if (error.code !== 'EEXIST' || !matches(dest, bytes)) throw error; }
    } finally {
      rmSync(work, { recursive: true });
    }
  }
  console.log('project templates ready: ' + files.length + ' files');
}

if (cmd === 'manifest') {
  const base = baseDir(), rules = rulesDir();
  const manifest = { version: need(values.version, 'version'), ...(values['django-cfg'] ? { django_cfg: values['django-cfg'] } : {}), files: build(base, rules) };
  writeFileSync(join(base, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
  console.log('manifest ' + manifest.version + ': ' + Object.keys(manifest.files).length + ' files');
} else if (cmd === 'sync') {
  const base = baseDir(), rules = rulesDir();
  const kinds = parseKinds(need(values.kind, 'kind'));
  const project = resolve(values.project);
  const linked = Boolean(values.link);
  const skillTargets = [...new Set((values.skills ?? '').split(',').map(s => s.trim()).filter(Boolean))];
  for (const target of skillTargets) {
    if (!Object.hasOwn(SKILL_DIRS, target)) fail('--skills takes ' + Object.keys(SKILL_DIRS).join(',') + ', not ' + target);
  }
  if (skillTargets.length && !linked) fail('--skills needs --link: skills are linked from the practice submodule');
  try {
    const { changes, rootLinked, version } = syncPlan(project, base, rules, kinds, linked, skillTargets);
    if (values['stage-list']) writeStageList(project, changes);
    if (!values.preflight) {
      applyProjection(project, changes);
      console.log('synced ' + version + ' (' + Object.keys(kinds).join(', ') + ') into ' + project + '; review the diff, then commit');
      if (!rootLinked) console.log('next: link @workflow/INDEX.md from ' + ROOT_DOCS.join(' or ') + ' (check fails until it does)');
      // Idempotent; a failure is reported here and fails the check that follows, never reads as installed.
      const hooks = githooks(project, false);
      if (hooks.text) console.log(hooks.text);
    }
  } catch (error) {
    fail(error.message);
  }
} else if (cmd === 'materialize') {
  try {
    materialize(resolve(values.project), values.design);
  } catch (error) {
    fail(error.message);
  }
} else if (cmd === 'legacy-version') {
  // Authenticate the old projection before the Make transaction can restore its gitlink.
  try {
    const project = resolve(values.project);
    const lockPath = join(project, '@workflow', 'practice.lock');
    if (!plainFile(lockPath) || readlinkSync(join(project, '@workflow', 'base')) !== LINK) {
      throw new Error('expected an installed linked Practice');
    }
    need(values['previous-manifest'], 'previous-manifest');
    const lock = JSON.parse(readFileSync(lockPath, 'utf8'));
    if (lock.source !== 'submodule') throw new Error('expected a submodule lock');
    const { version } = installedManifest(project, join(project, '@workflow', 'base'), lock);
    const [major, minor, patch] = version.split('.').map(Number);
    if (major > 3 || (major === 3 && (minor > 4 || (minor === 4 && patch >= 100)))) {
      throw new Error('installed release already uses the transactional updater');
    }
    console.log(version);
  } catch (error) {
    fail(error.message);
  }
} else if (cmd === 'restore-projection') {
  try {
    const project = resolve(values.project);
    restoreProjection(project, transactionPath(project, need(values.transaction, 'transaction')));
  } catch (error) {
    fail(error.message);
  }
} else if (cmd === 'status') {
  const lockFile = join(resolve(values.project), '@workflow', 'practice.lock');
  const lockData = existsSync(lockFile) ? JSON.parse(readFileSync(lockFile, 'utf8')) : {};
  const have = lockData.version ?? null;
  if (lockData.source === 'submodule' && !existsSync(join(resolve(values.project), PRACTICE, 'workflow', 'base', 'manifest.json'))) {
    console.log(`practice: EMPTY: the ${PRACTICE} submodule is not checked out (a fresh clone or worktree): run \`git submodule update --init ${PRACTICE}\``);
    process.exit(0);
  }
  const num = (v) => (/^\d+(\.\d+)*$/.test(v ?? '') ? v.split('.').map(Number) : null);
  if (have && !num(have)) { console.log(`practice: ${have} is a source snapshot, not a release: no release check`); process.exit(0); }
  const src = values.latest ?? LATEST;
  // The caller (Makefile.practice) passes the newest release tag read with git ls-remote: the raw manifest on main
  // is served from a CDN cache and lagged a release by minutes (2026-12-01).
  let latest = values['latest-version'];
  if (!latest) try {
    let text;
    if (/^https?:/.test(src)) {
      const res = await fetch(src, { signal: AbortSignal.timeout(10_000) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      text = await res.text();
    } else text = readFileSync(src, 'utf8');
    latest = JSON.parse(text).version;
  } catch (e) {
    console.log(`practice: SKIPPED (latest release unavailable); have ${have ?? 'none'}`);
    process.exit(0);
  }
  const a = num(have), b = num(latest);
  if (!b) fail('latest practice version is invalid');
  if (a) {
    for (let i = 0; i < Math.max(a.length, b.length); i++) {
      const delta = (a[i] ?? 0) - (b[i] ?? 0);
      if (delta > 0) fail('latest practice version is older than installed version');
      if (delta < 0) break;
    }
  }

  let behind = !a;
  if (a && b) for (let i = 0; i < Math.max(a.length, b.length); i++) if ((a[i] ?? 0) !== (b[i] ?? 0)) { behind = (a[i] ?? 0) < (b[i] ?? 0); break; }
  console.log(behind ? `practice: BEHIND: have ${have ?? 'none'}, latest ${latest}: run \`make practice-update\`` : `practice: current (${have}; latest ${latest})`);
  // Read-only, never fails the status.
  const hooks = githooks(resolve(values.project), true);
  if (hooks.text) console.log(hooks.text);
} else if (cmd === 'check') {
  const project = resolve(values.project);
  const lockFile = join(project, '@workflow', 'practice.lock');
  const manifestFile = join(project, '@workflow', 'base', 'manifest.json');
  if (!existsSync(lockFile)) fail('no @workflow/practice.lock: run sync');
  const lock = JSON.parse(readFileSync(lockFile, 'utf8'));
  const linked = lock.source === 'submodule';
  if (linked && !existsSync(manifestFile)) fail(`the ${PRACTICE} submodule is not checked out: run \`git submodule update --init ${PRACTICE}\``);
  if (!existsSync(manifestFile)) fail('no @workflow/base/manifest.json: run sync');
  const kinds = lock.kinds ?? { [lock.kind]: DEFAULT_RULES };
  const manifest = JSON.parse(readFileSync(manifestFile, 'utf8'));
  const problems = [];
  if (lock.manifest !== sha(manifestFile) || lock.version !== manifest.version) problems.push(`lock ${lock.version} does not match the vendored base ${manifest.version}`);
  if (linked) {
    const link = join(project, '@workflow', 'base');
    if (!lstatSync(link).isSymbolicLink() || readlinkSync(link) !== LINK) problems.push(`@workflow/base must be a link to ${LINK}: run sync`);
    // The submodule sits on the release tag with nothing changed in it. No git (a bare node image): said, not passed.
    try {
      const git = (...a) => execFileSync('git', ['-C', join(project, PRACTICE), ...a], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
      const tags = git('tag', '--points-at', 'HEAD').split('\n');
      if (!tags.includes(`v${manifest.version}`)) problems.push(`${PRACTICE} is not at tag v${manifest.version}: run make practice-update`);
      if (git('status', '--porcelain')) problems.push(`${PRACTICE} has local changes (change it upstream)`);
    } catch { console.log(`practice: no git in this runtime; make practice-check checks the ${PRACTICE} tag on the host`); }
  }
  const want = new Map();
  for (const [key, hash] of Object.entries(manifest.files)) {
    if (key.startsWith('base/')) want.set(join('@workflow', 'base', key.slice(5)), hash);
    for (const [kind, rel] of Object.entries(kinds)) {
      if (key.startsWith(`rules/${kind}/`)) want.set(join(rel, key.slice(`rules/${kind}/`.length)), hash);
    }
  }
  for (const [file, hash] of want) {
    const abs = join(project, file);
    if (!existsSync(abs)) problems.push(`missing ${file}`);
    else if (sha(abs) !== hash) problems.push(`edited ${file} (change it upstream)`);
  }
  const have = walk(join(project, '@workflow', 'base'), (f) => f !== 'manifest.json').map((f) => join('@workflow', 'base', f));
  for (const rel of Object.values(kinds)) {
    if (lstatSync(join(project, rel), { throwIfNoEntry: false })?.isSymbolicLink()) problems.push(`${rel} is a link, not a vendored copy: run sync`);
    have.push(...walk(join(project, rel), isMd).map((f) => join(rel, f)));
  }
  for (const file of have) if (!want.has(file)) problems.push(`extra ${file} (custom work belongs in @workflow/custom or @rules/custom)`);
  for (const t of lock.skills ?? []) {
    const names = [...new Set(Object.keys(manifest.files).filter((k) => /^base\/skills\/[^/]+\/SKILL\.md$/.test(k)).map((k) => k.split('/')[2]))];
    for (const n of names) {
      const p = join(project, SKILL_DIRS[t] ?? '', n);
      const l = lstatSync(p, { throwIfNoEntry: false });
      if (!l) problems.push(`missing skill link ${join(SKILL_DIRS[t] ?? t, n)}: run sync`);
      else if (l.isSymbolicLink() && !existsSync(join(p, 'SKILL.md'))) problems.push(`skill link ${join(SKILL_DIRS[t], n)} does not resolve: run sync`);
    }
  }
  const indexFile = join(project, INDEX);
  if (!existsSync(indexFile) || readFileSync(indexFile, 'utf8') !== projectionIndexText(manifest.version, kinds, linked, manifest.files) ||
      (lock.index && sha(indexFile) !== lock.index)) problems.push(`${INDEX} is missing or edited: run sync`);
  if (!ROOT_DOCS.some((f) => existsSync(join(project, f)) && readFileSync(join(project, f), 'utf8').includes('@workflow/INDEX.md'))) problems.push(`neither ${ROOT_DOCS.join(' nor ')} links @workflow/INDEX.md`);
  // The session-start hook is opt-in, so its absence is a note, not a problem. A project below the git root may carry
  // it at the root, so look upward.
  let hooked = false;
  for (let dir = project; ; dir = dirname(dir)) {
    const s = join(dir, '.claude', 'settings.json');
    if (existsSync(s)) {
      const text = readFileSync(s, 'utf8');
      // Direct, or through a project wrapper script the hook command names (a .sh path relative to that directory).
      // `$CLAUDE_PROJECT_DIR/x.sh` and `${CLAUDE_PROJECT_DIR}/x.sh` are that same directory; quotes do not matter.
      const commands = text.replace(/\$\{?CLAUDE_PROJECT_DIR\}?\//g, '');
      const wrappers = [...commands.matchAll(/[\w./@-]+\.sh/g)].map((m) => join(dir, m[0])).filter((f) => existsSync(f));
      if (text.includes('session-start.sh') || wrappers.some((f) => readFileSync(f, 'utf8').includes('session-start.sh'))) { hooked = true; break; }
    }
    if (existsSync(join(dir, '.git')) || dirname(dir) === dir) break;
  }
  if (!hooked) console.log('practice: note: no .claude/settings.json hook calls session-start.sh (custom-template/README.md, step 2)');
  // Git hooks: broken always fails; missing fails outside CI (a CI clone has no local hooks to run).
  const hooks = githooks(project, true);
  if (hooks.text) console.log(hooks.text);
  if (hooks.state === 'broken' || (hooks.state === 'missing' && !process.env.CI)) {
    problems.push(`git hooks ${hooks.state}: run make practice-update (or sh @workflow/base/githooks/install.sh)`);
  }
  // The update tools keep solver caches and receipts under .cache (framework-finish, Makefile.practice): it must be
  // ignored, or a receipt or a cached package lands in a commit. Only where git runs; a dev image has none.
  if (spawnSync('git', ['-C', project, 'rev-parse', '--git-dir'], { stdio: 'ignore' }).status === 0 &&
      spawnSync('git', ['-C', project, 'check-ignore', '-q', '--no-index', '.cache/framework-update/receipt.json'], { stdio: 'ignore' }).status !== 0) {
    problems.push('.cache is not ignored: add /.cache/ to the project .gitignore (update receipts and solver caches live there)');
  }
  relinkNote(project);
  if (problems.length) fail(`${problems.length} problem(s)\n  ${problems.join('\n  ')}`);
  console.log(`practice ${manifest.version} (${Object.keys(kinds).join(', ')}): ${want.size} files match`);
} else if (cmd === 'relink') {
  const project = resolve(values.project);
  const stale = staleMentions(project, join(project, '@workflow', 'base'), values.files);
  if (stale === null) fail('relink: cannot list the project files: give --files <git ls-files -z output> or run where git is');
  for (const [f, text] of stale) {
    if (!values.check) writeFileSync(join(project, f), text);
    console.log((values.check ? 'stale ' : 'relinked ') + f);
  }
  console.log(`practice relink: ${stale.length} file(s)${values.check ? ' to rewrite' : ' rewritten; review the diff'}`);
  if (values.check && stale.length) process.exit(1);
} else {
  console.log('usage: practice.mjs manifest|sync|materialize|check|status|relink (see the header of this file)');
  process.exit(cmd ? 2 : 0);
}
