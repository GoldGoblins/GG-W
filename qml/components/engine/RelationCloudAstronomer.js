// Merlin's connected surfaces. Local +X is forward, +Y is up, +Z is
// the right hand. Positions are metres. UV landmarks are source pixels on
// the 1536 by 1024 portrait plates, with the origin at the upper left.
import * as T from '../../knowledge-cell/vendor/three.module.js';

const {sin,cos,PI,abs,pow}=Math,turn=2*PI;
const {clamp,smoothstep:sm,lerp:mix}=T.MathUtils;
const suit=0,face=1,side=2,leather=3,gold=4,sole=5,hair=6,turquoise=7,hat=8;
const pair=[-1,1];
const bell=(x,w)=>Math.exp(-x*x/(w*w));

// Each strip has independent UV borders. Join its normals after computing
// the indexed surface so neither atlas seams nor the back of a sleeve split.
// Deterministic paired eyelids. Scrubbing back across a blink restores
// exactly the same lid position without recording any animation history.
export function eyelids(seconds){
    const t=((seconds%13.7)+13.7)%13.7;
    const pulse=x=>sm(x,0,.067)*(1-sm(x,.084,.192));
    return pulse(t-2.36)+pulse(t-6.83)+pulse(t-7.15)+pulse(t-11.91);
}

// Both index buffers refer to the same animated attributes. The second
// buffer skips subpixel flyaways, never a body part or a costume panel.
const distant=new WeakMap();
export function astronomerLevel(geometry,distance,current=geometry){
    // Separate entry and exit thresholds avoid flicker during a slow zoom.
    const low=distant.get(geometry);
    if(!low)return geometry;
    return distance>(current===low?2.60:2.84)?low:geometry;
}

export function contactKey(g){
    // Bind the bake to rest positions and topology, even if a sculpt keeps
    // both counts. Quantize to tenths of a millimetre before comparison.
    let key=2166136261;
    for(const n of g.attributes.position.array)key=Math.imul(key^Math.round(n*1e4),16777619);
    for(const index of g.index.array)key=Math.imul(key^index,16777619);
    return key>>>0;
}

// The same strip builder and dual index buffers serve every skinned outfit.
export function tailoredSkin(sculpt,contact){
    const points=[],parts=[],bindings=[],modes=[],shade=[],triangles=[],coarse=[],joins=[];
    function v(x,y,z,u,b,j,m=suit,mode=0,other=j,blend=0,ao=1,gx=0,gy=0){
        points.push(x,y,z);parts.push(u/1536,b/1024,j,m);
        bindings.push(other,blend,gx,gy);modes.push(mode);shade.push(ao);
    }
    function grid(cols,rows,sample,wrap=false,detail=false){
        const first=modes.length;
        for(let j=0;j<=rows;j++){
            const start=modes.length;
            for(let i=0;i<=cols;i++){
                sample(i/cols,j/rows,i,j);
                if(i&&j){
                    const d=start+i,a=d-cols-2;
                    triangles.push(a,d-1,d,a,d,a+1);
                }
            }
            if(wrap)joins.push(start,start+cols);
        }
        if(detail)return;
        // Keep endpoints and all material seams. Very short bands are
        // hems, welt or hardware where the intermediate ring matters.
        const du=cols>=12&&cols%2===0?2:1,dv=rows>=14?2:1;
        for(let j=0;j<rows;j+=dv){
            const offset=Math.min(dv,rows-j)*(cols+1);
            for(let i=0;i<cols;i+=du){
                const a=first+j*(cols+1)+i,b=a+offset;
                coarse.push(a,b,b+du,a,b+du,a+du);
            }
        }
    }
    function ring(cols,rows,sample,detail=false){
        grid(cols,rows,(u,t,i,j)=>sample(cos(turn*u),sin(turn*u),t,turn*u,j),true,detail);
    }
    // Interpolate a measured sequence of cross-sections, including their
    // own vertical UV landmarks. Variable spacing retains thin piping.
    function loft(cols,keys,fn,sub=1){
        const p=[];
        ring(cols,(keys.length-1)*sub,(c,s,t,a,j)=>{
            const k=Math.min(keys.length-2,Math.floor(j/sub)),q=keys[k],r=keys[k+1];
            for(let h=0;h<q.length;h++)p[h]=mix(q[h],r[h],j/sub-k);
            fn(c,s,p,a);
        });
    }
    function jewel(x,y,z,rx,ry,rz,j,m=gold,n=12){
        ring(n,8,(c,s,t)=>{
            const a=(t-.5)*3.134;
            v(x+rx*cos(a)*c,y+ry*sin(a),z+rz*cos(a)*s,0,0,j,m);
        });
    }
    // Sweep a closed profile along a 3D centreline. Carry the local frame
    // along the curve to keep a strand or a wire from flipping at bends.
    function wire(path,r,j,m=gold,n=6){
        const axis=new T.Vector3(),right=new T.Vector3(),up=new T.Vector3(),tmp=new T.Vector3();
        ring(n,path.length-1,(c,s,t,a,k)=>{
            const p=path[k];
            if(a===0){
                axis.fromArray(path[Math.min(k+1,path.length-1)]).sub(tmp.fromArray(path[Math.max(0,k-1)])).normalize();
                if(!k)abs(axis.x)<.85?right.set(1,0,0):right.set(0,0,1);
                up.crossVectors(axis,right).normalize();right.crossVectors(up,axis);
            }
            const radius=typeof r==='number'?r:r(t);
            v(p[0]+radius*(right.x*c+up.x*s),p[1]+radius*(right.y*c+up.y*s),
                p[2]+radius*(right.z*c+up.z*s),p[3]||0,p[4]||0,j,m);
        },m===hair&&n<=4);
    }
    const path=(n,f)=>Array.from({length:n+1},(_,i)=>f(i/n));
    sculpt({v,grid,ring,loft,jewel,wire,path});
    return finishSkin({points,parts,bindings,modes,shade,triangles,coarse,joins},contact);
}

