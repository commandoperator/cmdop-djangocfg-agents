/** Read and align the consuming project's framework pins. No dependencies; Node >=22. */
import { existsSync, readFileSync, readdirSync, realpathSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const STABLE = /^\d+\.\d+\.\d+$/;
const SPEC = /^([~^]?)(\d+\.\d+\.\d+)$/;
const GROUPS = ['dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'];
const CORE = new Set(['analytics','api','devtools','eslint-config','i18n','layouts','nextjs','payments','realtime','typescript-config','ui-core'].map(n => '@djangocfg/' + n));
const json = path => JSON.parse(readFileSync(path, 'utf8'));
function stable(v) { if (typeof v !== 'string' || !STABLE.test(v)) throw new Error('unsupported release version'); return v; }
export function compare(a,b) { const x=stable(a).split('.').map(Number),y=stable(b).split('.').map(Number); return (x[0]-y[0]) || (x[1]-y[1]) || (x[2]-y[2]); }

export function pythonPin(path) {
  const text=readFileSync(path,'utf8');
  const versions=new Set();
  // uv's top-level [[package]] records, not dependency-name occurrences.
  for (const record of text.split(/^\[\[package\]\]\s*$/m).slice(1)) {
    const head=record.split(/^\[/m)[0];
    if (/^name\s*=\s*["']django-cfg["']\s*$/m.test(head)) {
      const v=head.match(/^version\s*=\s*["']([^"']+)["']\s*$/m)?.[1];
      versions.add(stable(v));
    }
  }
  if (versions.size>1) throw new Error('ambiguous django-cfg pins in uv.lock');
  return [...versions][0] ?? null;
}

function manifests(root) {
  if (!root || !existsSync(join(root,'package.json'))) return [];
  const result=[join(root,'package.json')];
  // The canonical project layout: root and workspace member manifests. Walk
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

export async function targets(pins, {read=readRegistry, keepNpm=false}={}) {
  const names=[...new Set(pins.declarations.map(d=>d.name))].sort();
  const tasks=[];
  if (pins.python) tasks.push((async()=>{
    const d=await read('https://pypi.org/pypi/django-cfg/json');
    if (d.info?.name?.toLowerCase().replaceAll('_','-')!=='django-cfg' || !d.urls?.some(f=>!f.yanked)) throw new Error('invalid or yanked Python release');
    return ['django-cfg',stable(d.info.version)];
  })());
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

export function verifyLocks(pins,selected) {
  if (pins.python && pins.python!==selected['django-cfg']) throw new Error('uv.lock does not match selected django-cfg');
  for (const d of pins.declarations) if (d.version!==selected[d.name]) throw new Error('manifest does not match selected version: '+d.name);
  if (!pins.declarations.length) return;
  const text=readFileSync(join(pins.fe,'pnpm-lock.yaml'),'utf8');
  // pnpm 9 packages keys, excluding peer-suffixed snapshots. Match full key
  // lines, not references to dependencies in importer records.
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
}

async function main() {
  const {positionals:[cmd],values}=parseArgs({allowPositionals:true,options:{project:{type:'string',default:'.'},'py-dir':{type:'string',default:'.'},'fe-dir':{type:'string',default:'.'},'keep-npm':{type:'boolean'},plan:{type:'string'},'tool-version':{type:'string'}}});
  try {
    const pins=readPins(resolve(values.project),values['py-dir'],values['fe-dir']);
    if (cmd==='status') {
      if (!pins.python && !pins.declarations.length) { console.log('framework: SKIPPED (no framework pins)'); return; }
      console.log(statusLine(pins,await targets(pins))); return;
    }
    if (cmd==='plan') {
      if (pins.py && !existsSync(join(pins.py,'uv.lock'))) throw new Error('configured Python lock is missing; use a full checkout or set PY_DIR empty');
      if (pins.fe && !existsSync(join(pins.fe,'package.json'))) throw new Error('configured frontend manifest is missing; use a full checkout or set FE_DIR empty');
      const selected=await targets(pins,{keepNpm:values['keep-npm']});validatePlan(pins,selected);console.log(JSON.stringify(selected));return; }
    if (cmd==='check-pnpm-version') { checkPnpmVersion(pins,values['tool-version']??''); return; }
    const selected=JSON.parse(values.plan??'{}');
    if (cmd==='align-npm') alignNpm(pins,selected);
    else if (cmd==='verify-locks') {verifyLocks(pins,selected);console.log('framework: lock versions verified');}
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
