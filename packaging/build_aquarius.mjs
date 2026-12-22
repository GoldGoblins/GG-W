// Node 24+. No package manager, postinstall scripts, compiler plugins or remote runtime.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {existsSync, readFileSync, mkdirSync, writeFileSync, lstatSync, renameSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {join, dirname} from 'node:path';
import {gzipSync} from 'node:zlib';

if(process.argv.includes('--fetch')||process.argv.includes('--colony'))await import('./build_colony.mjs');
const root=dirname(import.meta.dirname);
const {aquarius_computer:dep,aquarius_demos:demos,pbit}=JSON.parse(readFileSync(join(root,'config/dependencies.json')));
const demoRoot=join(root,'.runtime/aquarius-demos');
const pbitRoot=join(root,'.runtime/aquarius-pbit');
const src=join(root,'.runtime/aquarius-computer'), out=join(root,'.runtime/aquarius-v5');
const git=(...args)=>execFileSync('git',['--no-replace-objects','-c','core.hooksPath='+(process.platform==='win32'?'NUL':'/dev/null'),
    '-c','credential.helper=','-c','http.extraHeader=','-c','protocol.allow=never','-c','protocol.https.allow=always',
    '-c','core.longpaths=true','-c','core.autocrlf=false',...args],{cwd:root,windowsHide:true,encoding:'utf8',
    env:{...process.env,GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:process.platform==='win32'?'NUL':'/dev/null',
        GIT_CONFIG_COUNT:'0',GIT_LFS_SKIP_SMUDGE:'1',GIT_TERMINAL_PROMPT:'0'}});
// Both inputs are immutable snapshots. A fetch may advance a previous managed
// detached checkout, never someone's working branch or a modified directory.
function checkout(dir,pin,sparse){
    if(process.argv.includes('--fetch')){
        const fresh=!existsSync(dir);
        if(fresh){
            git('clone','-q','--no-checkout','--depth','1','--single-branch',
                ...(sparse?['--filter=blob:none']:[]),pin.source,dir);
            if(sparse)git('-C',dir,'sparse-checkout','set','--cone',...sparse);
        }
        const changed=git('-C',dir,'rev-parse','HEAD').trim()!==pin.revision;
        if(changed&&!fresh){
            const origin=git('-C',dir,'remote','get-url','origin').trim();
            const known=origin===pin.source||pin===dep&&origin==='https://github.com/aquariuslab/computer.git';
            if(!known||git('-C',dir,'status','--porcelain')||
                git('-C',dir,'rev-parse','--abbrev-ref','HEAD').trim()!=='HEAD')
                throw Error('Expected a clean detached Aquarius dependency');
        }
        if(changed)git('-C',dir,'fetch','-q','--no-recurse-submodules','--depth','1',pin.source,pin.revision);
        if(changed||fresh)git('-C',dir,'checkout','-q','--detach',pin.revision);
    }
    if(!existsSync(dir)||git('-C',dir,'rev-parse','HEAD').trim()!==pin.revision)
        throw Error('Expected pinned Aquarius checkout at '+dir+' (install with --fetch)');
    git('-C',dir,'fsck','--full','--no-dangling');
    const tree=git('-C',dir,'ls-tree','-rz','HEAD').split('\0').filter(Boolean);
    if(tree.length!==pin.files)throw Error('Incomplete Aquarius tree');
    return tree;
}
function checked(dir,entry){
    const [,hash,path]=/^100(?:644|755) blob ([a-f0-9]{40})\t(.+)$/.exec(entry??'')??[];
    if(!path||!lstatSync(join(dir,path)).isFile())throw Error('Unexpected non-file in Aquarius');
    const data=readFileSync(join(dir,path));
    if(createHash('sha1').update('blob '+data.length+'\0').update(data).digest('hex')!==hash)
        throw Error('Checkout differs from pinned source at '+path);
    return [path,data];
}
const pbitTree=checkout(pbitRoot,pbit);
const tree=checkout(src,dep);
const demoTree=checkout(demoRoot,demos,['water','beach','fluid','shared']);
const modules=new Set(['crystalCore','crystalMorphology','softspaceTranscompiler','nativeIrToC','nativeIr',
    'monadPathways','softspaceUniversal','llvmFrontend','recursiveController','frozenSolver','softspaceIncrementalSeal',
    'crystalFusion','softspaceCoreWasm','sphere144Settling']);
