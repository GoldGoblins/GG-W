// Gaia DR3 angular source counts. Same order-6 holdout as skyDensity in LabLessons.
import {gaiaCounts,gaiaOrder} from './RelationCloudGaiaCounts.js';

const n=1<<gaiaOrder,side=n*n,spread=new Uint16Array(n),rad=Math.PI/180;
for(let x=0;x<n;x++)for(let b=0;b<gaiaOrder;b++)spread[x]|=((x>>b)&1)<<(2*b);
const pixel=(f,x,y)=>f*side+spread[x]+2*spread[y];

// HEALPix ang2pix NESTED. The ascending and descending edge lines are
// linear in sin(dec) in the equatorial belt and converge in each polar cap.
function nested(t,z){
    const a=Math.abs(z);
    if(a<=2/3){
        const j=Math.floor(n*(.5+t-.75*z)),k=Math.floor(n*(.5+t+.75*z));
        const u=j>>gaiaOrder,v=k>>gaiaOrder;
        return pixel(u===v?u|4:u<v?u:v+8,k&(n-1),n-1-(j&(n-1)));
    }
    const f=Math.floor(t),r=n*Math.sqrt(Math.max(0,3*(1-a)));
    const j=Math.min(n-1,Math.floor((t-f)*r)),k=Math.min(n-1,Math.floor((1+f-t)*r));
    return z>0?pixel(f,n-1-k,n-1-j):pixel(f+8,j,k);
}
export function skyIndex(lonDeg,latDeg){
    if(!Number.isFinite(lonDeg)||!Number.isFinite(latDeg)||Math.abs(latDeg)>90)return -1;
    return nested(((lonDeg%360+360)%360)/90,Math.sin(rad*latDeg));
}

// The atlas is a regular grid. Evaluate longitude per column and
// sin(declination) per row, retaining skyIndex's exact rounding order.
export function projectSky(pixels,out,w,h){
    const lon=new Float64Array(w);
    for(let x=0;x<w;x++){
        const a=(x+.5)*360/w;
        lon[x]=((a%360+360)%360)/90;
    }
    for(let y=0;y<h;y++){
        const z=Math.sin(rad*((y+.5)*180/h-90));
        for(let x=0;x<w;x++)out[y*w+x]=pixels[nested(lon[x],z)];
    }
    return out;
}

// Continue the stencil through lower face edges. South-cap neighbours
// rotate a quarter turn. There is no diagonal at a three-face vertex.
function around(f,x,y){
    if(x>=n||y>=n)return -1;
    if(x>=0&&y>=0)return pixel(f,x,y);
    if(x<0&&y<0)return f<4?pixel(f+8,n-1,n-1):f<8?-1:pixel(8+((f+2)&3),0,0);
    if(f>=8)return x<0?pixel(8+((f+3)&3),y,0):pixel(8+((f+1)&3),0,x);
    if(x<0)return pixel(f<4?f+4:8+((f+3)&3),n-1,y);
    return pixel(f<4?4+((f+1)&3):f+4,x,n-1);
}

