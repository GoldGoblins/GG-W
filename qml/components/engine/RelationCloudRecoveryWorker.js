import {layout,createRecovery} from './RelationCloudRecovery.js';

// No URL or file name comes from a worker message. The built-in reader only
// visits the local catalog and the fixed list shipped with the portable model.
function localBlob(relative,start,end,tail){
    const url=new URL(relative,import.meta.url);
    if(url.protocol!=='file:')throw Error('Den inbyggda källan kräver lokala filer.');
    return new Promise((resolve,reject)=>{
        const req=new XMLHttpRequest();
        req.open('GET',url.href);
        if(end!==undefined)req.setRequestHeader('Range','bytes='+start+'-'+(end-(tail?0:1)));
        req.responseType='blob';
        req.timeout=30000;
        req.onerror=req.ontimeout=req.onabort=()=>reject(Error('Kunde inte läsa lokal fil.'));
        req.onload=()=>{
            if((req.status&&req.status!==200&&req.status!==206)||!(req.response instanceof Blob))
                reject(Error('Kunde inte läsa lokal fil.'));
            else resolve(req.response);
        };
        req.send();
    });
}

async function bundled(file,start,end){
    const tail=end===file.size;
    let blob;
    try{blob=await localBlob('./'+file.name,start,end,tail);}
    catch{throw Error('Kunde inte läsa '+file.name+'. Välj en komplett engine-mapp.');}
    // Qt can answer 200 even for Range. Request one extra byte at EOF to
    // detect a source which has grown since the file catalog was built.
    if(blob.size!==end-start){
        if(blob.size!==file.size)throw Error('Ändrad längd för '+file.name+'. Välj aktuell mapp.');
        blob=blob.slice(start,end);
    }
    return new Uint8Array(await blob.arrayBuffer());
}

async function source(mode,selected){
    if(mode==='none')return [layout(),null];
    if(mode==='folder'){
        const folder=new Map();
        for(const file of selected){
            const name=file.webkitRelativePath.split('/').slice(1).join('/');
            if(folder.has(name))throw Error('Flera filer med samma namn i mappen.');
            folder.set(name,file);
        }
        const missing=layout().files.filter(file=>!folder.has(file.name));
        if(missing.length)throw Error('Saknar '+missing.length+' filer, bland annat '+missing[0].name+'. Välj själva engine-mappen.');
        return [layout(name=>folder.get(name).size),async(file,start,end)=>
            new Uint8Array(await folder.get(file.name).slice(start,end).arrayBuffer())];
    }
    if(mode!=='bundled')throw Error('Okänd källa.');
    try{
        const catalog=JSON.parse(await (await localBlob('../../../FILE-CATALOG.json')).text());
        const sizes=new Map(catalog.files.map(row=>[row.path,row.bytes]));
        return [layout((name,original)=>sizes.get('qml/components/engine/'+name)??original),bundled];
    }catch{throw Error('Filkatalogen saknas. Välj den lokala engine-mappen.');}
}

let recovery=null,busy=false;
self.onmessage=async({data})=>{
    if(busy)return;
    busy=true;
    try{
        if(data.op==='init'){
            recovery?.close();
            const [index,read]=await source(data.mode,data.selected);
            recovery=createRecovery(index,read);
            const {files,total,resized}=index;
            postMessage({op:'ready',files,total,resized});
        }else if(data.op==='scan'){
            const result=await recovery.verify(progress=>postMessage({op:'progress',...progress}));
            postMessage({op:'done',...result});
        }else if(data.op==='preview'){
            const point=data.key!==undefined?recovery.locate(BigInt(data.key)):data;
            const result=await recovery.preview(point.id,point.offset);
            postMessage({op:'preview',...result});
        }
    }catch(error){postMessage({op:'error',message:error.message});}
    finally{busy=false;}
};
