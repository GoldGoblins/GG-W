// Inclusive, unpolarized proton. These are fitted distributions in
// momentum fraction x at a factorization scale Q, not particle positions.
import {bjorken as x,scales as q,alphaScales,alphaValues,packed} from './RelationCloudQuarkData.js';
import {hPlanck,eV} from './RelationCloudAtoms.js';
export const hbarC=hPlanck*299792458/(2*Math.PI*eV*1e9); // GeV m
const lx=x.map(Math.log),lq=q.map(Math.log),la=alphaScales.map(Math.log);
let grid;
function interval(nodes,p){
    let a=0,b=nodes.length-1;
    while(b-a>1){
        const i=(a+b)>>1;
        if(p<nodes[i])b=i;else a=i;
    }
    return a;
}
// Shape-preserving Hermite on the logarithmic axes, including thresholds.
// Use a secant at the outermost knots. Interpolate x*f, not its logarithm:
// a heavy flavour can have exactly zero density below threshold.
function interpolate(nodes,y,i,p){
    const l=nodes[i],r=nodes[i+1],dx=r-l,a=y(i),b=y(i+1);
    if(p===l||a===b)return a;
    if(p===r)return b;
    const t=(p-l)/dx,m=(b-a)/dx;
    function slope(u,v,left,right){
        if(u*v<=0)return 0;
        return 3*(left+right)/((2*right+left)/u+(right+2*left)/v);
    }
    let m0=m,m1=m;
    if(i>0){
        const h=l-nodes[i-1];
        m0=slope((a-y(i-1))/h,m,h,dx);
    }
    if(i+2<nodes.length){
        const h=nodes[i+2]-r;
        m1=slope(m,(y(i+2)-b)/h,dx,h);
    }
    return a+(b-a)*t*t*(3-2*t)+dx*t*(1-t)*((1-t)*m0-t*m1);
}
export function supportedQ(Q){
    return Number.isFinite(Q)&&Q>=q[0]&&Q<=q.at(-1);
}
export function coupling(Q){
    if(!supportedQ(Q))return null;
    const log=Math.log(Q);
    return interpolate(la,j=>alphaValues[j],interval(la,log),log);
}
export function proton(xB,Q){
    if(!supportedQ(Q)||!Number.isFinite(xB)||xB<x[0]||xB>1)return null;
    grid??=new Float32Array(Uint8Array.from(atob(packed),c=>c.charCodeAt(0)).buffer);
    const X=Math.log(xB),L=Math.log(Q),i=interval(lx,X),j=interval(lq,L),row=q.length;
    const values=[];
    for(let k=0;k<11;k++){
        // Interpolate the small valence remainder itself. At very small x
        // fitting both large sea terms separately can reverse their order.
        const partner=k===5?4:k===6?3:-1;
        const along=u=>interpolate(lq,v=>{
            const p=(row*u+v)*11;
            return grid[p+k]-(partner>=0?grid[p+partner]:0);
        },j,L);
        values.push(interpolate(lx,along,i,X)+(partner>=0?values[partner]:0));
    }
    const [barB,barC,barS,barU,barD,d,u,s,c,b,g]=values;
    // LO electromagnetic DIS in the massless parton approximation. Near
    // flavour thresholds the fitted PDFs are not a full structure function.
    const F2=(4*(u+barU+c+barC)+d+barD+s+barS+b+barB)/9;
    return {x:xB,Q,g,u,d,s,c,b,barU,barD,barS,barC,barB,uv:u-barU,dv:d-barD,
        F2,total:values.reduce((a,b)=>a+b),alpha:coupling(Q)};
}
export function protonBudget(Q){
    if(!supportedQ(Q))return null;
    // Three-point Gauss quadrature in log x per grid interval. Do not
    // renormalize deficits due to interpolation, fit or missing small x.
    let up=0,down=0,momentum=0,gluon=0;
    for(let i=1;i<x.length;i++){
        const half=(lx[i]-lx[i-1])*.5,mid=(lx[i]+lx[i-1])*.5;
        for(let k=-1;k<=1;k++){
            const t=Math.exp(mid+k*half*Math.sqrt(.6)),r=proton(t,Q);
            const wt=half*(k===0?8:5)/9;
            up+=wt*r.uv;down+=wt*r.dv;
            momentum+=wt*t*r.total;gluon+=wt*t*r.g;
        }
    }
    return {Q,up,down,gluon,momentum,minX:x[0],maxX:1};
}
export function momentumSeries(Q){
    if(!supportedQ(Q))return null;
    return x.map(t=>proton(t,Q));
}
