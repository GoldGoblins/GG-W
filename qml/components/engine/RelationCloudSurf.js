import {phaseSeed,swellHeight,spectrumShader} from './RelationCloudSeaSpectrum.js';
// GG island wave response. Linear shallow water over a fixed bed. Heights
// live at cell centres, transports at faces. The coastal outline is fixed
// during the solve. The optical pass resolves the moving edge on the sand.
// 0.5 m cells, depth <= 3 m, dt=1/16 s: 2*g*H*(dt/dx)^2 <= .920.
const hz=16, dtDx=2/hz, gravity=9.81;
export const surfSize=256;
export const seaSpan=surfSize/2;

export function shallowBasin(n,depth,drag=1){
    if(n<3||!Number.isInteger(n)||depth.length!==n*n)throw RangeError('SURF_GRID');
    const array=()=>new Float32Array(depth.length);
    const level=array(),east=array(),south=array(),gx=array(),gz=array(),friction=array();
    function rebed(){
        for(let i=0;i<depth.length;i++){
            const h=depth[i];
            if(!(h>=0&&h<=3))throw RangeError('SURF_DEPTH');
            if(i%n!==n-1)gx[i]=gravity*dtDx*Math.min(h,depth[i+1]);
            if(i<depth.length-n)gz[i]=gravity*dtDx*Math.min(h,depth[i+n]);
            if(!gx[i])east[i]=0;
            if(!gz[i])south[i]=0;
            if(!h)level[i]=0;
            friction[i]=drag*(.995-.0025/(.07+h));
        }
    }
    rebed();
    function advance(){
        // Impermeable dry faces carry zero flux. Each interior exchange
        // enters one cell and leaves its neighbour in the same time step.
        for(let i=0;i<level.length;i++){
            if(gx[i])east[i]=east[i]*friction[i]+gx[i]*(level[i]-level[i+1]);
            if(gz[i])south[i]=south[i]*friction[i]+gz[i]*(level[i]-level[i+n]);
        }
        for(let i=0;i<level.length;i++){
            level[i]+=dtDx*((i?east[i-1]:0)-east[i]+(i>=n?south[i-n]:0)-south[i]);
        }
    }
    // A pressure pulse transfers volume across wet faces in equal and
    // opposite pairs. A dry face cannot transmit an impulse, even briefly.
    function push(i,volume,dx,dz){
        const x=volume*.25,z=x;
        if(gx[i]){level[i]-=x+dx;level[i+1]+=x+dx;}
        if(gx[i-1]){level[i]-=x-dx;level[i-1]+=x-dx;}
        if(gz[i]){level[i]-=z+dz;level[i+n]+=z+dz;}
        if(gz[i-n]){level[i]-=z-dz;level[i-n]+=z-dz;}
    }
    return {level,east,south,advance,push,rebed,reset(){level.fill(0);east.fill(0);south.fill(0);}};
}

