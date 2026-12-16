// Node 24+. No package manager, postinstall scripts, compiler plugins or remote runtime.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {existsSync, readFileSync, mkdirSync, writeFileSync, lstatSync, renameSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {join, dirname} from 'node:path';
import {gzipSync} from 'node:zlib';

const root=dirname(import.meta.dirname);
const dep=JSON.parse(readFileSync(join(root,'config/dependencies.json'))).aquarius_computer;
const src=join(root,'.runtime/aquarius-computer'), out=join(root,'.runtime/aquarius-v5');
const git=(...args)=>execFileSync('git',['--no-replace-objects','-c','core.hooksPath='+(process.platform==='win32'?'NUL':'/dev/null'),
    '-c','credential.helper=','-c','http.extraHeader=','-c','protocol.allow=never','-c','protocol.https.allow=always',
    '-c','core.longpaths=true','-c','core.autocrlf=false',...args],{cwd:root,windowsHide:true,encoding:'utf8',
    env:{...process.env,GIT_LFS_SKIP_SMUDGE:'1',GIT_TERMINAL_PROMPT:'0'}});
if(!existsSync(src)&&process.argv.includes('--fetch')){
    git('clone','-q','--no-checkout','--depth','1','--single-branch',dep.source,src);
    if(git('-C',src,'rev-parse','HEAD').trim()!==dep.revision)
        git('-C',src,'fetch','-q','--depth','1','origin',dep.revision);
    git('-C',src,'checkout','-q','--detach',dep.revision);
}
if(!existsSync(src)||git('-C',src,'rev-parse','HEAD').trim()!==dep.revision)throw Error('Expected the pinned Aquarius checkout');
git('-C',src,'fsck','--full','--no-dangling');
const tree=git('-C',src,'ls-tree','-rz','HEAD').split('\0').filter(Boolean);
if(tree.length!==dep.files)throw Error('Incomplete Aquarius tree');
const modules=new Set(['crystalCore','crystalMorphology','softspaceTranscompiler','nativeIrToC','nativeIr',
    'monadPathways','softspaceUniversal','llvmFrontend','recursiveController','frozenSolver','softspaceIncrementalSeal',
    'crystalFusion','softspaceCoreWasm','sphere144Settling']);
const outputs=new Map(),catalog=[],symbols=[],sources=[],assets={};
for(const entry of tree){
    const [,hash,path]=/^100(?:644|755) blob ([a-f0-9]{40})\t(.+)$/.exec(entry)??[];
    if(!path||!lstatSync(join(src,path)).isFile())throw Error('Unexpected non-file in Aquarius');
    const data=readFileSync(join(src,path));
    if(createHash('sha1').update('blob '+data.length+'\0').update(data).digest('hex')!==hash)
        throw Error('Checkout differs from pinned source at '+path);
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
    const wasm=/^app\/web\/space\/softspace_(core|laws|optics|world)\.wasm$/.exec(path)?.[1];
    if(wasm){
        if(WebAssembly.Module.imports(new WebAssembly.Module(data)).length)throw Error('External WASM imports');
        assets[wasm]=data;
    }
}
const {info,crystal}=assets;
if(info.release!==dep.crystalRelease||crystal.length!==info.bytes||createHash('sha256').update(crystal).digest('hex')!==info.sha256)
    throw Error('Wrong founding crystal');
for(const id of modules)if(!outputs.has(id+'.js'))throw Error('Missing engine dependency');
for(const name of ['core','laws','optics','world','crystal']){
    const data=assets[name];
    outputs.set(name+'.js','export default '+JSON.stringify(gzipSync(data,{level:9}).toString('base64'))+';\n');
}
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
console.log({files:catalog.length,modules:modules.size,release:info.release,operators:info.operators,
    installedBytes:Array.from(outputs.values()).reduce((n,d)=>n+Buffer.byteLength(d),0)});