export function astronomerSkin(contact){
    return tailoredSkin(astronomer,contact);
}

function astronomer({v,grid,ring,loft,jewel,wire,path}){
    const hoop=(x,y,z,ry,rz,r,j)=>wire(path(36,t=>[x,y+ry*sin(turn*t),z+rz*cos(turn*t)]),r,j);
    function medallion(x,y,z,r,j){
        jewel(x,y,z,.009,r,r,j,sole,18);
        hoop(x+.006,y,z,r,r,.0027,j);
        const star=path(8,t=>[x+.01,y+.94*r*sin(3*turn*t),z+.94*r*cos(3*turn*t)]);
        for(let k=1;k<star.length;k++)wire([star[k-1],star[k]],.00155,j);
        jewel(x+.012,y,z,.003,.006,.006,j);
    }

    // Tunic. Do not let the robe follow a shin when the knee flexes.
    // The hem blends both thighs across the centre line. The same rest
    // positions wrap over the lap in the saddle in the shared vertex shader.
    const bodice=[
        [.333,.192,.118,789,120],[.378,.202,.127,754,128],[.426,.209,.128,725,131],
        [.619,.188,.13,618,117],[.803,.171,.132,513,103],[.952,.153,.127,461,88],
        [1.035,.152,.113,434,85],[1.102,.15,.117,342,80],[1.118,.16,.124,338,84],
        [1.205,.178,.14,319,87],[1.301,.195,.141,274,101],[1.355,.183,.118,252,95],
        [1.407,.129,.101,227,71],[1.448,.076,.073,211,45]];
    function robe(x,y,z,u,b,ao,material=suit){
        const upper=y>=.91,leg=z<0?7:9;
        if(upper)v(x,y,z,u,b,1,material,0,0,1-sm(y,.91,1.04),ao);
        else if(y>=.76)v(x,y,z,u,b,leg,material,11,0,sm(y,.76,.91),ao);
        else v(x,y,z,u,b,leg,material,11,16-leg,.5*(1-sm(abs(z),0,.135)),ao);
    }
    loft(88,bodice,(c,s,[y,r,d,b,w],a)=>{
        const loose=1-sm(y,.44,1.01),fold=(.004+loose*.011)*cos(14*a+1.9*y+.7*sin(5*a));
        const z=s*(r+fold);
        robe(c*(d+fold),y+.008*cos(6*a)*loose,z,414-s*w,b,.81+.12*abs(c)+.06*cos(14*a+1.9*y));
    },3);
    // Outer open-front panels. Their curved edges reveal the inner layer.
    for(const sign of pair){
        function panel(u,t,trim){
            const y=.405+t*.903,flare=1-sm(y,.41,1.078),chest=sm(y,1.066,1.265);
            const a=mix(.344+.018*flare+.061*chest,1.99,u);
            const pleat=(.011*sin(16*u+1.3*t)+.006*sin(29*u+t))*(1-.8*bell(y-1.05,.098));
            const r=.166+.075*flare+.044*chest+pleat;
            const x=(.128+.022*flare+.036*chest+pleat)*cos(a);
            const h=y+.017*sin(6*u+sign)*flare;
            // Do not project the belt, bag or hands over the open coat.
            robe(x,h,sign*r*sin(a),1536*t*3.1,1024*(trim?.13+.74*u/.118:u*.87),
                .94-.092*sin(16*u+1.3*t),trim?10:hat);
        }
        grid(5,42,(u,t)=>panel(.118*u,t,true));
        grid(24,42,(u,t)=>panel(.118+.882*u,t,false));
    }
    grid(96,54,(u,t)=>{
        const a=(u-.5)*3.83,s=sin(a),c=cos(a),width=.203+.068*sm(t,0,.18)+.107*t*t;
        const pleat=cos(14*a+sin(7*t+2*a)*.69);
        const fold=(.007+.017*t)*pleat+.007*sin(23*a+3*t);
        const x=-.044-(.122+.154*t+fold)*c;
        const y=1.33-t*.971+.037*t*s*s+.009*t*cos(8*a);
        const z=(width+fold)*s;
        v(x,y,z,1150+Math.sin((u-.5)*2.87)*(90+86*t),289+479*t-13*t*s*s,
            1,suit,6,0,sm(t,.163,.457),.92+.08*pleat);
    });
    // Cowl falls down around the neck and rounds the top of each sleeve.
    function cowl(u,t,trim){
        const a=u*turn,c=cos(a),s=sin(a);
        const fold=.011*sin(19*t+.63*sin(6*a))+.003*sin(11*a-5*t);
        // Ease over the upper arm before turning the embroidered edge.
        const w=.101+.226*sin(1.47*t)+fold+.012*s*s*sm(t,.34,.72);
        const x=c*(.099+.084*sin(1.62*t)+fold+.026*s*s*sm(t,.38,.76));
        const y=1.462-.16*t-.044*c*c*t+.008*cos(19*t+.7*sin(6*a))-.013*sin(PI*t)+.006*sin(5*a+4*t);
        v(x,y,s*w,1536*u*(trim?9:3),1024*(trim?.05+.89*(t-.73)/.27:t*.64),
            1,trim?10:hat,0,2,.22*(1-t),.82+.13*sin(19*t+.63*sin(6*a)));
    }
    grid(96,18,(u,t)=>cowl(u,t*.73,false),true);
    grid(96,5,(u,t)=>cowl(u,.73+.27*t,true),true);
    // Waist and hardware.
    loft(56,[[1.025,.156,.123,404],[1.033,.162,.13,401],[1.079,.16,.13,380],[1.086,.153,.124,376]],
        (c,s,[y,r,d,b])=>v((d+.013)*c,y,(r+.016)*s,413-76*s,b,1,sole));
    for(const sign of pair){
        wire([[.148,1.056+.028*sign,-.041],[.148,1.056+.028*sign,.041]],.004,1);
        wire([[.148,1.028,.041*sign],[.148,1.084,.041*sign]],.004,1);
    }
    wire([[.151,1.055,-.046],[.151,1.055,.006]],.0026,1);
    // Pin pierces the cowl, the backing lies against the cloth. The
    // rolled rim catches highlights from either side in a grazing view.
    wire([[.106,1.33,.123],[.179,1.33,.123]],.008,1);
    jewel(.159,1.33,.123,.021,.032,.032,1,sole,18);
    medallion(.181,1.33,.123,.039,1);
    hoop(.182,1.33,.123,.037,.037,.003,1);
    wire([[.182,1.297,.123],[.191,1.286,.134]],.0038,1);
    wire([[.191,1.286,.134],[.209,1.205,.163]],.013,1);
    for(let i=0;i<4;i++)jewel(.191+.006*i,1.286-.027*i,.134+.01*i,.017,.005,.017,1);
    // Leather satchel with curved flap and two scroll cases under the belt.
    loft(36,[[.848,.012,.02,501],[.855,.055,.034,496],[.87,.064,.043,490],
        [.951,.068,.046,448],[.984,.061,.041,432],[.998,.043,.027,425],[1.001,.005,.006,424]],
        (c,s,[y,w,d,b])=>v(.134+c*d,y,.128+s*w,346-s*22,b,0,13));
    for(const sign of pair){
        wire([[.135,.972,.133+sign*.021],[.129-sign*.013,1.063,.132+sign*.036]],.016,0);
        jewel(.129-sign*.013,1.063,.132+sign*.036,.018,.006,.018,0);
    }
    jewel(.182,.933,.126,.005,.009,.009,0);
    medallion(.167,.88,.008,.036,0);
    for(const sign of pair)wire(path(10,t=>[.153+.009*t,1.032-.127*t,.008+sign*.074*(1-t)**1.6]),.002,0);

    // The eyes on the portrait are 132 pixels apart. Register the front
    // and temple views in head space. Pull the cheekbones out beneath the
    // sockets and keep the ridge of the nose away from the lenses.
    const head=[
        [1.393,.079,.095,.113],[1.461,.089,.104,.123],[1.503,.086,.102,.127],
        [1.536,.087,.107,.129],[1.559,.091,.114,.131],[1.583,.092,.11,.134],
        [1.601,.091,.106,.133],[1.617,.091,.114,.132],[1.651,.092,.103,.119],
        [1.678,.089,.096,.117],[1.709,.067,.067,.08],[1.724,.006,.003,.008]];
    function facialRelief(y,z){
        const mid=abs(z);
        const nose=(.013*bell(y-1.583,.032)+.023*bell(y-1.565,.013))*bell(z,.012);
        const wing=.009*bell(y-1.562,.007)*bell(mid-.013,.006);
        const relief=.009*bell(mid-.042,.025)*bell(y-1.575,.021)-.004*bell(mid-.032,.016)*bell(y-1.601,.01);
        const lid=.0038*bell(mid-.032,.013)*bell(y-1.6,.005);
        const lip=.004*bell(y-1.533,.006)*bell(mid,.023);
        return nose+wing+relief+lid+lip;
    }
    function eyelid(y,z){
        const k=y<1.601?5:6;
        const t=(y-head[k][0])/(head[k+1][0]-head[k][0]);
        const r=mix(head[k][1],head[k+1][1],t);
        return mix(head[k][2],head[k+1][2],t)*Math.sqrt(1-z*z/(r*r))+facialRelief(y,z);
    }
    loft(112,head,(c,s,[y,r,d,h])=>{
        const z=r*s,x=c>0?d*c+facialRelief(y,z)*sm(c,0,.4):h*c;
        v(x,y,z,416-z*2030,285+(1.6-y)*2030,2,face,0,1,1-sm(y,1.395,1.466));
    },5);
    for(const sign of pair){
        // The lower edge of the upper lid follows the convex eye.
        // binding.zw stores the closed pose in head coordinates.
        grid(24,7,(u,t)=>{
            const q=2*u-1,z=sign*(.0325+.0155*q),arc=1-q*q;
            const y=1.5993+arc*(.0047+.005*t)+.0003*t;
            const closed=y-.00905*arc*(1-t);
            const reach=.00052+.0004*sin(PI*t);
            v(eyelid(y,z)+reach,y,z,416-z*2030,268-9*t+5*q*q,2,face,12,2,0,
              .52+.48*sm(t,0,.17),eyelid(closed,z)+reach,closed);
        });
        const z=.033*sign;
        hoop(.113,1.596,z,.0218,.0226,.00102,2);
        wire([[.113,1.598,sign*.055],[.107,1.598,sign*.067],[.027,1.594,sign*.091],[-.008,1.582,sign*.092]],.00126,2);
        jewel(.113,1.598,sign*.056,.0024,.0021,.0026,2);
    }
    wire(path(12,t=>[.113+.007*sin(PI*t),1.6+.004*sin(PI*t),.021*(t-.5)]),.00118,2);

    // Hair flows continuously over the temples and down the nape.
    // Keep the untied ends tapered and break up the outer contour with
    // individual flyaways. Register roots and tips separately per plate.
    function wave(a,t,phase=0){
        const drift=.04*sin(20*t+3*a+phase)+.015*sin(32*t-a);
        const angle=a+drift;
        const curl=.005*sin(a*22+17*t+sin(28*t+3*a))+.0025*sin(41*a-18*t);
        const sweep=sm(t,0,.94);
        const x=(.12+.05*t+curl)*cos(angle)-.037*sweep;
        const z=(.1+.065*sweep+curl+.007*sin(17*t+a))*sin(angle);
        const y=1.66-t*(.31+.007*sin(9*a)+.011*cos(7*a+.6));
        return [x,y,z];
    }
    for(const sign of pair){
        grid(60,47,(u,t)=>{
            const a=.611+u*(PI-.611)+.036*sin(23*t+sign)*sm(1-u,.69,1);
            const [x,y,z]=wave(a,t);
            // The profile image is used at the temples. No facial texels.
            const root=sm(t,.66,.97);
            // Sink roots just below the rim and tuck the lower edge into
            // the cowl, leaving the tapered locks to break the silhouette.
            const tuck=1-.17*(1-sm(t,0,.137))-.16*sm(t,.8,1)-.087*bell(u,.1);
            v(x*tuck,y,z*sign*tuck,1224-385*u+12*sin(13*t+3*u),164+544*t,2,12,0,1,root);
        });
        for(let i=0;i<16;i++){
            const start=.665+i*.15,phase=i*2.39996+.45*sign;
            grid(6,24,(u,t)=>{
                const k=.186+.862*t+.107*t*sin(phase);
                const r=(.009+.004*sin(phase))*(1-.985*sm(t,.49,1));
                const a=start+.092*sin(phase+11*t)+r*(u-.5)*7.5;
                const [x,y,z]=wave(a,k,.37*sin(phase));
                const f=(.001+.008*sin(PI*u)+.007*t)*sm(t,0,.26);
                v(x+f*cos(a),y,sign*(z+f*sin(a)),1033+89*cos(phase)+44*(u-.5),
                    337+385*t,2,hair,0,1,sm(t,.44,1),.87+.13*sin(PI*u));
            });
        }
        for(let i=0;i<68;i++){
            const a=.612+i*.037,phase=i*2.39996+sign;
            const size=i%7===0?.00087:.00032;
            const start=.037+.15*sin(phase)**2;
            wire(path(27,t=>{
                const f=start+(.88-start+.174*cos(phase))*t;
                const [x,y,z]=wave(a,f,phase);
                const r=.001+(.014+.007*sin(phase))*sin(t*PI)+.005*sin(phase+15*f);
                return [x+r*cos(a),y,sign*(z+r*sin(a)),1033+58*cos(phase)+23*sin(14*t),226+444*f];
            }),t=>size*(1-.92*sm(t,.71,1)),2,hair,4);
        }
    }
    // Keep lips exposed. A wavy beard mass flows into the woven plait.
    loft(52,[[1.338,.009,.009,.181],[1.395,.031,.023,.174],[1.43,.053,.041,.15],
        [1.47,.07,.049,.12],[1.5,.074,.042,.09],[1.518,.064,.03,.082],[1.529,.054,.012,.087]],
        (c,s,[y,r,d,mid],a)=>{
            const wave=.0038*cos(15*a+2.7*sin(51*y)),z=(r+wave)*s;
            const x=mid+c*(d+wave)-.012*bell(y-1.446,.053);
            v(x,y,z,416-z*1910,437+(1.526-y)*1700,2,hair,0,1,1-sm(y,1.364,1.48));
        },5);
    // Separate strands break up the jaw line and the two swept moustache
    // tips. Sample the hair below the mouth rather than stretching the lips.
    for(const sign of pair){
        for(let i=0;i<23;i++){
            const q=i/22,phase=i*2.4+.12*sign;
            wire(path(17,t=>{
                const z=.002+.058*t+.005*q+.002*sin(6*t+phase);
                const x=.105+.016*sin(PI*t)-.023*t*t+.004*q;
                const y=1.555-.008*q-.027*t-.007*sin(t*PI)+.003*cos(phase+9*t);
                return [x,y,z*sign,416-sign*(11+78*t),389+17*q+7*t];
            }),t=>(.0016+.00055*sin(phase))*(1-.96*t*t),2,hair,4);
        }
        for(let i=0;i<38;i++){
            const a=(i+.5)*.043,phase=2.4*i+sign;
            wire(path(18,t=>{
                const y=1.524-.148*t+.008*cos(phase+t*4);
                const x=.089+.077*sm(t,.04,.96)+(.018+.028*sin(PI*t))*cos(a)+.002*cos(phase);
                const z=sin(a)*(.05+.026*sin(PI*t)-.035*t*t);
                return [x+.003*sin(phase+15*t),y,sign*(z+.0035*cos(17*t+phase)),
                    416-sign*(z*1690+7*sin(phase)),458+231*t];
            }),t=>.00037+.00069*sin(t*PI)**2,2,hair,4);
        }
    }
    for(let i=0;i<3;i++)ring(9,32,(c,s,t)=>{
        const a=turn*(2.08*t+i/3),r=.012-.005*t;
        v(.168+.024*sm(t,0,.52)+.007*cos(a)+r*c,1.406-t*.163,.011*sin(a)+r*s,
            420+21*sin(a)+12*s,685+200*t,2,hair,0,1,sm(t,0,.6));
    });
    jewel(.195,1.247,0,.014,.013,.016,1);
    for(let i=0;i<13;i++){
        const a=i*2.4;
        wire(path(6,t=>[.195+(.006+.004*t)*cos(a),1.242-t*(.032+.007*cos(5*a)),(.006+.006*t)*sin(a),
            425+15*sin(a),930+43*t]),t=>.004*(1-.96*t*t),1,hair,5);
    }

    // Felt brim with a rolled welt. The root is tied to the same head
    // frame as the crown. Tip bends both laterally and towards the nape.
    loft(72,[[.068,-.006],[.15,-.009],[.199,-.005],[.207,0],[.204,.006],[.169,.007],[.09,.006]],
        (c,s,[r,d],a)=>{
            const x=r*c*1.03,z=r*s;
            const y=1.672+d+.118*x-.128*z+.009*sin(2*a+.22)*r/.21;
            v(x,y,z,1536*x*3.1,1024*z*3.1,2,hat);
        },1);
    wire(path(80,t=>{
        const a=turn*t,x=.212*cos(a),z=.206*sin(a);
        return [x,1.673+.118*x-.128*z+.009*sin(2*a+.22),z];
    }),.0024,2);
    const bends=[[0,1.653,0,.099],[0,1.711,.003,.104],[-.009,1.765,.024,.094],
        [-.032,1.801,.058,.081],[-.069,1.827,.11,.063],[-.1,1.826,.161,.047],
        [-.133,1.796,.205,.034],[-.15,1.749,.238,.023],[-.161,1.724,.265,.014],
        [-.168,1.702,.289,.009],[-.17,1.706,.315,.004]];
    const bent=new T.CatmullRomCurve3(bends.map(b=>new T.Vector3(...b.slice(0,3))));
    const frames=bent.computeFrenetFrames(44,false);
    const line=bent.getSpacedPoints(44);
    const arc=bent.getLengths(200);
    const mark=bends.map((_,i)=>arc[i*20]/arc[200]);
    ring(44,44,(c,s,t,a,k)=>{
        let i=1;while(i<mark.length-1&&t>mark[i])i++;
        const radius=mix(bends[i-1][3],bends[i][3],(t-mark[i-1])/(mark[i]-mark[i-1]));
        const r=radius*(1+.042*sin(6*a+63*t)+.028*sin(44*t));
        const p=line[k].clone().addScaledVector(frames.normals[k],r*c).addScaledVector(frames.binormals[k],r*s);
        v(p.x,p.y,p.z,1536*a/PI,1024*t*1.52,2,hat);
    });
    jewel(-.17,1.706,.315,.005,.006,.006,2);
    loft(64,[[1.675,.114],[1.678,.115],[1.717,.113],[1.722,.114]],(c,s,[y,r])=>{
        v(r*c-.003,y+.011*c-.009*s,r*s+.002,387+s*8,470,2,
            sole);
    });
    for(const y of [1.675,1.722])wire(path(64,t=>[.115*cos(turn*t)-.003,y+.011*cos(turn*t)-.009*sin(turn*t),.115*sin(turn*t)+.002]),.002,2);
    hoop(.115,1.753,0,.057,.068,.003,2);
    for(const phi of [-.65,.65])wire(path(36,t=>{
        const u=.064*cos(turn*t),w=.023*sin(turn*t);
        return [.115,1.75+u*sin(phi)+w*cos(phi),u*cos(phi)-w*sin(phi)];
    }),.0019,2);
    jewel(.115,1.718,0,.011,.022,.024,2);
    jewel(.124,1.718,0,.011,.016,.018,2,turquoise);

    // Sleeves and wrist share the elbow blend and the existing 11 joints.
    for(const sign of pair){
        const upper=sign<0?3:5,wrist=upper+1,thigh=sign<0?7:9,calf=thigh+1;
        const sleeve=[
            [-.03,.026,268],[-.012,.076,282],[.038,.089,304],[.14,.083,341],
            [.215,.088,373],[.233,.092,383],[.24,.088,392],[.242,.062,395],
            [.279,.065,412],[.303,.061,420],[.325,.071,431],[.341,.069,437],
            [.373,.06,449],[.41,.054,462],[.46,.048,489],[.516,.038,517],[.55,.036,527],[.58,.034,541]];
        // Duplicate boundary rings at material seams. Interpolating across
        // swatch UVs and the glove atlas produces strips of unrelated texels.
        for(const [first,last,m] of [[0,4,hat],[4,6,10],[6,10,side],[10,sleeve.length-1,leather]]){
            loft(32,sleeve.slice(first,last+1),(c,s,[t,r,b],a)=>{
                const puff=.004*sin(8*a+21*t)+.003*cos(93*t+1.6*sin(4*a))
                    +.004*bell(t-.22,.094)*sin(11*a-4*t);
                const z=.199+.066*sm(t,-.03,.44)+.011*bell(t-.31,.175)+(r+puff)*s;
                const x=.014*sm(t,.34,.57)+(r+puff)*c;
                const shoulder=1-sm(t,-.067,.033);
                const u=402+9*sm(t,.36,.56)+sin(a+.54)*(t>.326?20:29);
                const hem=m===10,cloth=m===hat;
                v(x,1.33-t,sign*z,hem?1536*4*a/turn:cloth?1536*a/PI:u,
                    hem?1024*(.08+.84*(t-.215)/.025):cloth?1024*(t+.03)*2.1:b,
                    upper,m,0,shoulder?1:wrist,
                    shoulder||sm(t,.257,.368),.96+.04*s);
            },2);
        }

        // Palm, four independently curling fingers and the opposing thumb.
        // Store a second local position around the broom handle for each vertex.
        for(let finger=-1;finger<=4;finger++){
            const palm=finger<0,thumb=finger===4;
            const length=palm?.098:thumb?.073:[.082,.089,.083,.073][finger];
            ring(palm?20:10,palm?10:12,(c,s,t)=>{
                const pad=(1-.92*sm(t,.84,1)),a=palm?-2.49+2.01*t:thumb?-1.31-1.58*t:-.48+3.98*t;
                const radius=palm?.041+.049*(1-t)**2+c*.017*pad:.035+c*(thumb?.012:.0106)*pad;
                const lane=palm?0:thumb?-.043:(finger-1.5)*.021;
                const width=palm?.04:thumb?.013:.0105;
                const z=.248+lane+width*s*pad;
                const x=.008+(palm?.023*c*pad:thumb?.028-.002*t+.013*c*pad:
                    .011*c*pad+.007*t-.015*t*t);
                const y=(palm?.794:thumb?.762:.718)-length*t;
                v(x,y,sign*z,417+342*(z-.248),palm?533+t*28:553+t*30,wrist,leather,8,wrist,0,.92+.08*s,
                    .315+sin(a)*radius,1.341+cos(a)*radius);
            });
        }

        // Separate pant leg, boot shaft, flared toe box, welt and heel.
        const boot=[[.009,.095,.064,.043,979],[.02,.133,.067,.061,973],
            [.036,.134,.068,.061,963],[.052,.128,.071,.061,953],[.066,.112,.069,.049,942],
            [.087,.093,.062,.025,931],[.107,.075,.059,.011,914],[.127,.074,.06,.008,903],
            [.143,.064,.052,0,896],[.181,.06,.05,0,873],[.243,.066,.059,-.004,854],
            [.296,.072,.062,0,827],[.329,.078,.067,0,815],[.35,.078,.066,0,799],
            [.356,.058,.053,0,797],[.395,.065,.056,0,785],[.48,.071,.066,0,745],
            [.545,.078,.069,0,707],[.662,.074,.072,0,657],[.821,.078,.081,0,589]];
        for(const half of pair)grid(18,(boot.length-1)*2,(u,t,i,j)=>{
            const k=Math.min(boot.length-2,Math.floor(j/2));
            const [y,d,w,x,b]=boot[k].map((val,l)=>mix(val,boot[k+1][l],j/2-k));
            const phi=PI*u,c=cos(phi),s=sin(phi)*half;
            const fore=x+c*d,z=sign*(.134+s*w);
            const toe=sm(fore,.08,.19);
            const bootUV=clamp(378+(fore-.004)*468,354,393+69*(1-sm(y,.023,.088)));
            v(fore,y+.007*toe,z,bootUV,b,calf,y<.042?sole:y>.351?hat:11,
                0,thigh,sm(y,.438,.571),.92+.08*abs(s));
        });
        jewel(-.029,.026,.134*sign,.068,.026,.059,calf,sole);
        jewel(.106,.021,.134*sign,.089,.017,.065,calf,sole);
        for(const y of [.133,.303]){
            const d=y>.2?.075:.078,w=y>.2?.066:.062;
            ring(32,4,(c,s,t)=>v(d*c+.004,y+.034*(t-.5)-.007*c,
                sign*(.134+w*s),0,0,calf,sole));
        }
        for(const y of [.135,.303]){
            const z=sign*(.134+(y>.2?.067:.063));
            for(const q of pair){
                wire([[-.011,y+q*.014,z],[.026,y+q*.014,z]],.0026,calf);
                wire([[.008+q*.019,y-.014,z],[.008+q*.019,y+.014,z]],.0026,calf);
            }
        }
    }

}

