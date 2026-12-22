/* Local continuation worker. No decimal file or external math library.
 * Binary splitting gives (p,q,t) for a block: p/q is the ratio to the
 * next coefficient and t/q the sum relative to the first coefficient.
 * For pi we use the Chudnovsky series, for e the factorial series. */
import {createModel,editSymbol} from './RelationCloudMath.js';
import {runProgram} from './RelationCloudData.js';

// One 32 MiB array for the running sum. BigInt temporaries, partial
// products and the enclosing process are outside that array.
const SUM_BYTES=32n*1024n*1024n;
export function registerBytes(last){
    const bits=((last+48n)*3322n+999n)/1000n;
    return 2n*((bits+36n+11n)/12n);
}
export function checkRange(start){
    const need=registerBytes(start+95n);
    if(start<1n||need>SUM_BYTES)
        throw RangeError('Summans register kräver '+need.toLocaleString('sv-SE')+' byte. Det rymmer 32 MiB.');
}

function split(pi,a,b){
    if(b-a===1){
        const k=BigInt(a+1);
        if(!pi)return [1n,k,k];
        const p=-(6n*k-5n)*(2n*k-1n)*(6n*k-1n);
        const q=10939058860032000n*k*k*k;
        return [p,q,(13591409n+545140134n*(k-1n))*q];
    }
    const mid=Math.floor((a+b)/2);
    const [p,q,t]=split(pi,a,mid),[r,s,u]=split(pi,mid,b);
    return [p*r,q*s,t*s+p*u];
}
function isqrt(n,bits){
    let x=1n<<(bits+7n);
    for(;;){
        const y=(x+n/x)>>1n;
        if(y>=x)return x;
        x=y;
    }
}
// Keep the two contributions separate through the last decimal addition.
// The geometric ADD operates on all 32 three-digit lanes, low lane first.
function windowSum(left,right,carry){
    const model=createModel({clouds:2,pointsPerCloud:32,phaseBits:12});
    for(let i=0;i<32;i++){
        editSymbol(model,i,Number(left%1000n),0);
        editSymbol(model,i+32,Number(right%1000n),0);
        left/=1000n;right/=1000n;
    }
    runProgram(model,[{operation:'ADD',source:0,target:1}]);
    let digits='';
    for(let i=32;i<64;i++){
        const sum=model.phaseSymbols[i]+carry;
        digits=String(sum%1000).padStart(3,'0')+digits;
        carry=Math.floor(sum/1000);
    }
    return digits;
}
// Stream the signed fixed-point sum through Logiklabb's real 14-bit
// registers, 2,048 lanes at a time. Two bits per lane are reserved for
// overflow/sign. Carry propagation and series products use the host.
function geometricAccumulator(bits){
    const size=2048,words=Math.ceil((Number(bits)+36)/12);
    const limbs=new Uint16Array(words);
    const model=createModel({clouds:2,pointsPerCloud:size,phaseBits:12});
    let adds=0,subs=0;
    function put(term){
        const subtract=term<0n,text=(subtract?-term:term).toString(16);
        const op={operation:subtract?'SUB':'ADD',source:0,target:1};
        if(text.length>3*words)throw RangeError('Summan ryms inte i registret.');
        let carry=0;
        for(let base=0;base<words;base+=size){
            const width=Math.min(size,words-base);
            for(let i=0;i<width;i++){
                const end=text.length-3*(base+i);
                const word=end>0?parseInt(text.slice(Math.max(0,end-3),end),16):0;
                editSymbol(model,i,word,0);
                editSymbol(model,size+i,limbs[base+i],0);
            }
            runProgram(model,[op]);
            if(subtract)subs++;else adds++;
            for(let i=0;i<width;i++){
                const k=i+size;
                const raw=model.phaseSymbols[k]+4096*model.rateSymbols[k];
                const signed=(raw>=8192?raw-16384:raw)+carry;
                limbs[base+i]=signed&4095;
                carry=signed>>12;
            }
        }
        if(carry)throw Error('Fel vid överföring av minnessiffra.');
    }
    function finish(){
        const hex='0123456789abcdef',buf=new Uint8Array(3*words);
        for(let i=0;i<words;i++){
            const v=limbs[words-1-i];
            buf[3*i]=hex.charCodeAt(v>>8);
            buf[3*i+1]=hex.charCodeAt((v>>4)&15);
            buf[3*i+2]=hex.charCodeAt(v&15);
        }
        return {sum:BigInt('0x'+new TextDecoder().decode(buf)),adds,subs};
    }
    return {put,finish};
}
export function calculateWindow(key,start,report=()=>{},direct=false){
    checkRange(BigInt(start));
    if(!['pi','e'].includes(key)||!Number.isSafeInteger(start))
        throw RangeError('Positionen ryms inte i den lokala beräkningen.');
    const n=start+95,pi=key==='pi',bits=BigInt(Math.ceil((n+48)*3.322));
    const scale=1n<<bits;
    let conventional=0n;
    const series=direct?{
        put(term){conventional+=term;},
        finish:()=>({sum:conventional,adds:0,subs:0})
    }:geometricAccumulator(bits);
    let coeff=scale,count=0;
    while(coeff!==0n){
        // At least the last 2^(m-1) factors in (2^m)! are >=2^(m-1).
        // Each pi ratio has magnitude < 2^-44. Do not construct very large
        // denominators for very small requests.
        const end=count+(Math.min(262143,Math.ceil(Number(bits)/(pi?352:90)))|1);
        const [p,q,t]=split(pi,count,end);
        series.put(coeff*t/q);
        coeff=coeff*p/q;
        count=end;
        report(count);
    }
    // At most 1e6 blocks, indices < 2.1e8. Each block truncation
    // costs < 1 unit and incoming coefficient errors stay below 2 units
    // (factorial contracts at least by half per block, pi much faster).
    // For pi, the weighted block sum and the missing tail relative to
    // their initial coefficient are each < 1e18. For e each is <= 3.
    const {sum,adds,subs}=series.finish();
    const guard=10n**26n;
    let low=sum-guard,high=sum+guard;
    if(pi){
        const root=isqrt(10005n<<(bits*2n),bits);
        const base=426880n<<bits;
        low=base*root/(sum+guard);
        high=base*(root+1n)/(sum-guard)+1n;
    }
    // floor(value * 10^n) = floor((value * 2^bits) * 5^n / 2^(bits-n)).
    // Retain every fractional bit for the carry. The interval must agree
    // before showing ANY digit, including zeros.
    const power=5n**BigInt(n),shift=bits-BigInt(n),cut=shift>>1n;
    const mask=(1n<<shift)-1n,mod=10n**96n;
    const lowerPart=low&((1n<<cut)-1n);
    const a=power*(low-lowerPart),b=power*lowerPart;
    const residue=(a&mask)+(b&mask);
    const c=Number(residue>>shift);
    if((residue&mask)+(high-low)*power>mask)throw Error('Öka beräkningsprecisionen.');
    const x=(a>>shift)%mod,y=(b>>shift)%mod;
    const digits=direct?((x+y+BigInt(c))%mod).toString().padStart(96,'0'):windowSum(x,y,c);
    return {digits,count,adds:adds+(direct?0:1),subs};
}

// Same series, precision and terms. Only the accumulator and final
// decimal addition change. Exclude the atlas read and worker start.
export function compareArithmetic(key,last=100000){
    const start=last-95;
    const geometric=[],ordinary=[];
    let result,sample;
    for(let i=0;i<6;i++){
        for(const direct of (i%2?[false,true]:[true,false])){
            const t=performance.now();
            const r=calculateWindow(key,start,()=>{},direct);
            const ms=performance.now()-t;
            if(sample!==undefined&&r.digits!==sample)throw Error('Metoderna gav olika siffror.');
            sample=r.digits;
            if(!direct)result=r;
            if(i)(direct?ordinary:geometric).push(ms);
        }
    }
    const median=list=>list.sort((a,b)=>a-b)[2];
    return {...result,start,geometric:median(geometric),ordinary:median(ordinary),runs:5};
}

if(typeof WorkerGlobalScope!=='undefined'&&globalThis instanceof WorkerGlobalScope){
    globalThis.onmessage=({data})=>{
        try{
            const result=data.compare?compareArithmetic(data.key):calculateWindow(data.key,data.start,terms=>postMessage({terms}));
            postMessage(result);
        }catch(error){postMessage({error:error.message});}
    };
}
