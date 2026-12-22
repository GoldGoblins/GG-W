// Pin only the local instruments. Do not execute vendor scripts or installers.
import {createHash} from 'node:crypto';
import {gzipSync,gunzipSync} from 'node:zlib';
import {readFileSync,existsSync,mkdirSync,renameSync,writeFileSync} from 'node:fs';
import {dirname,join} from 'node:path';

const root=dirname(import.meta.dirname),out=join(root,'.runtime/aquarius-v5');
const {colonytech:spec}=JSON.parse(readFileSync(join(root,'config/dependencies.json')));
const hash=data=>createHash('sha256').update(data).digest('hex');
const outputs=new Map(),notices=new Map();
async function prepare([name,item]){
    const {repo,path,sha256}=item,rev=spec.revisions[repo],binary=path.endsWith('.wasm');
    const file=join(out,binary?name+'.js':'COLONY-'+name);
    let bytes;
    if(existsSync(file)){
        const old=readFileSync(file);
        if(!binary)bytes=old;
        else{
            const m=/^export default "([A-Za-z0-9+/=]+)";\n$/.exec(old.toString());
            if(m)try{bytes=gunzipSync(Buffer.from(m[1],'base64'),{maxOutputLength:1_000_000});}catch{}
        }
    }
    if(!bytes||hash(bytes)!==sha256){
        if(!process.argv.includes('--fetch'))throw Error('Missing or changed '+name+' · node packaging/build_colony.mjs --fetch');
        const res=await fetch('https://raw.githubusercontent.com/colonytech/'+repo+'/'+rev+'/'+path,
            {redirect:'error',signal:AbortSignal.timeout(30000)});
        if(!res.ok)throw Error('Download failed for '+name+' · '+res.status);
        bytes=Buffer.from(await res.arrayBuffer());
        if(hash(bytes)!==sha256)throw Error('Wrong ColonyTech snapshot · '+name);
    }
    if(binary){
        const mod=new WebAssembly.Module(bytes);
        if(WebAssembly.Module.imports(mod).length)throw Error('Expected freestanding '+name);
        outputs.set(file,'export default "'+gzipSync(bytes,{level:9}).toString('base64')+'";\n');
    }else{
        outputs.set(file,bytes);
        notices.set(name,bytes.toString());
    }
}
const entries=Object.entries(spec.files);
for(let i=0;i<entries.length;i+=4)await Promise.all(entries.slice(i,i+4).map(prepare));
const licenses=entries.filter(([n])=>notices.has(n)).map(([n,{repo,path}])=>
    'colonytech/'+repo+' · '+path+'\n'+notices.get(n)).join('\n\n');
outputs.set(join(out,'COLONY-LICENSES'),licenses);
outputs.set(join(out,'colonyNotices.js'),'export default '+JSON.stringify(licenses)+';\n');
mkdirSync(out,{recursive:true});
for(const [file,data] of outputs){
    if(existsSync(file)&&readFileSync(file).equals(Buffer.from(data)))continue;
    writeFileSync(file+'.new',data,{flag:'wx'});
    renameSync(file+'.new',file);
}
console.log('ColonyTech · verified',entries.length-notices.size,'offline kernels and',notices.size,'license/notice files');