// Local perturbations ride on the two incoming swells. Scaling both cell
// size and step keeps dt/dx and the original stability bound unchanged.
export const wakeSize=surfSize*1.5,wakeHz=hz*1.5,spraySlots=16;
const limit=(v,a,b)=>Math.max(a,Math.min(b,v));
export function wakeField(depth,modes,amplitude,bed=null){
    const n=wakeSize,rate=wakeHz,scale=n/seaSpan;
    const basin=shallowBasin(n,depth,.936),{level}=basin;
    const foam=new Float32Array(n*n),packed=new Uint8Array(4*n*n);
    const hits=new Float32Array(spraySlots*4),jets=new Float32Array(spraySlots*4);
    const column=bed?waterColumn(basin,depth,modes,amplitude,foam,bed):null;
    const previous=new Map();
    let tick,slot=0,stamp=0;
    // Match waveAmplitudes and windWave in the occupied basin, including
    // bilinear interpolation between the four cell centres.
    function surface(x,z,t,h){
        const angle=Math.PI*.25*(t%8);
        const tap=channel=>modeAt(modes,x,z,channel);
        return outerWave(x,z,t,h)+runup(x,z,t,h)+
            amplitude*(tap(0)*Math.cos(2*angle)+tap(1)*Math.sin(2*angle)+
            tap(2)*Math.cos(3*angle)+tap(3)*Math.sin(3*angle)+
            windHeight(x,z,t));
    }
    // Every moving shape contributes one or more sample volumes. y is
    // relative to mean water. Velocity is relative to the moving interface.
    function deposit(i,f,pressure,dx,dz,bubbles){
        if(f<=0||!depth[i])return;
        basin.push(i,pressure*f,dx*f,dz*f);
        foam[i]=Math.min(1,foam[i]+f*bubbles);
    }
    function body(id,x,y,z,r,halfHeight=r){
        const u=(x+seaSpan/2)*scale,v=(z+seaSpan/2)*scale;
        const col=Math.floor(u),row=Math.floor(v);
        const i=col+n*row;
        if(col<0||col>=n||row<0||row>=n||depth[i]<=0||r<=0){previous.delete(id);return;}
        // Probe the incident swell. Feeding a body's own pressure pulse
        // straight back into its entry speed can excite a stationary hull.
        const water=surface(x,z,stamp,depth[i]),gap=y-water;
        let last=previous.get(id);
        if(!last){previous.set(id,{x,z,gap,water});return;}
        const vx=(x-last.x)*rate,vz=(z-last.z)*rate,vy=(gap-last.gap)*rate;
        const speed=Math.hypot(vx,vz);
        const crossed=(last.gap>0)!==(gap>0);
        const immersion=limit((halfHeight-gap)/(2*halfHeight),0,1);
        const reach=Math.exp(Math.min(0,(gap+halfHeight)/(.076+1.35*r)));
        const strength=limit((.09*speed+.16*Math.abs(vy))*r*reach,0,.11);
        if((immersion>0||crossed)&&strength>.00001){
            const plunge=crossed?1:4*immersion*(1-immersion);
            const dipole=strength*(.22+.78*immersion)/Math.max(1,speed);
            // Bilinear deposition avoids a discontinuity when a body
            // crosses a cell centre. Every transfer stays on a wet face.
            const offX=u-col-.5,offZ=v-row-.5;
            const a=Math.abs(offX),b=Math.abs(offZ);
            const sx=offX<0?-1:1,sz=offZ<0?-n:n;
            const dx=vx*dipole,dz=vz*dipole,p=strength*(vy<0?1:-.55)*plunge;
            const air=strength*(.76+8*plunge);
            deposit(i,(1-a)*(1-b),p,dx,dz,air);
            deposit(i+sz,(1-a)*b,p,dx,dz,air);
            if(col+sx>=0&&col+sx<n){
                deposit(i+sx,a*(1-b),p,dx,dz,air);
                if(depth[i+sx]||depth[i+sz])deposit(i+sx+sz,a*b,p,dx,dz,air);
            }
            // A glancing impact can throw spray even if the body only
            // just dips below the surface (a skimming bird, for example).
            const entry=Math.hypot(vy,.64*speed);
            if(crossed&&entry>.6){
                const k=4*slot,f=last.gap/(last.gap-gap);
                slot=(slot+1)%spraySlots;
                hits[k]=last.x+f*(x-last.x);hits[k+1]=last.z+f*(z-last.z);
                hits[k+2]=stamp-(1-f)/rate;hits[k+3]=last.water+f*(water-last.water);
                jets[k]=.34*vx;jets[k+1]=.34*vz;
                jets[k+2]=Math.min(4.7,entry*(.51+1.3*r));
                jets[k+3]=r;
            }
        }
        last.x=x;last.z=z;last.gap=gap;last.water=water;
    }
    function step(t,emit,pack){
        stamp=t;
        basin.advance();
        emit(t,body);
        // Most cells carry no foam. Skip the nonlinear crest and packing
        // work there, keeping the conservative wave solver at its fixed rate.
        for(let i=0;i<level.length;i++){
            const h=level[i];
            if(h>.022||h<-.022)foam[i]=Math.max(foam[i]*.958,Math.min(1,(Math.abs(h)-.022)*12));
            else if(foam[i])foam[i]*=.958;
        }
        if(column&&tick%2===0)column.advance(t);
        if(!pack)return;
        for(let i=0,k=0;i<level.length;i++,k+=4){
            packed[k]=packed[k+1];packed[k+2]=packed[k+3];
            // The quiet interval rounds to the same neutral texel.
            const h=level[i];
            packed[k+1]=h>-.5/768&&h<.5/768?128:limit(Math.round(128+768*h),0,255);
            packed[k+3]=foam[i]<.5/255?0:Math.round(255*foam[i]);
        }
    }
    function update(t,emit){
        const end=Math.floor(t*rate)+1;
        if(tick===end)return false;
        // A newly opened projection needs only recent, damped interactions.
        // No frame history or catch-up proportional to time spent away.
        if(tick===undefined||tick>end||end-tick>rate*2){
            basin.reset();column?.reset();previous.clear();foam.fill(0);jets.fill(0);slot=0;
            tick=end-rate*2;
        }
        while(tick<end)step(++tick/rate,emit,end-tick<2);
        return true;
    }
    return {update,level,packed,hits,jets,foam,column,rebed(){basin.rebed();column?.prepare();}};
}

