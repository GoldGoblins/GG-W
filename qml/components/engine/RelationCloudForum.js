import * as T from '../../knowledge-cell/vendor/three.module.js';

// A walkable-scale forum. Local +Z is the entrance side.
// 20 travertine, 21 baked tile, 22 render, 23 paving, 24 wood, 25 plinth.
// 26 linen, 27 burnished bronze, 28 fruit skin, 29 pottery.
export function monument(kind,{box,tube,oval,part,random,material}){
    const lime=0xe6cfac,shade=0xb39c80,marble=0xf2e5cf,brick=0xa35033,
        tile=0xb64c2e,red=0x883023,bronze=0x836336,dark=0x33231b;
    material(20);
    function column(x,z,y,h,r){
        const trim=r*.48;
        box(lime,x,y+trim*.5,z,2.7*r,trim,r*2.7);
        if(h>4.5){
            const g=new T.CylinderGeometry(.81*r,r,h-trim*2,80,5,true);
            const pos=g.attributes.position;
            for(let k=0;k<pos.count;k++){
                const a=Math.atan2(pos.getX(k),pos.getZ(k));
                const f=1-.054*(.5+.5*Math.cos(a*20))+.023*Math.cos(pos.getY(k)*3.14/h);
                pos.setXYZ(k,pos.getX(k)*f,pos.getY(k),pos.getZ(k)*f);
            }
            g.computeVertexNormals();part(g,marble,x,y+h*.49,z);
        }else tube(marble,x,y+h*.49,z,r,r*.81,h-trim*2,16);
        for(const [a,w,b] of [[.62,1.24,.23],[.98,1.09,.16],[h/r-1.11,.96,.16],[h/r-.7,1.13,.53]])
            tube(marble,x,y+r*a,z,r*w,r*(w+.08),r*b,14);
        box(lime,x,y+h-trim*.42,z,2.72*r,trim,r*2.72);
    }
    function roof(x,y,z,w,d,pitch){
        material(21);
        const h=d*.25*Math.tan(pitch);
        for(const s of [-1,1]){
            box(tile,x,y+h,z+s*d*.25,w,.18,d*.502/Math.cos(pitch),pitch*s);
            box(shade,x,y-.12,z+s*d*.49,w+.1,.16,.22);
            for(let i=0;i<Math.floor(w*2.38);i++){
                const u=x-w/2+.24+i*.42;
                tube(i%3?0xc76139:0x9c4022,u,y+h+.07,z+s*d*.25,.056,.056,d*.5/Math.cos(pitch),5,Math.PI/2+pitch*s);
            }
        }
        tube(tile,x,y+2*h+.071,z,.16,.16,w,10,0,0,Math.PI/2);
        material(20);
    }
    // A continuous wedge between an inner arc and its outer casing.
    function arch(x,y,z,r,depth,thick){
        for(let i=0;i<13;i++){
            const start=Math.PI*i/13,end=Math.PI*(i+1)/13;
            const outline=new T.Shape(),outer=r+thick*(i===6?1.32:1);
            outline.moveTo(r*Math.cos(start),r*Math.sin(start));
            outline.lineTo(outer*Math.cos(start),outer*Math.sin(start));
            outline.lineTo(outer*Math.cos(end),outer*Math.sin(end));
            outline.lineTo(r*Math.cos(end),r*Math.sin(end));outline.closePath();
            const stone=new T.ExtrudeGeometry(outline,{depth,bevelEnabled:false});
            part(stone,i===6?marble:i%2?lime:0xd9b991,x,y,z-depth*.5);
        }
    }
    if(kind==='bust'||kind==='shell'){
        const h=kind==='bust'?1.155:.966;
        box(shade,0,.06,0,.96,.35,.96);
        box(marble,0,h*.5,0,.73,h-.14,.73);
        box(lime,0,h-.115,0,.84,.13,.84);
        material(25);box(marble,0,h-.04,0,.95,.08,.95);
        material(27);box(bronze,0,.58,.368,.39,.163,.024);
        return;
    }
    if(kind==='steps'){
        box(shade,0,.021,0,1.02,.37,1.02);material(25);box(lime,0,.172,0,1.08,.105,1.08);return;
    }
    if(kind==='stall'||kind==='spice'){
        // Sagging linen over a timber frame with a scalloped valance.
        const cloth=kind==='spice'?0x26767b:0xa63327;
        material(24);
        for(const s of [-1,1]){
            for(const z of [-.85,.85]){
                const h=z>0?2.45:3.1;
                tube(0x653d25,s*2.15,h*.5,z,.063,.046,h);
                material(27);oval(bronze,s*2.15,h+.067,z,.082,.14,.082);
                tube(bronze,s*2.15,.168,z,.12,.1,.25);material(24);
            }
            box(dark,0,s===1?2.4:3.06,s*.85,4.52,.083,.086);
        }
        // Planked counter, through fasteners and a shelf behind the vendor.
        box(dark,0,.49,.5,3.8,.85,.66);
        for(let i=0;i<17;i++){
            const x=(i-8)*.222;
            box([0x865433,0x9a633d,0x774632][i%3],x,.48,.843,.216,.86,.036);
            material(27);oval(bronze,x,.797,.87,.014,.014,.009,7);material(24);
        }
        box(0x532c1a,0,.846,.872,3.86,.091,.045);
        for(let i=0;i<5;i++)box(i%2?0xa87242:0xbc8a58,0,.976,.166+.175*i,4,.13,.171);
        box(0x774930,0,1.19,-.84,4.27,.1,.36);
        for(let i=-5;i<=5;i++){
            material(29);
            const x=.344*i+.024*random(),h=.27+.24*random();
            const jar=i%3?0xb65d31:0x57382b;
            const curve=[[.081,0],[.091,.05],[.134,.45],[.119,.67],[.061,.83],[.049,.96],[.07,1],[.046,1]];
            part(new T.LatheGeometry(curve.map(([r,y])=>new T.Vector2(r,h*y)),18),jar,x,1.24,-.845);
            tube(dark,x,1.24+h*.98,-.845,.045,.045,.004,16);
            tube(i%3?0x603829:0xd9b063,x,1.24+h*.54,-.845,.132,.128,.018,18);
        }
        material(26);
        for(let i=0;i<13;i++){
            const dye=i%2?0xf9dfaa:cloth;
            const x=(i-6)*.363;
            const g=new T.PlaneGeometry(.365,2.4,16,24),pos=g.attributes.position;
            const hem=[];
            for(let k=0;k<pos.count;k++){
                const u=pos.getX(k),t=.5-pos.getY(k)/2.4;
                const f=Math.min(1,t*1.2),drop=Math.max(0,t*6-5);
                const crease=Math.sin(49*(x+u)+.67*f)+.44*Math.sin(84*u+4*t);
                const sag=.079*(1-((x+u)/2.39)**2);
                const y=3.15-.69*f-.124*Math.sin(f*Math.PI)-.009*crease-sag
                    -drop*(.182+.111*Math.sqrt(Math.max(0,1-(u/.183)**2)));
                const z=1.92*f-.98+drop*(.056+.021*crease+.028*Math.sin(i));
                pos.setXYZ(k,u,y,z);
                if(drop>.99)hem.push(new T.Vector3(u,y,z));
            }
            g.computeVertexNormals();part(g,dye,x,0,0);
            part(new T.TubeGeometry(new T.CatmullRomCurve3(hem),16,.007,5),0xd6ac6c,x,0,0);
        }
        for(let i=0;i<6;i++){
            const x=(i-2.5)*.594+.023*Math.sin(i*3),z=.53+.116*Math.cos(4*i);
            const basket=i%3===0?0xc38a51:0xad7339;
            material(24);
            tube(0x68401c,x,1.106,z,.19,.257,.131,24);
            for(let j=0;j<7;j++){
                const r=.196+j*.0107;
                part(new T.TorusGeometry(r,.012,5,30),j%2?basket:0xd09b64,x,1.05+.021*j,z,Math.PI/2);
            }
            for(let j=0;j<21;j++){
                const a=j*6.283/21;
                tube(0xdeae72,x+.231*Math.sin(a),1.11,z+.231*Math.cos(a),.007,.007,.137,5,
                    .47*Math.cos(a),0,-.47*Math.sin(a));
            }
            const fruit=[0xe99e27,0x87983a,0xb33522,0xde8e39,0x682738,0xc0ad4a][i];
            // Set each type in two nested rings, then break the symmetry
            // with irregular highlights, stalks, a dimple and a crown.
            const rings=i===4?[16,10,5,1]:[10,6,3,1];
            for(let j=0;j<rings.length;j++)for(let m=0;m<rings[j];m++){
                const a=m*6.283/rings[j]+i*2.7+j*.41;
                const radius=(i===4?.039:.056)*(.86+.18*random());
                const r=[.179,.112,.064,0][j];
                const px=x+r*Math.sin(a),pz=z+r*Math.cos(a);
                const y=1.18+(.061+.024*(i!==4))*j+.018*random();
                const pear=i===1||i===5;
                const tone=new T.Color().setHex(fruit,T.LinearSRGBColorSpace)
                    .multiplyScalar(.64+.55*random()).getHex(T.LinearSRGBColorSpace);
                const skin=new T.SphereGeometry(radius,12,8),p=skin.attributes.position;
                for(let l=0;l<p.count;l++){
                    const h=p.getY(l)/radius,f=pear?1-.34*h:1+.08*h;
                    const dimple=pear?0:.18*Math.max(0,h)**16;
                    p.setXYZ(l,p.getX(l)*f,radius*(h*(pear?1.32:1)-dimple),p.getZ(l)*f);
                }
                skin.computeVertexNormals();material(28);
                part(skin,tone,px,y,pz,.47*(random()-.5),0,.46*(random()-.5));
                if(i!==4){
                    material(24);
                    tube(0x53341c,px,y+radius*(pear?1.41:1.),pz,.004,.002,.033,5,.3,.2,.29);
                    if(m%3===0)oval(0x50762b,px+.024,y+radius*1.14,pz,.031,.004,.014,7,.2,a,.36);
                }
            }
        }
        // A two-pan balance suspended below the timber lintel.
        material(27);
        const mid=-1.24;
        tube(bronze,mid,2.199,.853,.009,.009,.42,8);
        part(new T.TorusGeometry(.051,.009,7,18),bronze,mid,1.975,.853);
        tube(0xc09244,mid,1.93,.853,.016,.013,.815,9,0,0,Math.PI/2-.063);
        for(const s of [-1,1]){
            const x=mid+s*.36,y=1.62+s*.023;
            for(let j=0;j<3;j++){
                const a=2.0944*j;
                const cord=new T.LineCurve3(new T.Vector3(x,y+.31,.853),new T.Vector3(x+.148*Math.sin(a),y,.853+.148*Math.cos(a)));
                part(new T.TubeGeometry(cord,2,.0038,5),0xb08042,0,0,0);
            }
            const pan=new T.LatheGeometry([[0,-.055],[.086,-.043],[.137,-.017],[.153,0],[.149,.009]]
                .map(p=>new T.Vector2(...p)),28);
            // The first lattice row collapses to a point on the rotation axis.
            // Keep the fan, omit the zero-area half of each first quad.
            const ids=pan.index.array;
            pan.setIndex(Array.from(ids).filter((_,i)=>i%24>=3));
            part(pan,0xcc9747,x,y,.853);
        }
        for(const s of [-1,1]){
            material(29);
            const x=s*2.43;
            tube(0xbd5f30,x,.41,.82,.127,.242,.62,14);
            tube(0xd28150,x,.82,.82,.242,.094,.21,14);
            tube(0xbf6536,x,1.01,.82,.095,.102,.19,14);
            tube(0x542619,x,1.127,.82,.135,.135,.056,14);
            for(const t of [-1,1])
                part(new T.TorusGeometry(.117,.025,6,14).scale(.7,1.39,1),0xbc5729,x+.174*t,.887,.82);
        }
        return;
    }
    if(kind==='standard'){
        material(27);
        tube(bronze,0,2.99,0,.06,.04,5.98);
        tube(bronze,0,5.71,0,.048,.048,1.67,10,0,0,Math.PI/2);
        oval(0xd9a845,0,6.11,0,.112,.166,.112);
        material(26);
        const g=new T.PlaneGeometry(1.34,2.36,20,16),pos=g.attributes.position;
        for(let k=0;k<pos.count;k++){
            const u=pos.getX(k),v=pos.getY(k);
            pos.setXYZ(k,u,v+.42*Math.abs(u)*Math.max(0,-v),.034*Math.cos(17*u)+.076*(1.18-v)*Math.sin(4*u+v));
        }
        g.computeVertexNormals();part(g,0xb51b12,0,4.52,.096);
        material(27);
        const ring=new T.TorusGeometry(.33,.034,7,24);
        part(ring,0xe9b243,0,4.69,.238);
        for(const s of [-1,1])box(0xedb950,0,4.63+.721*s,.23,1.28,.04,.019);
        return;
    }
    if(kind==='pavement'){
        material(23);box(0xcdaf8e,0,-.038,0,32,.398,56);
        for(const s of [-1,1]){
            box(0xe4caaa,s*13.2,.173,0,.51,.08,56);
            box(0x865547,s*12.7,.172,0,.28,.064,56);
            box(0x8e584a,s*11.88,.172,0,.16,.064,56);
        }
        return;
    }
    if(kind==='bay'){
        // Amphitheatre arcade. Build the bay once and instance it round
        // an ellipse. Openings extend through to the stepped cavea.
        for(let j=0;j<3;j++){
            const y=j*3.94;
            box(shade,-1.56,y+1.23,0,.94,2.68,1.7);
            box(lime,-1.56,y+2.18,0,1.15,.22,1.84);
            arch(0,y+2.17,0,1.08,1.64,.327);
            column(-1.56,.86,y+.16,3.37,.213);
            box(lime,0,y+3.717,0,3.22,.516,1.82);
            box(marble,0,y+3.956,.09,3.28,.133,2.04);
        }
        box(lime,0,12.53,0,3.22,1.15,1.58);
        box(marble,0,13.18,0,3.28,.24,1.92);
        box(dark,0,12.55,.796,.47,.59,.041);
        for(let i=0;i<13;i++)box(shade,0,9.78-i*.633,-1.2-i*.54,3.18,.71,.67);
        return;
    }
    if(kind==='temple'){
        for(let j=0;j<9;j++)box(j%2?lime:0xd5c4a4,0,j*.184,1.5-j*.19,13.3-.17*j,.236,19-j*.26);
        for(let i=0;i<6;i++)for(let j=0;j<7;j++){
            if(j&&j<6&&i>0&&i<5)continue;
            column((i-2.5)*2.12,6.93-j*2.33,1.55,6.4,.386);
        }
        material(22);box(0xdebd93,0,4.44,-1.9,8.48,6.62,9.43);
        material(24);box(dark,0,4.23,2.89,3.18,5.34,.26);
        material(27);
        for(const s of [-1,1])for(let i=0;i<4;i++)box(bronze,s*.77,2.31+i*1.25,3.047,1.19,1.06,.08);
        material(20);
        box(lime,0,8.13,0,11.95,.49,15.46);
        box(red,0,8.55,0,12.07,.42,15.52);
        box(marble,0,8.86,0,12.41,.2,15.72);
        for(let i=-12;i<=12;i++)box(lime,i*.488,8.75,7.86,.239,.23,.29);
        // Gilt studs and recessed panels on the architrave, with a bronze
        // sun disc on the pediment. All face the entrance along local +Z.
        material(27);
        for(let i=-5;i<=5;i++){
            box(0xb78a44,i*1.059,8.5,7.786,.842,.263,.071);
            box(red,i*1.059,8.5,7.831,.738,.179,.045);
            oval(0xe4b560,i*1.059,8.5,7.872,.068,.068,.043);
        }
        oval(bronze,0,9.78,7.706,.835,.835,.153);
        oval(0xddac57,0,9.78,7.83,.493,.493,.128);
        for(let j=0;j<16;j++){
            const a=j*Math.PI/8;
            box(0xd6ac60,.65*Math.sin(a),9.78+.65*Math.cos(a),7.869,.048,.246,.05,0,0,-a);
        }
        for(const s of [-1,1]){
            for(let i=0;i<4;i++){
                const y=2.31+i*1.25;
                box(0x563520,s*.77,y,3.102,1.02,.909,.063);
                oval(0xe4b560,s*.77,y,3.145,.135,.135,.084);
            }
        }
        material(20);
        const pediment=new T.Shape();
        pediment.moveTo(-6,0);pediment.lineTo(6,0);pediment.lineTo(0,2.29);pediment.closePath();
        part(new T.ExtrudeGeometry(pediment,{depth:15.38,bevelEnabled:false}),shade,0,8.9,-7.69);
        for(const s of [-1,1]){
            material(21);box(tile,s*3.13,10.18,0,6.84,.24,16.14,0,0,-s*.363);
            material(20);box(marble,s*3.13,10.11,8.04,6.91,.29,.26,0,0,-s*.363);
            for(let i=1;i<6;i++)oval(lime,s*.69*i,9.77-i*.088,7.73,.27,.68-.078*i,.19,9);
        }
        oval(marble,0,9.91,7.77,.57,.79,.25,13);
        return;
    }
    if(kind==='bath'){
        material(22);tube(brick,0,3.2,0,7.51,7.51,6.72,36);
        material(20);
        for(const y of [.13,4.1,6.39])tube(lime,0,y,0,7.77,7.78,.42,36);
        oval(0x498379,0,6.5,0,7.39,4.67,7.39,34);
        material(27);tube(bronze,0,11.14,0,1.09,1,.29,20);material(20);
        for(let i=-3;i<=3;i++)column(i*2.04,9.1,.04,5.56,.358);
        box(lime,0,5.83,8.2,13.8,.56,4.05);roof(0,6.21,8.13,14.18,4.37,.35);
        for(let i=-2;i<=2;i++)box(dark,i*2.1,1.95,7.48,1.39,3.89,.32);
        return;
    }
    if(kind==='column'){
        for(let i=0;i<3;i++)box(shade,0,.19+i*.29,0,3.43-i*.52,.31,3.43-i*.52);
        column(0,0,.91,9.41,.62);
        material(27);tube(bronze,0,10.91,0,.43,.251,1.31,9);
        oval(bronze,0,11.68,0,.2,.24,.209);
        return;
    }
    // Insula with arcaded shopfronts and a shaded upper loggia.
    const villa=kind==='domus',levels=villa?2:3;
    const top=levels*2.78;
    material(22);box(villa?0xebc99a:0xd8ad7b,0,top*.5-.17,-.63,9.46,top+.35,6.03);
    box(villa?red:brick,0,.54,2.39,9.46,1.28,.09);
    material(20);
    for(let i=-2;i<=2;i++){
        const x=i*2.18;
        column(x,4.08,.08,2.72,.161);
        if(!villa)column(x,3.92,3.04,2.52,.126);
        if(i===2)continue;
        const u=x+1.09;
        for(let j=0;j<levels;j++){
            const y=1.16+j*2.78;
            material(24);
            box(dark,u,y,2.485,j?1.08:1.75,j?1.35:2.28,.16);
            for(let k=0;k<4;k++)box(j?0x643a22:0x4c301e,u+(k-1.5)*(j?.22:.39),y,2.581,j?.196:.36,j?1.25:2.18,.046);
            material(20);box(lime,u,y+(j?.74:1.21),2.59,j?1.32:1.94,.165,.29);
            if(j)box(lime,u,y-.74,2.63,1.37,.114,.31);
        }
        if(!villa)box(brick,u,3.37,4.02,2.2,.68,.26);
        else box(i%2?red:lime,u,2.72,4.36,2.18,.09,1.64,.31);
    }
    box(lime,0,2.91,3.43,9.66,.35,1.94);
    if(!villa)box(shade,0,5.69,3.47,9.68,.37,1.97);
    box(marble,0,top,0,9.78,.31,7.57);
    roof(0,top+.19,.12,10.06,8.18,.346);
}
