/* Temporary, coordinate-authoritative registers in the machine's existing
 * packed tensor bank. The CPU implements the transition rule; decoded arrays
 * are operands, not retained register authority between phase boundaries.
 * A bounded operand cache compares current packed cells and page identity.
 * An unexposed resident draft can instead prove unchanged cells through its
 * private write generations; its page/pose/owner checks still run afresh.
 * The caller exclusively owns this operation snapshot. Serial diagnostic
 * edits are observed at the next boundary; concurrent mutation during a
 * multi-chunk fresh read is outside that owned-operation contract.
 * Only initially absent, non-weight pages are borrowed and removed on close.
 */
import * as P from './RelationCloudPagedGeometry.js';
import {isOwnedCausalRegisterMemory} from './RelationCloudGeometricComputer.js';

const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const integer=(n,lo,hi,code)=>{need(Number.isSafeInteger(n)&&n>=lo&&n<=hi,code);return n;};
const TYPES=new Map([[Float64Array,{bytes:8,set:'setFloat64',get:'getFloat64',floating:true}],
    [Float32Array,{bytes:4,set:'setFloat32',get:'getFloat32',floating:true}],
    [Int32Array,{bytes:4,set:'setInt32',get:'getInt32'}],[Uint32Array,{bytes:4,set:'setUint32',get:'getUint32'}],
    [Int16Array,{bytes:2,set:'setInt16',get:'getInt16'}],[Uint16Array,{bytes:2,set:'setUint16',get:'getUint16'}],
    [Int8Array,{bytes:1,set:'setInt8',get:'getInt8'}],[Uint8Array,{bytes:1,set:'setUint8',get:'getUint8'}]]);
const PHASE=/^[A-Za-z0-9_:/ .-]{1,80}$/;
// Eight KiB logical spans stay below Paged's contiguous-cell limit. Its
// inner proposal loop retains the cancellation fences for every 128 cells.
const CHUNK_WORDS=4096,MAX_NODES=65536,MAX_DEPTH=12,MAX_CACHE_ENTRY_BYTES=256*1024,EMPTY_ADDRESSES=new Uint32Array(0);
const COMPARE_WORDS=1024;
const LITTLE_ENDIAN=new Uint8Array(Uint16Array.of(1).buffer)[0]===1;
// Only this module can mark the exact owned reader closure. Wrappers, bound
// functions and proxies remain ordinary external bridges to their callers.
const coordinateWeightReaders=new WeakSet();
export const isCoordinateWeightsReader=reader=>coordinateWeightReaders.has(reader);
const coordinateBridges=new WeakMap();
export function isCoordinateRegisterBridge(transition,weights,beginScope,endScope){
    const proof=coordinateBridges.get(transition);
    return !!proof&&proof.weights===weights&&proof.beginScope===beginScope&&proof.endScope===endScope;
}

function arrayType(value){
    if(!ArrayBuffer.isView(value)||value instanceof DataView)return null;
    for(const [Type,spec] of TYPES)if(Object.getPrototypeOf(value)===Type.prototype){
        need(value.buffer instanceof ArrayBuffer,'REGISTERS_ARRAY_INVALID');
        return {Type,spec};
    }
    throw new RangeError('REGISTERS_ARRAY_INVALID');
}
function finiteArray(value,spec){if(spec.floating)for(const number of value)need(Number.isFinite(number),'REGISTERS_NONFINITE');}

