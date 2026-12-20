// Edenhofer et al., DOI 10.5281/zenodo.10658339. Average differential
// extinction E(ZGR)/pc in NESTED HEALPix pixels. Unknown nearer than the
// first radial edge. These are fitted fields, not positions of dust grains.
import {atlasBytes} from './RelationCloudAtlasIO.js';
import {pc,ly,world} from './RelationCloudCosmos.js';
import {local,vmul,vadd,unit,global,vdot,norm,PI,turn,bound,ramp} from './RelationCloudChartSpace.js';

const axes=[[-.0548755604,-.8734370902,-.4838350155],[.4941094279,-.4448296300,.7469822445],
    [-.8676661490,-.1980763734,.4559837762]];
const lonOctants=[1,3,5,7,0,2,4,6,1,3,5,7];
function bits(i){
    let out=0;
    for(let b=0;b<6;b++)out|=((i>>(2*b))&1)<<b;
    return out;
}
// Centre of one equal-solid-angle pixel in Galactic Cartesian coordinates.
export function galacticPixel(i,n=64){
    const face=Math.floor(i/(n*n)),v=i%(n*n),x=bits(v),y=bits(v>>1);
    const j=(2+(face>>2))*n-x-y-1;
    const r=Math.min(j,n,4*n-j);
    const z=j<n?1-r*r/(3*n*n):j>3*n?r*r/(3*n*n)-1:(2*n-j)*2/(3*n);
    const l=PI*.25*(lonOctants[face]+(x-y)/r),a=Math.sqrt(1-z*z);
    return [a*Math.cos(l),a*Math.sin(l),z];
}
const npix=49152,blocks=43,first=8+4*(517+blocks*2);
export function unpackDust(code){return (2**(code/16)-1)*1e-5;}
export async function dustMaps(){
    const file=await atlasBytes('Dust');
    const data=await file.slice(0,first).arrayBuffer(),d=new DataView(data);
    if(new TextDecoder().decode(data.slice(0,8))!=='GGE23V01')throw Error('dust format');
    const r=Float32Array.from({length:517},(_,i)=>d.getFloat32(8+4*i,true)),at=[first];
    for(let j=0;j<2*blocks;j++)at.push(at.at(-1)+d.getUint32(2076+4*j,true));
    if(file.size!==at.at(-1)||r[0]<67||r.at(-1)>1260||r.some((x,i)=>!(x>0)||i&&x<=r[i-1]))throw Error('dust dimensions');
    async function read(i){
        const stream=file.slice(at[i],at[i+1]).stream().pipeThrough(new DecompressionStream('gzip'));
        const u=new Uint8Array(await new Response(stream).arrayBuffer());
        if(u.length!==12*npix)throw Error('dust layers');
        return u;
    }
    return {r,read};
}
async function points(){
    const {r,read}=await dustMaps(),p=[],shell=[],directions=[],front=new Uint16Array(npix/16);
    for(let i=0;i<npix;i++)directions.push(global(axes,galacticPixel(i)));
    // Condense only the display. Keep the densest voxel per two radial
    // slices per 4 angular pixels, carrying its own uncertainty.
    for(let j=0;j<blocks;j++){
        const [mean,scatter]=await Promise.all([read(j),read(j+blocks)]);
        for(let i=0;i<12;i+=2){
            const base=i*npix,k=12*j+i;
            for(let u=0;u<npix;u+=4){
                let best=base+u;
                for(let z=base+u;z<base+u+4;z++){
                    if(mean[z]>mean[best])best=z;
                    if(mean[z+npix]>mean[best])best=z+npix;
                }
                const value=mean[best];
                if(value<100)continue;
                const m=k+Number(best>=base+npix);
                if(value>=102&&!front[u>>4]&&r[m]<380)front[u>>4]=m+1;
                if(value<115)continue;
                const d=vmul(directions[best%npix],Math.sqrt(r[m]*r[m+1]));
                p.push(...d,value,scatter[best]);
            }
        }
    }
    for(let i=0;i<front.length;i++){
        const k=front[i];
        if(!k)continue;
        shell.push(...vmul(global(axes,galacticPixel(i,16)),Math.sqrt(r[k-1]*r[k])));
    }
    return {p:Float32Array.from(p),shell:Float32Array.from(shell)};
}
// Integrate a projected optical weight into floating point channels. Do
// the exposure once per pixel, so the dense side of a cloud keeps colour
// when a large number of voxels land on the same display sample.
function projectedClouds(data,f,eye,span,layer){
    const {W,H,px,pan,axis,sc,project,back:ctx}=f,{p,shell}=data;
    const k=Math.min(1,(f.full?772:275)/Math.max(W,H));
    const w=Math.ceil(k*W),h=Math.ceil(k*H),n=w*h;
    if(layer.canvas.width!==w||layer.canvas.height!==h){
        layer.canvas.width=w;layer.canvas.height=h;
        layer.ink=layer.createImageData(w,h);
        layer.photons=new Float32Array(2*n);
    }
    const a=layer.photons,ink=layer.ink.data;
    a.fill(0);ink.fill(0);
    const alpha=ramp(4,44,span)*ramp(6900,2300,span);
    const ds=k*px/span,pos=project([0,0,0]);
    const dirs=[[1,0,0],[0,1,0],[0,0,1]].map(v=>local(axis,local(sc.basis,world(v))));
    const [ex,ey,ez]=dirs;
    const lim=.82*span*span;
    for(let i=0;i<p.length;i+=5){
        const x=p[i]-eye[0],y=p[i+1]-eye[1],z=p[i+2]-eye[2];
        const d2=x*x+y*y+z*z;
        if(d2>=lim)continue;
        const u=(x*ex[0]+y*ey[0]+z*ez[0])*ds+pos[0]*k;
        const v=pos[1]*k-(x*ex[1]+y*ey[1]+z*ez[1])*ds;
        if(u<0||u>=w-1||v<0||v>=h-1)continue;
        const depth=(x*ex[2]+y*ey[2]+z*ez[2])/span;
        const code=p[i+3],noise=p[i+4];
        const trust=bound(.6+(code-noise)/55,.22,1);
        const t=bound((code-112)/57);
        const lum=trust*(.046+t*t)*(.9+.74*depth)*ramp(1,.62,d2/lim);
        const j=(v|0)*w+(u|0),fx=u-(u|0),fy=v-(v|0);
        const m=lum*(1-fy),r=lum*fy;
        a[j]+=(1-fx)*m;a[j+1]+=fx*m;a[j+w]+=(1-fx)*r;a[j+w+1]+=fx*r;
        a[n+j]+=(1-fx)*m*t;a[n+j+1]+=fx*m*t;
        a[n+j+w]+=(1-fx)*r*t;a[n+j+w+1]+=fx*r*t;
    }
    const exposure=bound(3.12*ds,.38,5.8);
    for(let j=w+1;j<n-w-1;j++){
        const sum=a[j]*.35+.11*(a[j-1]+a[j+1]+a[j-w]+a[j+w])+
            .0525*(a[j-w-1]+a[j-w+1]+a[j+w-1]+a[j+w+1]);
        if(sum<.0005)continue;
        const b=n+j,hot=(a[b]*.35+.11*(a[b-1]+a[b+1]+a[b-w]+a[b+w])+
            .0525*(a[b-w-1]+a[b-w+1]+a[b+w-1]+a[b+w+1]))/sum;
        const q=1-Math.exp(-sum*exposure),l=.48+.52*q;
        const red=ramp(.23,.72,hot);
        ink[4*j]=l*(65+180*red);
        ink[4*j+1]=l*(196+31*Math.sin(PI*red)-60*red);
        ink[4*j+2]=l*(247-123*red);
        ink[4*j+3]=alpha*(.22*Math.sqrt(q)+.68*q)*255;
    }
    layer.putImageData(layer.ink,0,0);
    ctx.drawImage(layer.canvas,0,0,W,H);
    for(let i=0;i<shell.length;i+=3){
        const x=shell[i]-eye[0],y=shell[i+1]-eye[1],z=shell[i+2]-eye[2];
        if(x*x+y*y+z*z>=lim)continue;
        const q=[(x*ex[0]+y*ey[0]+z*ez[0])*ds/k+pos[0],pos[1]-(x*ex[1]+y*ey[1]+z*ez[1])*ds/k];
        if(q[0]<0||q[0]>W||q[1]<0||q[1]>H)continue;
        f.dot(ctx,q,f.full?1.12:.64,'#94c9ff',.37*alpha);
    }
}
export function nearbyClouds(onReady){
    let started=false,data,error=false,layer;
    return {draw(f,icrs){
        const span=f.w/pc,eye=vmul(icrs,ly/pc);
        if(span<4||span>6900||norm(eye)>1300+span||norm(eye)+1.2*span<68)return;
        if(!started){
            started=true;
            points().then(u=>{data=u;onReady();}).catch(()=>{error=true;onReady();});
        }
        f.description=error?'Stoftdata saknas':!data?'Läser 3D-stoft…':
            'Stoft · 69–1 250 pc från solen. Punktskalet visar första täta skiktet i varje riktning.';
        if(!data)return;
        f.info='Lokalt stoft · 3D';
        layer??=(typeof document==='undefined'?new OffscreenCanvas(1,1):document.createElement('canvas')).getContext('2d');
        projectedClouds(data,f,eye,span,layer);
    }};
}
