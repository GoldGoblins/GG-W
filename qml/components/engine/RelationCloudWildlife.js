// Species-specific profiles in metres, +X forward, +Y dorsal. Smooth
// sections follow the spine or a limb. Adjacent rings share normals.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {projectGaussian,gaussianFragment} from './RelationCloudSplats.js';

// Pixel profiles against the local fauna sheet. The last coordinate in
// each section is the lateral radius, independent of the side photograph.
// Leg, horn, eye and foot surfaces have their own transforms and normals.
// Layer 5 and 6 use the same 1254 px working coordinates as layer 1.
const profiles={
    fox:[.00263,292,0xb25623,604,702,768,122,[[563,187,209,7],[578,155,221,24],[615,151,218,32],[661,157,225,32],[706,133,217,37],[732,111,173,29],[759,107,150,23],[781,121,147,15],[799,130,137,4]],5],
    lynx:[.00372,297,0xad865a,993,1119,1194,102,[[946,130,164,9],[966,104,197,32],[1013,101,197,41],[1071,109,199,43],[1112,101,201,40],[1151,86,174,37],[1182,81,135,32],[1206,98,134,19],[1217,111,120,5]],5],
    fennec:[.00167,655,0xd4a060,590,684,750,476,[[530,541,574,9],[561,500,583,32],[596,490,576,38],[638,498,564,35],[678,493,576,39],[710,464,533,33],[735,454,503,24],[762,476,499,15],[777,487,494,4]],6],
    jaguar:[.0058,936,0xb9732a,151,296,386,758,[[83,770,787,12],[107,732,817,37],[152,723,807,41],[221,737,819,39],[289,720,826,47],[330,735,792,31],[365,732,791,27],[395,751,794,17],[412,774,788,7]],6],
    reindeer:[.0047,307,0x89715c,73,230,355,124,[[44,131,152,6],[59,113,179,35],[96,105,182,43],[172,115,199,43],[215,104,197,47],[244,107,191,42],[291,121,172,26],[320,109,155,25],[352,112,151,23],[381,136,157,15],[399,148,156,5]]],
    sheep:[.0038,301,0xcbaf85,490,667,780,76,[[450,142,161,9],[467,112,210,47],[526,87,215,65],[614,91,216,62],[662,90,214,58],[710,78,188,51],[746,59,157,38],[770,53,102,25],[811,80,113,17],[821,104,111,5]]],
    pig:[.0036,299,0xe29d88,908,1089,1194,148,[[861,156,178,7],[881,122,203,44],[922,101,197,56],[985,95,217,59],[1065,103,211,57],[1119,101,189,44],[1174,119,180,32],[1208,142,182,24],[1239,161,176,12]]],
    boar:[.0043,614,0x583727,64,241,338,449,[[28,463,485,6],[53,425,512,37],[128,392,516,61],[204,370,516,68],[257,362,509,63],[294,382,499,52],[341,417,501,39],[376,464,503,24],[401,489,500,6]]],
    bear:[.0053,610,0x5a402e,492,660,784,398,[[442,452,479,7],[463,413,532,53],[506,376,529,77],[563,357,515,74],[613,365,507,75],[652,339,504,79],[695,351,489,69],[732,359,446,46],[773,364,442,41],[804,401,440,23],[828,419,431,6]]],
    goat:[.0039,614,0xdbceaa,914,1070,1192,391,[[879,431,467,4],[905,414,502,31],[957,392,509,49],[1035,388,508,51],[1089,371,504,46],[1144,368,427,30],[1186,379,424,27],[1212,408,447,17],[1236,426,438,5]]],
    perched:[.0008,920,0x92603e,0,264,344,687,[[23,913,917,1],[142,842,868,15],[220,767,858,41],[277,727,842,50],[320,676,795,39],[358,681,716,23],[400,697,700,1]]],
    raptor:[.00167,927,0x513423,0,680,774,657,[[444,893,920,5],[531,805,876,22],[646,709,854,58],[720,696,836,62],[750,656,778,40],[779,640,672,25],[819,658,665,3]]]
};
export const profileKinds=Object.keys(profiles);