function finishSkin({points,parts,bindings,modes,shade,triangles,coarse,joins},contact){
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));
    g.setIndex(triangles);g.computeVertexNormals();
    const normals=g.attributes.normal;
    for(let i=0;i<joins.length;i+=2){
        const a=joins[i],b=joins[i+1];
        const n=new T.Vector3().fromBufferAttribute(normals,a).add(new T.Vector3().fromBufferAttribute(normals,b)).normalize();
        normals.setXYZ(a,n.x,n.y,n.z);normals.setXYZ(b,n.x,n.y,n.z);
    }
    const surface=new Float32Array(4*modes.length);
    for(let i=0;i<modes.length;i++){
        surface[i*4]=normals.getX(i);surface[i*4+1]=normals.getY(i);
        surface[i*4+2]=normals.getZ(i);surface[i*4+3]=modes[i];
    }
    g.deleteAttribute('normal');
    g.setAttribute('surface',new T.BufferAttribute(surface,4));
    g.setAttribute('partInfo',new T.Float32BufferAttribute(parts,4));
    g.setAttribute('binding',new T.Float32BufferAttribute(bindings,4));
    // The optional Cycles bake follows the vertex order of this rig. A
    // missing or obsolete bake leaves the analytic fold shading intact.
    if(contact instanceof ArrayBuffer&&contact.byteLength===16+shade.length){
        const header=new DataView(contact);
        if(header.getUint32(0)===0x414f3032&&header.getUint32(4,true)===shade.length&&
           header.getUint32(8,true)===triangles.length&&header.getUint32(12,true)===contactKey(g)){
            const visibility=new Uint8Array(contact,16);
            for(let i=0;i<shade.length;i++)shade[i]*=.575+.425*visibility[i]/255;
        }
    }
    g.setAttribute('occlusion',new T.Float32BufferAttribute(shade,1));
    g.boundingSphere=new T.Sphere(new T.Vector3(0,1,0),1.58);
    const reduced=new T.BufferGeometry();
    for(const name in g.attributes)reduced.setAttribute(name,g.attributes[name]);
    reduced.setIndex(coarse);
    reduced.boundingSphere=g.boundingSphere;
    distant.set(g,reduced);
    return g;
}

