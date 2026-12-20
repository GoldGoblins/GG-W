// Finite affine coordinates stay exact until the conversion to screen
// geometry. This is a geometric display layer, separate from survey data.
export const modulus=(1n<<256n)-(1n<<32n)-977n;
const turn=2*Math.PI;
export function curvePoint(x,y){
    return typeof x==='bigint'&&typeof y==='bigint'&&x>=0n&&x<modulus&&y>=0n&&y<modulus&&
        (y*y-x*x*x-7n)%modulus===0n;
}
export function curveEmbedding(x,y,sigma=.12){
    if(!curvePoint(x,y)||!Number.isFinite(sigma)||sigma<0)throw new RangeError('Ogiltig punkt eller bredd');
    const angle=t=>turn*Number(t>modulus/2n?t-modulus:t)/Number(modulus);
    const u=angle(x),v=angle(y),out=new Float64Array(64);
    for(let k=1;k<=16;k++){
        const w=Math.exp(-.5*(sigma*k)**2);
        out.set([w*Math.cos(k*u),w*Math.sin(k*u),w*Math.cos(k*v),w*Math.sin(k*v)],4*(k-1));
    }
    return out;
}
// The first harmonic supplies the visible torus in units of field radius.
export function curvePosition(embedding){
    const [a,b,c,d]=embedding;
    const r=(1.10+.06*c)/Math.hypot(a,b);
    return [r*a,r*b,.06*d];
}
// Each numbered field covers 4096 candidates, including both ordinates.
// The nonzero stride permutes F_p, so the last (short) field closes a
// disjoint cover of all affine pairs. Field 0 is the fixed-size overview.
const width=4096n;
export const fieldCount=(modulus+width-1n)/width;
export function starField(number){
    if(typeof number!=='bigint'||number<0n||number>fieldCount)throw new RangeError('Ogiltigt stjärnfält');
    if(!number)return curveSample();
    const first=(number-1n)*width;
    return curveSample(8192,first,Number(modulus-first<width?modulus-first:width));
}
export function curveSample(limit=4096,first=0n,remaining=Infinity){
    const points=[];
    const stride=modulus*11400714819323198485n/(1n<<64n);
    let x=first*stride%modulus,marked=null;
    function extend(attempts){
        for(let i=0;i<attempts&&remaining>0&&points.length<limit;i++){
            remaining--;
            x=(x+stride)%modulus;
            let a=(x*x%modulus*x+7n)%modulus,y=1n;
            for(let e=(modulus+1n)/4n;e;e>>=1n){
                if(e&1n)y=y*a%modulus;
                a=a*a%modulus;
            }
            if(!curvePoint(x,y))continue;
            for(const b of y?[y,modulus-y]:[y]){
                if(points.length>=limit)break;
                if(marked?.x===x&&marked.y===b)continue;
                points.push({x,y:b,p:curvePosition(curveEmbedding(x,b))});
            }
        }
        return remaining>0&&points.length<limit;
    }
    function select(x,y){
        if(!curvePoint(x,y))return null;
        const index=points.findIndex(p=>p.x===x&&p.y===y);
        if(index>=0)return index;
        marked={x,y,p:curvePosition(curveEmbedding(x,y))};
        points[0]=marked;
        return 0;
    }
    return {points,extend,select};
}