export function animal(kind){
    const positions=[],indices=[],paints=[],roles=[],uv=[];
    const c=new T.Color(),dx=new T.Vector3(),dy=new T.Vector3(),dz=new T.Vector3();
    const ink=0x181618,ivory=0xeeddb9;
    let role=8;
    function put(x,y,z,paint,u,v){
        c.setHex(paint,T.LinearSRGBColorSpace);
        paints.push(c.r,c.g,c.b);positions.push(x,y,z);roles.push(role);uv.push(u,v);
    }
    function join(i,n){
        const a=i-n,b=i-2*n;
        for(let j=0;j<n;j++){
            const k=(j+1)%n;
            indices.push(b+j,b+k,a+j,b+k,a+k,a+j);
        }
    }
    // A cross section is [forward, height, lateral, depth, width].
    function loft(rows,paint,n=12,steps=2){
        const path=new T.CatmullRomCurve3(rows.map(r=>new T.Vector3(...r)));
        const rings=steps*(rows.length-1);
        for(let i=0;i<=rings;i++){
            const t=i/rings,centre=path.getPoint(t),k=Math.min(rows.length-2,Math.floor(i/steps));
            const interp=j=>T.MathUtils.lerp(rows[k][j],rows[k+1][j],i/steps-k);
            dx.copy(path.getTangent(t));
            dz.set(0,0,1);
            if(Math.abs(dx.z)>.94)dz.set(0,1,0);
            dy.crossVectors(dz,dx).normalize();dz.crossVectors(dx,dy);
            for(let j=0;j<n;j++){
                const u=j/n,a=u*Math.PI*2,f=Math.cos(a),g=Math.sin(a);
                const p=centre.clone().addScaledVector(dy,f*interp(3)).addScaledVector(dz,g*interp(4));
                put(p.x,p.y,p.z,typeof paint==='function'?paint(p,f,g,t):paint,t,u);
            }
            if(i)join(positions.length/3,n);
        }
    }
    function oval(paint,x,y,z,w,h,b,n=10){
        const rows=[];
        for(let j=0;j<=7;j++){
            const a=j*Math.PI/7,s=Math.max(.005,Math.sin(a));
            rows.push([x-w*Math.cos(a),y,z,s*h,s*b]);
        }
        loft(rows,paint,n,1);
    }
    function eyes(x,y,z,r){
        const old=role;role=15;
        for(const s of [-1,1]){
            oval(0x291e14,x,y,s*z,r*1.35,r,r*.79);
            oval(0xa06622,x+.22*r,y,z*s+.41*r*s,r*.8,r*.8,r*.48);
            oval(0x0d0e10,x+.43*r,y,s*(z+.72*r),r*.62,r*.64,r*.26);
            oval(0xfff9df,x+.66*r,y+.32*r,s*(z+.97*r),r*.17,r*.17,r*.09,6);
        }
        role=old;
    }
    function canine(){
        const saddle=(p,h,g,t)=>h<-.56?0xccc3ab:h<-.16?0xa89880:
            h>.27+.11*Math.sin(p.x*23)&&t<.77?0x4d4946:0x807566;
        loft([[-.59,.66,0,.01,.01],[-.51,.64,0,.138,.123],[-.35,.61,0,.19,.15],
            [-.14,.625,0,.159,.129],[.11,.592,0,.213,.16],[.27,.605,0,.24,.17],
            [.39,.67,0,.194,.154],[.475,.77,0,.164,.132],[.56,.827,0,.132,.11],
            [.65,.84,0,.04,.04]],saddle,24,3);
        // Long, full brush tapering to a dark guard-hair tip.
        role=13;
        loft([[-.44,.69,0,.062,.058],[-.61,.585,.01,.088,.074],[-.715,.4,.03,.095,.073],
            [-.805,.292,.034,.07,.058],[-.93,.245,.04,.027,.02],[-.986,.247,.04,.002,.001]],
            (p,h,g,t)=>t>.69?0x383533:h<-.4?0xb7aa8f:0x655f57);
        role=14;
        loft([[.47,.839,0,.05,.06],[.55,.855,0,.122,.106],[.644,.858,0,.122,.109],
            [.714,.84,0,.084,.085],[.757,.805,0,.06,.062],[.859,.789,0,.044,.047],[.882,.793,0,.018,.024]],
            (p,h,g,t)=>h<-.33?0xd9cdb6:h>.18&&t>.49?0x544e43:h>.24?0x70685c:0xa59881,20,3);
        role=15;
        oval(0x302b2d,.869,.806,0,.031,.027,.044,16);
        for(const s of [-1,1])oval(0x100e11,.894,.807,.021*s,.006,.007,.011);
        role=14;
        // The socket follows the curve of the skull, outside the ruff.
        for(const s of [-1,1]){
            oval(0x443832,.698,.87,.079*s,.034,.017,.011);
            loft([[.665,.88,.092*s,.006,.007],[.696,.897,.088*s,.009,.009],
                  [.735,.88,.065*s,.002,.003]],0xbfb095,8);
        }
        eyes(.707,.871,.082,.013);
        for(const s of [-1,1]){
            const z=s*.074;
            loft([[.552,.912,z,.057,.048],[.54,.996,1.31*z,.04,.035],[.536,1.075,1.5*z,.006,.003]],0x62584b);
            loft([[.587,.952,z,.011,.035],[.57,1.008,z*1.28,.01,.023],[.546,1.059,1.47*z,.002,.001]],0x42322b,8);
            loft([[.739,.78,.052*s,.002,.003],[.79,.766,.056*s,.004,.004],[.86,.763,.038*s,.002,.002]],ink,6);
            for(let i=0;i<4;i++){
                const x=.784+.013*i,y=.791-.003*(i%2);
                loft([[x,y,.054*s,.001,.001],[x-.027,y-.006,.088*s,.0007,.0007],
                    [x-.092,y-.023-.007*i,(.114+i*.008)*s,.00015,.00015]],0xb6a58f,4,1);
            }
            // Cheek ruff and longer tufts around the shoulder.
            for(let j=0;j<14;j++){
                const x=.68-.019*j,y=.83-.02*j+.012*Math.sin(7.7*j),z=s*(.098+.004*j+.012*Math.sin(j*3.1));
                loft([[x,y,z,.022,.015],[x-.048,y-.04,z*1.07,.043,.018],
                    [x-.105,y-.092-.021*Math.sin(j*3),z*1.17,.001,.001]],
                    j<5?0xc1b599:j%2?0x948774:0x837767,8,2);
            }
        }
        legs(false);
    }
    function legs(deer){
        for(const s of [-1,1])for(const rear of [false,true]){
            role=rear?12:11;
            const x=rear?-.343:.277,z=s*(deer?.091:.085);
            const coat=deer?0xa66940:0x918472;
            const points=rear?
                [[x,.743,z,.047,.034],[x,.61,z,.132,.081],[x+.075,.462,z,.097,.063],
                 [x-.046,.315,z,.052,.04],[x-.092,.23,z,.04,.029],[x-.064,.09,z,.022,.02],[x-.045,.044,z,.027,.024]]:
                [[x,.735,z,.048,.036],[x,.548,z,.087,.07],[x-.042,.405,z,.059,.044],
                 [x,.25,z,.033,.026],[x-.008,.119,z,.023,.02],[x+.017,.044,z,.03,.021]];
            if(deer)for(const p of points){p[1]*=1.19;p[3]*=.79;p[4]*=.75;}
            points[0][2]*=.45;points[1][2]*=.87;
            loft(points,(p,h,g,t)=>t<.54?coat:deer?0x68412a:0xc2b498,16,3);
            const toe=points.at(-1)[0]+.018;
            if(deer){
                for(const k of [-1,1])oval(0x392920,toe,.03,z+.012*k,.044,.031,.013,8);
            }else{
                oval(0xa89984,toe,.036,z,.058,.035,.043);
                for(let l=-1;l<=1;l++)oval(0x817462,toe+.044,.022,z+.024*l,.031,.021,.015,8);
            }
        }
    }
    function roe(buck){
        const fur=(p,h)=>h<-.57?0xdac6a0:h>.5?0x79462a:0xa96a3d;
        loft([[-.541,.739,0,.013,.025],[-.49,.762,0,.134,.119],[-.346,.753,0,.188,.155],
            [-.092,.735,0,.183,.134],[.124,.7,0,.202,.144],[.281,.726,0,.213,.146],[.383,.792,0,.146,.11],[.414,.84,0,.063,.06]],fur,22,3);
        oval(0xf1dfbd,-.502,.734,0,.051,.114,.089);
        oval(0x78442b,-.539,.805,0,.029,.047,.024);
        role=10;
        loft([[.246,.706,0,.078,.073],[.345,.807,0,.124,.103],[.415,.971,0,.098,.088],
            [.468,1.068,0,.088,.071],[.526,1.136,0,.098,.082],[.59,1.124,0,.085,.074],
            [.652,1.09,0,.059,.052],[.733,1.056,0,.039,.037],[.746,1.062,0,.012,.017]],
            (p,h,g,t)=>h<-.39?0xe0c5a1:t>.65?0x815338:0x9b6239,20,3);
        oval(ink,.733,1.064,0,.025,.022,.034);
        eyes(.602,1.138,.064,.017);
        for(const s of [-1,1]){
            loft([[.501,1.176,.049*s,.021,.022],[.47,1.23,.111*s,.041,.028],[.436,1.303,.165*s,.002,.003]],
                (p,h)=>h<-.3?0xc2a48b:0x69412a,12,3);
            loft([[.522,1.196,.069*s,.003,.006],[.495,1.236,.115*s,.008,.021],
                [.447,1.294,.158*s,.001,.002]],0xd7b7a0,8);
            if(!buck)continue;
            const horn=0xb9a382;
            loft([[.542,1.183,.044*s,.016,.018],[.536,1.245,.065*s,.016,.015],
                [.53,1.322,.087*s,.013,.012],[.501,1.378,.095*s,.01,.009],[.521,1.438,.104*s,.002,.002]],horn,9);
            loft([[.533,1.284,.078*s,.011,.009],[.582,1.322,.095*s,.008,.007],[.604,1.371,.098*s,.001,.001]],horn,8);
            loft([[.508,1.36,.091*s,.008,.008],[.45,1.4,.109*s,.001,.002]],horn,7);
        }
        legs(true);
    }
    // Curved cambered vanes. The tip spreads on an eagle's hand wing,
    // the inner secondaries overlap along the trailing edge.
    function feather(a,b,width,paint,camber,steps){
        const vx=b[0]-a[0],vz=b[2]-a[2],f=width/Math.hypot(vx,vz);
        const first=positions.length/3;
        for(let i=0;i<=steps;i++){
            const t=i/steps,w=f*(.06+.94*Math.pow(Math.sin(Math.PI*t),.55));
            for(let j=-1;j<2;j++){
                put(a[0]+vx*t+j*vz*w,a[1]+(b[1]-a[1])*t+camber*t*(1-t)*4-width*.17*Math.abs(j),
                    a[2]+vz*t-j*vx*w,j===0?paint:((paint&0xfefefe)>>>1)+((paint&0xfcfcfc)>>>2),t,(j+1)*.5);
            }
            if(i)for(let k=first+i*3;k<first+i*3+2;k++)indices.push(k-3,k-2,k,k,k-2,k+1);
        }
    }
    function flight(eagle){
        const dark=eagle?0x36251f:0x273342,mid=eagle?0x714832:0x5c7381;
        role=8;
        loft([[-.234,.002,0,.006,.009],[-.139,.004,0,.041,.045],[-.037,0,0,.069,.061],
            [.055,.005,0,.073,.064],[.122,.023,0,.051,.041],[.16,.037,0,.03,.029]],
            (p,h)=>!eagle&&h<-.14?0xd4c9b8:h>.28?mid:dark,16);
        loft([[.079,.024,0,.047,.049],[.135,.045,0,.053,.046],[.177,.054,0,.044,.039],
            [.209,.048,0,.026,.031],[.219,.037,0,.016,.018]],eagle?0xece5d2:0x33404d,16);
        loft([[.198,.043,0,.023,.025],[.225,.046,0,.019,.018],[.254,.035,0,.011,.01],
            [.26,eagle?.014:.032,0,.001,.001]],eagle?0xf9ac16:0x222020,12);
        loft([[.202,.028,0,.012,.02],[.224,.026,0,.009,.014],[.246,.026,0,.001,.001]],eagle?0xd38613:0x2d2622,8);
        eyes(.187,.059,.034,.0075);
        for(const s of [-1,1]){
            oval(eagle?0xe4d8bc:mid,.188,.067,.034*s,.022,.005,.006,8);
            oval(0x563316,.227,.05,.0168*s,.005,.002,.0016,7);
            for(let i=0;i<6;i++)feather([-.125,.003,.008*s],[-.314+.003*i,-.012,(.009+.015*i)*s],
                .015,eagle?0xfff7df:dark,.009,4);
            for(let i=0;i<6;i++)feather([.14,.081-.013*i,.026*s],[.073,.062-.015*i,.044*s],
                .011,eagle?0xe3dbc7:mid,.004,3);
            role=2;
            const hand=(x,y,z)=>[x,y,s*z];
            const edge=t=>.06+.071*Math.sin(3.55*t)-.03*t;
            // Rounded leading edge and arched wing coverts.
            for(let i=0;i<15;i++){
                const t=i/15,z=.024+.364*t,y=.018+.049*Math.sin(3*t),x=edge(t);
                feather(hand(x,y,z),hand(x-.195+.028*t,y-.039,z+.064),.031,
                    i%2?mid:eagle?0x5c402c:0x49616f,.023,5);
                feather(hand(x-.094,y-.006,z),hand(x-.255+.019*t,y-.052,z+.078),.025,
                    i%3?dark:eagle?0x50392c:0x36455a,.012,5);
            }
            for(let i=0;i<10;i++){
                const a=i/9;
                feather(hand(.067-.138*a,.043,.294+.028*a),
                    hand(.033-.303*a,.066-.066*a,(eagle?.573:.54)+.064*Math.sin(4.4*a)-.071*a),
                    .029+.009*a,i%2?dark:eagle?0x4d372c:0x344351,.014,7);
            }
            role=8;
        }
    }
    function profiled(){
        const [scale,base,paint,rear,fore,ex,ey,rows,sheet=1]=profiles[kind],origin=rear?(rear+fore)/2:fore;
        const x=u=>(u-origin)*scale,y=v=>(base-v)*scale;
        const rings=20;
        for(let i=0;i<rows.length;i++){
            const [u,top,bottom,depth]=rows[i];
            for(let j=0;j<rings;j++){
                const a=j*2*Math.PI/rings,v=top+(bottom-top)*(.5-.5*Math.cos(a));
                const wool=kind==='sheep'?1+.034*Math.sin(j*14+i*18):1;
                put(x(u),y(v),wool*scale*depth*Math.sin(a),paint,-u/1254,v/1254+sheet-1);
            }
            if(i)join(positions.length/3,rings);
        }
        const face=rows.at(-3),w=face[3]*scale;
        eyes(x(ex),y(ey),w*.89,scale*(rear?3.5:6));
        for(const s of [-1,1]){
            if(!rear){
                const z=s*scale*17;
                loft([[0,scale*87,z,scale*7,scale*7],[scale*6,.014,z,.004,.004],[.012,.003,z,.003,.003],[.034,.002,z,.002,.001]],0x96643b,6);
                continue;
            }
            role=8;
            const thick=sheet>1?(kind==='jaguar'?15:11):kind==='bear'?35:kind==='pig'||kind==='boar'?18:10;
            for(const u of [rear,fore]){
                role=u===rear?12:11;
                const z=s*(thick+16)*scale,f=x(u),k=scale*thick;
                if(sheet>1){
                    const h=y(rows[u===rear?2:4][2]),sg=u===rear?-1:1;
                    loft([[f,h*1.52,z*.61,1.9*k,1.64*k],[f,h,z,1.58*k,1.18*k],
                        [f-sg*h*.097,h*.71,z,k*1.15,k],[f+sg*h*.08,h*.29,z,k*.83,k*.68],[f,k,z,.68*k,.61*k]],paint,12);
                    oval(kind==='jaguar'?0x754320:0x594335,f+k*.44,k*.54,z,1.31*k,k*.62,k,12);
                    continue;
                }
                const knee=u===rear?-.045:.026;
                const upper=y(rows[u===rear?2:4][2])+.062;
                loft([[f,upper+.13,z*.57,k+.024,k*.85],[f,upper,z,k+.039,k*1.04],
                      [f+knee,.61*upper,z,k*1.25,k*.9],[f+knee*1.32,.11,z,k*.83,k*.76],
                      [f,.035,z,k*.82,k*.67]],paint,12);
                oval(kind==='bear'?0x382114:0x372b24,f+.027,.033,z,.042+k*.81,.036,.012+k*.68);
            }
            role=8;
            const a=x(face[0]-26),b=y(face[1]);
            if(sheet>1){
                const ear=scale*(kind==='fennec'?64:kind==='jaguar'?13:25),z=w*.84*s;
                const f=x(ex-21),h=y(ey)+w*.61;
                loft([[f,h,z,.69*w,w*.44],[f-ear*.31,h+.71*ear,z*1.22,w*.38,w*.29],
                    [f-ear*.54,h+ear,z*1.42,.004,.003]],paint,10);
                if(kind==='lynx')loft([[f-ear*.54,h+ear,z*1.42,.009,.008],[f-ear*.72,h+ear*1.54,z*1.58,.001,.001]],ink,6);
                continue;
            }
            oval(paint,a-.016,b,w*s*.92,.012+scale*4,.014+scale*9,.012+scale*3,10,0,0,.68);
            if(kind==='reindeer'||kind==='goat'){
                const goat=kind==='goat',r=goat?.56:1,z=w*s;
                const ivory=goat?0x635240:0x915c35;
                loft([[a,b-.036,z,.026,.027],[a-.063*r,b+.115*r,z*1.52,.021,.022],
                    [a-.192*r,b+.196*r,z*2,.017,.017],[a-.29*r,b+.322*r,z*2.33,.012,.014],
                    [a-.26*r,b+.421*r,z*2.65,.002,.002]],ivory,9);
                if(!goat)for(let k=0;k<3;k++){
                    loft([[a-.063*k-.066,b+.117+k*.049,z*(1.55+.25*k),.015,.016],
                        [a+.06-.048*k,b+.25+k*.054,z*1.98,.011,.011],
                        [a+.088-.048*k,b+.35+k*.054,z*2.36,.002,.002]],ivory,7);
                }
            }
        }
        if(rear){
            role=13;
            const a=x(rows[1][0]),b=y(rows[1][1]);
            if(sheet>1){
                const l=scale*(kind==='lynx'?49:kind==='jaguar'?152:144),w=scale*(kind==='jaguar'?9:20);
                const start=y(rows[1][1]+23);
                const pt=(q,r)=>[a-l*q,start-l*.47*q,Math.sin(q*2)*l*.1,w*r,w*r];
                loft([pt(-.1,.42),pt(.22,1),pt(.6,1.23),pt(.87,.75)],paint,14);
                loft([pt(.84,.8),pt(.95,.58),pt(1,.17)],kind==='fox'?ivory:ink,12);
                return;
            }
            loft([[a+.04,b-.035,0,.027,.02],[a-.05,b-.06,0,.022,.021],
                [a-.09,b-.19,0,.009,.009]],paint,8);
        }
    }
    if(Object.hasOwn(profiles,kind))profiled();
    else if(kind==='hawk'||kind==='bird')flight(kind==='hawk');
    else if(kind==='wolf')canine();
    else roe(kind==='deer');
    // Mark entire parts, never individual vertices within a triangle.
    // These signed coordinates are outside the ordinary plate UV range.
    const plate=kind==='wolf'?-2:kind==='hawk'?-3:kind==='doe'||kind==='deer'?-4:0;
    if(plate)for(let i=0;i<roles.length;i++){
        if([8,10,14].includes(roles[i]))uv[2*i]=plate;
    }
    const g=new T.BufferGeometry();
    for(const [name,array,size] of [['position',positions,3],['uv',uv,2],['paint',paints,3],['motionType',roles,1]])
        g.setAttribute(name,new T.Float32BufferAttribute(array,size));
    // The existing one-byte specimen channel also identifies a coat.
    // Keep eyes, beak tips and bare feet clear of feather or fur relief.
    const swatch=kind==='sheep'?5:['bird','hawk','sparrow','gull'].includes(kind)?6:
        kind==='pig'?0:4;
    const headJoint=kind==='wolf'?14:kind==='deer'||kind==='doe'?10:0;
    g.setAttribute('botanical',new T.Uint8BufferAttribute(roles.map(role=>role===15?headJoint:swatch),1));
    g.setIndex(indices);g.computeVertexNormals();
    if(['deer','doe','wolf'].includes(kind)){
        // Blend shoulder and haunch normals into the flank. The limb
        // bends below this zone, keeping the hair direction continuous.
        const n=g.attributes.normal,v=new T.Vector3(),flank=new T.Vector3();
        for(let i=0;i<roles.length;i++)if(roles[i]===11||roles[i]===12){
            const y=positions[i*3+1],z=positions[i*3+2],x=positions[i*3];
            const h=kind==='wolf'?.632:.748;
            flank.set((x-(x>0?.19:-.21))*1.93,(y-h)*5.1,z*7.8).normalize();
            v.fromBufferAttribute(n,i).lerp(flank,.86*T.MathUtils.smoothstep(y,h-.29,h-.046)).normalize();
            n.setXYZ(i,v.x,v.y,v.z);
        }
    }
    return g;
}

