// Measurements from Cast0–8. For each of the two rows in a sheet:
// shoulder, sole in thousandths of the row height. Skirt hem in metres.
// Garment UVs follow the cut, independent of the skeletal joint positions.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {tailoredSkin} from './RelationCloudAstronomer.js';

const register=[
    [338,866,307,839,309,811,310,855,306,811,298,814,314,856,323,816,324,834],
    [304,841,280,739,276,776,277,790,286,761,210,740,305,855,264,770,270,826]
];
const hems=[
    .24,.09,.54,.08,.105,.65,.19,.36, .12,.60,.21,.76,.35,.49,.21,.71,
    .49,.34,.12,.43,.20,.24,.14,.82, .37,.25,.28,.45,.57,.65,.27,.54,
    .43,.59,.56,.71,.36,.33,.72,.68, .49,.39,.45,.46,.75,.35,.64,.77,
    .13,.15,.13,.046,.09,.15,.11,.11, .38,.12,.27,.29,.26,.16,.13,.14,
    .32,.19,.15,.38,.07,.07,.13,.14
];
// Height above ground where the sleeve ends in the skinned rest pose.
const cuffs=[
    1.06,1.18,1.2,1.18,1.2,1.2,1.02,.91,.98,1.03,.79,.78,.79,.76,.82,.95,
    1.2,1.06,1.19,.74,.77,.96,.78,.79,1.2,1.16,1.19,1.11,1.14,1.18,.95,.81,
    .82,.83,.8,.81,.86,.89,.83,.8,1.1,1.04,1.16,.81,1.2,.9,.8,.79,
    1.16,1.12,1.2,.99,1.2,1.12,1.07,1.04,.81,.98,.85,.81,.81,1.08,.94,.96,
    1.1,.94,1.1,.81,.94,.98,.96,1.03
];
// The same outfit can belong to different people. Keep leaders and
// visitors distinctive, vary portraits of townsfolk with stable dye keys.
export function residentFace(id,face,dye){
    if(id>=48||face<0||!dye)return face;
    const variants=face<8?[0,2,1,3,4,7,6,5]:[8,9,12,11,15,10,14,13];
    return variants[(variants.indexOf(face)+dye)%variants.length];
}
const faces=[
    1,9,4,8,8,0,1,13,15,1,15,7,14,6,9,3,12,12,10,14,8,11,-1,-1,
    1,1,5,2,1,0,3,1,2,7,7,0,6,6,7,0,4,2,4,6,8,2,-1,-1,
    9,1,4,8,8,3,3,3,3,3,1,7,6,6,3,0,4,2,4,6,9,11,-1,-1
];
const {sin,cos,abs,exp,PI}=Math,tau=PI*2;
const bell=(x,w)=>exp(-x*x/(w*w));
const variants=new Map();
export function wardrobe(id){
    const sheet=id>>3,row=register[(id>>2)&1];
    const head=faces[id]<0?'visitor':id===53?'hood':id>=24&&id<48?'helm':
        id>=48?'circlet':faces[id]>=8?'long':'short';
    const hem=hems[id],cut=hem<.26?.136:hem<.52?.39:hem<.7?.615:.748;
    const key=head+cut;
    let shape=variants.get(key);
    if(!shape){
        shape=tailoredSkin(kit=>sculpt(kit,cut,head));
        variants.set(key,shape);
    }
    return {shape,cuff:cuffs[id],measure:[row[sheet*2]/1000,row[sheet*2+1]/1000,hem,faces[id]]};
}