// The central 32 m share the 1/3 m faces of the wake solver. Resolve
// circulation and suspended matter below those faces in eight depth bins.
// This is a hydrostatic reconstruction, not a second free-surface solver.
export const columnSize=96,columnLayers=8;
const dx=seaSpan/wakeSize,dz=3/columnLayers;
export function waterColumn(basin,depth,modes,amplitude,foam,bed){
    const n=columnSize,area=n*n,layers=columnLayers,size=area*layers;
    const cols=()=>new Float32Array(area),indices=new Int32Array(area);
    const east=cols(),south=cols(),pressure=cols(),wet=cols(),shelf=cols();
    const layersAt=new Uint8Array(area),packed=new Uint8Array(4*size);
    const coeff=new Float32Array(4*area);
    let air=new Float32Array(size),silt=new Float32Array(size);
    let nextAir=air.slice(),nextSilt=silt.slice(),ready=false;
    const rate=wakeHz/2,step=1/rate;
    let revision=0;
    function prepare(){
        for(let i=0;i<area;i++){
            const x=i%n,z=Math.floor(i/n),o=(wakeSize-n)/2;
            const j=x+o+wakeSize*(z+o);
            const px=(x+.5-n/2)*dx,pz=(z+.5-n/2)*dx;
            indices[i]=j;
            shelf[i]=bed(px,pz);
            layersAt[i]=Math.ceil(depth[j]/dz);
            for(let c=0;c<4;c++)coeff[4*i+c]=amplitude*modeAt(modes,px,pz,c);
        }
        ready=true;
    }
    function transport(field,k,e,w,f,b,top,bottom){
        const sum=e+w+f+b+top+bottom;
        const incoming=(e?e*field[k+1]:0)+(w?w*field[k-1]:0)+
            (f?f*field[k+n]:0)+(b?b*field[k-n]:0)+
            (top?top*field[k-area]:0)+(bottom?bottom*field[k+area]:0);
        return sum>1?incoming/sum:field[k]*(1-sum)+incoming;
    }
    function advance(t){
        if(!ready)prepare();
        revision++;
        // -g integral(grad eta dt), using the very same quadratures as
        // the boat and the GPU. Add the actual wake flux at each face.
        const a=Math.PI*.25*(t%8),c=Math.cos(2*a),s=Math.sin(2*a),d=Math.cos(3*a),b=Math.sin(3*a);
        for(let i=0;i<area;i++){
            const k=i*4,u=coeff[k],v=coeff[k+1],r=coeff[k+2],w=coeff[k+3];
            pressure[i]=gravity*((u*s-v*c)/(Math.PI*.5)+(r*b-w*d)/(Math.PI*.75))/dx;
            const high=u*c+v*s+r*d+w*b+basin.level[indices[i]];
            if(Math.abs(shelf[i])<.25){
                const x=(i%n+.5-n/2)*dx,z=(Math.floor(i/n)+.5-n/2)*dx;
                const wave=high+runup(x,z,t,shelf[i])+outerWave(x,z,t,shelf[i])
                    +amplitude*windHeight(x,z,t);
                wet[i]=shelf[i]+wave>0?1:wet[i]*.976;
            }else wet[i]=shelf[i]>0?1:0;
        }
        for(let i=0;i<area;i++){
            const j=indices[i],h=depth[j];
            if(!h)continue;
            const ex=Math.min(h,depth[j+1]),sz=Math.min(h,depth[j+wakeSize]);
            east[i]=ex&&i%n<n-1?limit(pressure[i]-pressure[i+1]+basin.east[j]/ex,-1,1)*step/dx:0;
            south[i]=sz&&i<area-n?limit(pressure[i]-pressure[i+n]+basin.south[j]/sz,-1,1)*step/dx:0;
        }
        // Upwind transport. Recover the vertical speed by summing horizontal
        // divergence from the impermeable bottom. No flux across dry faces.
        for(let i=0;i<area;i++){
            const count=layersAt[i],j=indices[i],x=i%n;
            packed[4*i+2]=Math.round(255*wet[i]);
            const nearRight=x<n-1?layersAt[i+1]:0,nearLeft=x?layersAt[i-1]:0;
            const nearFront=i<area-n?layersAt[i+n]:0,nearBack=i>=n?layersAt[i-n]:0;
            let vertical=0;
            for(let l=count-1;l>=0;l--){
                const k=l*area+i;
                const right=nearRight>l?east[i]:0;
                const left=nearLeft>l?east[i-1]:0;
                const front=nearFront>l?south[i]:0;
                const back=nearBack>l?south[i-n]:0;
                const below=vertical;
                vertical+=right-left+front-back;
                const down=limit(.5*(vertical+below),-.24,.24);
                const e=Math.max(0,-right),w=Math.max(0,left),f=Math.max(0,-front),b=Math.max(0,back);
                // Sum of incoming weights <= 4*0.25 + 0.304 before limiting.
                const u=l?Math.max(0,down-.064):0,v=l<count-1?Math.max(0,.064-down):0;
                const q=l?Math.max(0,down+.021):0,r=l<count-1?Math.max(0,-down-.021):0;
                const speed=Math.abs(right+left)+Math.abs(front+back);
                const entrain=l===0?foam[j]+Math.max(0,vertical-.046)*.9:0;
                const lift=l===count-1?Math.max(0,speed-.092)*.14:0;
                nextAir[k]=Math.min(1,.87*transport(air,k,e,w,f,b,u,v)+.55*entrain);
                nextSilt[k]=Math.min(1,.969*transport(silt,k,e,w,f,b,q,r)+lift);
                packed[4*k]=Math.round(255*nextAir[k]);
                packed[4*k+1]=Math.round(255*nextSilt[k]);
                packed[4*k+3]=Math.round(255*Math.abs(down)*4);
            }
        }
        [air,nextAir]=[nextAir,air];[silt,nextSilt]=[nextSilt,silt];
    }
    return {packed,advance,prepare,get revision(){return revision;},reset(){air.fill(0);silt.fill(0);wet.fill(0);packed.fill(0);}};
}