// Side elevations are registered in object space, before gait or wing
// displacement. Suppress the photographic eye where the glossy eyeball sits.
export const woodlandShader=`
    vec3 woodlandCoat(vec3 base,vec3 p,float tag,float joint){
        if(textureSize(specimenMaps,0).z<9)return base;
        vec2 st;
        float coverage=.8;
        if(tag== -2.){
            if(joint==14.){
                st=vec2(376.,277.)+(p.xy-vec2(.707,.871))*vec2(1160.,-1480.);
                st.y+=max(0.,.067-abs(p.z))*292.;
                float ear=smoothstep(.924,.986,p.y)*(1.-smoothstep(.58,.635,p.x));
                st=mix(st,vec2(218.,193.)+(p.xy-vec2(.54,.935))*vec2(938.,-1160.),ear);
                coverage=(1.-smoothstep(.791,.862,p.x))*
                    smoothstep(.0,.053,abs(p.z))*smoothstep(20.,44.,length(st-vec2(376.,277.)));
                coverage*=1.-smoothstep(.942,.99,p.y)*smoothstep(.593,.65,p.x);
                coverage*=smoothstep(.763,.793,p.y)+(1.-smoothstep(.631,.716,p.x))*(1.-smoothstep(.763,.793,p.y));
                st=clamp(st,vec2(16.),vec2(586.,608.));
            }else{
                st=vec2(933.+350.*p.x,271.+(.62-p.y)*298.-max(0.,p.x-.25)*125.);
            }
        }else if(tag== -3.){
            vec2 head=vec2(1157.,691.)+(p.xy-vec2(.187,.059))*vec2(930.,-643.);
            st=mix(vec2(1009.,910.)+p.xy*vec2(652.,-1080.),head,
                smoothstep(.072,.144,p.x)*smoothstep(.012,.036,p.y));
            coverage=smoothstep(-.19,-.12,p.x)*(1.-smoothstep(.183,.216,p.x))*
                smoothstep(13.,24.,length(st-vec2(1157.,691.)));
        }else if(joint==10.){
            st=vec2(522.,730.)+(p.xy-vec2(.602,1.138))*vec2(446.,-398.);
            coverage=smoothstep(12.,23.,length(st-vec2(522.,730.)))*
                (1.-smoothstep(1.162,1.221,p.y))*(1.-smoothstep(.649,.702,p.x));
            st=clamp(st,vec2(15.,644.),vec2(600.,1200.));
        }else st=vec2(254.+359.*p.x,907.+(.736-p.y)*319.);
        vec3 fur=texture(specimenMaps,vec3(st/1254.,8.),-.35).rgb;
        // Grey studio backdrop has almost no chroma. Keep the underlying
        // coat near the edge instead of transferring that background.
        float chroma=max(fur.r,fur.g)-min(fur.g,fur.b);
        coverage*=smoothstep(.071,.145,chroma+.23*abs(fur.g-.54));
        return mix(base,fur*fur*1.04,coverage);
    }
`;