const varyings=`
    varying vec2 atlasUV;
    flat varying float fabric;
    varying vec3 localP,worldP,worldN,ambient;
    varying float sunlight,ao,skyFacing;
`;

export const skinInputs=varyings+`
    attribute float occlusion;
    uniform float blink;
`;

export const skinLighting=`
    atlasUV=partInfo.xy;fabric=partInfo.w;localP=position;
    worldP=world;worldN=n;ao=occlusion;
    vec3 up=normalize(modelMatrix[1].xyz);
    vec3 local=world-vec3(0.,seaLevel,0.);
    skyFacing=dot(normalize(n),up);
    float day=smoothstep(-.19,.25,dot(up,solarVector));
    sunlight=day*canopyShade(local);
    ambient=mix(vec3(.20,.24,.35),vec3(.62,.67,.76),day)+vec3(.18,.12,.07);
    if(cityCentre.w>0.)ambient+=marketLight(local-cityCentre.xyz,up,n,day);
`;

export const skinFragment=varyings+`
    uniform sampler2D portrait,closeup,sideView,materials;
    #ifdef CITIZEN
    uniform vec4 measure;
    uniform vec3 dye;
    uniform float outfit,blink,cuff;
    vec3 features(vec2 uv){
        float id=max(measure.w,0.);
        return texture(closeup,(vec2(mod(id,4.),floor(id*.25))+clamp(uv,.022,.978))*.25,-.36).rgb;
    }
    vec3 textile(float u,float b){
        vec2 cell=vec2(mod(outfit,4.),mod(floor(outfit/4.),2.));
        return texture(portrait,(cell+clamp(vec2(u,b),.016,.984))*vec2(.25,.5),-.53).rgb;
    }
    #endif
    uniform mat4 projectionMatrix;
    uniform vec3 solarVector;
    vec3 swatch(vec2 st,vec2 quadrant){
        // Derivatives before the repeat, with a gutter between swatches.
        vec2 uv=quadrant*.5+.013+.474*fract(st);
        return textureGrad(materials,uv,dFdx(st)*.375,dFdy(st)*.375).rgb;
    }
    void main(){
        if(projectionMatrix[3][3]>0.){gl_FragColor=vec4(1.);return;}
        vec3 eye=normalize(cameraPosition-worldP),n=normalize(worldN);
        float orientation=dot(n,eye)<0.?-1.:1.;
        n*=orientation;
        vec3 lightDir=normalize(solarVector);

        float metal=0.,rough=.72;
        vec3 colour;
        bool keratin=fabric==6.||fabric==12.;
        #ifdef CITIZEN
        float span=(measure.y-measure.x)/1.33;
        float id=measure.w;
        vec2 warp=vec2(localP.x+localP.z,localP.y);
        vec3 cheek=features(vec2(.745,.51));
        vec3 hide=hasSurfaces()?surfaceAt(warp*6.,14.)*vec3(.69,.78,.85):swatch(warp*6.,vec2(0.,1.));
        if(fabric==1.){
            vec2 uv=atlasUV;
            vec2 lid=(abs(uv-vec2(.5,.36))-vec2(.17,0.))/vec2(.083,.044);
            float wet=1.-smoothstep(.68,1.15,length(lid));
            uv.y-=blink*wet*.113;
            colour=mix(cheek*.90,features(uv),smoothstep(.002,.059,localP.x));
            if(id<0.)colour=textile(.5-localP.z*.64,measure.x-span*(localP.y-1.33));
            rough=mix(.59,.24,wet*(1.-blink));
        }else if(fabric==7.||(fabric==11.&&localP.y<cuff)){
            colour=id<0.?vec3(.54,.51,.55):cheek*(.895+.22*hide.r);
        }else if(keratin){
            vec3 tint=id==3.||id==11.?vec3(.63,.575,.51):
                id==7.||id==15.?vec3(.4,.212,.123):vec3(.156,.109,.083);
            float hair=hasSurfaces()?surfaceAt(vec2(localP.x+localP.z,-localP.y)*6.,4.).r:hide.r;
            colour=tint*(.63+1.41*hair+.26*sin(746.*localP.z+142.*localP.x));
        }else if(fabric==3.||fabric==5.){
            colour=fabric==5.?hide*.36:hide*vec3(.96,.75,.66);
            rough=.49;
        }else if(fabric==4.){
            colour=swatch(warp*7.,vec2(1.))*.88+vec3(.115,.076,.033);
            metal=1.;rough=.36;
        }else{
            float row=measure.y-span*atlasUV.y;
            if(fabric==0.){
                float y=.975+atlasUV.y*(atlasUV.y<0.?.941-measure.z:1.);
                row=measure.y-span*y;
                // A sash already crosses the Roman waist on its source sheet.
                if(outfit==5.)row-=.024*(1.-smoothstep(1.09,1.23,y))*smoothstep(.76,.97,y);
            }
            if(fabric==8.||fabric==11.)row=measure.x+atlasUV.y;
            if(fabric==9.)row=measure.x-span*(min(1.757,atlasUV.y)-1.33);
            colour=textile(atlasUV.x,row);
            if(fabric==9.&&outfit>=24.&&outfit<48.){
                colour=mix(vec3(.39,.38,.36),swatch(warp*4.,vec2(1.)).bgr,.49);
                metal=.89;rough=.36;
            }else if(fabric==10.&&mod(outfit,24.)<8.){
                colour=cheek*.92;
            }else{
                float thread=hasSurfaces()?surfaceAt(warp*12.,15.).r:hide.r;
                colour*=sqrt(dye)*(.81+.29*thread);
                metal=.68*smoothstep(.115,.343,colour.r-colour.b)*smoothstep(.43,.88,colour.r);
                rough=mix(.78,.41,metal);
            }
        }
        #else
        if(fabric==4.){
            colour=swatch(vec2(localP.y,localP.z+localP.x)*7.,vec2(1.))*.88+vec3(.115,.076,.033);
            metal=1.;rough=.32;
        }else if(fabric==5.){
            colour=swatch(vec2(localP.y,localP.x+localP.z)*6.,vec2(0.,1.))*.56;rough=.52;
        }else if(fabric==13.){
            vec3 flap=texture(portrait,atlasUV,-.45).rgb;
            vec3 hide=swatch(vec2(localP.y,localP.x+localP.z)*6.,vec2(0.,1.));
            colour=mix(hide*.68,flap,smoothstep(.123,.167,localP.x));rough=.49;
        }else if(fabric==11.){
            vec2 boot=vec2(294.-374.*(abs(localP.z)-.134),960.-459.*localP.y-92.*max(localP.x,0.));
            vec3 front=texture(portrait,boot/vec2(1536.,1024.),-.35).rgb;
            vec3 profile=texture(sideView,atlasUV,-.35).rgb;
            vec3 hide=swatch(vec2(localP.y,localP.x+localP.z)*5.,vec2(0.,1.));
            float centre=(1.-smoothstep(.043,.068,abs(abs(localP.z)-.134)))*smoothstep(.111,.162,localP.y);
            colour=mix(profile,front,centre*smoothstep(-.012,.045,localP.x));
            colour=mix(hide*.68,colour,(.22+.56*smoothstep(.082,.137,localP.y))*smoothstep(.04,.25,colour.r));
            rough=.55;
        }else if(fabric==12.){
            vec2 rear=vec2(1152.+localP.z*526.,193.+(1.66-localP.y)*229.);
            vec3 temples=texture(closeup,atlasUV,-.51).rgb;
            vec3 back=texture(portrait,rear/vec2(1536.,1024.),-.5).rgb;
            colour=mix(temples,back,1.-smoothstep(-.111,-.057,localP.x));
        }else if(fabric==8.||fabric==10.){
            colour=swatch(atlasUV,vec2(float(fabric==10.),0.));
        }else if(fabric==7.){
            colour=vec3(.066,.61,.68);rough=.195;
        }else if(fabric==1.){
            // Do not sample a second eye at grazing angles. Blend in the
            // profile over the ear, using landmarks in rest coordinates.
            vec2 uv=vec2(1168.+localP.x*2030.,atlasUV.y*1024.);
            float temple=1.-smoothstep(.012,.065,localP.x);
            // The portrait includes a spectacle frame. Sample clean skin
            // beside it so only the physical gold rims catch highlights.
            vec2 lens=vec2(abs(localP.z)-.033,localP.y-1.596);
            float ring=1.-smoothstep(.0008,.0023,abs(length(lens)-.022));
            vec2 uv0=atlasUV+vec2(sign(localP.z),1.)*lens*vec2(.16,.24)*ring;
            colour=mix(texture(closeup,uv0,-.51).rgb,texture(closeup,uv/vec2(1536.,1024.)).rgb,temple);
            vec2 iris=vec2(abs(localP.z)-.0325,localP.y-1.6);
            float wet=1.-smoothstep(.72,1.,length(iris/vec2(.012,.00395)));
            rough=mix(.58,.235,wet);
        }else if(fabric==6.)colour=texture(closeup,atlasUV,-.51).rgb;
        else if(fabric==2.||fabric==3.){
            colour=texture(sideView,atlasUV,-.51).rgb;
            if(fabric==3.){
                vec3 hide=swatch(vec2(localP.y,localP.x+localP.z)*5.,vec2(0.,1.));
                colour=mix(hide*.68,colour,.77*smoothstep(.04,.18,colour.r));rough=.56;
            }
        }else colour=texture(portrait,atlasUV,-.51).rgb;
        if(fabric==0.||fabric==8.||fabric==2.||fabric==10.){
            metal=smoothstep(.04,.31,colour.r-colour.b)*smoothstep(.42,.88,colour.r);
        }
        // Keep the planet's single film pass. Decode the sRGB plates
        // locally, leaving ambient occlusion out of the direct solar term.
        if(keratin)rough=.61;
        if(fabric==0.||fabric==2.||fabric==8.||fabric==10.){
            vec2 grainUV=vec2(localP.y,localP.z+localP.x)*7.;
            float grain=swatch(grainUV,vec2(0.,1.)).r;
            colour*=.915+.22*grain;
            rough=mix(.81-.15*grain,.39,metal);
        }
        #endif
        vec3 base=mix(colour/12.92,pow((colour+.055)/1.055,vec3(2.4)),step(.04045,colour));
        // Surface gradient from the filtered plate. Use view-relative
        // derivatives, independent of atlas orientation and mesh UV seams.
        vec3 px=dFdx(worldP),py=dFdy(worldP);
        vec3 sx=cross(py,n),sy=cross(n,px);
        float det=dot(px,sx);
        float detail=dot(colour,vec3(.25,.65,.1));
        vec3 grad=dFdx(detail)*sx+dFdy(detail)*sy;
        float relief=keratin?.00063:fabric==1.?.00017:.00039;
        float gain=relief/max(abs(det),1.e-10);
        n=normalize(n-sign(det)*grad*min(gain,.27/max(length(grad),1.e-8)));
        float nl=max(0.,dot(n,lightDir)),nv=clamp(dot(n,eye),.015,1.);
        float rim=pow(1.-nv,3.);
        vec3 h=normalize(eye+lightDir);
        float nh=max(0.,dot(n,h));
        vec3 warm=vec3(1.,.844,.677);
        // GGX distribution with Schlick visibility and Fresnel. The
        // prelit plates need a modest direct term, especially on skin.
        float a=rough*rough,a2=a*a;
        float denom=nh*nh*(a2-1.)+1.;
        float D=a2/(3.141593*denom*denom);
        float k=(rough+1.)*(rough+1.)*.125;
        float vis=.25/((nv*(1.-k)+k)*(nl*(1.-k)+k));
        vec3 f0=mix(vec3(.035),base,metal);
        vec3 F=f0+(1.-f0)*pow(max(0.,1.-dot(eye,h)),5.);
        float brim=fabric==1.?smoothstep(1.563,1.658,localP.y):0.;
        #ifdef CITIZEN
        brim=0.;
        #endif
        vec3 key=warm*sunlight*(1.-.57*brim);
        vec3 diffuse=base*(1.-metal)*(1.-F);
        vec3 radiance=key*nl*(diffuse*(keratin?.66:.99)+min(vec3(3.),D*vis*F));
        float sky=.5+.5*skyFacing*orientation;
        vec3 fill=ambient*mix(vec3(.89,.78,.70),vec3(1.13,1.17,1.23),sky);
        #ifdef CITIZEN
        // Bare limbs lack the baked-in shading of the fabric and face plates.
        // Preserve the diffuse sky gradient under awnings and soften the terminator.
        bool skinPart=fabric==7.||(fabric==11.&&localP.y<cuff)||(fabric==10.&&mod(outfit,24.)<8.);
        if(skinPart){
            float wrap=clamp(.42+.58*dot(n,lightDir),0.,1.);
            fill*=.55+.45*wrap+.19*sky;
            radiance+=base*key*wrap*vec3(.17,.082,.046);
            radiance+=rim*base*ambient*.21;
        }
        fill*=.53+.47*smoothstep(.018,.19,localP.y);
        #endif
        radiance+=fill*ao*(diffuse+metal*base*(.63+1.12*sky*sky+.63*rim));
        radiance+=rim*key*colour*(keratin?.18:.046);
        if(keratin)radiance+=base*key*.16*max(0.,dot(-n,lightDir));
        if(fabric==1.)radiance+=base*key*vec3(.17,.082,.046)*clamp(.5-.5*dot(n,lightDir),0.,1.);
        gl_FragColor=vec4(radiance,1.);
    }
`;