// Packed amplitudes are centred on texels, not grid intersections.
function modeAt(modes,x,z,channel){
    const n=surfSize,u=limit(2*x+n/2-.5,0,n-1.00001),v=limit(2*z+n/2-.5,0,n-1.00001);
    const i=Math.floor(u),j=Math.floor(v),a=u-i,b=v-j;
    const k=4*(i+n*j)+channel;
    return (((1-a)*modes[k]+a*modes[k+4])*(1-b)+
        ((1-a)*modes[k+4*n]+a*modes[k+4*n+4])*b-128)/48;
}
export const columnShader=`
    uniform highp sampler3D suspension;
    vec4 waterMatter(vec2 x,float depth){
        float edge=max(abs(x.x),abs(x.y));
        if(edge>=16.||depth>=3.||coastDetail<=0.)return vec4(0.);
        return textureLod(suspension,vec3(x/32.+.5,max(depth,0.)/3.),0.)*
            (coastDetail*(1.-smoothstep(13.,16.,edge))*(1.-smoothstep(2.62,3.,depth)));
    }
    // Optical depths of entrained air and suspended mineral grains.
    vec3 scatterMatter(vec3 radiance,vec2 optical){
        vec3 loss=vec3(2.4*optical.x)+vec3(.69,.93,1.35)*optical.y;
        vec3 source=mix(vec3(.26,.205,.135),vec3(.76,.94,.97),optical.x/max(.0001,optical.x+optical.y));
        return mix(source,radiance,exp(-loss));
    }
`;