// Identical flight in the direct, depth and mirrored passes. Fold about
// the wrist in addition to the shoulder. A glide interrupts the beat.
export const wingMotion=`
    void fly(inout vec3 p,inout vec3 n,float t,float id,float size){
        float w=abs(p.z),s=sign(p.z);
        float glide=smoothstep(.03,.61,sin(t*1.78+id*3.1)+.26*step(1.35,size));
        float a=t*(size>1.35?6.6:12.9)+id*2.7;
        float angle=.093+.63*sin(a)*(1.-glide);
        float hand=.31*sin(a-1.47)*(1.-glide)*smoothstep(.19,.42,w);
        float v=angle+hand;
        float r=max(0.,w-.036);
        p.z=s*(w+r*(cos(v)-1.));
        p.y+=r*sin(v);
        p.x-=.056*hand*smoothstep(.2,.52,w);
        n.yz=mat2(cos(v),-s*sin(v),s*sin(v),cos(v))*n.yz;
    }
`;

export const gaitMotion=`
    void walkPose(inout vec3 p,float motionType,vec3 gait,float clockS,float id){
        // The procedural herd and its attached fibres share this pose.
        if(motionType==3.){
            float a=.97*max(0.,sin(.87*clockS+id*2.44));
            p.xy=mat2(cos(a),-sin(a),sin(a),cos(a))*(p.xy-vec2(.31,.77))+vec2(.31,.77);
        }
        if(motionType==5.)p.x+=.135*sin(7.*clockS+sign(p.z*p.x)*1.57)*(1.-p.y);
        float stride=gait.x;
        if(stride>=0.&&(motionType==11.||motionType==12.)){
            float leg=stride+(p.z<0.?3.14159:0.)+(motionType==12.?2.63:0.);
            float foot=1.-smoothstep(.06,.68,p.y);
            float lift=max(0.,sin(leg));
            float knee=sin(foot*3.14159)*(motionType==11.?1.:-1.);
            p.x+=.149*cos(leg)*foot+.051*lift*knee;
            p.y+=foot*(.094*lift-.035*abs(cos(leg))*(1.-foot));
        }
        if(motionType==13.)p.z+=.116*sin(stride*.54+p.x)*smoothstep(.46,.93,-p.x);
        if(motionType==10.||motionType==14.){
            float a=.037*sin(stride+1.)+.031*sin(2.1*clockS+id);
            p.xy=mat2(cos(a),-sin(a),sin(a),cos(a))*(p.xy-vec2(.32,.73))+vec2(.32,.73);
        }
        if(stride>=0.)p.y+=.012*sin(2.*stride)*smoothstep(.19,.62,p.y);
        float tilt=gait.y;
        p.y+=p.x*tilt*(1.-.56*smoothstep(.02,.78,p.y))+p.z*gait.z*(1.-smoothstep(.02,.67,p.y));
    }`;

