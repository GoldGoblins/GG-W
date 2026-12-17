// Same index as the three sets of eight outfits. These are designs for
// the alternate timeline. Rectangles refer to 512 px object-sheet cells.
export const equipment=[
 ['Sumer','Kopparsköld','Bronsyxa','Lertavla','slab',188,195,112,171],
 ['Babylon','Lejonsköld','Bladsvärd','Murslev','round',190,188,153,155],
 ['Egypten','Falksköld','Khopesh','Lodvinkel','arch',190,187,127,162],
 ['Fenicier','Skeppssköld','Kastspjut','Ankare','round',201,177,150,151],
 ['Grekland','Aspis','Xiphos','Lyra','round',196,171,150,148],
 ['Rom','Scutum','Gladius','Mätstav','slab',184,189,119,174],
 ['Skrifttorget','Olivsköld','Vaktspjut','Skriftrulle','oval',201,187,110,170],
 ['Osmanska riket','Kalkan','Kilij','Astrolabium','round',186,182,154,151],
 ['Dún Eira','Spiralsköld','Långsvärd','Skära','oval',192,201,110,184],
 ['Ravnhamn','Korssköld','Spatha','Smidestång','round',200,191,152,152],
 ['Askvik','Draksköld','Skäggyxa','Tväryxa','round',184,187,159,158],
 ['Gränsmark','Hornsköld','Långbåge','Hyvel','hex',189,182,146,126],
 ['Vindstaden','Stjärnsköld','Sabel','Ridpiska','round',194,202,157,157],
 ['Ordu','Flätsköld','Ryttarbåge','Stigbygel','round',203,177,139,138],
 ['Nürnberg','Bucklare','Hillebard','Sättlåda','round',181,181,137,140],
 ['Nördlingen','Klocksköld','Värja','Gjutarklubba','kite',184,191,121,170],
 ['Jadetrappan','Chimalli','Macuahuitl','Mortel','round',175,185,108,108],
 ['Mesagården','Regnsköld','Jaktbåge','Lerkärl','round',178,173,148,140],
 ['Lotusgården','Dhal','Talwar','Ciselörhammare','round',222,179,144,148],
 ['Isviken','Vindskydd','Harpun','Snöglasögon','oval',191,179,142,146],
 ['Atlantis','Snäcksköld','Treudd','Sextant','shell',194,181,145,131],
 ['Agartha','Solblad','Ljusvärja','Stämgaffel','leaf',209,188,77,187],
 ['Sändebuden','Fälttriangel','Jonstav','Sond','triangle',183,143,150,137],
 ['Lyshamn','Omloppssköld','Gryningslans','Gyroskop','oval',194,168,112,167]
];

