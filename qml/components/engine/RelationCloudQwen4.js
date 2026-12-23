// GG adaptation of Aquarius Lab / Merlin Numa's two-bit reuse threshold
// (qwen4_hwm1_state_table.h, Apache-2.0). There is no GPU offload here.
// Expert IDs refer to projected gate rows, not executable Qwen FFNs.
import {qwen4Layers,qwen4Notice} from './RelationCloudQwen4Data.js';
import {position} from './RelationCloudTritMemory.js';

export function createRouter(decks,encode,truth,base,topics){
    const plans=Array(6).fill(null);
    let volume=null,codes=null,recent=null,served=0,ranked=0;
    function installVolume(next){
        if(!volume){volume=next;plans.fill(null);}
    }
    function installRails(next){
        if(next.length!==3||next[0]!==0||next[1]!==1||next[2]!==3)throw Error('ROUTER_RAILS');
        codes=new Uint8Array(next);
        plans.fill(null);
    }
    // One layer is two 512-byte XYZ pages. Always verify the read-back
    // before replacing a pending training order. Keep Omni's cube isolated.
    function unpack(layer){
        const source=Uint8Array.from(atob(qwen4Layers[layer]),c=>c.charCodeAt(0));
        if(source.length!==1024)throw Error('ROUTER_PAGE');
        const page=volume?volume.put(source):source;
        if(page.length!==1024||page.some((v,i)=>v!==source[i]))throw Error('ROUTER_PBIT');
        const packed=new Uint8Array(1024);
        for(let i=0;i<4096;i++){
            const j=(i&2048)+position(i&2047,layer*2+(i>>11));
            const t=page[j>>2]>>(2*(j&3))&3;
            if(t===3)throw Error('ROUTER_TRIT');
            packed[i>>2]|=(codes?codes[t]:t)<<(2*(i&3));
        }
        return packed;
    }
    // Four groups of four trits. With Qbit's 00/01/11 rails the dot
    // product contribution is the sum of the two rails minus one.
    function route(packed,x){
        const table=new Int8Array(4*256);
        for(let j=0;j<4;j++){
            const offset=j*256;
            for(let k=0;k<4;k++){
                const size=1<<(k*2),v=x[4*j+k];
                for(let a=0;a<size;a++){
                    const s=table[offset+a];
                    table[offset+a+size]=s;
                    table[offset+a+2*size]=codes?s:s+v;
                    table[offset+a+3*size]=s+v;
                    table[offset+a]=s-v;
                }
            }
        }
        const ids=new Uint8Array(8),best=new Int16Array(8).fill(-32768);
        for(let e=0;e<256;e++){
            const i=e*4;
            const score=table[packed[i]]+table[256+packed[i+1]]+table[512+packed[i+2]]+table[768+packed[i+3]];
            if(score<=best[7])continue;
            let k=7;
            while(k>0&&score>best[k-1]){
                best[k]=best[k-1];ids[k]=ids[k-1];k--;
            }
            best[k]=score;ids[k]=e;
        }
        return ids;
    }
    function vote(plan,ids,exclude=-1){
        const scores=[0,0,0];
        let support=0;
        for(const e of ids){
            // A single previously seen row is not enough to promote.
            if(plan.heat[e]<(exclude<0?2:3))continue;
            const i=e*3;
            const n=plan.votes[i]+plan.votes[i+1]+plan.votes[i+2]-Number(exclude>=0);
            for(let c=0;c<3;c++)scores[c]+=(plan.votes[i+c]-Number(c===exclude))/n;
            support++;
        }
        const winner=scores.indexOf(Math.max(...scores));
        return {winner:support?winner:-1,scores,support};
    }
    function build(lane,layer,packed=unpack(layer),rank=true){
        const votes=new Uint8Array(768),heat=new Uint8Array(256);
        const plan={packed,layer,heat,votes,hot:0};
        const rows=decks[lane].slice(0,64).map((row,idx)=>{
            const label=truth(lane,row)-base[lane],ids=route(packed,encode(lane,row));
            for(const e of ids){
                votes[e*3+label]++;
                if(heat[e]<3&&++heat[e]===2)plan.hot++;
            }
            return {idx,ids,label};
        });
        if(!rank)return plan;
        // Leave out each row's own vote. Prioritise mistaken or unsupported
        // examples. Every row still occurs once per pass, no guard is read.
        for(const r of rows){
            const {scores,support}=vote(plan,r.ids,r.label);
            const correct=scores[r.label];scores[r.label]=-Infinity;
            r.margin=support?(correct-Math.max(...scores))/support:-1;
        }
        rows.sort((a,b)=>a.margin-b.margin||a.idx-b.idx);
        plan.order=Uint8Array.from(rows,r=>r.idx);
        plan.top=new Uint8Array(64);
        for(const r of rows)plan.top[r.idx]=r.ids[0];
        return plan;
    }
    function schedule(lane,count){
        const slot=count%64;
        // The first pass collects the 64 labelled examples in source order.
        if(count<64)return slot;
        const layer=(Math.floor(count/64)-1+lane*7)%40;
        let plan=plans[lane];
        if(!plan||plan.layer!==layer)plan=plans[lane]=build(lane,layer);
        return plan.order[slot];
    }
    function record(lane,count,idx){
        if(count<=64)return;
        const plan=plans[lane];
        recent={lane,layer:plan.layer,hot:plan.hot,expert:plan.top[idx],idx};
        served++;if(idx!==(count-1)%64)ranked++;
    }
    function reset(){
        plans.fill(null);recent=null;served=ranked=0;
    }
    function stats(){
        return {served,ranked,recent,qbit:!!codes,pbit:!!volume,
            bytes:plans.filter(Boolean).length*(1024+768+256+128)+(volume?.stats().bytes??0)+(codes?.byteLength??0)};
    }
    // Explicit queries stream all layers, one at a time. Never feed an
    // evaluation label or an observation into the local training deck.
    function predict(requests){
        const totals=requests.map(rows=>rows.map(()=>new Float64Array(3)));
        for(let l=0;l<40;l++){
            const packed=unpack(l);
            requests.forEach((rows,lane)=>{
                if(!rows.length)return;
                const plan=build(lane,l,packed,false);
                rows.forEach((row,i)=>{
                    const ids=route(packed,encode(lane,row));
                    const {scores,support}=vote(plan,ids);
                    if(support)for(let k=0;k<3;k++)totals[lane][i][k]+=scores[k]/support;
                });
            });
        }
        return totals.map((group,lane)=>group.map(row=>{
            const high=Math.max(...row);
            return high?base[lane]+row.indexOf(high):-1;
        }));
    }
    function report(value=''){
        const q=value.trim().toLowerCase();
        if(q==='licens')return qwen4Notice;
        if(q==='prov'){
            let hit=0,seen=0;
            const test=decks.map(rows=>rows.slice(80,96));
            const outputs=predict(test);
            const result=topics.map((name,lane)=>{
                let good=0;
                outputs[lane].forEach((label,i)=>{
                    if(label>=0)seen++;
                    if(label===truth(lane,test[lane][i]))good++;
                });
                hit+=good;return name+' '+good+'/16';
            });
            return 'Qwen4 · separat prov med 40 lager och lokala röster\n'+result.join(' · ')+
                '\n'+hit+'/96 rätt · '+(96-seen)+' utan stöd · /prov mäter hela Omni';
        }
        if(q)return 'Välj /qwen4, /qwen4 vind 4 -2, /qwen4 prov eller /qwen4 licens.';
        return 'Qwen4 · 40 projicerade lager × 256 expertval · 16 indata\n'+
            '80 XYZ-sidor · 40 KiB · '+(volume?'Pbit':'lokal läsning')+' · '+(codes?'Qbit':'tritar')+
            '\n'+(recent?topics[recent.lane]+' · lager '+(recent.layer+1)+'/40 · expert '+recent.expert+
            ' · '+recent.hot+' återanvända expertval\n'+served+' repetitioner · '+ranked+' med ändrad plats':
            'Först 64 träningsrader per område. Sedan får svåra exempel förtur.')+
            '\nStyr Omnis träning. /qwen4 prov mäter enbart expertvalen.';
    }
    return {installVolume,installRails,schedule,record,stats,reset,report,predict};
}