// The same features serve training, optimizer trials and the sky texture.
// Mask complete parents before reading any neighbour, including across faces.
function stencil(logs,f,x,y,validate){
    const dx=(x&1)?1:-1,dy=(y&1)?1:-1;
    const a=logs[around(f,x+dx,y)],b=logs[around(f,x,y+dy)];
    const c=logs[around(f,x-2*dx,y)],d=logs[around(f,x,y-2*dy)];
    let near=(a+b)/2,far=(c+d)/2,diag=logs[around(f,x+dx,y+dy)];
    if(!Number.isFinite(near+far+diag)){
        if(!validate)return null;
        const outwardX=Number.isFinite(a)?a:c,outwardY=Number.isFinite(b)?b:d;
        near=(outwardX+outwardY)/2;
        far=((Number.isFinite(c)?c:a)+(Number.isFinite(d)?d:b))/2;
        if(!Number.isFinite(diag))diag=near;
        if(!Number.isFinite(near+far+diag))throw Error('Gaia stencil');
    }
    return [near,diag,far];
}
const reserved=i=>(i&63)<4;
// Region readout inspired by Laminar's sum and normalise operation.
// The features here are stellar source counts. Build once from unmasked
// directions, then combine nested regions without re-reading the atlas.
export function skyRegions(){
    const levels=[];
    for(let cells=64;cells<=4096;cells*=4){
        const sums=new Float32Array(2*gaiaCounts.length/cells);
        const child=levels.at(-1)?.sums;
        if(!child){
            for(let i=0;i<gaiaCounts.length;i++){
                if(reserved(i))continue;
                const z=Math.log10(gaiaCounts[i])-4,u=1/Math.hypot(1,z),j=2*Math.floor(i/cells);
                sums[j]+=u;sums[j+1]+=z*u;
            }
        }else for(let i=0;i<child.length;i+=2){
            const j=2*Math.floor(i/8);
            sums[j]+=child[i];sums[j+1]+=child[i+1];
        }
        levels.push({cells,sums});
    }
    function read(i,zoom=1){
        if(!Number.isInteger(i)||i<0||i>=gaiaCounts.length)throw RangeError('LAB_SKY_PIXEL');
        const {cells,sums}=levels[zoom>=5?0:zoom>=3?1:zoom>=2?2:3],j=2*Math.floor(i/cells);
        const norm=Math.hypot(sums[j],sums[j+1]);
        const x=sums[j]/norm,y=sums[j+1]/norm;
        return {cells,used:cells*15/16,x,y,density:4+y/x};
    }
    return {read,bytes:levels.reduce((sum,l)=>sum+l.sums.byteLength,0)};
}
function maskedLogs(){
    return Float64Array.from(gaiaCounts,(count,i)=>reserved(i)?NaN:Math.log10(count));
}
// Regress log10 counts on exterior neighbours of the entire 2x2 parent.
// The sum-to-one constraint keeps a constant density constant. Features
// only see the masked buffer, including when generating training examples.
export function skyStudy(weights){
    const cells=gaiaCounts.length,held=new Uint8Array(cells),model=new Float32Array(cells);
    const logs=maskedLogs();
    for(let i=0;i<cells;i++){
        held[i]=reserved(i);
        if(!held[i])model[i]=gaiaCounts[i];
    }
    let fitted=0,xx=0,xy=0,yy=0,xz=0,yz=0,mae=0,baseline=0,test=0;
    if(weights!=null){
        if(weights.length!==3||!Array.from(weights).every(Number.isFinite)||
            Math.abs(weights[0]+weights[1]+weights[2]-1)>1e-6)throw Error('Gaia weights');
        weights=Array.from(weights);
    }
    function pass(validate){
        for(let f=0;f<12;f++)for(let y=0;y<n;y++)for(let x=0;x<n;x++){
            const i=pixel(f,x,y);
            if(!!held[i]!==validate)continue;
            const row=stencil(logs,f,x,y,validate);
            if(!row)continue;
            const [near,diag,far]=row;
            if(!validate){
                const u=near-far,v=diag-far,w=logs[i]-far;
                xx+=u*u;xy+=u*v;yy+=v*v;xz+=u*w;yz+=v*w;fitted++;
            }else{
                const pred=weights[0]*near+weights[1]*diag+weights[2]*far;
                model[i]=10**pred;
                const truth=Math.log10(gaiaCounts[i]);
                mae+=Math.abs(pred-truth);
                baseline+=Math.abs(.5*(near+far)-truth);
                test++;
            }
        }
    }
    if(!weights){
        pass(false);
        const det=xx*yy-xy*xy;
        if(!(det>0))throw Error('Gaia singular fit');
        const a=(xz*yy-yz*xy)/det,b=(yz*xx-xz*xy)/det;
        weights=[a,b,1-a-b];
    }
    pass(true);
    return {order:gaiaOrder,cells,total:gaiaCounts.reduce((s,v)=>s+v,0),
        train:cells-test,test,groups:test/4,fitted,mae:mae/test,baseline:baseline/test,
        gain:1-mae/baseline,weights,held,model};
}