export function createRegisterBridge({memory,pose,weightOffset,weightCount,shouldCancel,onPhase,shouldPublishPhase,maxBytes=16*1024*1024,maxCacheBytes=maxBytes,routeScratch=false}={}){
    need(memory?.schema===P.SINGLE_CLOUD_MEMORY_SCHEMA,'REGISTERS_MEMORY_INVALID');
    integer(weightOffset,0,P.MAX_SINGLE_CLOUD_BYTES/2,'REGISTERS_WEIGHTS_INVALID');
    integer(weightCount,1,P.MAX_SINGLE_CLOUD_BYTES/2,'REGISTERS_WEIGHTS_INVALID');
    need(2*(weightOffset+weightCount)<=memory.byteLength,'REGISTERS_WEIGHTS_INVALID');
    integer(maxBytes,P.PAGE_BYTES,P.MAX_SINGLE_CLOUD_BYTES,'REGISTERS_BUDGET_INVALID');
    need(maxBytes%P.PAGE_BYTES===0,'REGISTERS_BUDGET_INVALID');
    integer(maxCacheBytes,0,maxBytes,'REGISTERS_BUDGET_INVALID');
    need(shouldCancel===undefined||typeof shouldCancel==='function','REGISTERS_CALLBACK_INVALID');
    need(onPhase===undefined||typeof onPhase==='function','REGISTERS_CALLBACK_INVALID');
    need(shouldPublishPhase===undefined||typeof shouldPublishPhase==='function','REGISTERS_CALLBACK_INVALID');
    need(typeof routeScratch==='boolean','REGISTERS_ROUTING_INVALID');
    // Validate the original pose before making an owned copy, then use a read
    // to ensure its source arrays did not change during that capture.
    let handle=P.prepareMemory(memory,pose,{admitted:true}),ownedPose;
    try{ownedPose={centers:pose.centers.slice(),frames:pose.frames.slice()};P.read16(handle,weightOffset*2);}
    finally{P.releaseMemory(handle);}
    handle=P.prepareMemory(memory,ownedPose,{admitted:true,...(routeScratch?{scratch:{weightOffset,weightCount}}:{})});
    const initialPages=memory.pages,originalPages=new Set(memory.pages.map(page=>page.index)),borrowed=new Set(),arenaPages=[],registers=new WeakMap(),records=[],scopes=[],
        fullPages=Math.floor(memory.byteLength/P.PAGE_BYTES),firstWeightPage=Math.floor(2*weightOffset/P.PAGE_BYTES),
        lastWeightPage=Math.floor((2*(weightOffset+weightCount)-1)/P.PAGE_BYTES),caches=new Map(),
        weightRecord={start:weightOffset,words:weightCount,Type:Float64Array,length:weightCount,byteLength:weightCount*8,weight:true};
    // Core's read-only membership test identifies an unexposed resident draft,
    // never a caller option. Only this bridge can then write its scratch
    // coordinates. Public bridges retain complete cell comparisons below.
    const privateVersions=isOwnedCausalRegisterMemory(memory)?new Map():null;
    let closed=false,busy=false,inCallback=false,cursor=0,nextPage=0,cacheBytes=0,allocatedRegisterBytes=0;
    const counters={writtenHalfwords:0,writtenCells:0,readHalfwords:0,observedScalars:0,transitions:0,phaseCount:0,peakRegisterBytes:0,registerCount:0,
        cacheChecks:0,cacheHits:0,cacheMisses:0,cacheCellsRead:0,cachedScalars:0,unchangedStores:0,peakCacheBytes:0,writeWitnessHits:0,paddingHalfwords:0,
        privateWitnessHits:0,privateWitnessCells:0};
    const assertOpen=()=>need(!closed,'REGISTERS_CLOSED');
    function callback(fn){need(!inCallback,'REGISTERS_REENTRANT');inCallback=true;try{return fn();}finally{inCallback=false;}}
    function check(){assertOpen();if(shouldCancel&&callback(shouldCancel))throw new Error('GEOMETRIC_CANCELLED');assertOpen();}
    function ready(){assertOpen();need(!busy&&!inCallback,'REGISTERS_BUSY');}
    function beginScope(){
        ready();check();need(scopes.length<MAX_DEPTH,'REGISTERS_SCOPE_LIMIT');
        const token=Object.freeze({});scopes.push({token,cursor,records:records.length,retired:false});return token;
    }
    function endScope(token){
        // A failed transition closes the bridge before its caller's finally
        // runs. Retiring that same LIFO scope must preserve the original error.
        need(!busy&&!inCallback,'REGISTERS_BUSY');
        const scope=scopes[scopes.length-1];need(scope&&scope.token===token,'REGISTERS_SCOPE_INVALID');
        scopes.pop();scope.retired=true;
        for(let i=scope.records;i<records.length;i++){records[i].retired=true;discardCache(records[i]);}
        records.length=scope.records;cursor=scope.cursor;
        // Borrowed pages remain the owned high-water workspace. Reusing them
        // keeps Paged's page/pose identities and avoids allocation pulses.
        return true;
    }
    function close(){
        need(!inCallback,'REGISTERS_REENTRANT');if(closed)return false;closed=true;
        P.releaseMemory(handle);handle=null;
        // The memory is an exclusively owned operation snapshot. No original
        // page is removed or replaced, even if an operation faulted midway.
        if(Array.isArray(memory.pages)){
            const kept=memory.pages.filter(page=>!borrowed.has(page.index));
            memory.pages=kept.length===initialPages.length&&kept.every((page,index)=>page===initialPages[index])?initialPages:kept;
        }
        caches.clear();privateVersions?.clear();cacheBytes=0;return true;
    }
    function currentBytes(){return memory.pages.reduce((sum,page)=>sum+(borrowed.has(page.index)?P.PAGE_BYTES:0),0);}
    function stats(){return {...counters,closed,registerBytes:closed?0:currentBytes(),reservedBytes:closed?0:arenaPages.length*P.PAGE_BYTES,
        borrowedPages:closed?0:borrowed.size,activeRegisterBytes:closed?0:cursor*2,scopeDepth:scopes.length,
        cacheBytes,cacheEntries:caches.size,workspaceBytes:closed?0:currentBytes()+cacheBytes,
        budgetBytes:maxBytes,cacheLimitBytes:maxCacheBytes,cacheEntryLimitBytes:MAX_CACHE_ENTRY_BYTES,
        scope:'Coordinate pages plus private observed-value/cell-witness typed arrays. Public cache hits inspect every physical cell; unexposed resident draft witnesses check private page generations. Both check current page identity and pose; excludes CPU operands, JS metadata, runtime and rendering.'};}
    function discardCache(record){const entry=caches.get(record);if(entry){cacheBytes-=entry.bytes;caches.delete(record);}}
    function evictFor(bytes,reserved=arenaPages.length*P.PAGE_BYTES){
        while(caches.size&&(cacheBytes+bytes>maxCacheBytes||reserved+cacheBytes+bytes>maxBytes))discardCache(caches.keys().next().value);
        return cacheBytes+bytes<=maxCacheBytes&&reserved+cacheBytes+bytes<=maxBytes;
    }
    function reserve(words,Type,spec,length){
        // A Float32/64 or 32-bit integer begins on a complete packed cell.
        // Padding belongs to this scratch cursor and its existing budget;
        // scopes rewind it with the register, never a saved model address.
        const start=words&&spec.bytes>=4?cursor+cursor%2:cursor;
        need(words<=Math.floor(maxBytes/2)-start,'REGISTERS_BUDGET_EXCEEDED');
        const end=start+words,required=Math.ceil(end/(P.PAGE_BYTES/2));
        evictFor(0,Math.max(required,arenaPages.length)*P.PAGE_BYTES);
        while(arenaPages.length<required){
            while(nextPage<fullPages&&(originalPages.has(nextPage)||nextPage>=firstWeightPage&&nextPage<=lastWeightPage))nextPage++;
            need(nextPage<fullPages,'REGISTERS_CAPACITY_EXCEEDED');arenaPages.push(nextPage);borrowed.add(nextPage++);
        }
        const record={start,words,Type,spec,length,byteLength:length*spec.bytes,retired:false};
        counters.paddingHalfwords+=start-cursor;cursor=end;records.push(record);counters.registerCount++;return record;
    }
    function physical(logical){const page=Math.floor(logical/(P.PAGE_BYTES/2));return arenaPages[page]*P.PAGE_BYTES+(logical%(P.PAGE_BYTES/2))*2;}
    function* ranges(record,first,length){
        let at=0;
        while(at<length){const logical=record.start+first+at,page=Math.floor(logical/(P.PAGE_BYTES/2)),half=logical%(P.PAGE_BYTES/2),
            index=record.weight?page:arenaPages[page];
            let count=Math.min(length-at,P.PAGE_BYTES/2-half);
            // Paged already admits and observes every page of a contiguous
            // span. Join only physically adjacent pages of this <=8KiB chunk.
            while(count<length-at&&count<CHUNK_WORDS){
                const nextPage=page+Math.floor((half+count)/(P.PAGE_BYTES/2)),nextIndex=record.weight?nextPage:arenaPages[nextPage];
                if(nextIndex!==index+nextPage-page)break;
                count+=Math.min(length-at-count,CHUNK_WORDS-count,P.PAGE_BYTES/2);
            }
            yield {address:index*P.PAGE_BYTES+half*2,first:at,count,index};at+=count;
        }
    }
    function rawWords(bytes,first,count){
        if(first+count*4>bytes.length){const padded=new Uint8Array(count*4);padded.set(bytes.subarray(first));return rawWords(padded,0,count);}
        const offset=bytes.byteOffset+first;
        if(LITTLE_ENDIAN&&offset%4===0)return new Uint32Array(bytes.buffer,offset,count);
        const result=new Uint32Array(count),view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
        for(let i=0;i<count;i++)result[i]=view.getUint32(first+i*4,true);return result;
    }
    function wordBytes(words){
        if(LITTLE_ENDIAN)return new Uint8Array(words.buffer,words.byteOffset,words.byteLength);
        const result=new Uint8Array(words.byteLength),view=new DataView(result.buffer);
        for(let i=0;i<words.length;i++)view.setUint32(i*4,words[i],true);return result;
    }
    function readChunk(record,first,target){
        for(const range of ranges(record,first,Math.ceil(target.length/2))){
            const skip=range.address%4,count=Math.ceil((skip+range.count*2)/4),
                words=P.read32Range(handle,range.address-skip,count),bytes=wordBytes(words),
                targetFirst=range.first*2,length=Math.min(range.count*2,target.length-targetFirst);
            target.set(bytes.subarray(skip,skip+length),targetFirst);counters.readHalfwords+=words.length*2;
        }
    }
    function commitCells(address,values,options,entry=null){
        const result=P.write32Range(handle,address,values,options);
        if(privateVersions){
            // A page generation also invalidates a neighbouring halfword's
            // witness when two small registers share one packed cell.
            const first=Math.floor(address/P.PAGE_BYTES),last=Math.floor((address+values.length*4-1)/P.PAGE_BYTES);
            for(let index=first;index<=last;index++)privateVersions.set(index,(privateVersions.get(index)??0)+1);
        }
        // The range writer independently verifies every proposal, then commits
        // without callbacks. Capture these exact cells before the next range's
        // cancellation hook, not after the enclosing multi-page chunk.
        if(entry)captureCommitted(entry,address,values.length);
        // Only borrowed arena pages can reach this writer. Paged reports the
        // actual committed additions, including zero stores that allocate no
        // page. Updating a peak does not need another full page-table scan.
        allocatedRegisterBytes+=result.pagesAllocated*P.PAGE_BYTES;
        counters.peakRegisterBytes=Math.max(counters.peakRegisterBytes,allocatedRegisterBytes);
    }
    function writeChunk(record,first,bytes,entry=null){
        const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),
            halfAt=at=>at+2<=bytes.length?view.getUint16(at,true):bytes[at];
        for(const range of ranges(record,first,Math.ceil(bytes.length/2))){
            for(let index=range.index;index<=Math.floor((range.address+range.count*2-1)/P.PAGE_BYTES);index++)
                need(borrowed.has(index),'REGISTERS_ADDRESS_INVALID');
            let address=range.address,at=range.first*2,remaining=range.count;
            if(address%4){check();const previous=P.read32(handle,address-2);counters.readHalfwords+=2;
                // No callback may alter the neighbour between observation and
                // this one-cell commit. The cancellation fence is just above.
                commitCells(address-2,Uint32Array.of(((previous&65535)|(halfAt(at)<<16))>>>0),undefined,entry);
                counters.writtenCells++;address+=2;at+=2;remaining--;
            }
            const cells=Math.floor(remaining/2);
            if(cells){commitCells(address,rawWords(bytes,at,cells),{shouldCancel:()=>{check();return false;}},entry);
                counters.writtenCells+=cells;address+=cells*4;at+=cells*4;remaining-=cells*2;}
            if(remaining){check();const previous=P.read32(handle,address);counters.readHalfwords+=2;
                commitCells(address,Uint32Array.of(((previous&0xffff0000)|halfAt(at))>>>0),undefined,entry);
                counters.writtenCells++;}
        }
    }
    function pageAt(index){
        const pages=memory.pages;let lo=0,hi=pages.length;
        while(lo<hi){const middle=(lo+hi)>>>1;if(pages[middle].index<index)lo=middle+1;else hi=middle;}
        return lo<pages.length&&pages[lo].index===index?pages[lo]:null;
    }
    function validCells(cells){return cells instanceof Uint32Array&&cells.buffer instanceof ArrayBuffer&&cells.length===P.WORDS_PER_PAGE
        &&cells.byteOffset===0&&cells.buffer.byteLength===P.PAGE_BYTES;}
    function witness(record){
        // The budget includes both the immutable numeric observation and every
        // physical cell needed to justify it. Nothing is reserved for the
        // theoretical matrix size. JS descriptor overhead is reported by scope.
        if(!record.words||!maxCacheBytes)return null;
        const totalCells=Math.ceil((record.start%2+record.words)/2),bytes=record.byteLength+totalCells*4;
        // Reject an entry that cannot fit before allocating descriptors or
        // evicting useful smaller observations.
        if(bytes>MAX_CACHE_ENTRY_BYTES||bytes>maxCacheBytes||bytes>maxBytes-arenaPages.length*P.PAGE_BYTES||!evictFor(bytes))return null;
        const segments=[];let first=0,cellCount=0;
        while(first<record.words){const address=record.weight?2*(record.start+first):physical(record.start+first),
            index=Math.floor(address/P.PAGE_BYTES),half=(address%P.PAGE_BYTES)/2,
            count=Math.min(record.words-first,P.PAGE_BYTES/2-half),cell=Math.floor(half/2),cells=Math.ceil((half+count)/2)-cell,
            page=pageAt(index);
            segments.push({index,first,count,half,cell,cells,offset:cellCount,page,source:page?.cells??null,
                ...(privateVersions?{generation:privateVersions.get(index)??0}:{})});
            first+=count;cellCount+=cells;
        }
        need(cellCount===totalCells,'REGISTERS_WITNESS_INVALID');
        return {segments,cells:new Uint32Array(cellCount),bytes,observed:null,stable:true};
    }
    function captureCells(entry,first,count){
        if(!entry)return;
        const end=first+count;
        for(const segment of entry.segments){
            const begin=Math.max(first,segment.first),last=Math.min(end,segment.first+segment.count);if(begin>=last)continue;
            const page=pageAt(segment.index),source=page?.cells??null;
            if(page!==segment.page||source!==segment.source||source&&!validCells(source)){entry.stable=false;return;}
            const a=Math.floor((segment.half+begin-segment.first)/2),b=Math.ceil((segment.half+last-segment.first)/2);
            for(let at=a;at<b;at++)entry.cells[segment.offset+at-segment.cell]=source?source[at]:0;
            if(privateVersions)segment.generation=privateVersions.get(segment.index)??0;
        }
    }
    function captureCommitted(entry,address,count){
        while(count){
            const index=Math.floor(address/P.PAGE_BYTES),first=(address%P.PAGE_BYTES)/4,span=Math.min(count,P.WORDS_PER_PAGE-first),
                segment=entry.segments.find(value=>value.index===index);
            if(!segment){entry.stable=false;return;}
            const page=pageAt(index),source=page?.cells??null;
            if(segment.committed===undefined){segment.page=page;segment.source=source;segment.committed=0;}
            if(page!==segment.page||source!==segment.source||source&&!validCells(source)){entry.stable=false;return;}
            const begin=Math.max(first,segment.cell),end=Math.min(first+span,segment.cell+segment.cells);
            for(let at=begin;at<end;at++)entry.cells[segment.offset+at-segment.cell]=source?source[at]:0;
            if(privateVersions)segment.generation=privateVersions.get(index)??0;
            segment.committed+=end-begin;address+=span*4;count-=span;
        }
    }
    function sameCells(entry){
        // Empty read runs Paged's exclusive-owner, memory-table and immutable
        // pose checks. Matching raw coordinates can reuse ONLY our previously
        // margin-checked, private observation. Any different page/cell takes
        // the normal geometric decoder again (including its margin checks).
        // The machine owns this operation snapshot. Preflight callbacks may
        // change it diagnostically; after that fence, the witness comparison
        // and the caller's private operand copy are one synchronous interval.
        // There are NO callbacks or generator yields inside that interval.
        // Entries over 256 KiB are never cached and keep chunked fresh reads.
        check();P.read16Batch(handle,EMPTY_ADDRESSES);counters.cacheChecks++;
        const privateCurrent=privateVersions&&isOwnedCausalRegisterMemory(memory);
        for(const segment of entry.segments){
            const page=pageAt(segment.index),source=page?.cells??null;
            if(page!==segment.page||source!==segment.source||source&&!validCells(source))return false;
            if(privateCurrent&&segment.generation===(privateVersions.get(segment.index)??0)){
                counters.privateWitnessCells+=segment.cells;continue;
            }
            for(let at=0;at<segment.cells;at++){
                if((source?source[segment.cell+at]:0)!==entry.cells[segment.offset+at]){
                    counters.cacheCellsRead+=at+1;return false;
                }
            }
            counters.cacheCellsRead+=segment.cells;
            if(privateCurrent)segment.generation=privateVersions.get(segment.index)??0;
        }
        if(privateCurrent)counters.privateWitnessHits++;return true;
    }
    function* sameValues(values,observed){
        const left=new Uint8Array(values.buffer,values.byteOffset,values.byteLength),right=new Uint8Array(observed.buffer),
            aligned=left.byteOffset%4===0&&right.byteOffset%4===0,
            leftWords=aligned?new Uint32Array(left.buffer,left.byteOffset,Math.floor(left.length/4)):null,
            rightWords=aligned?new Uint32Array(right.buffer,right.byteOffset,Math.floor(right.length/4)):null;
        for(let first=0;first<left.length;first+=COMPARE_WORDS*2){check();const end=Math.min(first+COMPARE_WORDS*2,left.length);
            // Host-endian word equality is exact byte equality. Preserve the
            // original cancellation/yield chunk and inspect every tail byte.
            let byte=first;
            if(aligned){const wordEnd=Math.floor(end/4);for(let word=first/4;word<wordEnd;word++)
                if(leftWords[word]!==rightWords[word])return false;byte=wordEnd*4;}
            for(;byte<end;byte++)if(left[byte]!==right[byte])return false;yield;}
        return true;
    }
    function* cached(record,computed=null){
        const entry=caches.get(record);if(!entry)return null;
        check();
        if(computed&&!(yield* sameValues(computed,entry.observed)))return null;
        if(!sameCells(entry)){counters.cacheMisses++;discardCache(record);return null;}
        counters.cacheHits++;counters.cachedScalars+=record.length;
        caches.delete(record);caches.set(record,entry);
        const result=new record.Type(entry.observed);if(!record.weight)registers.set(result,record);return result;
    }
    function* retain(record,entry,result){
        if(!entry||!entry.stable)return;
        if(!sameCells(entry))return;
        // The caller receives a different buffer. Mutating a decoded operand
        // or returned phase tree can never mutate cache authority.
        entry.observed=new record.Type(result);
        discardCache(record);if(!evictFor(entry.bytes))return;
        caches.set(record,entry);cacheBytes+=entry.bytes;counters.peakCacheBytes=Math.max(counters.peakCacheBytes,cacheBytes);
    }
    function capture(value,mode){
        const seen=new Map(),active=new Set();let nodes=0,bytes=0;
        function visit(next,depth){
            need(++nodes<=MAX_NODES&&depth<=MAX_DEPTH,'REGISTERS_TREE_LIMIT');
            if(next===null||typeof next==='boolean')return {kind:'scalar',value:next};
            if(typeof next==='number'){need(Number.isFinite(next),'REGISTERS_NONFINITE');return {kind:'scalar',value:next};}
            if(typeof next==='string'){need(next.length<=256,'REGISTERS_TREE_LIMIT');return {kind:'scalar',value:next};}
            need(next&&typeof next==='object','REGISTERS_TREE_INVALID');
            need(!active.has(next),'REGISTERS_TREE_CYCLE');if(seen.has(next))return seen.get(next);
            const typed=arrayType(next);
            if(typed){
                const {Type,spec}=typed,length=next.length,record=registers.get(next);
                integer(length,0,Math.floor(maxBytes/spec.bytes),'REGISTERS_ARRAY_LIMIT');
                if(record)need(!record.retired&&record.Type===Type&&record.length===length&&next.byteLength===record.byteLength,'REGISTERS_ARRAY_STALE');
                const write=mode==='leave'||!record;
                if(write)finiteArray(next,spec);
                let values=null;
                if(write){bytes+=length*spec.bytes;need(bytes<=maxBytes,'REGISTERS_TREE_LIMIT');values=new Type(length);values.set(next);}
                const result={kind:'array',original:next,Type,spec,length,record,write,mode,values};seen.set(next,result);return result;
            }
            const array=Array.isArray(next),prototype=Object.getPrototypeOf(next);
            need(array||prototype===Object.prototype||prototype===null,'REGISTERS_TREE_INVALID');
            const keys=Object.keys(next);need(keys.length<=65536,'REGISTERS_TREE_LIMIT');
            const result={kind:array?'list':'object',entries:[],length:array?next.length:undefined};
            if(array)need(next.length===keys.length&&keys.every((key,index)=>key===String(index)),'REGISTERS_TREE_INVALID');
            seen.set(next,result);active.add(next);
            for(const key of keys){need(!['__proto__','prototype','constructor'].includes(key),'REGISTERS_TREE_INVALID');
                const property=Object.getOwnPropertyDescriptor(next,key);need(property&&Object.hasOwn(property,'value'),'REGISTERS_TREE_INVALID');
                result.entries.push([key,visit(property.value,depth+1)]);
            }
            active.delete(next);return result;
        }
        return visit(value,0);
    }
    function* writeArray(record,values){
        const {spec,length}=record,perChunk=Math.floor((CHUNK_WORDS*2)/spec.bytes),
            // Even halfword starts make every complete chunk cell-aligned.
            // Odd starts share a cell across chunks and retain fresh decoding.
            entry=record.start%2===0?witness(record):null;
        for(let first=0;first<length;first+=perChunk){check();const count=Math.min(perChunk,length-first),size=count*spec.bytes,
            bytes=LITTLE_ENDIAN?new Uint8Array(values.buffer,values.byteOffset+first*spec.bytes,size):new Uint8Array(size);
            if(!LITTLE_ENDIAN){const view=new DataView(bytes.buffer);for(let at=0;at<count;at++)view[spec.set](at*spec.bytes,values[first+at],true);}
            // These pages did not exist before this operation and cannot
            // contain weights or user data. Commit whole coordinate cells:
            // P.write32Range verifies every proposal against the owned pose,
            // with one bounded span admission instead of per-cell admissions.
            // A partial boundary observes and preserves the adjacent register.
            // Partial operation failure still removes the entire private arena.
            writeChunk(record,first*spec.bytes/2,bytes,entry);
            counters.writtenHalfwords+=Math.ceil(size/2);yield;
        }
        return entry;
    }
    function writtenObservation(record,values,entry){
        if(!entry?.stable||entry.segments.some(segment=>segment.committed!==segment.cells)||!sameCells(entry))return null;
        // Each stored span was verified before publication, and every current
        // cell/page/pose was checked again above. No callback or yield lies
        // between that check and this independent operand copy. A changed cell
        // takes readArray's normal fresh geometric decoding instead.
        const result=new record.Type(values);entry.observed=values;
        discardCache(record);if(evictFor(entry.bytes)){caches.set(record,entry);cacheBytes+=entry.bytes;
            counters.peakCacheBytes=Math.max(counters.peakCacheBytes,cacheBytes);}
        registers.set(result,record);counters.observedScalars+=record.length;counters.writeWitnessHits++;return result;
    }
    function* readArray(record){
        const {spec,length,Type}=record,result=new Type(length),destination=new Uint8Array(result.buffer),
            perChunk=Math.floor((CHUNK_WORDS*2)/spec.bytes),entry=witness(record);
        for(let first=0;first<length;first+=perChunk){check();const count=Math.min(perChunk,length-first),size=count*spec.bytes,
            target=LITTLE_ENDIAN?destination.subarray(first*spec.bytes,first*spec.bytes+size):new Uint8Array(size);
            readChunk(record,first*spec.bytes/2,target);
            if(!LITTLE_ENDIAN){const view=new DataView(target.buffer);for(let at=0;at<count;at++)result[first+at]=view[spec.get](at*spec.bytes,true);}
            captureCells(entry,first*spec.bytes/2,Math.ceil(size/2));
            counters.observedScalars+=count;yield;
        }
        finiteArray(result,spec);yield* retain(record,entry,result);registers.set(result,record);return result;
    }
    function* materialize(node,seen){
        if(node.kind==='scalar')return node.value;
        if(seen.has(node))return seen.get(node);
        if(node.kind==='array'){
            const existing=node.record??registers.get(node.original),record=existing??reserve(Math.ceil(node.length*node.spec.bytes/2),node.Type,node.spec,node.length);
            need(!record.retired,'REGISTERS_ARRAY_STALE');
            registers.set(node.original,record);
            if(existing){const observed=yield* cached(record,node.mode==='leave'?node.values:null);
                if(observed){if(node.mode==='leave')counters.unchangedStores++;seen.set(node,observed);return observed;}}
            discardCache(record);
            if(node.mode==='leave'||!existing){const entry=yield* writeArray(record,node.values),result=writtenObservation(record,node.values,entry);
                if(result){seen.set(node,result);return result;}}
            const result=yield* readArray(record);seen.set(node,result);return result;
        }
        const result=node.kind==='list'?new Array(node.length):{};seen.set(node,result);
        for(const [key,value] of node.entries)result[key]=yield* materialize(value,seen);return result;
    }
    function sample(){
        const pages=memory.pages.filter(page=>borrowed.has(page.index)),value=routeScratch
            ?P.sampleHandle(handle,{limit:256,pageIndices:pages.map(page=>page.index)})
            :P.sample({...memory,pages},{limit:256,pose:ownedPose}),
            checked=new Uint32Array(value.addresses.length*2);
        for(let i=0;i<value.addresses.length;i++){checked[2*i]=value.addresses[i];checked[2*i+1]=value.addresses[i]+2;}
        // P.sample only constructs positions. The same cells are freshly
        // observed here before this isolated sample can leave the operation.
        P.read16Batch(handle,checked);counters.readHalfwords+=checked.length;
        return value;
    }
    function transition(phase,mode,value){
        ready();need(typeof phase==='string'&&PHASE.test(phase)&&(mode==='enter'||mode==='leave'),'REGISTERS_PHASE_INVALID');
        const input=capture(value,mode),scope=scopes[scopes.length-1]??null;
        return (function*(){ready();busy=true;
            try{need(!scope?.retired&&(scopes[scopes.length-1]??null)===scope,'REGISTERS_SCOPE_STALE');check();const result=yield* materialize(input,new Map());assertOpen();counters.transitions++;
                if(mode==='leave')counters.phaseCount++;
                let publish=!!onPhase;
                if(mode==='leave'&&publish&&shouldPublishPhase){publish=callback(shouldPublishPhase);need(typeof publish==='boolean','REGISTERS_PUBLICATION_GATE_INVALID');check();}
                if(mode==='leave'&&publish){const registerSample=sample();check();
                    callback(()=>onPhase({phase,mode,verified:true,registerSample,registerBytes:currentBytes(),observedScalars:counters.observedScalars,phaseCount:counters.phaseCount}));check();}
                return result;
            }catch(error){close();throw error;}
            finally{busy=false;}
        })();
    }
    function weights(fallback){
        ready();need(fallback instanceof Float64Array&&fallback.buffer instanceof ArrayBuffer&&fallback.length===weightCount,'REGISTERS_WEIGHTS_INVALID');
        return (function*(){ready();busy=true;
            try{check();const previous=yield* cached(weightRecord);if(previous)return previous;
                const result=new Float64Array(weightCount),entry=witness(weightRecord);
                for(let first=0;first<weightCount;first+=CHUNK_WORDS){check();const count=Math.min(CHUNK_WORDS,weightCount-first),
                    bytes=new Uint8Array(count*2);readChunk(weightRecord,first,bytes);const view=new DataView(bytes.buffer);
                    for(let i=0;i<count;i++)result[first+i]=view.getInt16(i*2,true)/1024;
                    captureCells(entry,first,count);
                    counters.observedScalars+=count;yield;
                }
                yield* retain(weightRecord,entry,result);assertOpen();return result;
            }catch(error){close();throw error;}
            finally{busy=false;}
        })();
    }
    coordinateWeightReaders.add(weights);
    coordinateBridges.set(transition,{weights,beginScope,endScope});
    return Object.freeze({transition,weights,close,stats,beginScope,endScope});
}
