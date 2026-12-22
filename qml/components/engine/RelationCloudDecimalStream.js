/* Exact forward/backward digit stream. The constant after removing emitted
 * digits is inside the open interval (a/t, (a+q)/t). Refine pi by
 * P_k=2+k P_(k+1)/(2k+1), 3<P_k<4, P_1=pi. For e use the factorial
 * partial sum with remainder < 1/k!. No precision scale depends on the
 * requested address. Values grow only as digits are actually produced. */
import {createModel,editSymbol} from './RelationCloudMath.js';
import {runProgram} from './RelationCloudData.js';

const B=4096;
function trim(x){
    while(x.length>1&&!x[x.length-1])x.pop();
    return x;
}
function compare(x,y){
    if(x.length!==y.length)return x.length-y.length;
    for(let i=x.length-1;i>=0;i--)if(x[i]!==y[i])return x[i]-y[i];
    return 0;
}
function multiply(x,n){
    if(!n)return [0];
    if(n===1)return x;
    let r=0;
    const out=[];
    for(const word of x){
        r+=word*n;
        out.push(r%B);
        r=Math.floor(r/B);
    }
    while(r){out.push(r%B);r=Math.floor(r/B);}
    return out;
}
function divide(x,n){
    let r=0;
    const out=[];
    for(let i=x.length-1;i>=0;i--){
        r=r*B+x[i];
        out[i]=Math.floor(r/n);
        r%=n;
    }
    if(r)throw Error('Steget kunde inte inverteras exakt.');
    return trim(out);
}
export function digitStream(key){
    if(key!=='pi'&&key!=='e')throw Error('Okänd konstant.');
    const pi=key==='pi',registers=new Map(),history=[];
    let a=[pi?3:2],t=[1],q=[1],k=1,operations=0;
    function combine(x,y,sub=false){
        const len=Math.max(x.length,y.length),out=[];
        const width=Math.min(2048,2**Math.ceil(Math.log2(Math.max(8,len))));
        if(!registers.has(width))registers.set(width,createModel({clouds:2,pointsPerCloud:width,phaseBits:12}));
        const model=registers.get(width);
        let carry=0;
        for(let base=0;base<len;base+=width){
            const limit=Math.min(width,len-base);
            for(let i=0;i<limit;i++){
                editSymbol(model,i,y[base+i]??0,0);
                editSymbol(model,i+width,x[base+i]??0,0);
            }
            runProgram(model,[{source:0,target:1,operation:sub?'SUB':'ADD'}]);
            operations++;
            for(let i=width;i<width+limit;i++){
                const v=model.phaseSymbols[i]+B*model.rateSymbols[i];
                const value=carry+(v>=8192?v-16384:v);
                carry=value>>12;
                out.push(value&4095);
            }
        }
        if(carry<0)throw Error('Negativt intervall.');
        if(carry)out.push(carry);
        return trim(out);
    }
    function emit(){
        const before=k;
        for(;;){
            let digit=0;
            while(digit<9&&compare(a,multiply(t,digit+1))>=0)digit++;
            if(compare(combine(a,q),multiply(t,digit+1))<=0){
                a=multiply(combine(a,multiply(t,digit),true),10);
                q=multiply(q,10);
                history.push([digit,before]);
                return String(digit);
            }
            const m=pi?2*k+1:k+1;
            if(!Number.isSafeInteger(m*B))throw Error('För stor faktor.');
            a=combine(multiply(a,m),pi?multiply(q,k-1):q);
            if(pi)q=multiply(q,k);
            t=multiply(t,m);
            k++;
        }
    }
    function undo(){
        const [digit,before]=history.pop();
        q=divide(q,10);
        a=combine(divide(a,10),multiply(t,digit));
        while(k>before){
            k--;
            const m=pi?2*k+1:k+1;
            if(pi)q=divide(q,k);
            a=divide(combine(a,pi?multiply(q,k-1):q,true),m);
            t=divide(t,m);
        }
    }
    if(emit()!==(pi?'3':'2'))throw Error('Fel heltalsdel.');
    return {
        move(by){
            if(!Number.isSafeInteger(by)||Math.abs(by)>96)throw Error('Högst 96 siffror per steg.');
            if(by<0)for(let i=0;i>by&&history.length>1;i--)undo();
            else for(let i=0;i<by;i++)emit();
            return {count:history.length-1,digits:history.slice(Math.max(1,history.length-96)).map(h=>h[0]).join(''),operations};
        },
        state:()=>({a:a.slice(),t:t.slice(),q:q.slice(),k})
    };
}

if(typeof WorkerGlobalScope!=='undefined'&&globalThis instanceof WorkerGlobalScope){
    let stream;
    globalThis.onmessage=({data})=>{
        try{
            stream??=digitStream(data.key);
            postMessage(stream.move(data.by));
        }catch(error){postMessage({error:error.message});}
    };
}