function sculpt({v,ring,loft,wire,jewel,path},cut,head){
    const alien=head==='visitor',armour=head==='helm',flow=cut<.3;
    const sides=[-1,1],w=armour?1.06:1;
    // UV parameters are cell fractions. Fabric 1 is the face, 3 leather,
    // 4 bronze, 5 welt, 6 hair, 7 skin, 8 sleeve, 9 cap, 10 leg, 11 lower sleeve.
    function put(x,y,z,u,b,j,m,other=j,blend=0,ao=1){
        v(x,y,z,u*1536,b*1024,j,m,0,other,blend,ao);
    }
    const width=flow?.249:cut<.52?.226:.207;
    loft(48,[[cut,width,.18],[cut+.018,width,.18],[cut+.046,width-.006,.178],
        [.831,.184,.146],[.912,.173,.139],[.975,.156,.124],[1.022,.15,.116],
        [1.052,.169,.13],[1.14,.176,.144],[1.24,.198,.157],[1.319,.219,.146],
        [1.365,.218,.12],[1.4,.144,.101],[1.429,.072,.076],[1.43,.01,.01]],(c,s,[y,rz,rx],a)=>{
        const fall=Math.max(0,(.94-y)/(.94-cut)),torso=Math.max(0,y-1.024);
        const fold=sin(14*a+.56*sin(8*y+3*a))+.39*cos(21*a-5*y);
        const drape=.01*sin(4*a+11*y);
        const d=(.004+fall*.011+torso*.009)*fold+drape*(.36+fall*.46);
        const z=s*(w*rz+d),x=c*(w*rx+d)+.007;
        // One continuous UV parameter across the waist. Flat material
        // IDs cannot select different UV units within a single triangle.
        const uvY=y<.975?(y-.975)/(.975-cut):y-.975;
        // Hold both hips to the pelvis, transfer motion gradually down the skirt.
        const leg=s<0?7:9;
        if(y<.96)put(x,y+fall*.009*sin(7*a),z,.5-s*(.111+fall*.049),uvY,
            0,0,leg,fall*(.18+.46*abs(s)),.92+.045*fold);
        else put(x,y,z,.5-s*(.112+.034*bell(y-1.337,.094)),uvY,
            1,0,0,Math.max(0,(1.085-y)*6),.91+.045*fold-.21*bell(y-1.415,.065));
    },2);
    // Neck, mandible, philtrum, cheekbones, nasal bridge and brow.
    loft(36,[[1.36,.086,.073],[1.414,.066,.059],[1.48,.055,.06],[1.544,.07,.071]],
        (c,s,[y,rz,rx])=>put(c*rx-.012,y,s*rz,0,0,2,7,1,Math.min(1,(1.544-y)*7),.68));
    loft(48,[[1.456,.009,.071,.013],[1.463,.041,.093,.019],[1.483,.058,.099,.056],
        [1.506,.071,.098,.084],[1.531,.079,.093,.097],[1.551,.085,.092,.107],
        [1.567,.087,.094,.112],[1.587,.085,.09,.115],[1.607,.084,.096,.116],
        [1.641,.085,.091,.114],[1.672,.079,.079,.099],[1.699,.054,.053,.077],
        [1.713,.028,.022,.04],[1.717,.001,.001,.001]],(c,s,[y,rz,front,back])=>{
        const z=s*rz*(alien?1.18:1),q=abs(z)-.032;
        const nose=.029*bell(z,.013)*bell(y-1.548,.021)+.014*bell(z,.011)*bell(y-1.573,.033);
        const cheek=.009*bell(q-.015,.021)*bell(y-1.55,.019)-.007*bell(q,.022)*bell(y-1.583,.009);
        const mouth=.005*bell(z,.026)*bell(y-1.503,.009);
        const x=c*(c>0?front+(alien?.2:1)*(nose+cheek+mouth):back);
        put(x,y,z,.5-z*5.04,(1.66-y)*4.84,2,1,2,0,.93-.14*bell(y-1.463,.018));
    },2);
    if(!alien){
        for(const sign of sides){
            jewel(-.011,1.551,sign*.086,.019,.033,.011,2,7);
            wire(path(12,t=>[-.015+.013*sin(4*t),1.553+.026*cos(4*t),sign*.095]),.0037,2,7);
        }
        // A scalloped hairline and tapered locks around the ears and nape.
        const hood=head==='hood',long=head==='long'||hood;
        const hairline=c=>1.527+.107*c+.017*c*c-(c<.2&&long?.105*(.2-c):0);
        ring(40,12,(c,s,t,a)=>{
            const r=t<.49?1:cos(PI*(t-.49)/1.02),f=.004*sin(a*16+3*t)+.002*cos(27*a-2*t);
            const y=(t<.49?hairline(c)+(1.647-hairline(c))*t/.49:1.647+.076*sin(PI*(t-.49)/1.02))+
                .004*sin(a*9+2*t)*r;
            put(-.009+c*(.119+f)*r,y,s*(.097+f)*r,s,t,2,6);
        });
        if(!armour)for(let i=0;i<45;i++){
            const a=(i+.5)*tau/45,c=cos(a),end=hairline(c)-.006-.008*sin(13*a);
            wire(path(7,t=>{
                const angle=a+.047*sin(8*t+a*5)+.095*(1-t);
                const r=1-.28*(1-t)**3+.039*sin(9*t+i);
                return [-.009+.119*r*cos(angle),1.695+(end-1.695)*t,.096*r*sin(angle)];
            }),t=>.010*(1-.97*t**3),2,6,5);
        }
        if(!hood&&!armour){
            for(let i=0;i<56;i++){
                const a=tau*i/56,level=hairline(cos(a));
                wire(path(8,t=>{
                    const angle=a+.26*(1-t)+.048*sin(8*t+i*1.72);
                    const r=1-.297*(1-t)**4+.049*cos(9*t+i*7);
                    return [-.009+.126*r*cos(angle),1.7+(level-1.7-.014)*t,.102*r*sin(angle)];
                }),t=>.0039*(1-.89*t*t),2,6,4);
            }
        }
        if(hood||armour||head==='circlet'){
            ring(32,10,(c,s,t)=>{
                const r=hood?1.05-.89*t**6:armour?cos(1.57*t):1;
                const y=hood?1.326+.32*Math.max(0,c)+t*(.442-.32*Math.max(0,c)):
                    armour?1.606+.031*c+.147*sin(t*1.57):1.636+.035*t;
                put(-.011+c*r*.131,y,s*r*.121,.5-.087*s,y,2,9);
            });
            if(!hood)for(const dy of [0,.026]){
                wire(path(32,t=>[-.011+.132*cos(t*tau),dy+(armour?1.607+.031*cos(t*tau):1.638),.122*sin(t*tau)]),.004,2);
            }
            if(armour)for(const s of sides)jewel(.041,1.559,s*.087,.032,.066,.009,2,4);
        }
    }

    // Leather belt, buckle and brooch. Closed strips carry the sunlight
    // around the silhouette while the cloth still uses its original trim.
    loft(40,[[.986,.128,.165],[.99,.143,.178],[1.051,.146,.182],[1.054,.129,.161]],
        (c,s,[y,rx,rz])=>put(.006+c*rx*w,y-.008*c,s*rz*w,0,0,1,3,0,.4));
    for(const dy of [-1,1]){
        wire([[.158*w,1.019+.019*dy,-.032],[.158*w,1.019+.019*dy,.032]],.0033,1);
        wire([[.158*w,1.0,dy*.032],[.158*w,1.038,dy*.032]],.0033,1);
    }
    // Collar and a raised rosette follow the same shoulder as the sash.
    loft(32,[[1.392,.119,.167],[1.402,.116,.156],[1.432,.082,.084],[1.435,.073,.068]],
        (c,s,[y,rx,rz])=>put(.007+c*rx*w,y,s*rz*w,0,0,1,3));
    wire(path(32,t=>[.007+.084*w*cos(t*tau),1.432,.085*w*sin(t*tau)]),.003,1);
    const bx=.144*w,bz=-.083*w;
    jewel(bx,1.337,bz,.014,.032,.032,1,4,16);
    jewel(bx+.012,1.337,bz,.006,.023,.023,1,5,16);
    for(let i=0;i<8;i++){
        const a=i*tau/8;
        wire([[bx+.019,1.337,bz],[bx+.016,1.337+.021*cos(a),bz+.021*sin(a)]],.0023,1,4,4);
    }
    jewel(bx+.02,1.337,bz,.005,.006,.006,1,4,8);
    for(const sign of sides){
        const upper=sign<0?3:5,lower=upper+1,leg=upper+4,shin=leg+1;
        const axis=y=>sign*(.234*w+.029*bell(y-.91,.29));
        loft(20,[[.711,.03],[.752,.038],[.827,.041],[.928,.058],[.994,.047],
            [1.029,.05],[1.143,.061],[1.197,.057],[1.208,.085],[1.241,.086],
            [1.312,.092],[1.369,.074],[1.395,.044],[1.4,.001]],(c,s,[y,r],a)=>{
            const sleeve=y>1.2,d=r*(sleeve?1+.052*cos(7*a-8*y):1);
            const z=axis(y)-sign*.061*bell(y-1.42,.104)+s*d*.83;
            put(c*d,y,z,.5-sign*(.111+(1.376-y)*.472+s*.028),c*.012,upper,sleeve?8:11,
                lower,T.MathUtils.smoothstep(1.09-y,0,.145),
                (.96-.38*bell(y-1.193,.032)-.17*bell(y-.805,.044))*(.81+.19*s*sign));
        },2);
        // Piped sleeve edges sit across the elbow, clear of the forearm.
        for(const y of [1.209,1.223])ring(20,1,(c,s,t)=>
            put(.093*c,y+.006*t,axis(y)-sign*.003+s*.078,0,0,upper,4));
        for(const y of [.773,.807])ring(16,2,(c,s,t)=>put(.046*c,y+.012*t,axis(y)+s*.041,0,0,lower,4));
        jewel(0,.698,axis(.71),.044,.067,.024,lower,7);
        for(let i=0;i<4;i++){
            const x=.031-.02*i,l=[.084,.092,.087,.07][i];
            wire(path(5,t=>[x-.005*t,.666-l*t,axis(.71)-sign*.019*t*t]),t=>.0105*(1-.39*t**3),lower,7);
        }
        wire([[.031,.714,axis(.71)],[.056,.674,axis(.71)-.012*sign],[.06,.642,axis(.71)-.021*sign]],
            t=>.016-.007*t,lower,7);
        const mid=sign*.106;
        loft(20,[[.063,.033],[.153,.038],[.258,.048],[.336,.064],[.4,.06],[.47,.05],
            [.512,.054],[.63,.068],[.751,.083],[.85,.092],[.927,.072]],(c,s,[y,r])=>{
            put(c*r*1.14,y,mid+s*r,.5-sign*(.126+.028*s),y,leg,10,
                shin,T.MathUtils.smoothstep(.57-y,0,.143),
                (.87-.37*bell(y-cut,.115)-.24*bell(y-.19,.078))*(.9+.1*s*sign));
        });
        loft(20,[[.016,.134,.061,.041],[.043,.134,.06,.042],[.076,.12,.059,.034],
            [.095,.092,.052,.016],[.132,.056,.046,.006],[.188,.053,.046,0]],
            (c,s,[y,rx,rz,x])=>put(x+c*rx,y,mid+s*rz,0,0,shin,3));
        ring(20,2,(c,s,t)=>put(.041+c*.135,.024*t,mid+s*.062,0,0,shin,5));
        for(let i=0;i<3;i++)ring(16,2,(c,s,t)=>put(c*(.057+.005*i),.161+.04*i+.015*t-.008*c,mid+s*(.048+.004*i),0,0,shin,i===0?4:3));
    }
}
