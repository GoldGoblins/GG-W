// Emit into the same indexed, sunlit mesh as the other biome props.
// Bow +X, deck +Y, freeboard measured from the five-probe waterline.
export function shipyard(index,{T,part,box,tube,oval,branch,material}){
    const gold=0xe6a43b,oak=0x66371c,tar=0x201619,ivory=0xffebbe,red=0xb51e1a,azure=0x153875;
    const sun=0xffbf47;
    const rod=(a,b,r=.04,c=oak)=>branch(c,a,b,r,r*.9);
    const trim=(x,y,z,side,s=1)=>{
        const line=(u,v,a,b,c)=>rod([x+u*s,y+v*s,z],[x+a*s,y+b*s,z],.05*s,c);
        line(-.46,0,0,-.45,ivory);line(0,-.45,.46,0,ivory);
        line(-.34,-.3,0,.43,gold);line(.34,-.3,0,.43,gold);
        oval(sun,x,y+.43*s,z+side*.02,.09*s,.09*s,.05*s);
    };
    if(index==='chest'||index==='treasure'){
        const open=index==='treasure';
        material(24);
        for(let i=0;i<6;i++)box(i%2?0x663018:0x502618,0,.052+.1*i,0,1.12,.096,.61);
        if(!open)tube(0x532215,0,.6,0,.305,.305,1.12,18,0,0,Math.PI/2);
        else{
            box(oak,0,.83,-.39,1.12,.54,.075,-.29);
            box(0x81201c,0,.83,-.339,.91,.423,.04,-.29);
            material(27);
            for(let j=0;j<58;j++){
                const x=.438*Math.sin(j*1.76),z=.22*Math.cos(j*2.08);
                tube(gold,x,.63+.048*Math.cos(j*5),z,.065,.065,.051,10,j*.39);
            }
            oval(gold,0,.791,0,.243,.243,.035,22);
            trim(0,.791,.046,1,.41);
        }
        material(27);
        for(const x of [-.47,.47]){
            box(gold,x,.315,0,.082,.64,.65);
            if(!open)tube(gold,x,.6,0,.326,.326,.08,18,0,0,Math.PI/2);
            for(let j=0;j<4;j++)oval(oak,x,.08+.145*j,.329,.017,.017,.012);
        }
        for(const y of [.04,.59])box(gold,0,y,0,1.15,.048,.63);
        box(tar,0,.352,.317,.37,.38,.032);trim(0,.35,.35,1,.36);
        for(const x of [-.28,.28]){
            box(red,x,.348,.316,.145,.05,.024);box(red,x,.348,.316,.05,.192,.024);
        }
        return;
    }
    const i=Number(index),royal=i>=2&&i<=5||i===12,pirate=i===12;
    const long=i===6||i===7||i===8,double=i===11;
    const L=[10,11,12,13,12.7,11,12,10,13,10.6,10,9,13][i];
    const B=long?1.83:double?.92:royal?3.15:2.55,H=royal?2.82:long?1.21:double?.79:1.88;
    const body=[0x724126,0xe4daba,0x522b13,0x582919,0x693117,0x372623,0x88451b,0x3e2418,0x7d2314,0x75381c,0x82421f,0x965228,0x231b1c][i];
    const stripe=[0x9b3441,gold,0x191623,red,azure,gold,azure,0x954324,gold,red,0x135447,oak,0x12837f][i];
    const cloth=[0x652452,azure,ivory,ivory,ivory,ivory,0xf5dfb6,ivory,red,0xa12a24,0xfadcb1,0xedc691,0x171625][i];
    // Parametric strips keep the planking, gunwale and ribs coincident.
    function panel(c,w,h,point){
        const g=new T.PlaneGeometry(1,1,w,h),p=g.attributes.position;
        for(let k=0;k<p.count;k++)p.setXYZ(k,...point((k%(w+1))/w,Math.floor(k/(w+1))/h));
        g.computeVertexNormals();part(g,c,0,0,0);
    }
    const beam=u=>B*Math.pow(Math.max(.001,1-u*u),royal?.41:.62)*(1-.13*u);
    const rise=u=>H+(royal?1.05:1.44)*u**4;
    function hull(z,s){
        const at=(u,side,v)=>[L*s*u*(.83+.17*v),s*(rise(u)*v-1.42*(1-v)),
            z+side*s*beam(u)*(.04+.96*Math.pow(v,.42))];
        for(const side of [-1,1]){
            material(24);
            for(let n=0;n<11;n++){
                const c=n===10?gold:n===8||n===9?stripe:n<3?tar:n%2?body:(body&0xfefefe)*.5;
                panel(c,32,1,(a,b)=>at(2*a-1,side,(n+b)/11));
            }
            for(let j=-9;j<=9;j++){
                const u=j/10,x=L*u*s,y=s*rise(u),b=side*beam(u)*s;
                box(oak,x,y+.22*s,z+b,.075*s,.48*s,.075*s);
                if(royal&&Math.abs(j)<9&&j%2===0){
                    box(tar,x,y-.82*s,z+b*.92,.66*s,.54*s,.19*s);
                    tube(tar,x,y-.81*s,z+b,.13*s,.16*s,.66*s,7,Math.PI/2);
                }
                if(i===2)box(gold,x,y-.4*s,z+b*.97,.44*s,.44*s,.11*s,0,0,.785);
                if(i===7&&j%2===0){
                    tube(j%4?red:ivory,x,y-.13,z+b,.78,.78,.16,16,Math.PI/2);
                    oval(gold,x,y-.13,z+b+.1*side,.23,.23,.18);
                }
                if((i===6||i===8)&&Math.abs(j)<8){
                    rod([x,y-.27,z+b*.88],[x-1.13,-.11,z+b+2.72*side],.074);
                    rod([x-.94,.08,z+b+2.25*side],[x-1.27,-.23,z+b+3.03*side],.148,0x935e35);
                }
            }
            panel(gold,32,1,(a,b)=>{const p=at(2*a-1,side,1);p[1]+=s*(.42+.072*b);return p;});
        }
        panel(0x885532,32,1,(a,b)=>at(2*a-1,2*b-1,1));
    }
    if(double){
        for(const side of [-1,1])hull(side*2.15,1);
        for(let j=-4;j<=4;j++)box(oak,j*1.35,1.17,0,.19,.23,5.75);
        box(0xc38343,0,1.32,0,10.3,.15,4.7);
    }else hull(0,1);
    if(i===1){
        for(const side of [-1,1]){
            hull(side*5.7,.45);
            for(const x of [-3,3])rod([x,H,0],[x,1.1,side*5.7],.22,gold);
        }
        material(27);oval(gold,-3,3.54,0,1.54,1.49,1.54);
        for(const side of [-1,1])for(let n=-1;n<=1;n++)
            tube(ivory,n*.92-3,2.77,side*1.28,.12,.12,1.8);
    }
    material(24);
    if(royal||i===9||i===10||i===8){
        const n=royal&&i!==5?2:1;
        for(let k=0;k<n;k++){
            const y=H+.72+k*1.09,x=-.68*L-k*.18,w=B*.74-k*.08;
            box(i===4?azure:body,x,y,0,5.3,1.4,w*2);
            box(gold,x,y+.69,0,5.5,.105,w*2+.28);
            for(const side of [-1,1])for(let a=-2;a<=2;a++){
                box(gold,x+a*.91,y+.17,w*side,.64,.73,.11);
                box(pirate?0x35afa9:0x311f18,x+a*.91,y+.17,(w+.07)*side,.49,.59,.085);
            }
        }
        rod([L*.76,H+.2,0],[L+3.52,H+2.97,0],.18);
        rod([L+3.52,H+2.97,0],[L-.53,.36,0],.038,tar);
    }
    if(long||i===0||pirate){
        for(const side of [-1,1]){
            if(side<0&&i!==7)continue;
            let a=[side*(L-.82),H+.46,0];
            for(let j=1;j<=12;j++){
                const u=j/12,b=[side*(L-.82+1.86*Math.sin(2.84*u)),H+.46+3.33*u,0];
                rod(a,b,.38-.21*u,pirate?gold:body);a=b;
            }
            if(i===0||i===7){
                oval(gold,a[0]+side*.5,a[1]+.06,0,.81,.39,.39,12,0,0,-.37*side);
                for(const s of [-1,1])oval(tar,a[0]+side*.25,a[1]+.223,s*.37,.092,.09,.054);
            }
        }
    }
    if(i===5)for(const side of [-1,1])trim(0,1.74,side*B,side,1.88);
    // Each insignia is evaluated on the billowed sail, including its seams.
    function canvas(x,y,w,h,theta,main,lateen=false){
        material(26);
        function uv(a,b,offset=0){
            let span=(a-.5)*w*(lateen?1-.94*b:i===9?.96-.24*b:1-.09*b);
            const curve=Math.sin(Math.PI*a);
            if(lateen)span-=b*w*.41;
            const belly=curve*(Math.sin(b*Math.PI)*.088+.036)*w+offset;
            return [x+span*Math.cos(theta)+belly*Math.sin(theta),
                y+b*h+curve*(1-b)*h*.124+(i===9?(a-.5)*b*1.63:0),
                span*Math.sin(theta)-belly*Math.cos(theta)];
        }
        panel(cloth,20,12,uv);
        rod(uv(0,1),uv(1,1),.115);
        if(lateen)rod(uv(0,1),uv(1,0),.09);
        for(const a of [0,1])rod(uv(a,0),[x+(a-.5)*3,H,1.56*(2*a-1)],.026,tar);
        const mark=(c,point)=>{for(const side of [-.045,.045])
            panel(c,14,10,(a,b)=>uv(...point(a,b),side));};
        if(i===7)for(let k=0;k<6;k++)mark(red,(a,b)=>[(2*k+a)/12,b]);
        if(i===9)for(let k=1;k<7;k++)mark(oak,(a,b)=>[a,(k+b*.063)/7]);
        if(!main||lateen)return;
        if([2,5].includes(i))for(const swap of [true,false]){
            mark(red,(a,b)=>{
                const d=.68*(b-.5),f=(a-.5)*(i===2?.107:.115+.16*(d/.34)**2);
                return swap?[.5+d*h/w,.54+f]:[.5+f*h/w,.54+d];
            });
        }
        if(i===3)for(const s of [-1,1])mark(red,(a,b)=>[.5+.68*(b-.5),.54+.62*s*(b-.5)+.095*(a-.5)]);
        if(i===1||i===8)mark(i===8?ivory:gold,(a,b)=>{
            const d=(b-.5)*4.65,r=(.26-.115*a*(1-4*(b-.5)**2));
            return [.5-r*h/w*Math.cos(d),.54+r*Math.sin(d)];
        });
        if(i===4)for(const n of [-1,0,1]){
            for(const s of [-1,1])mark(gold,(a,b)=>[.5+n*.224+s*((.056+.028*a)*Math.sin(3.87*b)),.42+.183*b+.06*Math.sin(b*5)]);
            mark(gold,(a,b)=>[.5+n*.224+.056*(a-.5)*Math.sin(b*Math.PI),.32+.43*b]);
        }
        if(i===6)for(const s of [-1,1])mark(azure,(a,b)=>[.5+s*.089+(.063+.036*a)*Math.cos(6.283*b),.59+(.078+.052*a)*Math.sin(6.283*b)]);
    }
    const triangular=[8,10,11].includes(i);
    const stations=i===1||i===9||royal?[-.55,0,.54]:double?[-.38,.29]:[0];
    for(const k of stations){
        const main=k===0||k===.29,x=k*L,height=(royal?18.5:long?12.4:15.5)*(main?1:.73);
        material(24);
        branch(oak,[x,H,0],[x,H+height,0],.21,.087);
        for(const s of [-1,1]){
            rod([x,H+height*.83,0],[x+1.12,H,1.59*s],.039,tar);
            rod([x,H+height*.93,0],[s*L*.92,H+1.36,0],.03,tar);
        }
        if(royal)tube(oak,x,H+.683*height,0,.52,.78,.62,12);
        const w=stations.length===1?L*1.24:(main?L*1.01:L*.62);
        const a=triangular?.155:k===0?-.44:.51;
        const tops=royal&&i!==5;
        canvas(x,H+1.9,w, height*(tops?.524:.734),a,main,triangular);
        if(tops)canvas(x,H+.684*height,w*.68,height*.206,a,false);
        if(!main)continue;
        const fy=H+height-.66;
        if(pirate||i===5){
            const z=.2;
            box(tar,x-1.85,fy,z,3.8,2.1,.035);
            for(const side of [-1,1]){
                const front=z+side*.045;
                if(i===5)trim(x-1.85,fy,front,side,1.82);
                else{
                    oval(ivory,x-1.85,fy+.35,front,.49,.5,.062,16);
                    box(ivory,x-1.85,fy,front,.53,.39,.093);
                    for(const s of [-1,1]){
                        oval(tar,x-1.85+.22*s,fy+.32,front+side*.067,.119,.122,.025);
                        rod([x-1.85-s*.98,fy-.14,front],[x-1.85+s*.98,fy-.78,front],.085,ivory);
                        rod([x-1.85,fy-.44,front+side*.09],[x-1.85+s*.24,fy-.98,front+side*.09],.041,gold);
                    }
                }
            }
        }else{
            box(stripe,x-1.52,fy,0,3.11,.86,.036);
            if(i===2){box(ivory,x-1.5,fy,0,3,.84,.065);box(red,x-1.5,fy,0,3,.16,.09);box(red,x-1.5,fy,0,.19,.84,.09);}
        }
    }
}
