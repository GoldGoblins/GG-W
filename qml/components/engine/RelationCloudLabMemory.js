import {observeGeometry} from './RelationCloudGeometry.js';
import * as Paged from './RelationCloudPagedGeometry.js';

// Private XYZ pages at the model's observed pose, never its tensor or guest RAM.
// The two lengths, active coefficients and one reversible delta fit in 17 pages
// (204 KiB of Float32 positions). Only the active result has a decoded cache.
const limit=32768,header=8;
const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);

// Bytes beyond the end of the new payload have an implicit zero operand.
// Applying this twice recovers the previous payload even after a size change.
function xor(bytes,current){
    for(let i=0;i<Math.min(bytes.length,current.length);i++)bytes[i]^=current[i];
}

export function labMemory(model){
    const scene=model?.scene;
    if(scene?.geometry?.clouds!==9)throw RangeError('LAB_MEMORY_GEOMETRY');
    return bank(observeGeometry(scene.geometry,scene.time).pose);
}

function bank(pose){
    let memory=null,cache=null,writes=0,reads=0,hits=0,undos=0,observations=0,canUndo=false;
    function observe(source,previous=false){
        const handle=Paged.prepareMemory(source,pose,{admitted:true});
        try{
            const length=Paged.read32(handle,0),prior=Paged.read32(handle,4);
            if(!length||length>limit||prior>limit||header+length+prior>source.byteLength)throw Error('LAB_MEMORY_LENGTH');
            const current=Paged.readBytes(handle,header,length);
            observations++;
            if(!previous)return current;
            const delta=Paged.readBytes(handle,header+length,prior);
            xor(delta,current);
            return delta;
        }finally{Paged.releaseMemory(handle);}
    }
    function publish(current,previous){
        const prior=previous?.length??0,length=current.length;
        const candidate=Paged.createMemory({byteLength:4*Math.ceil((header+length+prior)/4)});
        const handle=Paged.prepareMemory(candidate,pose);
        try{
            Paged.write32(handle,0,length);
            Paged.write32(handle,4,prior);
            Paged.loadBytes(handle,header,current);
            if(prior){
                const delta=previous.slice();
                xor(delta,current);
                Paged.loadBytes(handle,header+length,delta);
            }
        }finally{Paged.releaseMemory(handle);}
        // Verify both directions with fresh observations before publication.
        // No failed proposal can invalidate the last good bank or its cache.
        if(!equal(observe(candidate),current)||prior&&!equal(observe(candidate,true),previous))
            throw Error('LAB_MEMORY_ROUNDTRIP');
        memory=candidate;cache=null;canUndo=prior>0;
    }
    function put(bytes){
        if(!(bytes instanceof Uint8Array)||!(bytes.buffer instanceof ArrayBuffer)||!bytes.length||bytes.length>limit)
            throw RangeError('LAB_MEMORY_PAYLOAD');
        publish(new Uint8Array(bytes),memory?observe(memory):null);
        writes++;
        return true;
    }
    function read(){
        reads++;
        if(!memory)return new Uint8Array();
        if(cache)hits++;
        else cache=observe(memory);
        return cache.slice();
    }
    function undo(){
        if(!canUndo)return false;
        publish(observe(memory,true),null);
        undos++;
        return true;
    }
    function stats(){
        const coordinateBytes=memory?Paged.stats(memory).coordinateBytes:0,cacheBytes=cache?.byteLength??0;
        return {bytes:coordinateBytes+cacheBytes+pose.centers.byteLength+pose.frames.byteLength,
            coordinateBytes,cacheBytes,writes,reads,hits,observations,undos,canUndo};
    }
    return {put,read,undo,stats};
}