// Short anisotropic Gaussians bonded to the animated surface. The opaque
// mesh supplies occlusion, so the low-opacity fibres need no full-fur sort.
export function coatGeometry(g,kind){
    const penguin=kind==='penguin',large=kind==='bear'||kind==='cow';
    const avian=kind==='bird'||kind==='hawk'||penguin,wolf=kind==='wolf';
    const {position,normal,paint,motionType}=g.attributes;
    const index=g.index.array;
    const centres=[],axes=[],radii=[],tints=[];
    let seed=127;
    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/4294967296;
    const a=new T.Vector3(),b=a.clone(),c=a.clone(),p=a.clone(),n=a.clone(),rgb=a.clone();
    const area=a.clone(),edge=a.clone();
    for(let i=0;i<index.length;i+=3){
        const x=index[i],y=index[i+1],z=index[i+2];
        const role=motionType.getX(x);
        if(role===15||role===2)continue;
        a.fromBufferAttribute(position,x);b.fromBufferAttribute(position,y);c.fromBufferAttribute(position,z);
        if(large){
            if(a.y<.126||a.x>1.19||a.x>1.02&&a.y>1.19)continue;
        }else if(avian&&a.x>(penguin?.155:.191)||!avian&&(a.y<.068||a.x>(wolf?.82:.70)||a.y>1.246))continue;
        const doubleArea=area.subVectors(b,a).cross(edge.subVectors(c,a)).length();
        const samples=Math.floor(random()+doubleArea*(large?1580:penguin?5950:avian?21500:wolf?4300:3450));
        for(let j=0;j<samples;j++){
            const t=Math.sqrt(random()),u=1-t,v=t*random(),w=t-v;
            function interpolate(out,attr){
                return out.fromBufferAttribute(attr,x).multiplyScalar(u)
                    .addScaledVector(edge.fromBufferAttribute(attr,y),v)
                    .addScaledVector(edge.fromBufferAttribute(attr,z),w);
            }
            interpolate(p,position);interpolate(n,normal).normalize();interpolate(rgb,paint);
            if(n.lengthSq()<.9)continue;
            const thick=kind==='sheep'?.022:large?(kind==='bear'?.023:.012):avian?.005:wolf?(p.x>.26&&p.x<.61?.013:.0085):.007;
            const length=thick*(.48+.85*random())*(p.y<.39&&!avian&&role!==13?.44:1);
            const tone=.82+.4*random();
            centres.push(p.x,p.y,p.z);
            axes.push(n.x,n.y,n.z);
            radii.push(length,length*(.069+.071*random()),role,random()-.5);
            tints.push(rgb.x*tone,rgb.y*tone,rgb.z*tone);
        }
    }
    const coat=new T.InstancedBufferGeometry();
    coat.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    coat.setIndex([0,1,2,0,2,3]);coat.instanceCount=centres.length/3;
    for(const [name,array,size] of [['root',centres,3],['axis',axes,3],['fibre',radii,4],['tint',tints,3]])
        coat.setAttribute(name,new T.InstancedBufferAttribute(new Float32Array(array),size));
    return coat;
}

