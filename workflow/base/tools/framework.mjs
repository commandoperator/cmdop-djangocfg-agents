/** Read and align the consuming project's framework pins. No dependencies; Node >=22. */
import { existsSync, readFileSync, readdirSync, realpathSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';

const STABLE = /^\d+\.\d+\.\d+$/;
const SPEC = /^([~^]?)(\d+\.\d+\.\d+)$/;
const GROUPS = ['dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'];
const CORE = new Set(['analytics','api','devtools','eslint-config','i18n','layouts','nextjs','payments','realtime','typescript-config','ui-core'].map(n => '@djangocfg/' + n));
const json = path => JSON.parse(readFileSync(path, 'utf8'));
function stable(v) { if (typeof v !== 'string' || !STABLE.test(v)) throw new Error('unsupported release version'); return v; }
export function compare(a,b) { const x=stable(a).split('.').map(Number),y=stable(b).split('.').map(Number); return (x[0]-y[0]) || (x[1]-y[1]) || (x[2]-y[2]); }

export function pythonPin(path, {retain=false}={}) {
  const text=readFileSync(path,'utf8');
  const versions=new Set();
  let records=0;
  // uv's top-level [[package]] records, not dependency-name occurrences.
  for (const record of text.split(/^\[\[package\]\]\s*$/m).slice(1)) {
    const head=record.split(/^\[/m)[0];
    if (/^name\s*=\s*["']django-cfg["']\s*$/m.test(head)) {
      const v=head.match(/^version\s*=\s*["']([^"']+)["']\s*$/m)?.[1];
      versions.add(stable(v));
      records++;
      if (retain && !/^source\s*=\s*\{\s*registry\s*=\s*["']https:\/\/[^"']+["']\s*\}\s*$/m.test(head)) {
        throw new Error('keep-python requires a locked HTTPS registry package, not local source');
      }
    }
  }
  if (versions.size>1 || (retain && records!==1)) throw new Error('ambiguous or missing django-cfg pins in uv.lock');
  return [...versions][0] ?? null;
}

/** The `packages:` globs of pnpm-workspace.yaml (include and `!` exclude), or null without the file. Only that one
 * list is read: a block sequence of plain or quoted scalars, or a flow sequence on the key's line. */
export function workspaceGlobs(root) {
  const file=join(root,'pnpm-workspace.yaml');
  if (!existsSync(file)) return null;
  const lines=readFileSync(file,'utf8').split(/\r?\n/);
  const unquote=s=>s.trim().replace(/\s+#.*$/,'').replace(/^(['"])(.*)\1$/,'$2');
  const globs=[];
  for (let i=0;i<lines.length;i++) {
    const key=/^packages\s*:\s*(.*)$/.exec(lines[i]);
    if (!key) continue;
    const rest=key[1].replace(/\s+#.*$/,'').trim();
    if (rest.startsWith('[')) {
      for (const item of rest.replace(/^\[|\]$/g,'').split(',')) if (unquote(item)) globs.push(unquote(item));
      break;
    }
    for (let j=i+1;j<lines.length;j++) {
      if (/^\s*(#.*)?$/.test(lines[j])) continue;
      const item=/^\s+-\s+(.+)$/.exec(lines[j]);
      if (!item) break;
      globs.push(unquote(item[1]));
    }
    break;
  }
  return globs;
}

function globRegex(glob) {
  const clean=glob.replace(/^\.\//,'').replace(/\/+$/,'');
  let re='';
  for (let i=0;i<clean.length;i++) {
    const c=clean[i];
    if (c==='*' && clean[i+1]==='*') { re+= clean[i+2]==='/' ? '(?:.*/)?' : '.*'; i+= clean[i+2]==='/' ? 2 : 1; }
    else if (c==='*') re+='[^/]*';
    else if (c==='?') re+='[^/]';
    else re+=c.replace(/[.+^${}()|[\]\\]/g,'\\$&');
  }
  return new RegExp('^'+re+'$');
}

function manifests(root) {
  if (!root || !existsSync(join(root,'package.json'))) return [];
  const result=[join(root,'package.json')];
  const globs=workspaceGlobs(root);
  if (globs) {
    // pnpm's own member set: an excluded package (a submodule with its own lock) is never aligned or verified.
    const include=globs.filter(g=>!g.startsWith('!')).map(globRegex);
    const exclude=globs.filter(g=>g.startsWith('!')).map(g=>globRegex(g.slice(1)));
    const walk=(dir,depth)=>{
      for (const item of readdirSync(join(root,dir),{withFileTypes:true})) {
        if (!item.isDirectory() || /^\./.test(item.name) || item.name==='node_modules') continue;
        const rel=dir ? dir+'/'+item.name : item.name;
        if (existsSync(join(root,rel,'package.json')) && include.some(r=>r.test(rel)) && !exclude.some(r=>r.test(rel))) result.push(join(root,rel,'package.json'));
        if (depth<6) walk(rel,depth+1);
      }
    };
    walk('',1);
    return [...new Set(result)].sort();
  }
  // No workspace file: the canonical project layout, root and member manifests. Walk
  // only the member trees, never node_modules, dot dirs, source or archives.
  for (const group of ['apps','packages','widgets']) {
    const path=join(root,group);
    if (!existsSync(path)) continue;
    for (const item of readdirSync(path,{withFileTypes:true})) {
      if (item.isDirectory() && !/^[.@]/.test(item.name) && existsSync(join(path,item.name,'package.json'))) result.push(join(path,item.name,'package.json'));
    }
  }
  return result.sort();
}

export function readPins(project, pyDir, feDir) {
  const py=pyDir ? resolve(project,pyDir) : null, fe=feDir ? resolve(project,feDir) : null;
  const python=py && existsSync(join(py,'uv.lock')) ? pythonPin(join(py,'uv.lock')) : null;
  if (py && !existsSync(join(py,'uv.lock')) && existsSync(join(py,'pyproject.toml')) && /["']django-cfg(?:[\[<>=~!;"'])/i.test(readFileSync(join(py,'pyproject.toml'),'utf8'))) throw new Error('missing uv.lock for declared django-cfg');
  const declarations=[];
  for (const path of manifests(fe)) {
    const doc=json(path);
    for (const group of GROUPS) for (const [name,spec] of Object.entries(doc[group] ?? {})) {
      if (!name.startsWith('@djangocfg/') || (typeof spec==='string' && spec.startsWith('workspace:'))) continue;
      if (!/^@djangocfg\/[a-z0-9-]+$/.test(name)) throw new Error('invalid framework package name');
      const match=SPEC.exec(spec);
      if (!match) throw new Error('non-numeric framework pin: '+name);
      declarations.push({ path, group, name, spec, version:match[2] });
    }
  }
  return { python, declarations, py, fe };
}

export async function readRegistry(url) {
  const r=await fetch(url,{headers:{accept:'application/json','cache-control':'no-cache'},signal:AbortSignal.timeout(5000),redirect:'error'});
  if (!r.ok) throw new Error('registry unavailable');
  return r.json();
}

// The django-cfg release this practice was published with; '' in the framework's own source, which has no manifest.
export function practiceFloor(path=join(fileURLToPath(new URL('..',import.meta.url)),'manifest.json')) {
  if (!existsSync(path)) return '';
  const version=JSON.parse(readFileSync(path,'utf8')).django_cfg;
  return version===undefined ? '' : stable(version);
}

// PyPI's list is served from caches for up to 15 minutes, whatever the request asks for. The practice comes from git at
// once, so a list older than the release it names is a stale copy: ask for that release itself, never settle for less.
async function pythonTarget(read, floor) {
  const d=await read('https://pypi.org/pypi/django-cfg/json');
  if (d.info?.name?.toLowerCase().replaceAll('_','-')!=='django-cfg' || !d.urls?.some(f=>!f.yanked)) throw new Error('invalid or yanked Python release');
  const listed=stable(d.info.version);
  if (!floor || compare(listed,floor)>=0) return listed;
  let named;
  try { named=await read('https://pypi.org/pypi/django-cfg/'+floor+'/json'); }
  catch (error) { throw new Error(`the practice names django-cfg ${floor}, PyPI's list still shows ${listed} and ${floor} cannot be read (${error.message}): run it again in a few minutes`); }
  if (named.info?.version!==floor || !named.urls?.length) throw new Error(`the practice names django-cfg ${floor}, and PyPI does not serve it yet: run it again in a few minutes`);
  return named.urls.some(f=>!f.yanked) ? floor : listed; // a withdrawn release: what the list shows is right
}

export async function targets(pins, {read=readRegistry, keepNpm=false, keepPython=false, floor=practiceFloor()}={}) {
  const names=[...new Set(pins.declarations.map(d=>d.name))].sort();
  const tasks=[];
  if (keepPython) {
    if (!pins.py || !pins.python || pythonPin(join(pins.py,'uv.lock'),{retain:true})!==pins.python) {
      throw new Error('keep-python requires an exact existing django-cfg registry lock');
    }
    tasks.push(Promise.resolve(['django-cfg',stable(pins.python)]));
  } else if (pins.python) tasks.push(pythonTarget(read,floor).then(version=>['django-cfg',version]));
  const registryNames=names.some(n=>CORE.has(n)) ? [...new Set([...names,...CORE])] : names;
  if (!keepNpm) for (const name of registryNames) tasks.push((async()=>{
    const d=await read('https://registry.npmjs.org/'+encodeURIComponent(name)+'/latest');
    if (d.name!==name) throw new Error('registry identity mismatch');
    return [name,stable(d.version)];
  })());
  const selected=Object.fromEntries(await Promise.all(tasks));
  // A synchronized core release can appear in the registry piecemeal.
  // Never resolve a mixed core line. Independent widgets keep their own versions.
  const core=[...new Set(registryNames.filter(n=>CORE.has(n)).map(n=>selected[n]).filter(Boolean))];
  if (core.length>1) throw new Error('synchronized npm core release not fully visible');
  if (keepNpm) for (const name of names) {
    const v=[...new Set(pins.declarations.filter(d=>d.name===name).map(d=>d.version))];
    if (v.length!==1) throw new Error('mixed retained pins: '+name);
    selected[name]=v[0];
  }
  return selected;
}

// Only our reviewed first-party package families use this short floor.
// Do not modify a project's third-party package-manager age policy.
export const FIRST_PARTY_PUBLICATION_AGE_MS = 5 * 60 * 1000;

function publishedTime(value, now) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$/.test(value)) {
    throw new Error('missing exact publication time');
  }
  const time=Date.parse(value);
  if (!Number.isFinite(time) || time>now) throw new Error('invalid or future publication time');
  if (now-time<FIRST_PARTY_PUBLICATION_AGE_MS) throw new Error('first-party publication age hold until '+new Date(time+FIRST_PARTY_PUBLICATION_AGE_MS).toISOString());
  return time;
}

function artifactUrl(value, host) {
  const u=new URL(value);
  if (u.protocol!=='https:' || u.hostname!==host || u.port || u.username || u.password || u.hash || u.search) {
    throw new Error('unexpected registry artifact URL');
  }
  return u.href;
}

function npmArtifact(doc, name, version) {
  if (doc?.name!==name || doc?.version!==version ||
      typeof doc.dist?.integrity!=='string' || !/^sha512-[A-Za-z0-9+/]{86}==$/.test(doc.dist.integrity)) {
    throw new Error('invalid exact npm artifact identity: '+name);
  }
  return {integrity:doc.dist.integrity,url:artifactUrl(doc.dist.tarball,'registry.npmjs.org')};
}

export async function artifactReachable(url, {fetchImpl=fetch}={}) {
  const r=await fetchImpl(url,{method:'HEAD',redirect:'error',headers:{'cache-control':'no-cache'},signal:AbortSignal.timeout(10_000)});
  const size=r.headers.get('content-length');
  const type=r.headers.get('content-type')?.split(';')[0].trim().toLowerCase();
  // npm serves exact tarballs over HTTP/2 without Content-Length.
  // HEAD proves reachability only; frozen install verifies actual bytes.
  if (r.status!==200 || !['application/octet-stream','binary/octet-stream','application/gzip','application/x-gzip','application/x-tar','application/zip'].includes(type)
      || (size!==null && (!/^\d+$/.test(size) || !Number.isSafeInteger(Number(size)) || Number(size)<=0))) {
    throw new Error('registry artifact unavailable');
  }
}

// Read-only admission of an exact changed first-party graph. Full packument
// supplies npm's per-version publication timestamp; the exact version endpoint
// must agree with its digest and tarball. Already aligned families do not
// acquire a new artificial age hold on every status/update check.
export async function admitPublication(pins, selected, {read=readRegistry,reachable=artifactReachable,now=Date.now(),keepNpm=false}={}) {
  validatePlan(pins,selected);
  const pythonChanged=Boolean(pins.python && selected['django-cfg']!==pins.python);
  const npmChanged=!keepNpm && pins.declarations.some(d=>selected[d.name]!==d.version);
  const jobs=[];
  if (pythonChanged) jobs.push(async()=>{
    const version=stable(selected['django-cfg']);
    const d=await read('https://pypi.org/pypi/django-cfg/'+version+'/json');
    if (d.info?.name?.toLowerCase().replaceAll('_','-')!=='django-cfg' || d.info.version!==version ||
        !Array.isArray(d.urls) || d.urls.length!==2) throw new Error('invalid exact Python release');
    const kinds=new Set(),files=[];
    for(const file of d.urls) {
      if (file.yanked!==false || !['bdist_wheel','sdist'].includes(file.packagetype) ||
          kinds.has(file.packagetype) || !/^[a-f0-9]{64}$/.test(file.digests?.sha256??'') ||
          (file.packagetype==='bdist_wheel' && file.filename!=='django_cfg-'+version+'-py3-none-any.whl') ||
          (file.packagetype==='sdist' && file.filename!=='django_cfg-'+version+'.tar.gz')) throw new Error('invalid Python artifact');
      kinds.add(file.packagetype);
      const published=publishedTime(file.upload_time_iso_8601,now);
      const url=artifactUrl(file.url,'files.pythonhosted.org');
      await reachable(url);
      files.push({filename:file.filename,sha256:file.digests.sha256,published,url});
    }
    return {name:'django-cfg',version,files};
  });
  if(npmChanged) {
    const names=new Set(pins.declarations.map(d=>d.name));
    if([...names].some(n=>CORE.has(n))) for(const n of CORE) names.add(n);
    const coreVersions=new Set([...names].filter(n=>CORE.has(n)).map(n=>stable(selected[n])));
    if(coreVersions.size>1) throw new Error('mixed synchronized npm core');
    for(const name of [...names].sort()) jobs.push(async()=>{
      if (!/^@djangocfg\/[a-z0-9-]+$/.test(name)) throw new Error('invalid framework package name');
      const version=stable(selected[name]),url='https://registry.npmjs.org/'+encodeURIComponent(name);
      const [packument,exact]=await Promise.all([read(url),read(url+'/'+version)]);
      if(packument.name!==name) throw new Error('registry identity mismatch');
      const a=npmArtifact(packument.versions?.[version],name,version),b=npmArtifact(exact,name,version);
      if(a.integrity!==b.integrity||a.url!==b.url) throw new Error('changed npm artifact: '+name);
      const published=publishedTime(packument.time?.[version],now);
      await reachable(a.url);
      return {name,version,published,...a};
    });
  }
  // At most four full packuments in flight; no persistent cache or retry
  // storm. A missing/unknown artifact stops the update.
  const evidence=[];
  for(let i=0;i<jobs.length;i+=4) evidence.push(...await Promise.all(jobs.slice(i,i+4).map(job=>job())));
  return evidence;
}

export function statusLine(pins, selected) {
  const behind=[];
  if (pins.python && compare(pins.python,selected['django-cfg'])<0) behind.push('django-cfg '+pins.python+'→'+selected['django-cfg']);
  const core=new Set();
  for (const d of pins.declarations) if (compare(d.version,selected[d.name])<0) {
    if (CORE.has(d.name)) core.add(d.version+'→'+selected[d.name]);
    else behind.push(d.name+' '+d.version+'→'+selected[d.name]);
  }
  if (core.size) behind.splice(pins.python && behind[0]?.startsWith('django-cfg ')?1:0,0,'@djangocfg '+[...core].sort().join('/'));
  if (behind.length) return 'framework: BEHIND '+[...new Set(behind)].join(', ')+': run make update';
  if ((pins.python && compare(pins.python,selected['django-cfg'])>0) || pins.declarations.some(d=>compare(d.version,selected[d.name])>0)) return 'framework: AHEAD (review registry rollback; no automatic downgrade)';
  return 'framework: current (registry checked)';
}

export function checkPnpmVersion(pins, installed) {
  const manager=json(join(pins.fe,'package.json')).packageManager;
  if (!STABLE.test(installed)) throw new Error('pnpm version is not a stable numeric version');
  if (manager !== undefined) {
    const pin=/^pnpm@(\d+\.\d+\.\d+)(?:\+[^\s]+)?$/.exec(manager);
    if (!pin || pin[1]!==installed) throw new Error('pnpm toolchain does not match packageManager: use the pinned project command');
  }
}

export function validatePlan(pins, selected) {
  if (pins.python && compare(selected['django-cfg'],pins.python)<0) throw new Error('refusing Python downgrade; review registry rollback explicitly');
  for (const d of pins.declarations) if (compare(selected[d.name],d.version)<0) throw new Error('refusing npm downgrade: '+d.name);
}

export function alignNpm(pins,selected) {
  validatePlan(pins,selected);
  const files=new Map();
  for (const d of pins.declarations) {
    if (!files.has(d.path)) files.set(d.path,json(d.path));
    files.get(d.path)[d.group][d.name]=SPEC.exec(d.spec)[1]+selected[d.name];
  }
  for (const [path,doc] of files) {
    const before=json(path);
    if (JSON.stringify(before)!==JSON.stringify(doc)) writeFileSync(path,JSON.stringify(doc,null,2)+'\n');
  }
}

function verifyImporterPins(pins, selected, text) {
  // pnpm 9+ puts exact declared dependencies under an importer for
  // every workspace member. Old package keys alone can look correct
  // while a stale importer still resolves an earlier version at runtime.
  const manager = json(join(pins.fe, 'package.json')).packageManager;
  const managerVersion = /^pnpm@(\d+)\./.exec(manager ?? '');
  const importersPresent = /^importers:[ \t]*$/m.test(text);
  if (!importersPresent) {
    if (managerVersion && Number(managerVersion[1]) >= 9) {
      throw new Error('pnpm lock importer entries missing for pinned pnpm 9+ workspace');
    }
    return; // Old minimal single-package lock test fixtures.
  }
  const found = new Map();
  let inImporters = false;
  let member = null, group = null, dependency = null;
  const unquote = value => value?.replace(/^['"]|['"]$/g, '');
  // pnpm can include nested peer suffixes such as
  // 2.1.689(react@19(@types/react@19)); only its numeric identity
  // is the installed package version, and the suffix must be closed.
  const exactBaseVersion = value => {
    const match = /^(\d+\.\d+\.\d+)(.*)$/.exec(value ?? '');
    if (!match || (match[2] && (!match[2].startsWith('(') || !match[2].endsWith(')')))) return null;
    return match[1];
  };
  for (const line of text.split(/\r?\n/)) {
    if (/^importers:[ \t]*$/.test(line)) {
      inImporters = true; member = group = dependency = null;
      continue;
    }
    if (/^[^ \t#]/.test(line)) {
      inImporters = false;
      member = group = dependency = null;
    }
    if (!inImporters) continue;
    const item = line.match(/^  (['"]?[^\s:'"]+['"]?):[ \t]*$/);
    if (item) {
      member = unquote(item[1]);
      group = dependency = null;
      continue;
    }
    const section = line.match(/^    (dependencies|devDependencies|peerDependencies|optionalDependencies):[ \t]*$/);
    if (section) { group = section[1]; dependency = null; continue; }
    const pkg = line.match(/^      (['"]?(@djangocfg\/[a-z0-9-]+)['"]?):[ \t]*$/);
    if (pkg && member && group) {
      dependency = pkg[2];
      const id = [member, group, dependency].join('\0');
      if (found.has(id)) throw new Error('duplicate pnpm importer: ' + member + '/' + dependency);
      found.set(id, {});
      continue;
    }
    const field = line.match(/^        (specifier|version):[ \t]*(.+?)[ \t]*$/);
    if (field && member && group && dependency) {
      const id = [member, group, dependency].join('\0');
      const current = found.get(id);
      if (current) {
        if (current[field[1]] !== undefined) throw new Error('duplicate pnpm importer ' + field[1]);
        current[field[1]] = unquote(field[2]);
      }
      continue;
    }
    if (/^      [^ \t#]/.test(line) && !pkg) dependency = null;
  }
  const declarations = new Map();
  for (const d of pins.declarations) {
    const member = relative(pins.fe, dirname(d.path)).replaceAll('\\', '/') || '.';
    const id = [member, d.group, d.name].join('\0');
    if (declarations.has(id)) throw new Error('duplicate declared importer: ' + d.name);
    declarations.set(id, d);
  }
  // With autoInstallPeers=true, pnpm 9 may install a peer-only framework
  // declaration as an importer *dependency*. This is not an independent
  // manifest dependency. Permit exactly that alias, for the same member/name,
  // only when no other direct/dev/optional manifest group owns the package.
  const peerAliases = new Map();
  const manifests = new Map();
  for (const [id, d] of declarations) {
    if (d.group !== 'peerDependencies') continue;
    if (!manifests.has(d.path)) manifests.set(d.path, json(d.path));
    const manifest = manifests.get(d.path);
    if (GROUPS.some(g => g !== 'peerDependencies' && Object.hasOwn(manifest[g] ?? {}, d.name))) continue;
    const [member] = id.split('\0');
    const alias = [member, 'dependencies', d.name].join('\0');
    peerAliases.set(alias, id);
  }
  for (const [id, d] of declarations) {
    const [member] = id.split('\0');
    const alias = [member, 'dependencies', d.name].join('\0');
    const installedPeer = peerAliases.get(alias) === id ? found.get(alias) : null;
    const declared = found.get(id);
    if (declared && installedPeer) {
      throw new Error('pnpm lock ambiguous peer importer: ' + member + '/' + d.name);
    }
    const locked = declared ?? installedPeer;
    // Pure peers may be absent from the lock importer, but if pnpm installs
    // them, the actual specifier AND resolved package must match exactly.
    if (!locked && d.group === 'peerDependencies') continue;
    if (!locked) throw new Error('pnpm lock missing importer for ' + member + '/' + d.name);
    const version = exactBaseVersion(locked.version);
    if (locked.specifier !== d.spec || version !== selected[d.name]) {
      throw new Error('pnpm lock importer mismatch: ' + member + '/' + d.name);
    }
  }
  for (const [key, locked] of found) {
    const [, , name] = key.split('\0');
    if (selected[name] && !declarations.has(key) && !peerAliases.has(key)) {
      throw new Error('pnpm lock has an unowned importer pin: ' + name);
    }
    // Packages may be aligned while an importer resolves a stale copy.
    if (selected[name] && locked.version &&
        exactBaseVersion(locked.version) !== selected[name]) {
      throw new Error('pnpm lock importer retains stale framework pin: ' + name);
    }
  }
}

export function verifyLocks(pins,selected) {
  if ((pins.python || selected['django-cfg']) && pins.python!==selected['django-cfg']) throw new Error('uv.lock does not match selected django-cfg');
  for (const d of pins.declarations) if (d.version!==selected[d.name]) throw new Error('manifest does not match selected version: '+d.name);
  if (!pins.declarations.length) return;
  const text=readFileSync(join(pins.fe,'pnpm-lock.yaml'),'utf8');
  // pnpm 9 packages keys, excluding peer-suffixed snapshots. Check
  // the package graph AND per-member importer resolutions separately.
  const locked=new Map();
  // pnpm 12 can prefix a package-manager lock document before the workspace
  // document. Inspect every top-level packages section, never snapshots.
  let inPackages=false;
  for (const line of text.split(/\r?\n/)) {
    if (/^packages:[ \t]*$/.test(line)) { inPackages=true; continue; }
    if (/^[^ \t#]/.test(line)) inPackages=false;
    if (!inPackages) continue;
    const m=line.match(/^  ['"]?(@djangocfg\/[a-z0-9-]+)@(\d+\.\d+\.\d+)['"]?:[ \t]*$/);
    if (!m) continue;
    if (!locked.has(m[1])) locked.set(m[1],new Set());
    locked.get(m[1]).add(m[2]);
  }
  // Also reject stale transitive copies of the synchronized core packages.
  for (const [name,found] of locked) if (selected[name] && (found.size!==1 || !found.has(selected[name]))) throw new Error('pnpm lock is not aligned: '+name);
  for (const d of pins.declarations) {
    const found=locked.get(d.name);
    if (found?.size!==1 || !found.has(selected[d.name])) throw new Error('pnpm lock is not aligned: '+d.name);
  }
  verifyImporterPins(pins, selected, text);
}

// Generator pins shipped with the practice: which Orval the django-cfg generator expects, by the django-cfg
// release that introduced it. A project's frontend must lock exactly that Orval (no drift into a commit).
export function generatorPins(path=join(fileURLToPath(new URL('.',import.meta.url)),'generator-pins.json')) {
  const table=json(path);
  for (const tool of Object.keys(table)) {
    if (!Array.isArray(table[tool]) || !table[tool].length) throw new Error('invalid generator pin table: '+tool);
    for (const row of table[tool]) { stable(row.django_cfg); stable(row.version); }
  }
  return table;
}

export function generatorPin(table, tool, djangoCfg) {
  const rows=[...table[tool]].sort((a,b)=>compare(a.django_cfg,b.django_cfg));
  if (!djangoCfg) return rows.at(-1).version;
  let pin=null;
  for (const row of rows) if (compare(row.django_cfg,djangoCfg)<=0) pin=row.version;
  return pin;
}

function lockedOrval(text) {
  // Top-level packages sections only (pnpm 9+; pnpm 12 may prefix a package-manager document), as verifyLocks does.
  const found=new Set();
  let inPackages=false;
  for (const line of text.split(/\r?\n/)) {
    if (/^packages:[ \t]*$/.test(line)) { inPackages=true; continue; }
    if (/^[^ \t#]/.test(line)) inPackages=false;
    if (!inPackages) continue;
    const m=line.match(/^  ['"]?orval@([^'"():\s]+)/);
    if (m) found.add(m[1]);
  }
  return found;
}

export function verifyGenerator(pins, {table=generatorPins(), djangoCfg=pins.python}={}) {
  if (!pins.fe || !existsSync(join(pins.fe,'package.json'))) return null;
  const pin=generatorPin(table,'orval',djangoCfg);
  const declared=[];
  for (const path of manifests(pins.fe)) {
    const doc=json(path);
    for (const group of GROUPS) if (doc[group]?.orval!==undefined) declared.push({path,spec:doc[group].orval});
  }
  const lock=join(pins.fe,'pnpm-lock.yaml');
  const locked=existsSync(lock) ? lockedOrval(readFileSync(lock,'utf8')) : new Set();
  if (!declared.length && !locked.size) return null;
  if (!pin) throw new Error('no generator Orval pin for django-cfg '+djangoCfg);
  for (const d of declared) if (d.spec!==pin) throw new Error('orval must be pinned exactly to '+pin+' (the django-cfg generator pin), found "'+d.spec+'" in '+d.path);
  for (const v of locked) if (v!==pin) throw new Error('pnpm lock has orval '+v+'; the django-cfg generator pins '+pin+': set "orval": "'+pin+'" and relock');
  return pin;
}


// Read-only freshness observation reuses the updater's actual lock checks.
// It does not replace artifact admission, frozen install, or runtime gates.
const PRACTICE_REPO = 'https://github.com/commandoperator/cmdop-djangocfg-agents.git';
const sha256 = value => createHash('sha256').update(value).digest('hex');
const identity = (version, metadata) => ({version, identity:sha256(JSON.stringify(metadata))});

function frozenTargets(pins) {
  const selected={};
  if(pins.python) {
    if(pythonPin(join(pins.py,'uv.lock'),{retain:true})!==pins.python) throw new Error('not a frozen registry Python pin');
    selected['django-cfg']=pins.python;
  }
  for(const d of pins.declarations) {
    if(selected[d.name] && selected[d.name]!==d.version) throw new Error('mixed frozen npm versions');
    selected[d.name]=d.version;
  }
  const core=new Set(Object.entries(selected).filter(([name])=>CORE.has(name)).map(([,version])=>version));
  if(core.size>1) throw new Error('mixed frozen core versions');
  if(core.size===1) for(const name of CORE) selected[name]=[...core][0];
  verifyLocks(pins,selected);
  verifyGenerator(pins);
  return selected;
}

function pythonIdentity(doc, version) {
  if(doc?.info?.name?.toLowerCase().replaceAll('_','-')!=='django-cfg' ||
      doc.info.version!==version || !Array.isArray(doc.urls) || doc.urls.length!==2) throw new Error('invalid Python release identity');
  const files=doc.urls.map(f=>{
    const suffix=f.packagetype==='bdist_wheel'?'-py3-none-any.whl':f.packagetype==='sdist'?'.tar.gz':null;
    if(!suffix || f.filename!=='django_cfg-'+version+suffix ||
        f.yanked!==false || !/^[a-f0-9]{64}$/.test(f.digests?.sha256??'')) throw new Error('unknown or yanked Python artifact');
    return {filename:f.filename,sha256:f.digests.sha256,url:artifactUrl(f.url,'files.pythonhosted.org')};
  }).sort((a,b)=>a.filename.localeCompare(b.filename));
  if(new Set(files.map(f=>f.filename)).size!==2) throw new Error('incomplete Python release identity');
  return identity(version,files);
}

function livePracticeTags() {
  const text=execFileSync('git',['-c','credential.helper=','ls-remote','--tags',PRACTICE_REPO,'refs/tags/v*'],{
    encoding:'utf8',timeout:10000,maxBuffer:1024*1024,
    env:{...process.env,GIT_TERMINAL_PROMPT:'0'},stdio:['ignore','pipe','ignore'],
  });
  const tags=new Map(), peeled=new Map();
  for(const line of text.trim().split('\n')) {
    const m=/^([a-f0-9]{40})\s+refs\/tags\/v(\d+\.\d+\.\d+)(\^\{\})?$/.exec(line);
    if(m) (m[3]?peeled:tags).set(m[2],m[1]);
  }
  for(const [version,commit] of peeled) if(tags.has(version)) tags.set(version,commit);
  if(!tags.size) throw new Error('no public stable Practice tags');
  return tags;
}

async function livePracticeManifest(commit) {
  if(!/^[a-f0-9]{40}$/.test(commit)) throw new Error('invalid Practice commit');
  const response=await fetch('https://raw.githubusercontent.com/commandoperator/cmdop-djangocfg-agents/'+commit+'/workflow/base/manifest.json',{
    headers:{'cache-control':'no-cache'},redirect:'error',signal:AbortSignal.timeout(5000),
  });
  if(!response.ok) throw new Error('Practice manifest unavailable');
  const bytes=Buffer.from(await response.arrayBuffer());
  if(bytes.length>1024*1024) throw new Error('oversized Practice manifest');
  return bytes;
}

async function practiceIdentities(project,{tags,manifest}) {
  const lock=json(join(project,'@workflow','practice.lock'));
  const version=stable(lock.version);
  const installed=readFileSync(join(project,'@workflow','base','manifest.json'));
  if(sha256(installed)!==lock.manifest || JSON.parse(installed).version!==version) throw new Error('installed Practice manifest differs from lock');
  const refs=tags();
  const latest=[...refs.keys()].map(stable).sort(compare).at(-1);
  if(!latest || !refs.has(version)) throw new Error('installed Practice tag unavailable');
  async function one(v) {
    const commit=refs.get(v);
    if(!/^[a-f0-9]{40}$/.test(commit??'')) throw new Error('invalid Practice tag identity');
    const raw=await manifest(commit);
    const doc=JSON.parse(raw);
    if(doc.version!==v || !doc.files || typeof doc.files!=='object') throw new Error('Practice manifest identity mismatch');
    if(v===version && sha256(raw)!==lock.manifest) throw new Error('installed Practice is not the official tag manifest');
    return identity(v,{commit,manifest:sha256(raw)});
  }
  const pinned=await one(version);
  return {pinned,latest:latest===version?pinned:await one(latest)};
}

export async function releaseFreshness(project,pins,{read=readRegistry,tags=livePracticeTags,manifest=livePracticeManifest,now=Date.now}={}) {
  const started=now();
  const selected=frozenTargets(pins);
  const documents=new Map();
  const cached=url=>{
    if(!documents.has(url)) documents.set(url,Promise.resolve().then(()=>read(url)));
    return documents.get(url);
  };
  const latestVersions=await targets(pins,{read:cached});
  const pinned={}, latest={};
  if(JSON.stringify(Object.keys(selected).sort())!==JSON.stringify(Object.keys(latestVersions).sort())) throw new Error('release family coverage differs');
  const jobs=Object.keys(selected).sort().map(name=>async()=>{
    const old=selected[name], fresh=latestVersions[name];
    const base=name==='django-cfg'?'https://pypi.org/pypi/django-cfg':'https://registry.npmjs.org/'+encodeURIComponent(name);
    const latestUrl=name==='django-cfg'?base+'/json':base+'/latest';
    const exactUrl=v=>name==='django-cfg'?base+'/'+v+'/json':base+'/'+v;
    const readIdentity=(doc,v)=>name==='django-cfg'?pythonIdentity(doc,v):identity(v,npmArtifact(doc,name,v));
    latest[name]=readIdentity(await cached(latestUrl),fresh);
    pinned[name]=readIdentity(await cached(exactUrl(old)),old);
  });
  for(let i=0;i<jobs.length;i+=4) await Promise.all(jobs.slice(i,i+4).map(job=>job()));
  const practice=await practiceIdentities(project,{tags,manifest});
  pinned.practice=practice.pinned;
  latest.practice=practice.latest;
  return {schema:1,started_at:new Date(started).toISOString(),observed_at:new Date(now()).toISOString(),pinned,latest};
}

async function main() {
  const {positionals:[cmd],values}=parseArgs({allowPositionals:true,options:{project:{type:'string',default:'.'},'py-dir':{type:'string',default:'.'},'fe-dir':{type:'string',default:'.'},'keep-npm':{type:'boolean'},'keep-python':{type:'boolean'},plan:{type:'string'},'tool-version':{type:'string'}}});
  try {
    const pins=readPins(resolve(values.project),values['py-dir'],values['fe-dir']);
    if (cmd==='freshness') { console.log(JSON.stringify(await releaseFreshness(resolve(values.project),pins))); return; }
    if (cmd==='status') {
      if (!pins.python && !pins.declarations.length) { console.log('framework: SKIPPED (no framework pins)'); return; }
      console.log(statusLine(pins,await targets(pins))); return;
    }
    if (cmd==='plan') {
      if (pins.py && !existsSync(join(pins.py,'uv.lock'))) throw new Error('configured Python lock is missing; use a full checkout or set PY_DIR empty');
      if (pins.fe && !existsSync(join(pins.fe,'package.json'))) throw new Error('configured frontend manifest is missing; use a full checkout or set FE_DIR empty');
      const selected=await targets(pins,{keepNpm:values['keep-npm'],keepPython:values['keep-python']});validatePlan(pins,selected);
      if(values['keep-python']) console.error('framework: retaining exact locked django-cfg '+selected['django-cfg']+'; installed verification remains required');
      const evidence=await admitPublication(pins,selected,{keepNpm:values['keep-npm']});
      if(evidence.length) console.error('framework: first-party publication eligible '+JSON.stringify(evidence));
      console.log(JSON.stringify(selected));return; }
    if (cmd==='check-pnpm-version') { checkPnpmVersion(pins,values['tool-version']??''); return; }
    const selected=JSON.parse(values.plan??'{}');
    if (cmd==='align-npm') alignNpm(pins,selected);
    else if (cmd==='verify-locks') {verifyLocks(pins,selected);const o=verifyGenerator(pins,{djangoCfg:selected['django-cfg']??pins.python});console.log('framework: lock versions verified'+(o?'; orval '+o:''));}
    else if (cmd==='verify-generator') {const o=verifyGenerator(pins);console.log(o?'framework: orval '+o+' matches the generator pin':'framework: no orval in this project');}
    else if (cmd==='python-target') {console.log(selected['django-cfg']??'');}
    else throw new Error('unknown framework command');
  } catch(e) {
    if (cmd==='status') {console.log('framework: SKIPPED (registry or pins unavailable)');return;}
    console.error('framework: '+e.message);process.exitCode=1;
  }
}
// Node resolves the main module through symlinks; argv retains the invoked path.
// The practice is normally invoked through @workflow/base -> @agents/workflow/base.
if (process.argv[1] && existsSync(process.argv[1]) &&
    realpathSync(process.argv[1])===realpathSync(fileURLToPath(import.meta.url))) await main();
