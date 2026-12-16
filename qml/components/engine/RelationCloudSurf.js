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
    for(let i=0;i<depth.length;i++){
        const h=depth[i];
        if(!(h>=0&&h<=3))throw RangeError('SURF_DEPTH');
        if(i%n!==n-1)gx[i]=gravity*dtDx*Math.min(h,depth[i+1]);
        if(i<depth.length-n)gz[i]=gravity*dtDx*Math.min(h,depth[i+n]);
        friction[i]=drag*(.995-.0025/(.07+h));
    }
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
    return {level,advance,push,reset(){level.fill(0);east.fill(0);south.fill(0);}};
}

// Local perturbations ride on the two incoming swells. Scaling both cell
// size and step keeps dt/dx and the original stability bound unchanged.
export const wakeSize=surfSize*1.5,wakeHz=hz*1.5,spraySlots=16;
const limit=(v,a,b)=>Math.max(a,Math.min(b,v));
export function wakeField(depth,modes,amplitude){
    const n=wakeSize,rate=wakeHz,scale=n/seaSpan;
    const basin=shallowBasin(n,depth,.936),{level}=basin;
    const foam=new Float32Array(n*n),packed=new Uint8Array(4*n*n);
    const hits=new Float32Array(spraySlots*4),jets=new Float32Array(spraySlots*4);
    const previous=new Map();
    let tick,slot=0,stamp=0;
    // Match waveAmplitudes and windWave in the occupied basin, including
    // bilinear interpolation between the four cell centres.
    function surface(x,z,t){
        const u=limit(2*x+surfSize/2-.5,0,surfSize-1.00001),v=limit(2*z+surfSize/2-.5,0,surfSize-1.00001);
        const i=Math.floor(u),j=Math.floor(v),a=u-i,b=v-j;
        const k=4*(i+surfSize*j),angle=Math.PI*.25*(t%8);
        const tap=q=>((modes[q]*(1-a)+modes[q+4]*a)*(1-b)+
            (modes[q+4*surfSize]*(1-a)+modes[q+4*surfSize+4]*a)*b-128)/48;
        return amplitude*(tap(k)*Math.cos(2*angle)+tap(k+1)*Math.sin(2*angle)+
            tap(k+2)*Math.cos(3*angle)+tap(k+3)*Math.sin(3*angle)+
            .23*Math.sin(1.5*x+.87*z-3.86*t)+.15*Math.sin(-.76*x+2.4*z-4.82*t));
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
        const water=surface(x,z,stamp),gap=y-water;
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
        for(let i=0,k=0;i<level.length;i++,k+=4){
            foam[i]=Math.max(foam[i]*.958,Math.min(1,(Math.abs(level[i])-.022)*12));
            if(!pack)continue;
            packed[k]=packed[k+1];packed[k+2]=packed[k+3];
            packed[k+1]=limit(Math.round(128+768*level[i]),0,255);
            packed[k+3]=Math.round(255*foam[i]);
        }
    }
    function update(t,emit){
        const end=Math.floor(t*rate)+1;
        if(tick===end)return false;
        // A newly opened projection needs only recent, damped interactions.
        // No frame history or catch-up proportional to time spent away.
        if(tick===undefined||tick>end||end-tick>rate*2){
            basin.reset();previous.clear();foam.fill(0);jets.fill(0);slot=0;
            tick=end-rate*2;
        }
        while(tick<end)step(++tick/rate,emit,end-tick<2);
        return true;
    }
    return {update,level,packed,hits,jets,foam};
}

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

// A moored hull always probes the same five positions. Interpolate the
// packed amplitudes once, using the same texel centres as WebGL. Each view
// then updates one pose per frame, shared by the hull, sail and shadow.
export function mooredHull(modes,amplitude,x,z,heading,length=1){
    const n=surfSize,c=Math.cos(heading),s=Math.sin(heading);
    function probe(u,v){
        const px=x+c*u-s*v,pz=z+s*u+c*v;
        const ix=px*2+n*.5-.5,iz=pz*2+n*.5-.5;
        const i=Math.floor(ix),j=Math.floor(iz),a=ix-i,b=iz-j;
        const k=4*(i+n*j);
        const row=at=>modes[at]*(1-a)+modes[at+4]*a;
        const coeff=offset=>amplitude*((1-b)*row(k+offset)+b*row(k+offset+4*n)-128)/48;
        const p=coeff(0),q=coeff(1),r=coeff(2),w=coeff(3);
        function at(t){
            const angle=Math.PI*.25*(t%8);
            return p*Math.cos(angle*2)+q*Math.sin(angle*2)+r*Math.cos(angle*3)+w*Math.sin(angle*3)
                +amplitude*(.23*Math.sin(1.5*px+.87*pz-3.86*t)+.15*Math.sin(-.76*px+2.4*pz-4.82*t));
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
    uniform float amplitude;
    vec2 wakeAt(vec2 x,float t){
        vec4 field=texture2D(wakes,x/${seaSpan}.+.5);
        vec2 signal=mix(field.rb,field.ga,fract(t*${wakeHz}.));
        float fade=1.-smoothstep(62.,64.,max(abs(x.x),abs(x.y)));
        return vec2((signal.x*255.-128.)/768.,signal.y)*fade;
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
        return amplitude*(.23*sin(dot(x,vec2(1.5,.87))-t*3.86)+
            .15*sin(dot(x,vec2(-.76,2.4))-t*4.82));
    }
    float seaHeight(vec2 x,float t){
        return dot(waveAmplitudes(x),wavePhase(t))+windWave(x,t)+wakeAt(x,t).x;
    }
`;