export function localKit(index,item,{T,part,tube,box,branch,oval,role}){
    const type=equipment[index][4],gold=index>=20?0xeeb964:0xc98638,wood=0x663820;
    const steel=index<5?0xc99a69:index>=21?0xc7ddeb:0x9ca9ae;
    const glow=index===23?0xffab2f:0x5ed6ff;
    const ring=(x,y,z,r,c=gold,ry=0)=>part(new T.TorusGeometry(r,.008,5,20),c,x,y,z,0,ry);
    // Convex segmented face, rolled rim, thickness and a rear cap. UVs
    // are relative to the heraldic device, independent of the grip.
    if(item==='shield'){
        const segments=48,pos=[],st=[],ix=[];
        const h=type==='round'?(index===14?.224:.346):type==='leaf'?.51:.413;
        const w=h*equipment[index][7]/equipment[index][8];
        const point=(x,y,z)=>{pos.push(x,1.103+y*h,z*w);st.push((index%6+.5+z*.48)/6,(Math.floor(index/6)+.5-y*.48)/4);};
        const outline=i=>{
            const a=i/segments*Math.PI*2;
            let y=Math.cos(a),z=Math.sin(a);
            if(type==='slab'||type==='arch'&&y<0){
                const k=Math.pow(Math.abs(y)**8+Math.abs(z)**8,-.125);y*=k;z*=k;
            }else if(type==='hex'){const k=.866/Math.cos((a+Math.PI/3)%(Math.PI/3)-Math.PI/6);y*=k;z*=k;}
            else if(type==='triangle'){
                const l=i/segments*3,n=Math.floor(l),u=l-n;
                z=[-1,1,0][n]*(1-u)+[1,0,-1][n]*u;
                y=n===0?1:n===1?1-2*u:2*u-1;
            }else if(type==='kite'){
                const r=Math.max(Math.abs(z),Math.abs(y));z/=r;y/=r;
                if(y<.17)z*=Math.sqrt(Math.max(0,(1+y)/1.17));
                if(y>.86)y-=.09*z*z;
            }else if(type==='leaf')z*=Math.abs(z);
            else if(type==='shell'){z*=.89+.10*y+.045*Math.cos(16*a);y*=.931+.054*Math.cos(16*a);}
            return [y,z];
        };
        point(-.325,0,0);
        const edge=[];
        for(let l=1;l<=5;l++)for(let i=0;i<segments;i++){
            const [y,z]=outline(i),r=Math.min(l/4,1),x=l===5?-.219:-.325+.071*r*r;
            point(x,y*r,z*r);
            const k=1+(l-1)*segments+i,b=1+(l-1)*segments+(i+1)%segments;
            if(l===1)ix.push(0,k,b);
            else ix.push(k-segments,k,b,b,b-segments,k-segments);
            if(l===4)edge.push(new T.Vector3(x,1.103+y*h,z*w));
        }
        const rear=pos.length/3;point(-.212,0,0);
        for(let i=0;i<segments;i++)ix.push(rear,1+4*segments+(i+1)%segments,1+4*segments+i);
        const g=new T.BufferGeometry();
        g.setAttribute('position',new T.Float32BufferAttribute(pos,3));
        g.setAttribute('uv',new T.Float32BufferAttribute(st,2));g.setIndex(ix);g.computeVertexNormals();
        role(49);part(g,0x71442d,0,0,0);role(44);
        part(new T.TubeGeometry(new T.CatmullRomCurve3(edge,true),60,.012,6,true),gold,0,0,0);
        if(index===16)for(let i=0;i<32;i++){
            const a=i*Math.PI/16;
            oval(i%3?0x14796e:0xf8bd34,-.245,1.11+.386*Math.cos(a),.383*Math.sin(a),.016,.087,.026,7,a);
        }
        if(index===23||index===22)oval(glow,-.336,1.104,0,.026,.043,.043);
        return;
    }
    // Local hand frame. All pieces use the arm's existing gait and grip.
    role(43);
    const grip=.102,y=.754,z=-.272;
    const shaft=(a,b,c=wood,r=.017)=>tube(c,grip,(b+a)*.5,z,r,r,b-a,9);
    const rod=(u,v,c=steel,r=.013,t=r)=>branch(c,[grip+u[0],y+u[1],z],[grip+v[0],y+v[1],z],r,t);
    const arc=(r,angle,c=gold)=>part(new T.TorusGeometry(r,.014,6,24,angle),c,grip,y+.1,z);
    if(item==='weapon'){
        if([11,13,17].includes(index)){
            const len=index===11?.698:index===13?.455:.554;
            let prev;
            for(let i=0;i<=24;i++){
                const v=i/12-1;
                const p=[-.182*v*v+(index===13?.046*(1-Math.cos(v*9)):0),len*v];
                if(i)rod(prev,p,wood,.015,.013);
                prev=p;
            }
            rod([prev[0],-len],prev,0xe6dcb1,.002);
        }else if([0,10,14].includes(index)){
            const pole=index===14,top=pole?1.91:index===0?1.12:1.28;
            shaft(pole?.12:.49,top);
            rod([0,top-y-.06],[.148,top-y-.069],steel,.026,index===10?.096:.074);
            if(pole){
                shaft(top-.07,top+.051,gold,.024);
                tube(steel,grip,top+.168,z,.04,.001,.252,5);
                rod([0,top-y-.05],[-.13,top-y-.14],steel,.04,.004);
            }
        }else if([3,6,19,20,22,23].includes(index)){
            shaft(.12,1.81,index>=20?gold:wood);
            for(const h of [.16,.64,.84,1.72])shaft(h,h+.051,gold,.022);
            if(index===22){ring(grip,1.886,z,.113,steel);oval(glow,grip,1.886,z,.057,.057,.057);}
            else tube(index===23?glow:steel,grip,1.891,z,.048,.001,.241,6);
            if(index===19)rod([0,1.148],[.076,.937],steel,.021,.001);
            if(index===20||index===23)for(const d of [-1,1]){
                rod([0,.897],[d*.091,1.001],gold,.021);
                rod([d*.091,1.001],[d*.091,1.198],gold,.021,.001);
            }
        }else if(index===16){
            shaft(.58,.912);
            box(wood,grip,1.195,z,.123,.601,.039);
            for(const d of [-1,1])for(let i=0;i<10;i++)
                box(0x221f28,grip+d*.068,.941+i*.057,z,.043,.042,.022,0,0,.47);
        }else{
            shaft(.601,.872,wood,.023);
            oval(gold,grip,.604,z,.033,.031,.033);
            box(gold,grip,.864,z,.185,.029,.045);
            const len=[1,4,5].includes(index)?.521:index===15?.933:.788;
            const curve=index===2?.212:index===7?.145:index===12?.097:index===18?.127:0;
            const bend=u=>index===2?curve*(.5-.5*Math.cos(u*5)):curve*u*u;
            const width=u=>index===15?.014:index===1?.021+.025*Math.sin(u*Math.PI):index===2?.043:.031;
            for(let j=0;j<12;j++){
                const a=j/12,b=(j+1)/12;
                rod([bend(a),.11+len*a],[bend(b),.11+len*b],steel,width(a),j===11?.001:width(b));
            }
            if(index===15||index===18)arc(.089,4.7);
            if(index===21){ring(grip,.882,z,.062);rod([0,.18],[0,.84],glow,.012,.002);}
        }
        return;
    }
    switch(index){
    case 0:
        box(0xb46a3c,.128,.795,z,.163,.23,.041);
        for(let i=0;i<5;i++)box(0x804720,.133,.724+.036*i,z-.023,.128,.005,.006);
        rod([-.056,-.12],[.141,.135],wood,.009,.001);break;
    case 1:
        shaft(.68,.93);rod([0,.16],[.159,.27],steel,.066,.002);break;
    case 2:
        rod([0,0],[0,.271],wood);rod([0,.271],[.342,0],wood);rod([0,0],[.342,0],wood);
        rod([.148,.15],[.148,.036],gold,.003);tube(gold,.25,.79,z,.004,.021,.046);break;
    case 3:case 21:
        shaft(.617,.971,index===21?steel:wood);
        for(const d of [-1,1]){
            rod([0,.18],[.093*d,.214],gold);
            rod([.093*d,.214],[.093*d,index===21?.489:.273],index===21?0xc1faff:gold,.014,index===21?.014:.002);
        }break;
    case 4:
        arc(.164,Math.PI);rod([-.16,.091],[.16,.091],wood);
        for(let k=-3;k<=3;k++)rod([k*.029,.09],[k*.029,.231],gold,.002);
        oval(wood,grip,.788,z,.177,.083,.05);break;
    case 5:case 12:
        shaft(.636,1.067,index===5?gold:wood);
        if(index===5)for(let i=0;i<14;i++)box(wood,.12,.87+i*.014,z,.011,.004,.024);
        else ring(grip,.649,z,.047,wood);break;
    case 6:
        shaft(.584,.94,0xead6a1,.036);shaft(.728,.769,0x8e3833,.041);break;
    case 7:case 20:case 23:
        ring(grip,.895,z,.127);
        if(index===23){ring(grip,.895,z,.131,gold,1.5);oval(glow,grip,.895,z,.061,.061,.061);}
        else if(index===7)ring(grip,.895,z,.08);
        for(let k=-1;k<=1;k++)rod([0,0],[k*.103,.211],gold,.007);break;
    case 8:shaft(.648,.9);arc(.127,4.1,steel);break;
    case 9:
        for(const s of [-1,1])rod([-.032*s,-.104],[.023*s,.24],steel,.011);
        break;
    case 10:case 15:case 18:
        shaft(.625,1.021);
        box(steel,.128,.999,z,.18,index===18?.045:.069,.065,0,0,index===10?.72:0);
        if(index===10)box(steel,.199,1.041,z,.021,.127,.106);
        break;
    case 11:
        box(wood,grip,.722,z,.291,.085,.097);
        box(steel,.112,.793,z,.024,.139,.091,0,0,.47);break;
    case 13:
        ring(grip,.711,z,.129,steel);
        box(steel,grip,.595,z,.168,.026,.072);break;
    case 14:
        box(wood,grip,.789,z,.25,.048,.15);
        for(let k=0;k<8;k++)box(steel,k*.029,.828,z,.024,.051,.098);break;
    case 16:case 17:
        oval(index===16?0x72594d:0xc06c49,grip,.719,z,.112,index===16?.071:.127,.113);
        tube(wood,grip,index===16?.771:.831,z,.09,.08,.037);
        if(index===16)rod([0,0],[.113,.176],steel,.026);break;
    case 19:
        oval(0xecddbd,grip,.777,z,.121,.046,.023);
        for(const s of [-1,1])box(wood,grip+.05*s,.777,z-.024,.063,.008,.01);break;
    case 22:
        oval(steel,grip,.839,z,.142,.023,.125);
        oval(glow,grip,.847,z,.073,.065,.073);break;
    }
}
