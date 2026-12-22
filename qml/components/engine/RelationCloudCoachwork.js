// Procedural vehicle panels in metres. +X nose, +Z right, wheel contacts at y=0.
// Paint, glass, running lights, stop lights, rotating wheels and neon have
// their own roles in the shared instanced biosphere shader.
import {vehicle} from './RelationCloudMotors.js';
export function coachwork(code,{T,part,material,box,branch,tube,oval},distant=false){
    const c=vehicle(code),{paint:P,motif:M,accent:A,shape:f=.52}=c;
    const dark=0x07090e,rubber=0x030406,alloy=0x808990,glass=0x0b1722,red=0xe40404;
    const sides=[-1,1],pi=Math.PI;
    const rod=(col,a,b,r=.018,t=r)=>branch(col,a,b,r,t);
    function poly(col,...v){
        const g=new T.BufferGeometry();
        g.setAttribute('position',new T.Float32BufferAttribute(v.flat(),3));
        const idx=[];
        for(let i=2;i<v.length;i++)idx.push(0,i-1,i);
        g.setIndex(idx);g.computeVertexNormals();
        part(g,col,0,0,0);
    }
    const panel=(col,d,...v)=>poly(col,...(d===1?v:v.reverse()));
    function ring(col,x,y,z,r,w,axis=0,n=28){
        part(new T.TorusGeometry(r,w,7,n),col,x,y,z,0,axis,0);
    }
    function wheel(x,y,z,r,w,rotate=true){
        const d=Math.sign(z)||1;
        material(rotate?60:55);
        const disc=(color,radius,width,offset)=>tube(color,x,y,z+offset*d,radius,radius,width,28,pi/2);
        disc(rubber,r-.018,w,0);
        for(const sign of sides)ring(rubber,x,y,z+sign*(w*.5-.027),r-.033,.033);
        disc(dark,.73*r,.026,w*.5);
        ring(alloy,x,y,z+d*(w*.5+.013),.69*r,.009);
        disc(0x454954,.54*r,.022,w*.5+.005);
        if(rotate)material(62); // The caliper follows steering, not wheel spin.
        box(red,x-.34*r,y,z+d*(w*.5+.02),r*.25,r*.65,.021);
        if(rotate)material(60);
        for(let i=0;i<c.spokes;i++){
            const a=i*2*pi/c.spokes;
            box(c.id==='ds3'?0xbacacc:0x202533,x+.39*r*Math.cos(a),y+.39*r*Math.sin(a),z+d*(w*.5+.04),
                r*.59,r*.081,.035,0,0,a+.13);
        }
        disc(0x15181d,.18*r,.052,w*.5+.038);
        disc(A,.085*r,.016,w*.5+.07);
        material(55);
    }
    function lamp(col,x,y,z,w,h,b,stop=false){
        material(stop?59:58);box(col,x,y,z,w,h,b);material(55);
    }
    function wing(x,y,width,h){
        for(const d of sides){
            rod(dark,[x+.22,y-h,.52*d],[x,y,.52*d],.045);
            panel(dark,d,[x-.221,y+.081,d*width],[x+.173,y+.068,d*width],[x+.09,y-.111,d*width],[x-.184,y-.068,d*width]);
            box(A,x,y+.05,d*(width+.015),.27,.026,.008,0,0,-.17);
        }
        box(dark,x,y,0,.33,.041,width*2,0,0,-.13);
        for(const d of sides)rod(dark,[x+.224,y-.43,.543*d],[x+.129,y-.024,.612*d],.016);
        box(P,x-.15,y+.06,0,.088,.054,width*2);
    }
    // Sweep panels along the chassis. A shared ring keeps the coat smooth
    // across each curved shoulder. Duplicate rings only at material seams.
    function skin(col,sections,count,point,closed){
        const g=new T.BufferGeometry(),vertices=[],idx=[];
        for(let i=0;i<sections.length;i++){
            for(let j=0;j<count;j++){
                vertices.push(...point(sections[i],j/(closed?count:count-1)));
                if(i&& (j||closed)){
                    const b=i*count+j,a=j?b-1:b+count-1;
                    idx.push(a-count,b-count,a,b-count,b,a);
                }
            }
        }
        g.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
        g.setIndex(idx);g.computeVertexNormals();part(g,col,0,0,0);
    }
    function loft(col,sections,round=.68,n=20){
        const curve=t=>Math.sign(t)*Math.pow(Math.abs(t),round);
        skin(col,sections,n,([x,y,w,h],t)=>[x,y+h*curve(Math.cos(t*2*pi)),w*curve(Math.sin(t*2*pi))],true);
    }
    function crown(col,sections){
        skin(col,sections,13,([x,y,z,bow=.048],t)=>{
            const d=t*2-1;
            return [x,y+bow*(1-d*d)*(.98+.4*d*d),z*d];
        },false);
    }
    function hatch(){
        const a=c.axle/2,L=c.length/2,Z=c.track;
        const city=c.kind==='bil',sport=c.street,focus=c.id==='focus',lion=c.id==='208',toy=c.id==='yaris';
        const roof=(sport?1.26:toy?1.41:focus?1.47:lion?1.43:1.51)+.12*(f-.5);
        const rear=sport?-1.03:toy?-1.18:focus?-1.43:-1.33,front=sport?.21:lion?.38:.31;
        const belt=sport?.80:.91,wide=city?.91:1.045;
        material(56);
        // Continuous curved bonnet, swept glazing and a gently crowned roof.
        const hatch=[[-L-.025,.721,.704,.023],[-L+.002,.802,.791,.032],
            [-L+.087,belt,.84],[rear-.35,belt+.08,.82]];
        const roofline=[[rear,roof-.045,.68],[rear+.112,roof-.009,.679],
            [rear+.34,roof,.675],[(rear+front)/2,roof+.017,.681],[front-.17,roof,.67],
            [front-.062,roof-.022,.677],[front,roof-.065,.676]];
        const hood=[[1.035,belt,.833],[1.164,belt-.014,.858],[L-.53,.813,.878],
            [L-.34,.788,.86],[L-.116,.735,.81],[L-.04,.687,.742],[L,.59,.668]];
        crown(P,hatch);crown(P,roofline);crown(city?P:M,hood);
        material(57);
        crown(glass,[hatch.at(-1),[rear-.175,(belt+.08+roof-.045)/2+.009,.756],roofline[0]]);
        crown(glass,[roofline.at(-1),[(1.035+front)/2,(belt+roof-.065)/2+.015,.76],hood[0]]);
        material(56);
        for(const d of sides){
            for(const section of [hood,hatch]){
                for(let i=1;i<section.length;i++){
                    const [x,y,z]=section[i-1],[u,v,w]=section[i];
                    panel(P,d,[x,.61,.848*d],[u,.61,.848*d],[u,v,w*d],[x,y,z*d]);
                }
            }
            for(const [first,last] of [[hatch.at(-1),roofline[0]],[roofline.at(-1),hood[0]]]){
                const [x,y,z]=first,[u,v,w]=last;
                rod(P,[x,y,z*d],[u,v,w*d],.038);
            }
            for(let i=1;i<roofline.length;i++){
                const [x,y,z]=roofline[i-1],[u,v,w]=roofline[i];
                rod(P,[x,y,z*d],[u,v,w*d],.019);
            }
            const blade=d>0?.02:-.628;
            rod(dark,[1.011,belt+.054,blade],[.887,belt+.15,blade+.493],.009);
            rod(dark,[.241,roof-.068,.669*d],[.645,belt+.159,.761*d],.015);
            const crease=hood.slice(0,-1).map(([x,y,z])=>[x,y+.039,.577*d*z]);
            for(let i=1;i<crease.length;i++)rod(city?P:dark,crease[i-1],crease[i],.006);
        }
        // Replace the box bumper with tapered bodywork and a return around the lip.
        loft(P,[[-L-.048,.498,.749,.247],[-L+.038,.49,.855,.321],
            [-L+.263,.477,.913,.319],[-L+.427,.478,.828,.27]],.39,28);
        material(55);
        box(dark,0,.412,0,2*L-.15,.54,1.35);
        box(P,0,.685,0,2*L-.69,.145,1.67);
        for(const d of sides){
            const side=(x,y,z)=>[x,y,z*d];
            const strip=(col,v,w,t)=>rod(col,side(...v),side(...w),t);
            material(57);
            const glassEdge=[side(rear-.35,belt+.08,.82),side(1.035,belt,.833),side(front,roof-.065,.676),
                side(front-.17,roof,.67),side(rear+.34,roof,.675),side(rear,roof-.045,.68)];
            panel(glass,d,...glassEdge);
            material(56);
            for(let i=0;i<glassEdge.length;i++)rod(i===0?dark:P,glassEdge[i],glassEdge[(i+1)%6],.027);
            strip(dark,[-.37,belt+.028,.842],[-.47,roof-.01,.68],.048);
            strip(P,[rear-.13,belt+.055,.841],[rear+.12,roof-.005,.68],c.id==='ds3'?.098:.051);
            const q=a-.355;
            panel(P,d,side(-q,.155,.86),side(q,.155,.86),side(q,belt,.838),side(-q,belt+.059,.837));
            box(dark,0,.137,.887*d,2*q,.11,.21);
            box(city?P:A,0,.148,.998*d,2*q,.028,.025);
            if(!city){
                // Diagonal wrap and contrasting pinstripe, mirrored on each door.
                for(const [color,x,width,depth] of [[M,-.78,.74,.868],[A,.04,.075,.877],[M,.18,.18,.873]]){
                    panel(color,d,side(q*x,.2,depth),side(q*(x+width),.2,depth),
                        side(q*(x+width+.57),belt-.021,depth-.021),side(q*(x+.57),belt-.021,depth-.021));
                }
                // Vented rear quarter and race number plate.
                box(dark,-q+.104,.55,d*.897,.21,.38,.062,0,0,-.18);
                for(let j=0;j<4;j++)box(alloy,-q+.104,.43+.069*j,d*.934,.158,.016,.024,0,0,-.08);
                const n=['1111110','0110000','1101101','1111001','0110011','1011011','1011111','1110000','1111111','1111011'];
                box(dark,.245,.624,.879*d,.427,.309,.021);
                const digits=(c.seed||({focus:'00',ds3:'21','208':'09',yaris:'69',natt:'77',volt:'33'})[c.id]).padStart(2,'0').slice(-2);
                for(let i=0;i<2;i++)for(let k=0;k<7;k++)if(n[digits[i]][k]==='1'){
                    const u=[0,1,1,0,-1,-1,0][k],v=[2,1,-1,-2,-1,1,0][k];
                    box(0xeaff45,.245+d*((i-.5)*.167+.052*u),.624+.054*v,.894*d,u?.022:.114,u?.099:.023,.009);
                }
            }
            strip(dark,[.737,belt+.02,.817],[.741,belt+.064,1.01],.026);
            oval(city?P:A,.73,belt+.092,1.014*d,.097,.06,.114,12);
            box(dark,-.207,belt-.041,d*.857,.16,.031,.023);
            if(focus)box(dark,-1.07,belt+.02,d*.864,.15,.029,.026);
            for(const b of sides){
                const x=b*a;
                wheel(x,.337,Z*d,.337,.262);
                // Folded arches with a real tyre aperture, return lip and end caps.
                const point=(angle,r,z)=>side(x+r*Math.cos(angle),.337+r*Math.sin(angle),z);
                for(let i=0;i<18;i++){
                    const u=(i/18*1.22-.11)*pi,v=((i+1)/18*1.22-.11)*pi;
                    const edge=(t)=>point(t,.413,wide-.087*Math.sin(t)**2);
                    const join=t=>side(x+.51*Math.cos(t),.337+.476*Math.sin(t),.833);
                    material(56);
                    panel(P,d,edge(u),join(u),join(v),edge(v));
                    panel(i<5||i>13?M:P,d,point(u,.386,wide),edge(u),edge(v),point(v,.386,wide));
                    panel(dark,d,point(u,.386,.664),point(u,.386,wide),point(v,.386,wide),point(v,.386,.664));
                    if(i%3===0)oval(alloy,...edge(u),.012,.012,.014,6);
                }
                box(dark,x-.407,.231,Z*d,.043,.31,.331,0,0,-.09);
                const width=L-a-.38;
                box(P,b*(L-width/2-.088),.432,d*.788,width-.066,.497,.296);
                for(let j=0;j<3;j++)box(dark,x+b*.507,.56-j*.064,d*.952,.166,.031,.019,0,0,.13*b);
            }
            material(56);
            // Swept lamps and nose intakes.
            panel(dark,d,side(L-.015,.547,.359),side(L-.031,.56,.815),side(L-.338,.766,.893),side(L-.12,.694,.421));
        }
        material(56);
        // Taper both bumper corners into the flares, a recessed hexagonal
        // grille and an outer splitter. Four corners differ across chassis.
        const w=toy?.659:focus?.571:.496;
        box(P,L-.137,.408,0,.097,.526,1.61);
        for(const d of sides){
            const pt=(x,y,z)=>[L+x,y,d*z];
            panel(P,d,pt(.059,.157,.51),pt(-.167,.167,.948),pt(-.236,.646,.913),pt(.004,.593,w));
            panel(P,d,pt(.004,.593,w),pt(-.236,.646,.913),pt(-.403,.774,.853),pt(-.04,.687,.742));
            panel(dark,d,pt(-.065,.236,.672),pt(-.14,.214,.898),pt(-.215,.493,.892),pt(-.125,.452,.696));
            for(let j=0;j<3;j++){
                const y=.244+.07*j;
                rod(0x282f34,pt(-.017-.019*j,y,.664),pt(-.115-.019*j,y,.879),.016);
            }
            panel(dark,d,pt(.112,.118,.584),pt(-.051,.105,.992),pt(-.282,.102,.946),pt(-.11,.141,.491));
            rod(A,pt(.123,.107,.595),pt(-.045,.107,.991),.014);
            panel(dark,d,pt(.034,.535,.321),pt(-.112,.55,.849),pt(-.311,.789,.896),pt(-.009,.678,.397));
            for(let j=0;j<3;j++){
                const z=.424+j*.123,x=-.124*j;
                material(58);
                oval(0xc8eeff,...pt(.039+x*.442,.62+j*.023,z),.031,.033,.049,12);
            }
            rod(0xfafcff,pt(.057,.577,.42),pt(-.078,.621,.841),.014);
            material(56);
            rod(A,pt(.114,.112,0),pt(.114,.112,.584),.013);
            panel(P,d,pt(-.04,.687,.742),pt(.036,.533,.442),pt(.062,.534,0),pt(-.04,.732,0));
            panel(dark,d,pt(.084,.201,0),pt(.084,.201,w*.784),pt(.084,.377,w),pt(.084,.532,w*.816),pt(.084,.532,0));
            for(let j=0;j<8;j++){
                const y=.222+.039*j;
                rod(0x222934,pt(.09,y,0),pt(.09,y,w*(1-.96*Math.abs(y-.377))),.009);
            }
            box(dark,L-.071,.125,d*.281,.375,.047,.571);
            box(M,L-.049,.177,d*.268,.27,.059,.543);
            if(!city){
                for(let j=0;j<3;j++)box(dark,L-.5-.088*j,.847+.018*j,d*.362,.056,.036,.296,0,0,-.214);
            }
        }
        box(A,L+.1,.517,0,.027,.039,.127);
        // Recessed plate, light bridge, shaped diffuser and concentric exhausts.
        loft(dark,[[-L-.136,.214,.69,.059],[-L-.109,.219,.87,.086],[-L+.12,.227,.907,.113]],.42);
        for(let k=-3;k<=3;k++)box(0x1b2025,-L-.096,.171,k*.189,.228,.123,.014,0,0,.135);
        box(dark,-L-.054,.538,0,.024,.185,.531);
        box(0xe4ded0,-L-.071,.538,0,.015,.137,.423);
        for(let i=-3;i<=3;i++)box(dark,-L-.081,.54,i*.05,.01,.063,.024);
        material(57);
        box(0x181725,-L-.047,.695,0,.031,.128,1.441);
        for(const d of sides){
            for(let j=0;j<2;j++){
                material(59);
                rod(red,[-L-.07,.693+j*.042,.252*d],[-L-.071,.69+j*.042,.716*d],.014);
                rod(red,[-L-.071,.69+j*.042,.716*d],[-L+.117,.723+j*.042,.858*d],.014);
            }
            material(55);
            box(dark,-L-.026,.39,.69*d,.096,.16,.243);
            for(let j=-1;j<2;j++)box(0x353942,-L-.082,.39+.044*j,.69*d,.013,.014,.192);
            tube(alloy,-L-.127,.238,.613*d,.07,.07,.158,22,0,0,pi/2);
            tube(rubber,-L-.21,.238,.613*d,.057,.057,.015,22,0,0,pi/2);
        }
        if(c.wing)wing(-L+.12,roof+(sport?-.026:.093)*c.wing,.923,sport?.46:.349);
        material(55);
        if(!city){
            loft(P,[[-.463,roof+.048,.023,.002],[-.182,roof+.083,.21,.046],
                [.114,roof+.086,.228,.054],[.122,roof+.081,.193,.038]],.59);
            box(dark,.125,roof+.082,0,.01,.064,.369);
        }
        if(sport){
            material(61);
            for(const d of sides)box(A,0,.096,d*.959,1.83,.026,.042);
            box(A,-L-.183,.095,0,.045,.035,1.75);
        }
    }
    function jet(){
        // Hollow turbine mouths, guide vanes, exhaust petals, braided feeds.
        const rotor=.483+.089*f,z0=1.46+.33*f;
        material(46);
        oval(M,-.11,.96,0,1.08,.295,.468,26);
        oval(P,.427,.887,0,.91,.27,.39,24);
        oval(0x171314,-.128,1.129,0,.54,.127,.308,18);
        for(const d of sides){
            const z=d*z0,axis=pi/2;
            rod(P,[-.82,.81,.26*d],[.76,1.15,.42*d],.113,.047);
            rod(alloy,[.44,.951,.216*d],[.254,1.29,.211*d],.036);
            box(M,-.67,1.28,.431*d,.585,.67,.043,d*.43,0,.32);
            lamp(red,-.958,1.06,d*.228,.062,.047,.223,true);
            for(let i=0;i<3;i++){
                let last=[.35,.8+.112*i,.33*d];
                for(let j=1;j<=9;j++){
                    const u=j/9,pt=[.35+1.93*u,last[1]+.016-.087*Math.cos(pi*u),(.33+u*(z0-.33))*d];
                    rod(i===1?A:dark,last,pt,i?.035:.054);
                    last=pt;
                }
            }
            const duct=(color,x,r,t,len)=>tube(color,x,1.04,z,r,t,len,36,0,0,-axis);
            material(46);
            duct(M,3,.464,rotor,1.84);duct(dark,2.093,.376,.463,.68);
            duct(P,3.55,rotor+.02,rotor+.043,.76);
            for(let i=0;i<6;i++)ring(i===4?A:alloy,2+i*.38,1.04,z,i<3?.455:rotor+.048,.025,axis);
            for(let i=0;i<16;i++){
                const angle=pi*i/8,y=Math.cos(angle),s=Math.sin(angle);
                box(i%2?P:M,2.67,1.04+.48*y,z+.48*s,.71,.087,.152,angle,0,-.08);
                box(i%2?alloy:M,1.895,1.04+.382*y,z+.382*s,.41,.068,.121,angle,0,.19);
                rod(alloy,[4.006,1.04+.081*y,z+.081*s],[3.951,1.04+rotor*y,z+rotor*s],.032,.049);
            }
            duct(dark,3.942,rotor,rotor,.01);duct(alloy,4.039,.137,.018,.213);
            ring(P,3.989,1.04,z,rotor+.011,.059,axis);
            ring(A,2.215,1.04,z,.461,.032,axis);
            for(let j=0;j<4;j++)rod(M,[2.72+j*.071,1.12,z+d*.33],[2.46+j*.071,1.8,z+d*.82],.062,.019);
            material(47);
            duct(0x1ce8ff,1.749,.306,.309,.023);
            duct(0xffdb9c,1.725,.191,.19,.044);
            ring(0x73ddfc,3.976,1.04,z,rotor-.064,.014,axis);
        }
    }
    function utility(){
        const train=c.kind==='tåg',fork=c.kind==='truck',a=fork?.72:train?3.5:c.axle/2;
        const L=train?5.8:fork?1.13:c.length/2,Z=fork?.65:1.16;
        material(55);
        box(dark,0,.592,0,2*L,.365,Z*1.72);
        for(const d of sides){
            for(const b of sides)wheel(b*a,.408,Z*d,.408,.265,false);
            if(!fork)wheel(-a+1,.408,Z*d,.408,.265,false);
            if(train)wheel(a-1,.408,Z*d,.408,.265,false);
            lamp(red,-L,.685,Z*.74*d,.099,.19,.38,true);
            lamp(0xffdfaa,L,.62,Z*.74*d,.099,.17,.38);
        }
        material(56);
        const x=L-(fork?.92:1),top=fork?2.36:3.15;
        box(P,x,1.31,0,1.94,1.075,Z*2);
        box(M,x,top,0,1.98,.16,2*Z);
        material(57);box(glass,x,(top+1.76)/2,0,1.906,top-1.76,2*Z-.051);
        for(const d of sides){
            material(55);
            box(P,L-.056,(top+1.74)/2,d*(Z-.035),.083,top-1.74,.083);
            box(alloy,x+.39,2.105,d*(Z+.144),.174,.379,.114);
        }
        if(fork){
            for(const d of sides){
                box(dark,L+.165,1.513,.393*d,.221,3,.125);
                box(alloy,L+.771,.137,.393*d,1.54,.087,.151);
            }
            box(A,-.753,1.062,0,1.05,.578,1.56);
            return;
        }
        const b=2*L-2.22,roof=train?top:3.35+f*.42;
        box(train?P:M,-1.05,(roof+.865)/2,0,b,roof-.865,Z*2);
        for(const d of sides){
            box(A,-1.05,1.28,d*(Z+.016),b,.175,.038);
            for(let j=0;j<b-.3;j+=train?1.12:.325){
                if(train)box(glass,-L+.623+j,2.36,d*(Z+.021),.91,.713,.042);
                else box(alloy,-L+.18+j,(roof+1.42)/2,d*(Z+.022),.031,roof-1.42,.054);
            }
        }
        for(let i=0;i<5;i++)box(dark,L,.972+.142*i,0,.045,.081,1.38);
    }
    function pilot(seated=false){
        const hip=seated?.91:1,head=hip+.657,x=seated?.265:.075;
        material(55);oval(M,x*.5,hip+.243,0,.167,.336,.231,14);
        oval(A,x,head,0,.179,.182,.162,14);oval(glass,x+.075,head,0,.139,.109,.154,14);
        for(const d of sides){
            const arm=[x*.5,hip+.446,.206*d],elbow=[x-.066,hip+.226,.33*d];
            rod(P,arm,elbow,.083,.066);rod(dark,elbow,[seated?.566:.214,hip+.12,seated?.31*d:.468*d],.071);
            const knee=[seated?.313:.167,.56,.15*d];
            rod(dark,[0,hip,.103*d],knee,.103,.08);
            rod(M,knee,[seated?-.142:-.071,seated?.354:.194,.17*d],.083);
            box(dark,seated?-.09:-.019,seated?.347:.167,d*.17,.291,.122,.113);
        }
    }
    function motorcycle(){
        const off=c.kind==='cross',a=c.axle/2,r=c.tyreRadius;
        const ink=0x141721,chrome=0xc4c7cc,brass=0xc48b3a,silver=0x69717d;
        const white=0xe6e9ec,coat=off?0x129279:0xc42424;
        const color=c.seed==='1'?coat:P,trim=c.seed==='1'?(off?0xff8028:brass):A;
        // Each tyre has a round crown, hollow rim and its own rotating disc.
        for(const b of sides){
            const x=b*a,front=b>0,w=off?.056:front?.063:.098,rim=off?.252:.218;
            material(60);
            const tyre=new T.TorusGeometry((r+rim)/2,(r-rim)/2,14,48);
            tyre.scale(1,1,2*w/(r-rim));
            part(tyre,rubber,x,r,0);
            ring(ink,x,r,0,rim,.021,0,40);
            for(const d of sides){
                ring(trim,x,r,d*w*.64,rim-.005,.004,0,40);
                ring(silver,x,r,d*w*.52,rim-.023,.006,0,40);
            }
            tube(ink,x,r,0,.043,.043,.155,16,pi/2);
            for(let i=0;i<(off?28:7);i++){
                const angle=i*2*pi/(off?28:7);
                const spoke=(s,t,z)=>[x+s*Math.cos(t),r+s*Math.sin(t),z];
                for(const d of sides)rod(off?alloy:0x31343d,spoke(.034,angle,d*.029),
                    spoke(rim-.014,angle+.19*d,d*.009),off?.003:.017,off?.002:.011);
            }
            if(off)for(let k=0;k<36;k++){
                const t=2*pi*k/36;
                box(ink,x+(r-.008)*Math.cos(t),r+(r-.008)*Math.sin(t),k%2?.014:-.014,
                    .019,.037,.081,0,0,t);
            }
            const rd=front?.151:.116;
            for(const d of front&&!off?sides:[1]){
                const z=d*.076;
                tube(alloy,x,r,z,rd,rd,.006,32,pi/2);
                tube(0x282b30,x,r,z+d*.004,rd*.72,rd*.72,.008,18,pi/2);
                for(let j=0;j<14;j++){
                    const t=j*2*pi/14;
                    tube(ink,x+rd*.87*Math.cos(t),r+rd*.87*Math.sin(t),z+d*.005,.006,.006,.004,6,pi/2);
                }
            }
            material(55);
            box(brass,x-b*rd*.81,r+.051,.085,.064,.109,.039,0,0,-b*.31);
        }
        for(const d of sides){
            const side=(x,y,z)=>[x,y,d*z];
            const link=(col,u,v,w,t)=>rod(col,side(...u),side(...v),w,t);
            link(silver,[-a,r,.122],[-.103,.421,.124],.026,.061);
            link(ink,[-.622,r+.04,.121],[-.16,.551,.128],.018,.034);
            link(chrome,[a,r,.103],[.583,.665,.103],.025);
            link(brass,[.583,.665,.103],[.412,off?1.14:.96,.103],.035);
            link(ink,[-.179,.367,.148],[.385,.924,.139],.051);
            link(ink,[-.185,.414,.115],[-.661,.831,.096],.026);
            link(chrome,[-.181,.374,.108],[-.181,.374,.269],.017);
            link(ink,[.416,off?1.14:.96,.11],[.428,off?1.185:.976,.354],.019);
            link(dark,[.428,off?1.185:.976,.266],[.428,off?1.185:.976,.375],.027);
            if(!off){
                link(dark,[.593,1.008,.133],[.611,1.088,.344],.013);
                oval(ink,.609,1.096,.361*d,.064,.038,.086,12);
            }
        }
        // Chain, engine covers, rear damper and brushed exhaust.
        for(const y of [-1,1])rod(alloy,[-a,r+y*.102,-.106],[-.12,.404+y*.048,-.116],.008);
        ring(silver,-a,r,-.106,.102,.008);
        for(let i=0;i<9;i++)ring(trim,-.32+.014*i,.504+.026*i,0,.047,.009,0,12);
        tube(0x353942,.008,.487,0,.178,.178,.303,18,pi/2);
        tube(silver,-.041,.46,.17,.097,.097,.049,16,pi/2);
        for(let j=0;j<6;j++)box(ink,.112,.595+j*.026,0,.198,.018,.245,0,0,-.28);
        rod(brass,[.19,.535,.123],[.225,.251,.123],.032);
        rod(brass,[.225,.251,.123],[-.27,.263,.173],.033);
        const outlet=off?[-.82,.786,.17]:[-.667,.532,.196];
        rod(chrome,[-.27,.263,.173],outlet,.049,.074);
        rod(dark,outlet,[outlet[0]-.048,outlet[1]+.018,outlet[2]],.056,.047);
        material(56);
        if(off){
            loft(color,[[-.95,1.058,.01,.004],[-.66,1.017,.125,.042],[-.26,.91,.138,.093],[.12,.90,.164,.136],[.377,.968,.196,.079],[.421,1.01,.028,.017]]);
            loft(color,[[.425,.864,.053,.02],[.593,.932,.112,.061],[.759,.954,.103,.042],[1.113,.912,.046,.006]]);
            loft(white,[[.437,1.057,.05,.023],[.514,1.051,.146,.131],[.588,.979,.095,.01]]);
            for(const d of sides){
                panel(white,d,[-.704,1.012,.12*d],[-.533,.77,.147*d],[-.264,.765,.166*d],[-.18,.913,.155*d]);
                panel(color,d,[.008,.87,.187*d],[.245,.597,.156*d],[.415,.943,.208*d]);
                rod(trim,[.253,.67,.177*d],[.398,.925,.218*d],.017);
            }
        }else{
            loft(color,[[-.878,.942,.012,.008],[-.807,.936,.12,.034],[-.517,.881,.166,.094],[-.214,.767,.137,.073],[-.022,.761,.161,.116],
                [.105,.838,.224,.164],[.224,.871,.221,.162],[.381,.889,.159,.112],[.426,.906,.074,.029]]);
            loft(color,[[-.305,.247,.131,.035],[-.11,.346,.19,.153],[.212,.481,.238,.301],[.341,.609,.247,.298],
                [.454,.797,.232,.186],[.621,.91,.205,.117],[.795,.906,.126,.041],[.828,.91,.012,.009]],.77);
            material(57);
            loft(glass,[[.358,1.152,.061,.01],[.449,1.104,.152,.04],[.591,1.031,.163,.067],[.76,.947,.095,.025]],.85);
            material(56);
            loft(color,[[.483,.576,.043,.008],[.623,.665,.087,.033],[.741,.675,.084,.027],[.948,.61,.03,.004]]);
            for(const d of sides){
                const edge=(x,y,z)=>[x,y,d*z];
                panel(white,d,edge(-.18,.32,.201),edge(.18,.37,.242),edge(.59,.913,.22),edge(.302,.788,.251));
                panel(ink,d,edge(.02,.425,.232),edge(.246,.556,.259),edge(.366,.745,.253),edge(.162,.62,.23));
                rod(trim,edge(-.23,.279,.198),edge(.263,.332,.232),.017);
                rod(white,edge(-.696,.894,.147),edge(-.297,.81,.157),.015);
                material(58);
                rod(0xe4f7ff,edge(.814,.911,.037),edge(.705,.934,.179),.016);
                material(56);
            }
            lamp(red,-.827,.935,0,.025,.026,.186,true);
        }
        material(55);
        const hip=off?1.011:.868,neck=off?[.217,1.411,0]:[.276,1.218,0];
        oval(ink,-.262,hip-.037,0,.278,.063,.133,16,0,0,-.156);
        // Fitted riding leathers, flexed elbows, separate boots and visor.
        rod(ink,[-.191,hip,0],neck,.148,.176);
        rod(color,[-.073,hip+.136,0],neck,.138,.179);
        oval(ink,-.149,hip+.027,0,.176,.129,.179,18);
        for(const d of sides){
            const knee=[.116,hip-.219,.225*d],boot=[-.174,.426,.204*d];
            rod(ink,[-.127,hip,.117*d],knee,.099,.085);
            oval(color,knee[0],knee[1],knee[2],.085,.087,.062,14);
            rod(ink,knee,boot,.084,.056);rod(white,boot,[.012,.514,.215*d],.067,.073);
            oval(ink,-.114,.401,.214*d,.138,.052,.066,14);
            const shoulder=[neck[0]-.057,neck[1]-.027,.152*d],elbow=[.153,neck[1]-.178,.308*d];
            const palm=[.431,off?1.187:.977,.311*d];
            rod(ink,shoulder,elbow,.087,.069);oval(white,...shoulder,.094,.084,.086,14);
            rod(color,elbow,palm,.074,.044);oval(ink,...palm,.071,.058,.056,14);
        }
        const hx=neck[0]+.109,hy=neck[1]+.132;
        material(56);oval(white,hx,hy,0,.169,.158,.147,26);
        oval(color,hx-.033,hy+.044,0,.156,.121,.149,20);
        material(57);oval(glass,hx+.068,hy+.009,0,.126,.086,.153,26);
        material(55);oval(ink,hx+.074,hy-.089,0,.126,.054,.126,20);
        if(off)box(white,hx+.152,hy+.114,0,.217,.022,.286,0,0,-.096);
    }
    function ride(){
        if(c.tyreRadius)return motorcycle();
        const bike=c.kind==='cykel';
        const surf=['surfbräda','kite'].includes(c.kind);
        if(bike){
            const a=c.axle/2,r=.317;
            for(const d of sides){
                wheel(d*a,r,0,r,.12,false);
                rod(alloy,[d*a,r,0],[d*.436,d>0?1.06:.676,0],.059);
            }
            rod(M,[-a,.317,0],[.277,.31,0],.047);
            rod(P,[.234,.29,0],[.45,1.05,0],.065);
            rod(M,[-.384,.657,0],[.458,.991,0],.079);
            rod(dark,[.526,1.043,-.377],[.526,1.043,.377],.033);
            box(dark,-.157,.799,0,.536,.091,.226);
        }else if(c.kind==='inlines'){
            for(const d of sides)for(let j=0;j<4;j++)wheel(.111-j*.083,.041,d*.17,.041,.037,false);
        }else if(surf||c.kind==='skateboard'){
            const l=surf?1.19+.45*f:.458;
            oval(P,0,.105,0,l,.045,surf?.359:.286,20);
            for(const d of sides){
                box(A,0,.141,d*.124,l*1.37,.012,.053);
                if(!surf)for(const b of sides)wheel(d*.325,.046,.169*b,.046,.054,false);
            }
        }
        pilot(bike);
        if(c.kind==='kite'||c.kind==='fallskärm'){
            const k=c.kind==='kite'?2.54:0,wing=2.84+f;
            for(let j=-7;j<=7;j++){
                const z=j*wing/7,y=5.28-1.35*(j/7)**2;
                oval(j%3?P:A,k,y,z,1.013,.248,wing*.109,14,Math.atan(-2.7*j/7/wing));
                if(j%2)rod(alloy,[.174,1.144,Math.sign(j)*.414],[k,y,z],.011);
            }
        }
    }
    function vessel(){
        const ship=['fartyg','skepp'].includes(c.kind),l=(ship?5:1.91)*c.scale,w=ship?1.24:.828;
        material(56);
        for(const d of sides){
            const a=[-l,.09,0],b=[l,.151,0],v=[-l,.926,w*d],u=[l*.53,.912,w*d],tip=[l*1.12,1.203,0];
            panel(P,d,a,b,u,v);panel(P,d,b,tip,u);
            panel(M,d,v,u,tip,[-l,.926,0]);
            rod(A,v,u,.041);rod(A,u,tip,.042);
            for(let j=0;j<5;j++)rod(alloy,[-l+j*.365*l,.926,d*w],[-l+j*.365*l,1.13,d*w],.016);
            rod(alloy,[-l,1.13,d*w],[.53*l,1.13,d*w],.017);
        }
        box(P,-l,.551,0,.06,.747,w*2);
        if(c.kind==='skepp'){
            for(const d of sides){
                const x=d*1.416;
                rod(dark,[x,.928,0],[x,6.51,0],.073,.04);
                for(let i=0;i<9;i++){
                    const u=(i-4)/4;
                    rod(i%3?P:M,[x,5.9,u*1.75],[x+.61,2.29,u*2.08],.23,.287);
                }
            }
        }else{
            box(M,-.224*l,1.212,0,l*.641,.62,w*1.57);
            box(glass,-.224*l,1.777,0,l*.61,.451,w*1.49);
            box(P,-.224*l,2.032,0,l*.672,.112,w*1.622);
            rod(alloy,[0,2,0],[0,2.79,0],.03);
            if(ship)for(let j=0;j<4;j++)box(j%2?P:A,1.453+.406*j,1.432,0,.371,1.01,2.09);
        }
    }
    function flight(){
        if(c.kind==='satellit'){
            box(0xc79531,0,1,0,1.4,1.34,1.27);
            for(const d of sides)for(let j=0;j<5;j++){
                const z=d*(1+.673*j);
                box(alloy,0,1,z,1.877,.086,.672);
                for(const dy of sides)box(0x142954,0,1+.046*dy,z,1.82,.016,.641);
            }
            tube(M,0,1.921,0,.154,.716,.491,21);return;
        }
        const glider=c.kind==='glidare',fighter=c.kind==='rymdskepp',span=glider?7:fighter?2.89:4.371;
        material(56);
        oval(P,0,1.033,0,3.804,.581,.569,29);
        oval(glass,1.17,1.381,0,1.22,.437,.456,24);
        rod(M,[-.844,1,0],[-4.22,1.262,0],.491,.095);
        for(const d of sides){
            const tip=span*d,sweep=fighter?2.7:.91+.75*f;
            const points=[[1.27,1,.391*d],[-sweep,1.299,tip],[-sweep-.516,1.299,tip],[-1.28,1,.39*d]];
            panel(P,d,...points);panel(M,-d,...points.map(([x,y,z])=>[x,y-.068,z]));
            for(let i=0;i<3;i++)rod(i===1?A:P,points[i],points[i+1],.047);
            lamp(d>0?0x31ff81:red,-sweep,1.328,tip,.111,.095,.089);
            box(M,-3.381,1.184,d*.699,.779,.075,1.606,0,d*.287);
            if(!glider){
                const z=1.37*d;
                tube(M,0,.68,z,.367,.384,1.895,21,0,0,pi/2);
                ring(alloy,.95,.68,z,.353,.035,pi/2);
                lamp(fighter?0x45ddff:A,-.962,.68,z,.054,.352,.352);
            }
        }
        box(A,-3.46,1.777,0,.826,1.47,.099,0,0,.435);
    }
    material(55);
    if(distant){
        const truck=c.kind==='lastbil',x=truck?c.length/2-1.11:0,L=c.length/2;
        material(56);
        loft(P,[[-L,.495,.686,.251],[-L+.215,.509,.868,.398],[L-.36,.525,.887,.319],[L,.466,.764,.246]],.45,10);
        material(57);
        loft(glass,[[x-1.52,.829,.785,.04],[x-.93,1.047,.774,.314],[x+.299,1.075,.74,.29],[x+1.12,.808,.791,.025]],.53,10);
        material(56);
        box(P,x-.305,1.355,0,1.265,.076,1.327);
        material(55);
        if(truck)box(M,-1.15,1.62,0,c.length-2.4,2.53,2.06);
        if(c.street)box(A,-c.length/2,1.19,0,.28,.13,1.94);
        for(const d of sides){
            for(const b of sides){
                tube(rubber,b*c.axle/2,.345,d*.851,.345,.345,.216,12,pi/2);
                tube(alloy,b*c.axle/2,.345,d*.965,.199,.199,.019,10,pi/2);
            }
            lamp(0xffedc3,L+.012,.612,d*.538,.046,.09,.316);
            lamp(red,-L-.012,.612,d*.552,.046,.085,.359,true);
        }
    }else if(c.kind==='svävare')jet();
    else if(['tåg','lastbil','truck'].includes(c.kind))utility();
    else if(['rally','tuner','bil'].includes(c.kind))hatch();
    else if(['båt','skepp','fartyg'].includes(c.kind))vessel();
    else if(['flygplan','glidare','satellit','rymdskepp'].includes(c.kind))flight();
    else ride();
}