// Separate the response to two incident swells. Integrate once per
// coastline, then evaluate both quadratures at the shared display clock.
// This also keeps an independently opened projection exactly in phase.
export function coastalModes(depth){
    const n=surfSize,{advance,level}=shallowBasin(n,depth);
    const edges=[],weight=[],period=hz*8;
    const wind=new Float32Array(depth.length*4);
    for(let j=0;j<n;j++)for(let i=0;i<n;i++){
        const k=j*n+i,d=Math.min(i,j,n-1-i,n-1-j);
        if(depth[k]&&d<10){
            edges.push(k);
            weight.push(.38*(1-d*.1)**2);
        }
        // Local wind over the fetch between islands. Nudge the surface
        // towards travelling pressure modes, fading to free propagation
        // across the shallow shelf. No forcing inside dry cells.
        const fetch=Math.max(0,Math.min(1,(depth[k]-.15)*1.12));
        if(fetch>0&&d>=10){
            edges.push(k);
            weight.push(.039*fetch);
        }
        const u=i-64,v=j-64,a=.205*u-.085*v,b=.19*u-.32*v;
        wind.set([.81*Math.cos(a),.81*Math.sin(a),.46*Math.cos(b),.46*Math.sin(b)],4*k);
    }
    const modes=new Float32Array(4*n*n);
    for(let step=-2*period;step<period;step++){
        const a=step*Math.PI*2/period;
        const c=Math.cos(2*a),s=Math.sin(2*a),d=Math.cos(3*a),b=Math.sin(3*a);
        advance();
        for(let j=0;j<edges.length;j++){
            const i=edges[j],k=i*4;
            const wave=wind[k]*c+wind[k+1]*s+wind[k+2]*d+wind[k+3]*b;
            level[i]+=weight[j]*(wave-level[i]);
        }
        if(step<0)continue;
        for(let i=0;i<level.length;i++){
            const h=level[i]*2/period;
            modes[4*i]+=h*c;modes[4*i+1]+=h*s;
            modes[4*i+2]+=h*d;modes[4*i+3]+=h*b;
        }
    }
    // Signed packed amplitudes in units of incident swell. No simulation
    // history, frame queue or floating-point texture extension required.
    const packed=new Uint8ClampedArray(modes.length);
    for(let i=0;i<modes.length;i++)packed[i]=128+48*modes[i];
    return packed;
}

// Directional, dispersive waves over the existing basin and wake field.
// Derive GPU coefficients from the CPU probes. The zero-mean second
// harmonic sharpens crests without raising the still water level.
const bands=[[.58,-.26,.151],[.61,-.81,.095],[1.36,.17,.047]];
const offsets=bands.map((_,i)=>phaseSeed(332+i)*2*Math.PI);
export const chop=Array.from({length:6},(_,i)=>{
    const angle=-.44+1.23*(phaseSeed(17+i)-.5);
    const k=1.36+.33*i+.21*phaseSeed(23+i);
    return {kx:k*Math.cos(angle),kz:k*Math.sin(angle),rate:Math.sqrt(9.81*k),
        phase:2*Math.PI*phaseSeed(180+i),strength:.14-.012*i};
});
export function windHeight(x,z,t){
    let value=0;
    for(const m of chop)value+=m.strength*Math.sin(x*m.kx+z*m.kz-t*m.rate+m.phase);
    return value;
}
const omega=bands.map(([x,z])=>Math.sqrt(9.81*Math.hypot(x,z)));
const vector=k=>'vec3('+bands.map(b=>b[k]).join(',')+')';
function ramp(a,b,x){
    const t=Math.max(0,Math.min(1,(x-a)/(b-a)));
    return t*t*(3-2*t);
}
// Match the swash seen through the surface, from the sand and from below.
// The depth gate leaves open water and the interior of dry land untouched.
function runup(x,z,t,h){
    if(h<=-.2||h>=.45)return 0;
    const edge=ramp(-.2,0,h)*(1-ramp(.1,.45,h));
    return edge*.038*Math.sin(t*1.78+.55*Math.sin(.94*t)+.32*Math.sin(.83*x+.51*z));
}
export function outerWave(x,z,t,depth){
    const gain=ramp(9,24,Math.hypot(x,z))*ramp(.035,1.28,depth);
    let wave=0;
    for(let i=0;i<bands.length;i++){
        const [u,v,a]=bands[i],s=Math.sin(u*x+v*z-omega[i]*t+offsets[i]);
        wave+=a*(s+.39*(s*s-.5));
    }
    return gain*(wave+.49*swellHeight(x,z,t));
}