const coatVertex=projectGaussian+gaitMotion+`
    attribute vec3 root,axis,tint;
    attribute vec4 fibre;
    uniform vec4 motion;
    uniform vec3 sunlight;
    uniform mat4 grovePV;
    uniform sampler2D groveMap;
    uniform float seaLevel;
    uniform float clockS,coverage;
    void main(){
        vec3 p=root,n=normalize(axis);
        if(motion.w>=0.)walkPose(p,fibre.z,motion.xyz,clockS,motion.w);
        vec3 direction=vec3(-1.,-.24+.4*fibre.w,.31*fibre.w);
        if(fibre.z==11.||fibre.z==12.)direction=vec3(-.21,-1.,.23*fibre.w);
        if(fibre.z==14.)direction=vec3(-.84,-.51+.45*fibre.w,.41*fibre.w);
        if(fibre.z==10.)direction=vec3(-.45,-1.,.29*fibre.w);
        vec3 hair=normalize(direction-n*dot(n,direction)+n*.37);
        vec3 side=cross(n,hair);
        if(dot(side,side)<.00001)side=cross(n,vec3(0.,0.,1.));
        side=normalize(side);
        p+=n*(.27*fibre.x)+.33*fibre.x*hair;
        vec4 center=modelViewMatrix*vec4(p,1.);
        gl_Position=projectionMatrix*center;
        if(center.z>=-.025){gl_Position=vec4(3.,3.,3.,1.);return;}
        mat3 axes=mat3(modelViewMatrix)*mat3(hair*fibre.x,side*fibre.y,cross(hair,side)*fibre.y);
        float opacity=projectSplat(center,axes);
        vec3 worldN=normalize(mat3(modelMatrix)*n);
        vec3 up=normalize(modelMatrix[1].xyz);
        float day=smoothstep(-.16,.33,dot(up,sunlight));
        float sun=max(0.,dot(worldN,sunlight));
        float rim=1.-abs(dot(worldN,normalize(cameraPosition-(modelMatrix*vec4(p,1.)).xyz)));
        vec3 world=(modelMatrix*vec4(p,1.)).xyz;
        vec3 q=(grovePV*vec4(world-vec3(0.,seaLevel,0.),1.)).xyz*.5+.5;
        float beam=1.-.56*step(textureLod(groveMap,q.xy,0.).x+.00065,q.z);
        vec3 eye=normalize(cameraPosition-world);
        vec3 T=normalize(mat3(modelMatrix)*hair);
        // Longitudinal highlight along each guard hair, plus transmission
        // through backlit fibres at the silhouette.
        float longitudinal=dot(T,normalize(eye+sunlight));
        float glint=pow(max(0.,1.-longitudinal*longitudinal),15.);
        float edge=rim*rim*(.29+.71*max(0.,-dot(eye,sunlight)));
        vec3 lit=vec3(.057,.082,.123)+day*(vec3(.47,.49,.52)+sun*.72*beam);
        vec3 scatter=vec3(1.,.839,.66)*day*beam*(.099*glint+.51*edge);
        pigment=vec4(tint*lit+scatter,coverage*opacity*mix(.205,.66,rim*rim));
    }`;