// A two-parameter optimizer trains the density model and updates a copy
// of itself. An accepted child performs the next meta-update. Only ordinary
// training cells participate. The 12,288 final test cells stay inaccessible.
export async function tuneSky(weights,policy=[.01,.2],{cancel=()=>false,progress=()=>{},recursive=true,rounds=6}={}){
    if(!Number.isInteger(rounds)||rounds<1||rounds>6)throw RangeError('LAB_SKY_ROUNDS');
    if(cancel())throw Error('LAB_CANCELLED');
    let start=performance.now();
    async function checkpoint(){
        if(performance.now()-start>7){await new Promise(r=>setTimeout(r,0));start=performance.now();}
        if(cancel())throw Error('LAB_CANCELLED');
    }
    const logs=maskedLogs(),sets=[[],[],[]];
    for(let f=0;f<12;f++){
        await checkpoint();
        // Spread each split over all faces. Trim a two-cell halo to keep
        // stencils from crossing between 32x32 development tiles.
        for(let y=2;y<n-2;y++)for(let x=2;x<n-2;x++){
            if((x&31)<2||(y&31)<2||(x&31)>29||(y&31)>29)continue;
            const fold=(f*3+(x>>5)+4*(y>>5))%8;
            const rows=sets[fold<6?0:fold-5];
            const i=pixel(f,x,y);
            if(reserved(i))continue;
            const p=stencil(logs,f,x,y,false);
            if(p)rows.push(p[0]-p[2],p[1]-p[0],logs[i]-p[2]);
        }
    }
    const [train,meta,gate]=sets;
    function error(rows,w,gradient){
        let loss=0;
        for(let i=0;i<rows.length;i+=3){
            const u=rows[i],v=rows[i+1],d=w[0]*u+w[1]*v-rows[i+2];
            loss+=Math.abs(d);
            if(gradient){
                const g=d/Math.sqrt(d*d+1e-6);
                gradient[0]+=g*u;gradient[1]+=g*v;
            }
        }
        return loss*3/rows.length;
    }
    function step(rule,w,g,v,scale){
        const rate=scale*rule[0]/Math.max(1e-12,Math.hypot(...g));
        return w.map((x,j)=>x+(v[j]=rule[1]*v[j]-rate*g[j]));
    }
    async function fit(rule){
        let w=[.5,0];
        const velocity=[0,0];
        for(let k=0;k<16;k++){
            await checkpoint();
            const g=[0,0];error(train,w,g);w=step(rule,w,g,velocity,1-k/16);
        }
        return w;
    }
    const unpack=w=>[w[0]-w[1],w[1],1-w[0]];
    let rule=policy.slice(),best=await fit(rule),loss=error(gate,best);
    const fixed=unpack(best);
    const before=loss,incumbent=error(gate,[weights[0]+weights[1],weights[1]]),history=[],velocity=[0,0];
    let attempts=0;
    for(let round=0;round<rounds;round++){
        attempts++;
        const grad=[];
        for(let j=0;j<rule.length;j++){
            const trial=async h=>{const r=rule.slice();r[j]+=h;return error(meta,await fit(r));};
            grad.push((await trial(.0001)-await trial(-.0001))/.0002);
        }
        const v=velocity.slice(),child=step(recursive?rule:policy,rule,grad,v,.25/(round+1));
        child[0]=Math.max(.001,Math.min(.16,child[0]));
        child[1]=Math.max(0,Math.min(.85,child[1]));
        const w=await fit(child),next=error(gate,w);
        if(next<loss-1e-10){
            rule=child;best=w;loss=next;velocity.splice(0,2,...v);
            history.push({round:round+1,rule:rule.slice(),loss});
        }else break;
        progress(round+1,loss);
    }
    const improved=loss<incumbent-1e-10;
    return {policy:rule,history,before,loss,incumbent,improved,fixed,attempts,counts:sets.map(x=>x.length/3),
        weights:improved?unpack(best):weights.slice()};
}

