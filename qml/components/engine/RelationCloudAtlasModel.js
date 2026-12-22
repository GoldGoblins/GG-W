// One record for all three learned fields. Four trits per byte, 16 parity
// columns. The variable length payload has a leading one to preserve zeros.
const TRITS=2048, DATA=2032, FIELD=72;
export const packedProfile='pARChSIaGZWkhVokRmRGlJAFGkiYkYhEVaGIEiRlJggVFYKqmYJqEoqYBohpppRIhSoFFKIlgRImKJoYIJGaiGWqYRVRaFpgqBJqFlBQKlZCmiAUBSgllokGkloYUaQlGpRmmEqmVKCQUqREFliolYBWChimJCZBCSqlWYhRJoBQZpCGUSSAaBBCJSIghqBKRYhZhSIGiWYUlhEBWCEhQUoYRRViAWEQKRYmRBgImmIGpkCBCEEaVImVpVCBgYKYhgKBAApFhhBZpmCoYGRRCWlZAigCARlkRlglgWBqSaUpGYFEBIZlipAVplGCRZGKCmJQYGmEgiAiKVqBEWiZFQkJFQpgFUWQZigUBiAaEpCSGQFlkFUJFqpQQVYiEGKQIEQklBFBYCBRgBgGIiRiRJapAghECGABFEZGZgWmBJICFAiIpRGQUSImZaBSkpUphCRIVqZhSRGIgYAqkaEGBlAAUKBKEipQpBICaSCRpkqiZYiSAhUpkgIiEAooWgZEIJEYhYRWCSBgAYiUYVqIhioRFmooKCCoZpklWSZYaglkESFaEVEVYoEZAUhUJFCpYEFYlhqkEUmKRpKIFoamGiWQRAFUEJRBZpJhAiZFJFaZVQWaKGmpBkkYZKklqUoEmmlIiRFmUUVmSZZlAYaSmqlAaokgIKJUGQAAAKoAIVE=';

const bits=(number,n)=>number.toString(2).padStart(n,'0');
function encodeBand(band){
    // Use literals with a repeat flag, or Rice coding of signed differences.
    let prev=0,literal='',rice='';
    for(const value of band){
        const d=((value-prev+128)&255)-128,u=d<0?-2*d-1:2*d;
        literal+=value===prev?'0':'1'+bits(value,8);
        rice+='0'.repeat(u>>3)+'1'+bits(u&7,3);
        prev=value;
    }
    return literal.length<rice.length?'0'+literal:'1'+rice;
}
export function packProfile(weights,field=new Uint8Array(FIELD)){
    if(!(weights instanceof Uint8Array)||weights.length!==512||
        !(field instanceof Uint8Array)||field.length!==FIELD)throw Error('Fel antal modellvikter.');
    let binary='1'+encodeBand(weights.subarray(0,256))+encodeBand(weights.subarray(256));
    for(const v of field)binary+=bits(v,8);
    const digits=BigInt('0b'+binary).toString(3);
    if(digits.length>DATA)throw Error('Vikterna ryms inte i en post med kontrolltritar.');
    const record=new Uint8Array(TRITS/4),parity=new Uint8Array(TRITS-DATA);
    for(let i=0;i<digits.length;i++){
        const d=Number(digits[digits.length-1-i]);
        record[i>>2]|=d<<((i&3)*2);
        parity[i%16]=(parity[i%16]+3-d)%3;
    }
    for(let j=0;j<16;j++)record[(DATA+j)>>2]|=parity[j]<<((j&3)*2);
    return record;
}

export function unpackAtlas(record){
    if(!(record instanceof Uint8Array)||record.length!==512)throw Error('Fel längd på modellposten.');
    const parity=new Uint16Array(16);
    let digits='';
    for(let i=TRITS-1;i>=0;i--){
        const d=(record[i>>2]>>((i&3)*2))&3;
        if(d>2)throw Error('Ogiltig trit i modellposten.');
        parity[i%16]+=d;
        if(i<DATA)digits+=d;
    }
    if(parity.some(v=>v%3))throw Error('Modellens kontrolltritar stämmer inte.');
    let value=0n;
    for(const digit of digits)value=value*3n+BigInt(digit);
    const binary=value.toString(2);
    let at=1;
    function take(n){
        if(at+n>binary.length)throw Error('Ofullständig modellpost.');
        const part=parseInt(binary.slice(at,at+n),2);
        at+=n;
        return part;
    }
    const weights=new Uint8Array(512);
    for(const base of [0,256]){
        const rice=take(1);
        let prev=0;
        for(let i=0;i<256;i++){
            if(!rice){
                if(take(1))prev=take(8);
            }else{
                let q=0;
                while(!take(1))if(++q>31)throw Error('Ogiltig differens i modellposten.');
                const u=q*8+take(3);
                prev=(prev+((u&1)?-(u+1)/2:u/2))&255;
            }
            weights[base+i]=prev;
        }
    }
    const field=Uint8Array.from({length:FIELD},()=>take(8));
    if(at!==binary.length||!packProfile(weights,field).every((v,i)=>record[i]===v))
        throw Error('Ogiltig modellpost.');
    return {weights,field};
}
export function unpackProfile(record){return unpackAtlas(record).weights;}
export function readAtlasModel(){
    return unpackAtlas(Uint8Array.from(atob(packedProfile),c=>c.charCodeAt(0)));
}

// The 72 sky coefficients: population size, 16 XYZ centres with a per-axis
// scatter in light-years, ten paired log-light/temperature knots, cluster scale.
export function readSky(field){
    const count=field[0]+256*field[1]+65536*field[2];
    if(!count)throw Error('Den tränade stjärnmodellen saknas.');
    const cells=Array.from({length:16},(_,i)=>{
        const k=3+3*i,word=field[k]+256*field[k+1]+65536*field[k+2];
        const centre=[0,6,12].map(s=>(((word>>s)&63)-31.5)*1e9);
        return {centre,sigma:(word>>>18)*2e8};
    });
    function light(first,n){
        const rows=Array.from({length:n},(_,i)=>{
            const k=51+2*(first+i);
            return [field[k]/20-6,field[k+1]/150+3.1];
        });
        return {n,rows};
    }
    return {count,cells,local:light(0,6),luminous:light(6,4),cluster:field[71]*4e6};
}
