import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { admitPublication, artifactReachable, practiceFloor, FIRST_PARTY_PUBLICATION_AGE_MS, alignNpm, checkPnpmVersion, compare, pythonPin, readPins, releaseFreshness, statusLine, targets, validatePlan, verifyLocks } from './framework.mjs';

const core='@djangocfg/ui-core', api='@djangocfg/api', widget='@djangocfg/widget-data';
function fixture(t, python='2.4.138', frontend='2.1.671') {
  const root=mkdtempSync(join(tmpdir(),'framework-status-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  const py=join(root,'django'),fe=join(root,'frontend');
  mkdirSync(py);mkdirSync(join(fe,'apps/site'),{recursive:true});
  writeFileSync(join(py,'uv.lock'),`version = 1\n[[package]]\nname = "other"\nversion = "1.0.0"\ndependencies = [{ name = "django-cfg" }]\n[[package]]\nname = "django-cfg"\nversion = "${python}"\nsource = { registry = "https://pypi.org/simple" }\n`);
  writeFileSync(join(py,'pyproject.toml'),'[project]\nname = "sample"\ndependencies = ["django-cfg[full]"]\n');
  writeFileSync(join(fe,'package.json'),JSON.stringify({name:'sample',private:true,dependencies:{[core]:frontend,react:'19.3.1'}}));
  writeFileSync(join(fe,'apps/site/package.json'),JSON.stringify({name:'site',peerDependencies:{[api]:'^'+frontend},dependencies:{[widget]:'0.1.30'}}));
  writeFileSync(join(fe,'pnpm-lock.yaml'),`lockfileVersion: '9.0'\npackages:\n  '${core}@${frontend}':\n    resolution: {}\n  '${api}@${frontend}':\n    resolution: {}\n  '${widget}@0.1.30':\n    resolution: {}\nsnapshots:\n`);
  return {root,py,fe,pins:()=>readPins(root,'django','frontend')};
}
const registry=async url=>{
  if(url.includes('pypi.org'))return {info:{name:'django-cfg',version:'2.4.140'},urls:[{yanked:false}]};
  const name=decodeURIComponent(url.split('registry.npmjs.org/')[1].split('/latest')[0]);
  return {name,version:name===widget?'0.1.39':'2.1.678'};
};

test('status compares actual uv package record and every workspace declaration',async t=>{
  const f=fixture(t);const pins=f.pins();assert.equal(pins.python,'2.4.138');assert.equal(pins.declarations.length,3);
  assert.equal(statusLine(pins,await targets(pins,{read:registry})),`framework: BEHIND django-cfg 2.4.138→2.4.140, @djangocfg 2.1.671→2.1.678, ${widget} 0.1.30→0.1.39: run make update`);
});

test('a stale PyPI list never wins over the release that the practice names',async t=>{
  const f=fixture(t,'2.4.139');const page=(version,yanked=false)=>({info:{name:'django-cfg',version},urls:[{yanked}]});
  const ask=(named,floor)=>targets(f.pins(),{keepNpm:true,floor,read:async url=>{
    if(!url.endsWith('/django-cfg/json')) { if(named instanceof Error) throw named; return named; }
    return page('2.4.140');
  }});
  const explode=Error('must not be asked');
  assert.equal((await ask(explode,''))['django-cfg'],'2.4.140');
  assert.equal((await ask(explode,'2.4.139'))['django-cfg'],'2.4.140','an older practice is no cap');
  assert.equal((await ask(page('2.4.141'),'2.4.141'))['django-cfg'],'2.4.141');
  assert.equal((await ask(page('2.4.141',true),'2.4.141'))['django-cfg'],'2.4.140','withdrawn');
  await assert.rejects(ask(Error('HTTP 404'),'2.4.141'),/practice names django-cfg 2\.4\.141, PyPI's list still shows 2\.4\.140/);
  await assert.rejects(ask(page('2.4.140'),'2.4.141'),/does not serve it yet/);
});

test('frontend-only and Python-only projects do not query the absent family',async t=>{
  const f=fixture(t,'2.4.113','2.1.579');
  const fe=readPins(f.root,'','frontend');const seen=[];
  assert.match(statusLine(fe,await targets(fe,{read:async u=>{seen.push(u);return registry(u)}})),/^framework: BEHIND @djangocfg 2.1.579→2.1.678/);
  assert.ok(seen.every(u=>u.includes('registry.npmjs.org')));
  const py=readPins(f.root,'django','');
  assert.equal(statusLine(py,await targets(py,{read:registry})),'framework: BEHIND django-cfg 2.4.113→2.4.140: run make update');
});

test('the named release is read from the manifest beside the tool',t=>{
  const f=fixture(t);const path=join(f.root,'manifest.json');
  assert.equal(practiceFloor(path),'');writeFileSync(path,'{"version":"3.6.217"}');assert.equal(practiceFloor(path),'');
  writeFileSync(path,'{"django_cfg":"2.4.256"}');assert.equal(practiceFloor(path),'2.4.256');
});

test('registry failures, yanked releases and partially visible synchronized core refuse a plan',async t=>{
  const f=fixture(t);
  await assert.rejects(targets(f.pins(),{read:async()=>{throw Error('offline')}}),/offline/);
  await assert.rejects(targets(f.pins(),{read:async u=>u.includes('pypi.org')?{info:{name:'django-cfg',version:'2.4.140'},urls:[{yanked:true}]}:registry(u)}),/yanked/);
  await assert.rejects(targets(f.pins(),{read:async u=>{const d=await registry(u);if(d.name==='@djangocfg/nextjs')d.version='2.1.677';return d;}}),/not fully visible/);
});

test('only framework manifest pins change; peer prefixes retained; lock is independently verified',async t=>{
  const f=fixture(t);const selected=await targets(f.pins(),{read:registry});alignNpm(f.pins(),selected);
  assert.equal(JSON.parse(readFileSync(join(f.fe,'package.json'))).dependencies.react,'19.3.1');
  assert.equal(JSON.parse(readFileSync(join(f.fe,'apps/site/package.json'))).peerDependencies[api],'^2.1.678');
  assert.throws(()=>verifyLocks(f.pins(),selected),/uv.lock/);
  const py=join(f.py,'uv.lock');writeFileSync(py,readFileSync(py,'utf8').replace('2.4.138','2.4.140'));
  assert.throws(()=>verifyLocks(f.pins(),selected),/pnpm lock/);
  const lock=join(f.fe,'pnpm-lock.yaml');writeFileSync(lock,readFileSync(lock,'utf8').replaceAll('2.1.671','2.1.678').replace('0.1.30','0.1.39'));
  verifyLocks(f.pins(),selected);
});

test('keep npm preserves independent pins; rollback does not silently downgrade',async t=>{
  const f=fixture(t,'2.4.141','2.1.679');const selected=await targets(f.pins(),{read:registry,keepNpm:true});
  assert.equal(selected[core],'2.1.679');assert.equal(selected[widget],'0.1.30');
  assert.match(statusLine(f.pins(),selected),/AHEAD/);assert.throws(()=>validatePlan(f.pins(),selected),/downgrade/);
  assert.ok(compare('2.1.99','2.1.100')<0);
});

test('ambiguous Python lock and unsupported local npm aliases are not guessed',t=>{
  const f=fixture(t);const lock=join(f.py,'uv.lock');writeFileSync(lock,readFileSync(lock,'utf8')+'\n[[package]]\nname = "django-cfg"\nversion = "2.4.139"\n');
  assert.throws(()=>pythonPin(lock),/ambiguous/);
  writeFileSync(join(f.fe,'package.json'),JSON.stringify({dependencies:{[core]:'link:../../framework'}}));
  assert.throws(()=>readPins(f.root,'','frontend'),/non-numeric/);
});

test('a mismatched pnpm toolchain fails before changing any locks',t=>{
  const f=fixture(t); const path=join(f.fe,'package.json'); const doc=JSON.parse(readFileSync(path,'utf8'));doc.packageManager='pnpm@9.15.4';writeFileSync(path,JSON.stringify(doc));
  assert.throws(()=>checkPnpmVersion(f.pins(),'12.18.0'),/does not match packageManager/);
  checkPnpmVersion(f.pins(),'9.15.4');assert.equal(readFileSync(path,'utf8'),JSON.stringify(doc));
});

// Real consumers link @workflow/base into the tagged @agents checkout.
test('CLI runs through the consumer practice directory symlink',t=>{
  const root=mkdtempSync(join(tmpdir(),'framework-entrypoint-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  mkdirSync(join(root,'@workflow'));
  symlinkSync(fileURLToPath(new URL('..',import.meta.url)),join(root,'@workflow/base'),'dir');
  const cli=join(root,'@workflow/base/tools/framework.mjs');
  const args=['--project',root,'--py-dir','','--fe-dir',''];
  assert.equal(execFileSync(process.execPath,[cli,...args,'status'],{encoding:'utf8'}).trim(),'framework: SKIPPED (no framework pins)');
  assert.equal(execFileSync(process.execPath,[cli,...args,'python-target','--plan','{"django-cfg":"2.4.140"}'],{encoding:'utf8'}).trim(),'2.4.140');
  assert.equal(execFileSync(process.execPath,[cli,...args,'plan'],{encoding:'utf8'}).trim(),'{}');
});

test('Makefile skips solvers for verified current locks and rejects empty CLI output',t=>{
  const f=fixture(t,'2.4.140','2.1.678');
  const base=fileURLToPath(new URL('..',import.meta.url));
  mkdirSync(join(f.root,'@workflow'));
  symlinkSync(base,join(f.root,'@workflow/base'),'dir');
  const mock=join(f.root,'registry.mjs');
  writeFileSync(mock,`globalThis.fetch=async url=>({ok:true,json:async()=>url.includes('pypi.org')?{info:{name:'django-cfg',version:'2.4.140'},urls:[{yanked:false}]}:{name:decodeURIComponent(url.split('/').at(-2)),version:url.includes('widget-data')?'0.1.30':'2.1.678'}});`);
  writeFileSync(join(f.root,'Makefile'),'PY_DIR=django\nFE_DIR=frontend\nUV=false\nPNPM=false\ninclude @workflow/base/custom-template/Makefile.practice\n');
  const files=[join(f.py,'uv.lock'),join(f.fe,'package.json'),join(f.fe,'pnpm-lock.yaml'),join(f.fe,'apps/site/package.json')];
  const before=files.map(p=>readFileSync(p,'utf8'));
  const options={cwd:f.root,encoding:'utf8',env:{...process.env,NODE_OPTIONS:'--import '+mock}};
  const args=['-s','update-locks','NODE='+process.execPath];
  assert.match(execFileSync('make',args,options),/locks already match the published target/);
  assert.deepEqual(files.map(p=>readFileSync(p,'utf8')),before);
  assert.throws(()=>execFileSync('make',[...args,'FRAMEWORK=true'],options),e=>e.status!==0&&e.stdout.includes('framework plan produced no output'));
  assert.deepEqual(files.map(p=>readFileSync(p,'utf8')),before);
});


test('pnpm 12 package-manager document does not hide workspace pins or stale copies',async t=>{
  const f=fixture(t,'2.4.140','2.1.678');
  const path=join(f.fe,'pnpm-lock.yaml');
  const lock=readFileSync(path,'utf8');
  const manager="---\nlockfileVersion: '9.0'\npackages:\n  'pnpm@12.18.0':\n    resolution: {}\nsnapshots:\n  'pnpm@12.18.0': {}\n---\n";
  const selected=await targets(f.pins(),{read:registry,keepNpm:true});
  writeFileSync(path,manager+lock);
  verifyLocks(f.pins(),selected);
  writeFileSync(path,manager.replace("  'pnpm@12.18.0':\n","  '@djangocfg/ui-core@2.1.671':\n")+lock);
  assert.throws(()=>verifyLocks(f.pins(),selected),/pnpm lock/);
  writeFileSync(path,manager+lock.replace("'@djangocfg/ui-core@2.1.678':","'@djangocfg/ui-core@2.1.671':"));
  assert.throws(()=>verifyLocks(f.pins(),selected),/pnpm lock/);
});


test('first-party graph age admission uses last exact artifact and refuses incomplete or changed identity',async t=>{
  const f=fixture(t),pins=f.pins(),selected=await targets(pins,{read:registry});
  const now=Date.parse('2026-12-05T12:00:00Z');
  assert.equal(FIRST_PARTY_PUBLICATION_AGE_MS,300_000);
  const time=new Date(now-300_000).toISOString();
  const integrity='sha512-'+Buffer.alloc(64,1).toString('base64');
  const reads=[],heads=[];
  const doc=(name,version)=>({name,version,dist:{integrity,tarball:'https://registry.npmjs.org/'+encodeURIComponent(name)+'/-/artifact.tgz'}});
  const read=async url=>{
    reads.push(url);
    if(url.includes('pypi.org')) return {info:{name:'django-cfg',version:selected['django-cfg']},urls:[
      {filename:'django_cfg-'+selected['django-cfg']+'-py3-none-any.whl',packagetype:'bdist_wheel',yanked:false,digests:{sha256:'a'.repeat(64)},upload_time_iso_8601:time,url:'https://files.pythonhosted.org/wheel.whl'},
      {filename:'django_cfg-'+selected['django-cfg']+'.tar.gz',packagetype:'sdist',yanked:false,digests:{sha256:'b'.repeat(64)},upload_time_iso_8601:time,url:'https://files.pythonhosted.org/source.tar.gz'},
    ]};
    const [name,version]=url.slice('https://registry.npmjs.org/'.length).split('/').map(decodeURIComponent);
    if(version) return doc(name,version);
    const v=selected[name];
    return {name,time:{[v]:time},versions:{[v]:doc(name,v)}};
  };
  const reachable=async url=>heads.push(url);
  const evidence=await admitPublication(pins,selected,{read,reachable,now});
  assert.equal(evidence.length,13); // Python + 11 core + one widget
  assert.equal(heads.length,14);
  // Explicit boundary rather than deriving the expected value from the constant.
  const holdUntil=new Date(now).toISOString();
  await assert.rejects(admitPublication(pins,selected,{read,reachable,now:now-1}),new RegExp(holdUntil));
  const young=new Date(now-299_999).toISOString();
  const recentPython=async u=>{
    const d=await read(u);
    if(u.includes('pypi.org')) d.urls.find(f=>f.packagetype==='sdist').upload_time_iso_8601=young;
    return d;
  };
  await assert.rejects(admitPublication(pins,selected,{read:recentPython,reachable,now}),/publication age hold/);
  const recentNpm=name=>async u=>{
    const d=await read(u);
    if(u.endsWith(encodeURIComponent(name))) d.time[selected[name]]=young;
    return d;
  };
  // Even an undeclared core member or the independent widget may be the last upload.
  for(const name of ['@djangocfg/nextjs',widget]) {
    await assert.rejects(admitPublication(pins,selected,{read:recentNpm(name),reachable,now}),/publication age hold/);
  }
  // The complete graph becomes eligible exactly five minutes after its last artifact.
  assert.equal((await admitPublication(pins,selected,{read:recentPython,reachable,now:now+1})).length,13);
  assert.equal((await admitPublication(pins,selected,{read:recentNpm(widget),reachable,now:now+1})).length,13);
  assert.equal((await admitPublication(fixture(t,'2.4.140','2.1.678').pins(),{...selected,[widget]:'0.1.30'},{read:async()=>{throw Error('unexpected registry read')},reachable,now})).length,0);
  await assert.rejects(admitPublication(pins,selected,{read:async u=>{
    const d=await read(u);
    if(u.endsWith('/2.1.678')&&d.name===api)d.dist.integrity='sha512-'+Buffer.alloc(64,2).toString('base64');
    return d;
  },reachable,now}),/changed npm artifact/);
  await assert.rejects(admitPublication(pins,selected,{read:async u=>{
    const d=await read(u);if(u.endsWith(encodeURIComponent(api)))delete d.time;return d;
  },reachable,now}),/publication time/);
  await assert.rejects(admitPublication(pins,selected,{read,reachable:async()=>{throw Error('offline artifact')},now}),/offline artifact/);
  const held=await targets(pins,{read:registry,keepNpm:true});
  assert.equal((await admitPublication(pins,held,{read,reachable,now,keepNpm:true})).length,1);
});


test('exact artifact HEAD permits npm binary responses without length, not missing or empty artifacts',async()=>{
  const url='https://registry.npmjs.org/@djangocfg/api/-/fixture.tgz';
  const response=(status,headers)=>async (actual,opts)=>{
    assert.equal(actual,url); assert.equal(opts.method,'HEAD'); assert.equal(opts.redirect,'error');
    return new Response(null,{status,headers});
  };
  await artifactReachable(url,{fetchImpl:response(200,{'Content-Type':'application/octet-stream'})});
  await assert.rejects(artifactReachable(url,{fetchImpl:response(404,{'Content-Type':'application/octet-stream'})}),/unavailable/);
  await assert.rejects(artifactReachable(url,{fetchImpl:response(200,{'Content-Type':'application/octet-stream','Content-Length':'0'})}),/unavailable/);
  await assert.rejects(artifactReachable(url,{fetchImpl:response(200,{'Content-Type':'text/html'})}),/unavailable/);
});

test('keep-python retains the exact registry-backed lock without reading PyPI',async t=>{
  const f=fixture(t);
  const pins=f.pins();
  const selected=await targets(pins,{keepPython:true,read:async url=>{
    assert.ok(url.startsWith('https://registry.npmjs.org/'),url);
    return registry(url);
  }});
  assert.equal(selected['django-cfg'],'2.4.138');
  assert.equal(selected[core],'2.1.678');
  assert.equal(selected[widget],'0.1.39');
  assert.equal(Object.keys(selected).length,13);
  const lock=join(f.py,'uv.lock');
  const before=readFileSync(lock,'utf8');
  for(const invalid of [
    before.replace('source = { registry = "https://pypi.org/simple" }','source = { editable = "../django-cfg" }'),
    before+'\n[[package]]\nname = "django-cfg"\nversion = "2.4.138"\nsource = { registry = "https://pypi.org/simple" }\n',
    before.replace('\nname = "django-cfg"\n','\nname = "unrelated"\n'),
  ]){
    writeFileSync(lock,invalid);
    await assert.rejects(targets(f.pins(),{keepPython:true,read:registry}),/keep-python|ambiguous or missing/);
  }
  writeFileSync(lock,before);
  await assert.rejects(targets(readPins(f.root,'','frontend'),{keepPython:true,read:registry}),/keep-python/);
  writeFileSync(lock,before.replace('\nname = "django-cfg"\n','\nname = "unrelated"\n'));
  assert.throws(()=>verifyLocks(f.pins(),selected),/uv.lock/);
});

test('Makefile keep-Python skips uv entirely and retains its full lock while qualifying npm',t=>{
  const f=fixture(t,'2.4.157','2.1.684');
  const base=fileURLToPath(new URL('..',import.meta.url));
  mkdirSync(join(f.root,'@workflow'));
  symlinkSync(base,join(f.root,'@workflow/base'),'dir');
  const mock=join(f.root,'registry.mjs');
  const calls=join(f.root,'registry-calls.jsonl');
  writeFileSync(mock,`
    import {appendFileSync} from 'node:fs';
    globalThis.fetch=async (url,opts={})=>{
      appendFileSync(${JSON.stringify(calls)},JSON.stringify({url,method:opts.method||'GET'})+'\\n');
      if(!url.startsWith('https://registry.npmjs.org/')) throw Error('unexpected PyPI lookup');
      if(opts.method==='HEAD') return new Response(null,{status:200,headers:{'Content-Type':'application/octet-stream'}});
      const [name,suffix]=url.slice('https://registry.npmjs.org/'.length).split('/').map(decodeURIComponent);
      const version=name.endsWith('widget-data')?'0.1.39':'2.1.689';
      const doc={name,version,dist:{integrity:'sha512-'+Buffer.alloc(64,1).toString('base64'),tarball:'https://registry.npmjs.org/'+encodeURIComponent(name)+'/-/fixture.tgz'}};
      if(suffix==='latest'||suffix===version) return new Response(JSON.stringify(doc));
      if(suffix) throw Error('unexpected exact version');
      return new Response(JSON.stringify({name,time:{[version]:new Date(Date.now()-3600000).toISOString()},versions:{[version]:doc}}));
    };
  `);
  const fakePnpm=join(f.root,'pnpm.mjs');
  writeFileSync(fakePnpm,`
    import {readFileSync,writeFileSync} from 'node:fs';
    if(process.argv[2]==='--version')console.log('12.18.0');
    else if(process.argv[2]==='install')writeFileSync('pnpm-lock.yaml',readFileSync('pnpm-lock.yaml','utf8').replaceAll('2.1.684','2.1.689').replaceAll('0.1.30','0.1.39'));
    else process.exit(2);
  `);
  writeFileSync(join(f.root,'Makefile'),'PY_DIR=django\nFE_DIR=frontend\nUV=false\nPNPM='+process.execPath+' '+fakePnpm+'\ninclude @workflow/base/custom-template/Makefile.practice\n');
  const before=readFileSync(join(f.py,'uv.lock'),'utf8');
  const options={cwd:f.root,encoding:'utf8',env:{...process.env,NODE_OPTIONS:'--import '+mock}};
  const args=['-s','update-locks','NODE='+process.execPath,'DJANGOCFG_PY=keep'];
  assert.match(execFileSync('make',args,options),/lock versions verified/);
  assert.equal(readFileSync(join(f.py,'uv.lock'),'utf8'),before);
  assert.equal(f.pins().python,'2.4.157');
  assert.ok(f.pins().declarations.filter(d=>d.name!==widget).every(d=>d.version==='2.1.689'));
  const observed=readFileSync(calls,'utf8').trim().split('\n').map(JSON.parse);
  assert.ok(observed.every(row=>row.url.startsWith('https://registry.npmjs.org/')));
  assert.equal(observed.filter(row=>row.method==='HEAD').length,12);
  assert.match(execFileSync('make',args,options),/no solver changes/);
  assert.throws(()=>execFileSync('make',[...args,'DJANGOCFG_PY=wrong'],options),e=>e.status!==0&&e.stdout.includes('must be latest or keep'));
  assert.equal(readFileSync(join(f.py,'uv.lock'),'utf8'),before);
});

test('pnpm9 lockfile-only is noninteractive, updates 22 importers and preserves node_modules',t=>{
  const f=fixture(t,'2.4.157','2.1.684');
  const base=fileURLToPath(new URL('..',import.meta.url));
  mkdirSync(join(f.root,'@workflow'));
  symlinkSync(base,join(f.root,'@workflow/base'),'dir');
  const rootManifest=join(f.fe,'package.json');
  const rootDoc=JSON.parse(readFileSync(rootManifest,'utf8'));
  rootDoc.packageManager='pnpm@9.15.4';
  writeFileSync(rootManifest,JSON.stringify(rootDoc));
  const importerPaths=['.','apps/site'];
  for(let i=0;i<20;i++){
    const member='apps/member-'+String(i).padStart(2,'0');
    mkdirSync(join(f.fe,member),{recursive:true});
    writeFileSync(join(f.fe,member,'package.json'),JSON.stringify({
      name:'synthetic-member-'+i,
      dependencies:{'@djangocfg/api':'2.1.684'},
    }));
    importerPaths.push(member);
  }
  writeFileSync(join(f.fe,'pnpm-workspace.yaml'),"packages:\n  - 'apps/*'\n");
  const body=['lockfileVersion: \'9.0\'','importers:'];
  for(const member of importerPaths){
    const manifest=JSON.parse(readFileSync(join(f.fe,member,'package.json'),'utf8'));
    body.push('  '+member+':');
    for(const group of ['dependencies','devDependencies','peerDependencies','optionalDependencies']){
      const declared=Object.entries(manifest[group]??{}).filter(([name])=>name.startsWith('@djangocfg/'));
      if(!declared.length)continue;
      body.push('    '+group+':');
      for(const [name,spec] of declared){
        body.push("      '"+name+"':",'        specifier: '+spec,
                  '        version: '+spec.replace(/^[~^]/,''));
      }
    }
  }
  body.push('packages:',"  '@djangocfg/ui-core@2.1.684':",
            '    resolution: {}',"  '@djangocfg/api@2.1.684':",
            '    resolution: {}',"  '@djangocfg/widget-data@0.1.30':",
            '    resolution: {}','snapshots:');
  const lock=join(f.fe,'pnpm-lock.yaml');
  writeFileSync(lock,body.join('\n')+'\n');
  const modules=join(f.fe,'node_modules');
  mkdirSync(modules);
  const sentinel=join(modules,'EXISTING_NONDESTRUCTIVE_SENTINEL');
  writeFileSync(sentinel,'keep this installed tree intact');
  const beforeSentinel=readFileSync(sentinel,'utf8');
  const mock=join(f.root,'registry.mjs');
  writeFileSync(mock,[
    "globalThis.fetch=async (url,opts={})=>{",
    " if(!url.startsWith('https://registry.npmjs.org/')) throw Error('unapproved HTTP');",
    " if(opts.method==='HEAD') return new Response(null,{status:200,headers:{'Content-Type':'application/octet-stream'}});",
    " const [name,suffix]=url.slice('https://registry.npmjs.org/'.length).split('/').map(decodeURIComponent);",
    " const version=name.endsWith('widget-data')?'0.1.39':'2.1.689';",
    " const doc={name,version,dist:{integrity:'sha512-'+Buffer.alloc(64,1).toString('base64'),tarball:'https://registry.npmjs.org/'+encodeURIComponent(name)+'/-/fixture.tgz'}};",
    " if(suffix==='latest'||suffix===version) return new Response(JSON.stringify(doc));",
    " if(suffix) throw Error('unexpected exact version');",
    " return new Response(JSON.stringify({name,time:{[version]:new Date(Date.now()-3600000).toISOString()},versions:{[version]:doc}}));",
    "};",
  ].join('\n'));
  const fakePnpm=join(f.root,'fake-pnpm9.mjs');
  const recorded=join(f.root,'pnpm-observed.json');
  writeFileSync(fakePnpm,[
    "import {readFileSync,writeFileSync} from 'node:fs';",
    "if(process.argv[2]==='--version') console.log('9.15.4');",
    "else if(process.argv[2]==='install'){",
    " if(process.env.CI!=='true'){console.error('ERR_PNPM_ABORTED_REMOVE_MODULES_DIR_NO_TTY');process.exit(1);}",
    " const flags=process.argv.slice(3);",
    " if(!['--lockfile-only','--ignore-scripts','--no-frozen-lockfile'].every(x=>flags.includes(x)))process.exit(4);",
    " writeFileSync("+JSON.stringify(recorded)+",JSON.stringify({ci:process.env.CI,flags}));",
    " const path='pnpm-lock.yaml';",
    " writeFileSync(path,readFileSync(path,'utf8').replaceAll('2.1.684','2.1.689').replaceAll('0.1.30','0.1.39'));",
    "}else process.exit(2);",
  ].join('\n'));
  writeFileSync(join(f.root,'Makefile'),'PY_DIR=django\nFE_DIR=frontend\nUV=false\nPNPM='+process.execPath+' '+fakePnpm+'\ninclude @workflow/base/custom-template/Makefile.practice\n');
  const opts={cwd:f.root,encoding:'utf8',
    env:{...process.env,CI:'',NODE_OPTIONS:'--import '+mock}};
  const args=['-s','update-locks','NODE='+process.execPath,'DJANGOCFG_PY=keep'];
  const stdout=execFileSync('make',args,opts);
  assert.match(stdout,/lock versions verified/);
  assert.deepEqual(JSON.parse(readFileSync(recorded,'utf8')).ci,'true');
  assert.equal(readFileSync(sentinel,'utf8'),beforeSentinel);
  assert.equal(importerPaths.length,22);
  const updated=readFileSync(lock,'utf8');
  assert.equal((updated.match(/specifier: 2.1.689/g)||[]).length,21);
  assert.equal((updated.match(/specifier: \^2.1.689/g)||[]).length,1);
  assert.equal((updated.match(/version: 2.1.689/g)||[]).length,22);
  assert.ok(!updated.includes('2.1.684'));
  verifyLocks(f.pins(),{...Object.fromEntries(f.pins().declarations.map(x=>[x.name,x.version])),'django-cfg':'2.4.157'});
  const target={...Object.fromEntries(f.pins().declarations.map(x=>[x.name,x.version])),
                'django-cfg':'2.4.157'};
  for(const invalid of [
    updated.replace('specifier: 2.1.689','specifier: 2.1.684'),
    updated.replace('version: 2.1.689','version: 2.1.684'),
    updated.replace('importers:', 'missing-importers:'),
    updated.replace('specifier: 2.1.689','specifier: 2.1.689\n        specifier: 2.1.689'),
    updated.replace('  apps/member-00:', '  apps/ghost:\n    dependencies:\n      \'@djangocfg/api\':\n        specifier: 2.1.689\n        version: 2.1.689\n  apps/member-00:'),
  ]){
    writeFileSync(lock,invalid);
    assert.throws(()=>verifyLocks(f.pins(),target),/importer/);
  }
  writeFileSync(lock,updated);
  verifyLocks(f.pins(),target);
  assert.equal(readFileSync(sentinel,'utf8'),beforeSentinel);
});


test('pnpm9 autoInstallPeers importer dependencies match only identical peer-only declarations',t=>{
  const f=fixture(t,'2.4.205','2.1.713');
  const rootPath=join(f.fe,'package.json');
  const rootDoc=JSON.parse(readFileSync(rootPath,'utf8'));
  rootDoc.packageManager='pnpm@9.15.4';
  writeFileSync(rootPath,JSON.stringify(rootDoc));
  const members=Array.from({length:12},(_,i)=>'apps/peer-'+String(i).padStart(2,'0'));
  for(const member of members){
    mkdirSync(join(f.fe,member),{recursive:true});
    writeFileSync(join(f.fe,member,'package.json'),JSON.stringify({
      name:'peer-importer-'+member.split('/')[1],
      peerDependencies:{'@djangocfg/layouts':'^2.1.713'},
    }));
  }
  const body=[
    "lockfileVersion: '9.0'",
    'settings:',
    '  autoInstallPeers: true',
    'importers:',
    '  .:',
    '    dependencies:',
    "      '@djangocfg/ui-core':",
    '        specifier: 2.1.713',
    '        version: 2.1.713',
    '  apps/site:',
    '    dependencies:', // pnpm 9 auto-install of a peer, not a direct declaration
    "      '@djangocfg/api':",
    '        specifier: ^2.1.713',
    '        version: 2.1.713(react@19.3.1)',
    "      '@djangocfg/widget-data':",
    '        specifier: 0.1.30',
    '        version: 0.1.30',
  ];
  for(const member of members)body.push(
    '  '+member+':',
    '    dependencies:',
    "      '@djangocfg/layouts':",
    '        specifier: ^2.1.713',
    '        version: 2.1.713(react@19.3.1)',
  );
  body.push(
    'packages:',
    "  '@djangocfg/ui-core@2.1.713':",
    '    resolution: {}',
    "  '@djangocfg/api@2.1.713':",
    '    resolution: {}',
    "  '@djangocfg/widget-data@0.1.30':",
    '    resolution: {}',
    "  '@djangocfg/layouts@2.1.713':",
    '    resolution: {}',
    'snapshots:',
  );
  const source=body.join('\n')+'\n';
  const lock=join(f.fe,'pnpm-lock.yaml');
  const selected=Object.fromEntries(f.pins().declarations.map(d=>[d.name,d.version]));
  selected['django-cfg']='2.4.205';
  const assertAccepted=value=>{
    writeFileSync(lock,value);
    verifyLocks(f.pins(),selected);
  };
  const assertRejected=value=>{
    writeFileSync(lock,value);
    assert.throws(()=>verifyLocks(f.pins(),selected),/pnpm lock .*importer/);
  };
  // A real pnpm 9 auto-install puts 13 peer-only packages in the importer
  // dependencies group; there are no manifest dependencies for any of them.
  assertAccepted(source);
  const before=readFileSync(lock,'utf8');
  assert.equal((source.match(/'@djangocfg\/layouts':/g)||[]).length,12);
  assertAccepted(source.replace(
    "  apps/peer-00:\n    dependencies:\n      '@djangocfg/layouts':\n        specifier: ^2.1.713\n        version: 2.1.713(react@19.3.1)\n",
    '  apps/peer-00:\n',
  )); // peer-only entry may be omitted entirely
  assertRejected(source.replace('specifier: ^2.1.713','specifier: ^2.1.712'));
  assertRejected(source.replace('version: 2.1.713(react@19.3.1)','version: 2.1.712'));
  assertRejected(source.replace(
    '  apps/peer-00:\n    dependencies:',
    '  apps/peer-00:\n    optionalDependencies:',
  ));
  assertRejected(source.replace(
    '  apps/peer-00:',
    "  apps/unowned:\n    dependencies:\n      '@djangocfg/layouts':\n        specifier: ^2.1.713\n        version: 2.1.713\n  apps/peer-00:",
  ));
  assertRejected(source.replace(
    '  apps/peer-01:',
    "    peerDependencies:\n      '@djangocfg/layouts':\n        specifier: ^2.1.713\n        version: 2.1.713\n  apps/peer-01:",
  )); // duplicate peer and auto-installed group for one member
  const peerManifest=join(f.fe,members[0],'package.json');
  const peerDoc=JSON.parse(readFileSync(peerManifest,'utf8'));
  peerDoc.dependencies={'@djangocfg/layouts':'2.1.713'}; // conflicting direct declaration
  writeFileSync(peerManifest,JSON.stringify(peerDoc));
  assertRejected(source);
  delete peerDoc.dependencies;
  writeFileSync(peerManifest,JSON.stringify(peerDoc));
  const managerDoc="---\nlockfileVersion: '9.0'\npackages:\n  'pnpm@12.18.0':\n    resolution: {}\nsnapshots:\n  'pnpm@12.18.0': {}\n---\n";
  assertAccepted(managerDoc+source);
  assert.equal(source,before,'this gate never rewrites the lock, manifests or other data');
});

test('generator pin: orval must be exactly the django-cfg generator pin in manifests and lock',async t=>{
  const { generatorPin, generatorPins, verifyGenerator } = await import('./framework.mjs');
  const table={orval:[{django_cfg:'2.4.0',version:'8.48.0'},{django_cfg:'2.5.0',version:'8.60.0'}]};
  assert.equal(generatorPin(table,'orval','2.4.138'),'8.48.0');
  assert.equal(generatorPin(table,'orval','2.5.1'),'8.60.0');
  assert.equal(generatorPin(table,'orval',null),'8.60.0');
  assert.equal(generatorPin(table,'orval','2.3.9'),null);
  assert.ok(generatorPins().orval.length>=1);

  const f=fixture(t);
  assert.equal(verifyGenerator(f.pins(),{table}),null,'no orval anywhere: nothing to check');
  const manifest=join(f.fe,'package.json');
  const doc=JSON.parse(readFileSync(manifest,'utf8'));
  const lock=readFileSync(join(f.fe,'pnpm-lock.yaml'),'utf8');
  const withOrval=(spec,locked)=>{
    writeFileSync(manifest,JSON.stringify({...doc,devDependencies:{orval:spec}}));
    writeFileSync(join(f.fe,'pnpm-lock.yaml'),lock.replace('snapshots:\n',`  orval@${locked}:\n    resolution: {}\nsnapshots:\n  orval@${locked}(typescript@5.9.3):\n    dependencies: {}\n`));
  };
  withOrval('8.48.0','8.48.0');
  assert.equal(verifyGenerator(f.pins(),{table}),'8.48.0');
  withOrval('8.48.0','8.51.0');
  assert.throws(()=>verifyGenerator(f.pins(),{table}),/pnpm lock has orval 8.51.0; the django-cfg generator pins 8.48.0/);
  withOrval('^8.48.0','8.48.0');
  assert.throws(()=>verifyGenerator(f.pins(),{table}),/pinned exactly to 8.48.0/);
  withOrval('8.51.0','8.51.0');
  assert.throws(()=>verifyGenerator(f.pins(),{table}),/8.48.0/);
  // The selected django-cfg (after update) decides the pin, not the old lock.
  withOrval('8.60.0','8.60.0');
  assert.equal(verifyGenerator(f.pins(),{table,djangoCfg:'2.5.0'}),'8.60.0');
});

test('verify-generator CLI and practice-check target exist',()=>{
  const make=readFileSync(new URL('../custom-template/Makefile.practice',import.meta.url),'utf8');
  assert.match(make,/practice-check:[\s\S]*\$\(FRAMEWORK\) verify-generator \|\| exit 1/);
  const hook=readFileSync(new URL('../githooks/pre-commit',import.meta.url),'utf8');
  assert.match(hook,/verify-generator/);
  const out=execFileSync(process.execPath,[fileURLToPath(new URL('./framework.mjs',import.meta.url)),'verify-generator','--project',tmpdir(),'--py-dir','','--fe-dir',''],{encoding:'utf8'});
  assert.match(out,/no orval/);
});

test('UV and PNPM default to the pinned dev image, host tools only without one',t=>{
  const root=mkdtempSync(join(tmpdir(),'framework-solver-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  mkdirSync(join(root,'@workflow'));
  symlinkSync(fileURLToPath(new URL('..',import.meta.url)),join(root,'@workflow/base'),'dir');
  writeFileSync(join(root,'Makefile'),'include @workflow/base/custom-template/Makefile.practice\nshow:\n\t@echo "UV=$(UV)"\n\t@echo "PNPM=$(PNPM)"\n');
  const run=(...vars)=>execFileSync('make',['-s','show',...vars],{cwd:root,encoding:'utf8'});
  assert.match(run(),/^UV=uv\nPNPM=pnpm\n$/);
  const pinned=run('DEV_IMAGE=example-dev:2026');
  assert.match(pinned,/UV=docker run --rm --pull=never .* --entrypoint uv "?example-dev:2026"?/);
  assert.match(pinned,/PNPM=docker run --rm --pull=never .* -e CI --entrypoint pnpm "?example-dev:2026"?/);
  assert.match(run('DEV_IMAGE=a','PNPM_IMAGE=b'),/--entrypoint pnpm "?b"?/);
  assert.match(run('DEV_IMAGE=a','UV=custom-uv'),/^UV=custom-uv$/m);
  assert.match(run('DEV_IMAGE=a','UV_IMAGE='),/^UV=uv$/m);
});


function freshnessFixture(t,{python='2.4.140',npm='2.1.678',practice='3.6.65',latestPractice='3.6.66'}={}) {
  const f=fixture(t,python,npm);
  const workflow=join(f.root,'@workflow');
  mkdirSync(join(workflow,'base'),{recursive:true});
  const old=Buffer.from(JSON.stringify({version:practice,files:{'base/README.md':'a'.repeat(64)}})+'\n');
  const newer=Buffer.from(JSON.stringify({version:latestPractice,files:{'base/README.md':'b'.repeat(64)}})+'\n');
  const oldCommit='a'.repeat(40), newCommit='b'.repeat(40);
  writeFileSync(join(workflow,'base/manifest.json'),old);
  writeFileSync(join(workflow,'practice.lock'),JSON.stringify({version:practice,manifest:createHash('sha256').update(old).digest('hex')}));
  const tags=()=>new Map([[practice,oldCommit],[latestPractice,latestPractice===practice?oldCommit:newCommit]]);
  const manifest=async commit=>commit===oldCommit?old:newer;
  const read=async url=>{
    if(url.includes('pypi.org')){
      const version=/django-cfg\/(\d+\.\d+\.\d+)\/json$/.exec(url)?.[1]??'2.4.140';
      return {info:{name:'django-cfg',version},urls:[
        {filename:'django_cfg-'+version+'-py3-none-any.whl',packagetype:'bdist_wheel',yanked:false,digests:{sha256:'a'.repeat(64)},url:'https://files.pythonhosted.org/packages/fixture.whl'},
        {filename:'django_cfg-'+version+'.tar.gz',packagetype:'sdist',yanked:false,digests:{sha256:'b'.repeat(64)},url:'https://files.pythonhosted.org/packages/fixture.tar.gz'}]};
    }
    const [encoded,versionRaw]=url.split('registry.npmjs.org/')[1].split('/');
    const name=decodeURIComponent(encoded),version=versionRaw==='latest'?(name===widget?'0.1.30':'2.1.678'):versionRaw;
    return {name,version,dist:{integrity:'sha512-'+Buffer.alloc(64).toString('base64'),tarball:'https://registry.npmjs.org/'+encoded+'/-/fixture-'+version+'.tgz'}};
  };
  const options={read,tags,manifest,now:()=>Date.parse('2026-12-10T12:00:00Z')};
  return {...f,options};
}

test('freshness observes exact pinned and latest artifacts, complete core and official Practice tag',async t=>{
  const f=freshnessFixture(t,{latestPractice:'3.6.65'});
  const result=await releaseFreshness(f.root,f.pins(),f.options);
  assert.deepEqual(result.pinned,result.latest);
  assert.equal(result.pinned.practice.version,'3.6.65');
  assert.equal(result.pinned['@djangocfg/nextjs'].version,'2.1.678');
  assert.equal(Object.keys(result.pinned).length,14);
  assert.match(result.pinned['django-cfg'].identity,/^[a-f0-9]{64}$/);
});

test('freshness sees newer official versions without rewriting frozen input',async t=>{
  const f=freshnessFixture(t,{python:'2.4.139',npm:'2.1.677'});
  const lock=readFileSync(join(f.py,'uv.lock'));
  const result=await releaseFreshness(f.root,f.pins(),f.options);
  assert.equal(result.pinned['django-cfg'].version,'2.4.139');
  assert.equal(result.latest['django-cfg'].version,'2.4.140');
  assert.equal(result.latest[core].version,'2.1.678');
  assert.equal(result.latest.practice.version,'3.6.66');
  assert.deepEqual(readFileSync(join(f.py,'uv.lock')),lock);
});

test('freshness refuses stale lock, missing Practice, unknown and mixed registry evidence',async t=>{
  const f=freshnessFixture(t);
  const options=f.options;
  await assert.rejects(releaseFreshness(f.root,f.pins(),{...options,tags:()=>new Map()}),/Practice tag unavailable/);
  await assert.rejects(releaseFreshness(f.root,f.pins(),{...options,read:async u=>{
    if(u.endsWith('/latest')&&u.includes('nextjs'))return {...await options.read(u),version:'2.1.677'};
    return options.read(u);
  }}),/not fully visible/);
  await assert.rejects(releaseFreshness(f.root,f.pins(),{...options,read:async u=>{
    const d=await options.read(u);if(u.includes('pypi.org'))d.urls[0].yanked=true;return d;
  }}),/yanked Python artifact/);
  writeFileSync(join(f.fe,'pnpm-lock.yaml'),readFileSync(join(f.fe,'pnpm-lock.yaml'),'utf8').replace('2.1.678','2.1.677'));
  await assert.rejects(releaseFreshness(f.root,f.pins(),options),/pnpm lock is not aligned/);
});

test('pnpm-workspace.yaml decides the members: an excluded package is neither aligned nor verified',async t=>{
  const f=fixture(t);
  // A consumer's shape: apps/news is a submodule with its own lock, excluded from the workspace.
  for (const name of ['news','web_v1','admin']) {
    mkdirSync(join(f.fe,'apps',name),{recursive:true});
    writeFileSync(join(f.fe,'apps',name,'package.json'),JSON.stringify({name,dependencies:{[api]:'2.1.600'}}));
  }
  mkdirSync(join(f.fe,'packages/deep/inner'),{recursive:true});
  writeFileSync(join(f.fe,'packages/deep/inner/package.json'),JSON.stringify({name:'inner',dependencies:{[core]:'2.1.671'}}));
  writeFileSync(join(f.fe,'pnpm-workspace.yaml'),"packages:\n  - 'apps/*'\n  - \"packages/**\"   # nested\n  - '!apps/news'\n  - '!apps/web_v1'\n\ncatalog:\n  react: 19.3.1\n");
  const paths=[...new Set(f.pins().declarations.map(d=>d.path.slice(f.fe.length+1)))].sort();
  assert.deepEqual(paths,['apps/admin/package.json','apps/site/package.json','package.json','packages/deep/inner/package.json']);
  const selected=await targets(f.pins(),{read:registry});alignNpm(f.pins(),selected);
  assert.equal(JSON.parse(readFileSync(join(f.fe,'apps/news/package.json'))).dependencies[api],'2.1.600','excluded: untouched');
  assert.equal(JSON.parse(readFileSync(join(f.fe,'apps/web_v1/package.json'))).dependencies[api],'2.1.600','excluded: untouched');
  assert.equal(JSON.parse(readFileSync(join(f.fe,'apps/admin/package.json'))).dependencies[api],'2.1.678','included: aligned');
  assert.equal(JSON.parse(readFileSync(join(f.fe,'packages/deep/inner/package.json'))).dependencies[core],'2.1.678','nested include: aligned');
  const py=join(f.py,'uv.lock');writeFileSync(py,readFileSync(py,'utf8').replace('2.4.138','2.4.140'));
  const lock=join(f.fe,'pnpm-lock.yaml');writeFileSync(lock,readFileSync(lock,'utf8').replaceAll('2.1.671','2.1.678').replace('0.1.30','0.1.39'));
  verifyLocks(f.pins(),selected);
});

test('a flow-sequence workspace list works, and no workspace file keeps the apps/packages/widgets layout',async t=>{
  const f=fixture(t);
  mkdirSync(join(f.fe,'widgets/chart'),{recursive:true});
  writeFileSync(join(f.fe,'widgets/chart/package.json'),JSON.stringify({name:'chart',dependencies:{[api]:'2.1.671'}}));
  const before=[...new Set(f.pins().declarations.map(d=>d.path.slice(f.fe.length+1)))].sort();
  assert.deepEqual(before,['apps/site/package.json','package.json','widgets/chart/package.json']);
  writeFileSync(join(f.fe,'pnpm-workspace.yaml'),"packages: ['apps/*', '!widgets/*']\n");
  const after=[...new Set(f.pins().declarations.map(d=>d.path.slice(f.fe.length+1)))].sort();
  assert.deepEqual(after,['apps/site/package.json','package.json']);
});

test('no reachable Docker daemon: runtime steps are none for this run, said aloud; an explicit value wins',t=>{
  const f=fixture(t);
  const base=fileURLToPath(new URL('..',import.meta.url));
  mkdirSync(join(f.root,'@workflow'));
  symlinkSync(base,join(f.root,'@workflow/base'),'dir');
  writeFileSync(join(f.root,'Makefile'),'PY_DIR=django\nFE_DIR=frontend\ninclude @workflow/base/custom-template/Makefile.practice\n');
  const bin=join(f.root,'bin');mkdirSync(bin);
  const docker=code=>writeFileSync(join(bin,'docker'),`#!/bin/sh\nexit ${code}\n`,{mode:0o755});
  const env={...process.env,PATH:bin+':'+process.env.PATH};
  const dry=(...a)=>execFileSync('make',['-n',...a],{cwd:f.root,encoding:'utf8',env});
  docker(1);
  assert.match(dry('update-runtime-check'),/--config "none"/);
  assert.match(execFileSync('make',['-n','-p','update-runtime-check'],{cwd:f.root,encoding:'utf8',env}),/FRAMEWORK_RUNTIME_AUTO := 1/);
  assert.match(dry('update-runtime-check','FRAMEWORK_RUNTIME=ops/runtime.json'),/--config "ops\/runtime.json"/);
  docker(0);
  assert.match(dry('update-runtime-check'),/--config "@workflow\/custom\/framework-runtime.json"/);
  // A pnpm that would ask before purging node_modules never waits on a missing TTY.
  assert.match(dry('update-locks'),/--lockfile-only --ignore-scripts --no-frozen-lockfile --config\.confirmModulesPurge=false/);
});