// Equal-area Hammer projection in Galactic coordinates. North is up,
// longitude increases to the left. Transpose the ICRS-to-Galactic matrix
// used by ChartDust before indexing the *equatorial* HATS sky map.
export function drawSky(canvas,study,mode='model'){
    const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
    const scale=Math.min(w/900,h/450),error=mode==='error',obs=mode==='observed';
    const image=ctx.createImageData(w,h),out=image.data;
    const palette=[[5,11,26],[14,37,71],[32,99,142],[106,194,202],
        [243,224,175],[252,148,86],[255,245,219]];
    for(let j=0,p=0;j<h;j++)for(let i=0;i<w;i++,p+=4){
        const u=(w/2-i-.5)/(415*scale),v=(h/2-j-.5)/(207.5*scale);
        const r=u*u+v*v;
        out[p]=4;out[p+1]=10;out[p+2]=20;out[p+3]=255;
        if(r>=1)continue;
        const t=Math.sqrt(2-r),a=1-r,b=t*u,c=Math.hypot(a,b);
        const x=(a*a-b*b)/c,y=2*a*b/c,z=t*v;
        const X=-.0548755604*x+.4941094279*y-.8676661490*z;
        const Y=-.8734370902*x-.4448296300*y-.1980763734*z;
        const Z=-.4838350155*x+.7469822445*y+.4559837762*z;
        const k=nested((4+Math.atan2(Y,X)*2/Math.PI)%4,Z);
        if(error&&study.held[k]){
            const d=Math.log10(study.model[k]/gaiaCounts[k]);
            const strength=Math.min(1,Math.sqrt(Math.abs(d)/.08));
            out[p]=d>0?255:171-130*strength;
            out[p+1]=d>0?214-123*strength:214+18*strength;
            out[p+2]=d>0?170-126*strength:255;
        }else{
            const value=obs?gaiaCounts[k]:study.model[k];
            const tone=Math.max(0,Math.min(5.999,(Math.log10(value)-2.5)*2));
            const l=Math.floor(tone),f=tone-l;
            for(let channel=0;channel<3;channel++){
                const color=palette[l][channel]*(1-f)+palette[l+1][channel]*f;
                out[p+channel]=error?out[p+channel]+color*.16:color;
            }
        }
    }
    ctx.putImageData(image,0,0);
    ctx.save();
    ctx.fillStyle='#ddedf7';
    ctx.font='600 '+Math.round(16*scale)+'px sans-serif';
    ctx.textAlign='left';
    ctx.fillText('Gaia DR3',18*scale,26*scale);
    ctx.textAlign='right';
    ctx.fillText(error?'Fel i provområden':obs?'Observerat':'Ifyllda provområden',w-18*scale,26*scale);
    ctx.font=Math.round(13*scale)+'px sans-serif';
    ctx.fillStyle=error?'#ff9b67':'#ffce99';
    ctx.fillText(error?'Överskattning':'316 000',w-18*scale,h-16*scale);
    ctx.textAlign='left';
    ctx.fillStyle='#84dfea';
    ctx.fillText(error?'Underskattning':'Källor per cell · logskala',18*scale,h-16*scale);
    if(!error){
        ctx.textAlign='right';
        ctx.fillText('316',w-196*scale,h-16*scale);
        for(let l=0;l<100;l++){
            const i=l*6/100,j=Math.floor(i),f=i-j;
            const col=palette[j].map((v,c)=>Math.round(v*(1-f)+palette[j+1][c]*f));
            ctx.fillStyle='rgb('+col.join(',')+')';
            ctx.fillRect(w-(187-l)*scale,h-25*scale,Math.ceil(scale),9*scale);
        }
    }
    ctx.restore();
}