const outputs=new Map(),catalog=[],symbols=[],sources=[],assets={};
for(const entry of tree){
    const [path,data]=checked(src,entry);
    catalog.push([path,data.length]);
    if(data.length>1&&data.length<=4_000_000&&!data.includes(0)){
        try{
            new TextDecoder('utf-8',{fatal:true}).decode(data);
            sources.push([path,createHash('sha256').update(data).digest('hex')]);
            catalog.at(-1).push(sources.length-1);
        }catch(error){if(error.code!=='ERR_ENCODING_INVALID_ENCODED_DATA')throw error;}
    }
    // Index declarations, never bodies, literal values or configuration. Keep the
    // independent file index cold until a source lookup is actually requested.
    if(/\.(?:[cm]?[jt]sx?|py|rs|h|c|cpp)$/.test(path)){
        const names=new Set();
        const declarations=/^(?:export |pub |static |inline |extern |async |const |unsafe |default )*(?:function|class|type|interface|enum|def|fn|struct|void|int|uint\w+_t|float|double)\s+([a-zA-Z_]\w{1,100})\b/gm;
        for(const m of data.toString('utf8').matchAll(declarations))names.add(m[1]);
        if(names.size)symbols.push([catalog.length-1,[...names].join(' ')]);
    }
    if(path==='LICENSE.md')outputs.set(path,data);
    if(path==='components/manifest.json'){
        const components=JSON.parse(data).components.map(({id,role})=>id+' · '+role);
        if(components.length!==11)throw Error('Missing component descriptions');
        outputs.set('components.js','export default '+JSON.stringify(components)+';\n');
    }
    const id=/^engine\/src\/(\w+)\.ts$/.exec(path)?.[1];
    if(modules.has(id)){
        const code=stripTypeScriptTypes(data.toString('utf8'),{mode:'transform'});
        // Expose the size of the *actual* law heap without loading a second WASM instance.
        outputs.set(id+'.js',code+(id==='sphere144Settling'?
            '\nexport const lawHeapBytes=()=>activeLawsWasm.exports.memory.buffer.byteLength;\n':''));
    }
    if(path==='app/web/dwelling/canonical.json')assets.info=JSON.parse(data);
    if(path==='app/web/dwelling/founding-crystal.mcry')assets.crystal=data;
    const wasm=/^app\/web\/space\/softspace_(core|laws|optics|world|vessel12)\.wasm$/.exec(path)?.[1];
    if(wasm){
        if(WebAssembly.Module.imports(new WebAssembly.Module(data)).length)throw Error('External WASM imports');
        assets[wasm]=data;
    }
}
const {info,crystal}=assets;
if(info.release!==dep.crystalRelease||crystal.length!==info.bytes||createHash('sha256').update(crystal).digest('hex')!==info.sha256)
    throw Error('Wrong founding crystal');
for(const id of modules)if(!outputs.has(id+'.js'))throw Error('Missing engine dependency');
for(const name of ['core','laws','optics','world','vessel12','crystal']){
    const data=assets[name];
    outputs.set(name+'.js','export default '+JSON.stringify(gzipSync(data,{level:9}).toString('base64'))+';\n');
}
// The glass has its own vessel12 executable. It is not interchangeable
// with Plato's oscillator or the shore's combined contact lattice.
const readDemo=path=>checked(demoRoot,demoTree.find(row=>row.endsWith('\t'+path)))[1];
for(const [file,name] of [['LICENSE','DEMO-LICENSE'],['water/native/pbit/LICENSE','PBIT-LICENSE'],
        ['water/native/pbit/NOTICE','PBIT-NOTICE']])outputs.set(name,readDemo(file));
for(const [id,file] of Object.entries({glass:'water/public/space/softspace_vessel12.wasm',
    shore:'beach/public/space/softspace_beach.wasm',fall:'fluid/public/fluid.wasm'})){
    const bytes=readDemo(file);
    const imports=WebAssembly.Module.imports(new WebAssembly.Module(bytes));
    if(id==='fall'?imports.length!==1||imports[0].module!=='env'||imports[0].name!=='memory'||imports[0].kind!=='memory':
        imports.length!==0)throw Error('Unexpected '+id+' imports');
    outputs.set(id+'.js','export default '+JSON.stringify(gzipSync(bytes,{level:9}).toString('base64'))+';\n');
}
// Standalone sparse memory. Reuse the reviewed C source in the coastal
// snapshot as a cross-check. Do not execute the project's installer or CLI.
const readPbit=path=>checked(pbitRoot,pbitTree.find(row=>row.endsWith('\t'+path)))[1];
if(!readPbit('src/pbit_core.c').equals(readDemo('water/native/pbit/pbit_core.c')))
    throw Error('Different pbit core in water and standalone snapshots');
const memoryBytes=readPbit('wasm/pbit.wasm'), memoryModule=new WebAssembly.Module(memoryBytes);
const memoryExports=WebAssembly.Module.exports(memoryModule);
if(WebAssembly.Module.imports(memoryModule).length||
   !['memory','pbit_init','pbit_probe','pbit_write','pbit_rewind','pbit_hilbert48_encode','pbit_selftest',
      'pbit_vault_count','pbit_undo_depth','pbit_resident_slab_bytes'].every(k=>memoryExports.some(e=>e.name===k)))
    throw Error('Unexpected pbit interface');
outputs.set('PBIT-CORE-LICENSE',readPbit('LICENSE'));
outputs.set('pbit.js','export default '+JSON.stringify(gzipSync(memoryBytes,{level:9}).toString('base64'))+';\n');
outputs.set('package.json','{"private":true,"type":"module"}\n');
outputs.set('sources.json',JSON.stringify(sources));
if(createHash('sha256').update(outputs.get('sources.json')).digest('hex')!==dep.sourceIndexSha256)
    throw Error('Wrong source registry');
outputs.set('catalog.js','export const files='+JSON.stringify(catalog)+', release='+info.release+', operators='+info.operators+';\n');
outputs.set('symbols.js','export default '+JSON.stringify(symbols)+';\n');
mkdirSync(out,{recursive:true});
for(const [file,data] of outputs){
    const dest=join(out,file);
    if(existsSync(dest)&&readFileSync(dest).equals(Buffer.from(data)))continue;
    writeFileSync(dest+'.new',data,{flag:'wx'});
    renameSync(dest+'.new',dest);
}
console.log({files:catalog.length,demoFiles:demoTree.length,modules:modules.size,release:info.release,operators:info.operators,
    installedBytes:Array.from(outputs.values()).reduce((n,d)=>n+Buffer.byteLength(d),0)});