// Only the nearest few animals need a second pass. Keep the same meshes
// and attributes across frames, including when a herd leaves the view.
export function closeCoats(scene,uniforms){
    const pool=[],shapes=new Map(),nearby=[];
    const matrix=new T.Matrix4(),point=new T.Vector3(),sunlight=new T.Vector3();
    return (animals,camera)=>{
        for(const m of pool)m.visible=false;
        if(!camera)return;
        nearby.length=0;
        if(uniforms.solarVector)sunlight.copy(uniforms.solarVector.value);
        for(const source of animals.children){
            if(!source.visible||!source.layers.isEnabled(0)||!['wolf','deer','doe','hawk','bird','cow','penguin',...profileKinds].includes(source.name))continue;
            for(let i=0;i<source.count;i++){
                source.getMatrixAt(i,matrix);
                const r2=point.setFromMatrixPosition(matrix).distanceToSquared(camera.position);
                if(r2<36)nearby.push({source,i,r2});
            }
        }
        nearby.sort((a,b)=>a.r2-b.r2);
        for(let j=0;j<Math.min(4,nearby.length);j++){
            const {source,i,r2}=nearby[j],kind=source.name;
            if(!shapes.has(kind))shapes.set(kind,coatGeometry(source.geometry,kind));
            if(!pool[j]){
                const material=new T.ShaderMaterial({vertexShader:coatVertex,fragmentShader:gaussianFragment,
                    uniforms:{grovePV:uniforms.grovePV,groveMap:uniforms.groveMap,seaLevel:uniforms.seaLevel,
                        clockS:uniforms.clockS??{value:0},sunlight:{value:sunlight},exposure:{value:new T.Vector3(1,1,1)},
                        coverage:{value:1},motion:{value:new T.Vector4()}},transparent:true,depthWrite:false});
                const m=new T.Mesh(shapes.get(kind),material);
                m.matrixAutoUpdate=false;m.frustumCulled=false;m.name='Coat';
                pool.push(m);scene.add(m);
            }
            const m=pool[j],u=m.material.uniforms;
            m.geometry=shapes.get(kind);
            m.visible=true;source.getMatrixAt(i,m.matrix);m.matrixWorldNeedsUpdate=true;
            const gait=source.instanceColor;
            if(gait)u.motion.value.set(gait.getX(i),gait.getY(i),gait.getZ(i),i);
            else u.motion.value.set(0,0,0,-1);
            u.coverage.value=1-T.MathUtils.smoothstep(r2,7,36);
        }
    };
}