// A moored hull always probes the same five positions. Interpolate the
// packed amplitudes once, using the same texel centres as WebGL. Each view
// then updates one pose per frame, shared by the hull, sail and shadow.
// Hull, rig and passenger must agree on both slopes at the same tick.
export const deckFrame=`
    mat3 deckAttitude(vec3 motion){
        vec3 up=normalize(vec3(-motion.x,1.,-motion.z));
        vec3 along=normalize(vec3(1.,motion.x,0.));
        return mat3(along,up,cross(along,up));
    }
`;
export function mooredHull(modes,amplitude,x,z,heading,length=1,bottom=null){
    const c=Math.cos(heading),s=Math.sin(heading);
    function probe(u,v){
        const px=x+c*u-s*v,pz=z+s*u+c*v;
        const coeff=offset=>amplitude*modeAt(modes,px,pz,offset);
        const p=coeff(0),q=coeff(1),r=coeff(2),w=coeff(3);
        const depth=bottom?bottom(px,pz):0;
        function at(t){
            const angle=Math.PI*.25*(t%8);
            return outerWave(px,pz,t,depth)+(bottom?runup(px,pz,t,depth):0)+p*Math.cos(angle*2)+q*Math.sin(angle*2)+r*Math.cos(angle*3)+w*Math.sin(angle*3)
                +amplitude*windHeight(px,pz,t);
        }
        return t=>.56*at(t-.06)+.31*at(t-.19)+.13*at(t-.38);
    }
    const centre=probe(0,0),bow=probe(length,0),stern=probe(-length,0),port=probe(0,.4*length),starboard=probe(0,-.4*length);
    const pose=new Float32Array(3);
    return t=>{
        const a=bow(t),b=stern(t),l=port(t),r=starboard(t);
        const pitch=.5*(a-b)/length,roll=1.25*(l-r)/length;
        pose[0]=pitch*c-roll*s;
        pose[1]=(2*centre(t)+a+b+l+r)/6;
        pose[2]=pitch*s+roll*c;
        return pose;
    };
}

export const waterField=`
    uniform sampler2D breakers;
    uniform sampler2D wakes;
    uniform float coastDetail;
    uniform float amplitude;
    vec2 wakeAt(vec2 x,float t){
        if(coastDetail<=0.)return vec2(0.);
        vec4 field=texture2D(wakes,x/${seaSpan}.+.5);
        vec2 signal=mix(field.rb,field.ga,fract(t*${wakeHz}.));
        float fade=1.-smoothstep(62.,64.,max(abs(x.x),abs(x.y)));
        return vec2((signal.x*255.-128.)/768.,signal.y)*fade*coastDetail;
    }
    vec4 wavePhase(float t){
        float a=.7853981634*mod(t,8.);
        return vec4(cos(2.*a),sin(2.*a),cos(3.*a),sin(3.*a));
    }
    vec4 waveAmplitudes(vec2 x){
        vec4 response=(texture2D(breakers,x/${seaSpan}.+.5)*255.-128.)/48.;
        float rim=smoothstep(59.,63.5,max(abs(x.x),abs(x.y)));
        if(rim<=0.)return amplitude*response;
        float a=dot(x+31.75,vec2(.41,-.17)),b=dot(x+31.75,vec2(.38,-.64));
        vec4 offshore=vec4(.81*cos(a),.81*sin(a),.46*cos(b),.46*sin(b));
        return amplitude*mix(response,offshore,rim);
    }
    float windWave(vec2 x,float t){
        return amplitude*(${chop.map(m=>'('+m.strength+'*sin(dot(x,vec2('+m.kx+','+m.kz+'))-t*'+m.rate+'+'+m.phase+'))').join('+')});
    }
    uniform sampler2D heights;
    ${spectrumShader(false)}
    vec4 oceanBands(vec2 x,float t,float depth){
        if(depth<.035||dot(x,x)<81.)return vec4(0.);
        const vec3 kx=${vector(0)},kz=${vector(1)},a=${vector(2)};
        vec3 phase3=kx*x.x+kz*x.y-vec3(${omega.join(',')})*t+vec3(${offsets.join(',')});
        float gain=smoothstep(9.,24.,length(x))*smoothstep(.035,1.28,depth);
        vec3 s=sin(phase3),slope=a*cos(phase3)*(1.+.78*s);
        float crest=smoothstep(.72,1.16,dot(s,vec3(.76,.38,.19)));
        vec4 sea=swellSpectrum(x,t,.19);
        vec3 base=vec3(dot(a,s+.39*(s*s-.5)),dot(kx,slope),dot(kz,slope));
        return gain*vec4(base+.49*sea.xyz,clamp(crest+sea.w,0.,1.));
    }
    float swash(vec2 x,float t,float h){
        float edge=smoothstep(-.2,0.,h)*(1.-smoothstep(.1,.45,h));
        return edge*.038*sin(t*1.78+.55*sin(.94*t)+.32*sin(dot(x,vec2(.83,.51))));
    }
    float seaHeightAtDepth(vec2 x,float t,float depth){
        return swash(x,t,depth)+oceanBands(x,t,depth).x+dot(waveAmplitudes(x),wavePhase(t))+windWave(x,t)+wakeAt(x,t).x;
    }
    float seaHeight(vec2 x,float t){
        vec2 code=texture2D(heights,x/144.+.5).rg;
        float depth=seaLevel+4.-dot(code,vec2(256.,1.))*255./4096.;
        return seaHeightAtDepth(x,t,depth);
    }
`;
