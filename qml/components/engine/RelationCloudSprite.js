// Joint-local Gaussian rings and the astronomer's connected skin share
// one pose and vertex deformation. +X faces forward and Y measures metres.
// Wizard has a separate rear view. For the other sheets the rear uses
// the garment colour, never a second face. Depth is an anatomical prior.
import {wardrobe,residentFace} from './RelationCloudCitizen.js';
import {surfaceShader} from './RelationCloudFoliage.js';
import {deckFrame} from './RelationCloudSurf.js';
import {astronomerSkin,astronomerLevel,eyelids,skinInputs,skinLighting,skinFragment} from './RelationCloudAstronomer.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';

export function pointFigure(image,id,step){
    const work=buildFigure(image,id,step);
    let slice;
    do{slice=work.next();}while(!slice.done);
    return slice.value;
}

// Each suspended build owns just one preallocated buffer. Yield between
// rings so a new face at conversational distance cannot stall the pilot.
function* buildFigure(image,id,step){
    let rings=0;
    const {width:n,height=n,data}=image,wizard=id===72,side=wizard?2:4;
    const left=wizard?0:(id%4)/4,top=wizard?0:Math.floor(id%8/4)*.5;
    const U=u=>left+u/side,V=v=>top+v/(wizard?1:2);
    function texel(u,v){
        return (Math.floor(height*V(v))*n+Math.floor(n*U(u)))*4;
    }
    const bg=texel(.04,.055);
    function body(u,v){
        const i=texel(u,v);
        if(wizard)return Math.max(data[i],data[i+1],data[i+2])>10;
        const sky=v>.49?texel(.048,v):bg;
        const r=data[i]-data[sky],g=data[i+1]-data[sky+1],b=data[i+2]-data[sky+2];
        return Math.max(Math.abs(r-b),Math.abs(g-b))>13||r+g+b< -81||r+g+b>83;
    }
    // Register the arm centre and boot soles independently on each sheet.
    let shoulder=.32,feet=.86,weight=0,moment=0;
    for(let i=40;i<100;i++){
        const v=i/240;
        let fill=0;
        for(let j=0;j<20;j++)if(body(.055+.012*j,v)&&body(.945-.012*j,v))fill++;
        if(fill>5){weight+=fill*fill;moment+=v*fill*fill;}
    }
    if(weight)shoulder=moment/weight;
    for(let i=230;i>167;i--){
        const v=i/240;
        let fill=0;
        for(let j=0;j<45;j++)if(body(.27+.01*j,v))fill++;
        if(fill>=5){feet=v;break;}
    }
    const sm=T.MathUtils.smoothstep,clamp=T.MathUtils.clamp;
    if(wizard){shoulder=.267;feet=.945;}
    const rise=(feet-shoulder)/1.33,centre=wizard?.53:.5;
    const stride=15;
    // Keep an interleaved buffer, including the second joint, its weight,
    // and the two local texture derivatives used by the point shader.
    let cloud=new Float32Array(stride*Math.ceil((wizard?5.07:id===53?3.11:2.55)/(step*step))),used=0;
    function emit(x,y,z,u,v,joint,nx,ny,nz,material,spacing,other,blend,du,dv){
        if(used===cloud.length){
            const more=new Float32Array(cloud.length*2);more.set(cloud);cloud=more;
        }
        cloud[used++]=x;cloud[used++]=y;cloud[used++]=z;cloud[used++]=U(u);cloud[used++]=V(v);
        cloud[used++]=joint;cloud[used++]=spacing;cloud[used++]=nx;cloud[used++]=ny;cloud[used++]=nz;
        cloud[used++]=material;cloud[used++]=other;cloud[used++]=blend;
        cloud[used++]=du/side;cloud[used++]=dv/(wizard?1:2);
    }
    // The tunic follows the torso inside a separate hanging mantle.
    // Columns are height,
    // half-width, depth, then front and rear half-widths on the sheet.
    const cloak=[[.335,.225,.134,.218,.2],[.62,.206,.137,.188,.18],
        [.84,.189,.149,.174,.16],[.955,.178,.137,.152,.153],
        [1.061,.144,.123,.128,.13],[1.086,.16,.135,.134,.13],[1.136,.16,.135,.133,.13],
        [1.172,.163,.144,.129,.15],[1.26,.196,.16,.157,.169],
        [1.337,.221,.147,.173,.182],[1.392,.18,.133,.14,.164],[1.465,.094,.1,.093,.11]];
    // Distances from the skull axis to the temple, forehead and nape.
    // The concavity below the chin and the eyebrow ridge matter in profile.
    const skull=[[1.375,.084,.085,.097],[1.443,.076,.064,.115],
        [1.476,.082,.084,.116],[1.499,.088,.113,.121],[1.534,.096,.117,.127],
        [1.561,.103,.119,.13],[1.596,.102,.107,.132],[1.62,.104,.116,.13],
        [1.663,.099,.102,.121],[1.695,.081,.076,.103],[1.723,.042,.035,.063],
        [1.733,.007,.002,.013]];
    function profile(knots,y,out){
        let j=1;while(j<knots.length-1&&knots[j][0]<y)j++;
        const p=knots[j-1],q=knots[j],t=clamp((y-p[0])/(q[0]-p[0]),0,1);
        for(let i=1;i<q.length;i++)out[i-1]=p[i]+(q[i]-p[i])*t;
    }
    const form=[],pair=[-1,1],single=[0],hem=[0,-1,1];
    const sample=(u,v,focus)=>{
        if(body(u,v))return u;
        const dir=focus>u?1:-1;
        for(let i=1;i<=16;i++){
            const du=.004*i*dir;
            if(body(u+du,v))return u+du;
            if(body(u-du,v))return u-du;
        }
        return focus;
    };
    // Trace each costume on the sheet. Hands in the horizontal pose are
    // separate below. Never let their span change the width of the chest.
    for(let y=.004,dy;y<(wizard?1.71:id===53?1.733:2.06);y+=dy){
        if(++rings%6===0)yield;
        const head=y>1.438,spacing=step*(step<.009&&head?.68:1);
        dy=spacing;
        const v=feet-y*rise;
        if((id===53||wizard)&&y>=1.38){
            profile(skull,y,form);
            const [brow,fore,nape]=form;
            const hood=sm(1.59-y,0,.2);
            const count=Math.max(10,Math.ceil(Math.PI*(brow+nape+.035*hood)/spacing));
            const nose=.021*Math.exp(-((y-1.566)**2)/.00048);
            for(let k=0;k<count;k++){
                const phi=2*Math.PI*k/count,c=Math.cos(phi),s=Math.sin(phi);
                const fringe=1-sm(c,.28,.7);
                const curl=wizard?.004*Math.sin(19*phi+2.6*Math.sin(43*y)):.002*Math.cos(12*phi-y*18);
                const fall=hood*(wizard?.021:.014)+curl;
                let z=(brow+fall*fringe)*s;
                const ridge=c>0?nose*c**38:0;
                const x=c*(c>0?fore:nape+fringe*fall*.5)+ridge;
                const u=centre-(wizard?.51:.59)*z;
                emit(x,y,z,sample(u,v,centre),v,2,c,Math.max(0,y-1.65)*10,s,
                    4,spacing,1,1-sm(y,1.38,1.5),-.53,-rise);
            }
            if(y>=1.448)continue;
        }
        if(v<=.012||v>=.988)continue;
        const limbs=wizard?y<.354:y<.68&&!body(centre,v);
        let u0=1,u1=0,radius,depth,front,back;
        if(wizard&&!limbs){
            profile(cloak,y,form);[radius,depth,front,back]=form;
        }else if(!limbs){
            const limit=head?.147:.20-.069*sm(y,1.1,1.234);
            for(let k=-48;k<=48;k++){
                const u=centre+limit*k/48;
                if(body(u,v)){u0=Math.min(u0,u);u1=Math.max(u1,u);}
            }
            if(u1<=u0)continue;
            front=back=(u1-u0)*.47;
            const shoulderCap=.218-.137*sm(y,1.315,1.452);
            const skull=.075+.025*sm(y,1.435,1.53)+.011*sm(y,1.57,1.64);
            radius=Math.min(front*1.54,head?skull:y>1.2?shoulderCap:.259);
            depth=head?Math.min(.12,radius*1.16):Math.min(.154,radius*.79);
        }
        // The Roman galea has a solid brass brow, a domed crown and
        // swept neck guard. Its frontal photograph has no rear pixels.
        const helmet=id===29&&y>=1.466;
        const dome=helmet&&y>=1.594;
        const h=dome?clamp((y-1.602)/.096,0,.998):0;
        if(dome){
            radius=.106*Math.sqrt(1-h*h)+.008*(1-sm(y,1.598,1.613));
            depth=radius*1.12;
        }
        for(const sign of limbs?pair:wizard&&y<.56?hem:single){
            const toe=sign?sm(.139-y,0,.074):0;
            const z0=sign*(wizard?.134:.103+.025*sm(.59-y,0,.49));
            let u=sign?centre-sign*(wizard?.119:.116+.056*sm(.56-y,0,.55)):wizard?centre:(u0+u1)/2;
            let shin=.036;
            if(sign&&!wizard){
                // Follow the actual leg on the sheet. Ankles can be much
                // farther apart than the knees in the source T pose.
                let min=1,max=0;
                for(let k=2;k<82;k++){
                    const q=centre-sign*k/256;
                    if(body(q,v)){min=Math.min(min,q);max=Math.max(max,q);}
                }
                if(min>=max)continue;
                u=.5*(min+max);shin=Math.min(.056,.41*(max-min));
            }
            const r=sign?.054+.012*toe+.009*sm(y,.18,.43):radius;
            const a=sign?.065+.063*toe+.012*sm(y,.13,.32):depth;
            const count=Math.max(9,Math.ceil(Math.PI*(r+a)/spacing));
            const face=head&&y<1.676;
            const nose=.022*Math.exp(-((y-(id===5?1.561:1.534))**2)/.00061);
            for(let i=0;i<count;i++){
                const angle=2*Math.PI*i/count,c=Math.cos(angle),s=Math.sin(angle);
                const rear=c<0;
                const span=sign?shin:rear?back:front;
                const mid=rear&&wizard?1.488+sign*.126:u;
                let su=mid+(rear&&wizard?1:-1)*s*span,sv=v;
                if(wizard&&sign&&y>.328)sv=.778-.023*sm(y,.328,.56);
                if(!wizard&&rear&&face)su=u-(u1-u0)*(.39+.045*Math.abs(s))*Math.sign(s||1);
                su=sample(su,sv,mid);
                const fold=head||sign?0:(.003+(wizard?.015:.005)*sm(.97-y,0,.56))*Math.cos(14*angle+3*y);
                let z=z0+(r+fold)*s;
                let x=(a+fold)*c+.059*toe+(c>0?nose*c**30:0);
                if(wizard&&!sign){
                    // Leather pouch hangs over the left hip, off the waist.
                    const pouch=sm(z,.016,.063)*(1-sm(z,.142,.19))*sm(y,.838,.898)*(1-sm(y,1.04,1.12));
                    x+=.075*pouch*sm(c,.18,.59);
                }
                let metal=0;
                if(helmet){
                    const neck=(1-sm(y,1.466,1.523))*sm(-c,.03,.87);
                    const edge=.34-.23*sm(y,1.5,1.555)+.09*sm(y,1.575,1.594);
                    if(dome||c<edge){
                        const flare=.034*neck;
                        if(!dome){
                            const lobe=.009*sm(c,-.35,0)*(1-sm(c,.07,.29));
                            z=(.098+.32*flare+lobe)*s;
                            x=(.113+flare)*c;
                        }
                        const seam=Math.abs(Math.sin(angle*5));
                        const rivet=seam<.18&&Math.abs(y-1.602)<.004;
                        metal=(rivet||y<1.471||y>1.592&&y<1.597||y>1.606&&y<1.611||
                            y>1.677||!dome&&edge-c<.04)?3:2;
                        // Sample worn metal from the actual helmet. Avoid
                        // stretching the eyes or chin onto the neck plates.
                        su=.505-.036*Math.sin(angle*2);
                        sv=(dome&&y>1.61?99-5*h:100+2*Math.cos(angle*3+52*y))/627;
                    }
                }
                let node=0,other=0,blend=0;
                if(y>1.37){node=2;other=1;blend=1-sm(y,1.37,1.51);}
                else if(y>.896){node=1;blend=1-sm(y,.896,1.04);}
                else if(sign){
                    node=sign<0?8:10;other=node-1;blend=sm(y,.438,.571);
                }else{
                    node=z<0?7:9;other=z<0?9:7;
                    blend=.5*(1-sm(Math.abs(z),0,.105));
                    if(y>.75){other=0;blend=sm(y,.75,.896);}
                }
                const radial=dome?Math.sqrt(1-h*h):1;
                const skirt=wizard&&!sign&&y<.91;
                emit(x,y,z,su,sv,node,c*radial,dome?h:.062,s*radial,skirt?11:metal||(face?1:0),spacing,other,blend,
                    (rear&&wizard?1:-1)*span/r,-rise);
            }
        }
    }
    if(id===53){
        // Drape the two hems forward of the ears. Keep the rear of
        // the hood over the neck, clear of the face on a turn.
        for(let y=1.327;y<=1.729;y+=step){
            if(++rings%6===0)yield;
            const fall=sm(1.63-y,0,.305),top=sm(y,1.623,1.75);
            const r=.102+.044*fall-.07*top;
            const count=Math.ceil(.66/step);
            for(let k=0;k<=count;k++){
                const t=k/count,phi=(t-.5)*4.34,c=Math.cos(phi),s=Math.sin(phi);
                const z=s*(r+.006*Math.cos(21*phi));
                const x=-c*(.14+.027*fall-.067*top)-.006-.021*fall;
                emit(x,y,z,.5-.58*z,.14+(.172-(y-1.38)*.44),2,-c,.1,s,10,step,1,1-sm(y,1.36,1.53),.45,-.4);
            }
        }
    }
    if(wizard){
        // The rear photograph supplies the mantle. Its scalloped bottom
        // hangs outside both legs and does not rotate around either knee.
        const clothStep=step*1.14;
        for(let drop=0;drop<=1.075;drop+=clothStep){
            if(++rings%6===0)yield;
            const f=drop/1.075,w=.176+.074*sm(f,0,.14)+.087*f*f;
            const count=Math.ceil(3.21*w/clothStep);
            for(let k=0;k<=count;k++){
                const a=(k/count-.5)*3.21,s=Math.sin(a),c=Math.cos(a);
                const fold=(.007+.017*f)*Math.cos(14*a+.57*Math.sin(6*f+a));
                const x=-.053-(.10+.111*f+.074*f*f+fold)*c;
                const z=s*(w+fold),y=1.417-drop+.052*f*s*s+.009*f*Math.cos(8*a);
                const v=.23+.53*f-.018*f*s*s;
                const u=1.496+s*(.135+.109*f);
                emit(x,y,z,sample(u,v,1.496),v,1,-c,.08,s,6,clothStep,0,sm(f,.2,.53),.68,-.49);
            }
        }
        // Whiskers project in front of the chest and narrow to a plait.
        const beard=[[1.24,.006,.007,.176],[1.27,.019,.016,.18],
            [1.32,.014,.013,.182],[1.384,.024,.021,.168],
            [1.432,.046,.039,.137],[1.476,.066,.059,.105],
            [1.516,.074,.044,.094],[1.536,.062,.015,.11]];
        const hairStep=step*(step<.009?.72:1);
        for(let y=1.24;y<1.536;y+=hairStep){
            if(++rings%6===0)yield;
            profile(beard,y,form);
            const [r,d,mid]=form,count=Math.max(9,Math.ceil(Math.PI*(r+d)/hairStep));
            for(let k=0;k<count;k++){
                const phi=2*Math.PI*k/count,c=Math.cos(phi),s=Math.sin(phi);
                const plait=.0026*Math.cos(3*phi+154*y),z=s*(r+plait);
                emit(mid+c*(d+plait),y,z,.536-z*.58,.156+(1.54-y)*.5,2,c,-.15,s,
                    5,hairStep,1,1-sm(y,1.32,1.5),-.58,-.5);
            }
        }
        // Separate locks with curved ends overlap the fastening and shoulders.
        for(const sign of pair)for(let band=0;band<7;band++){
            const len=.223+.018*band+.029*Math.sin(12*band+sign);
            for(let t=0;t<len;t+=step){
                if(++rings%6===0)yield;
                const a=1.37+.273*band+.118*Math.sin(45*t+band);
                const radius=(.018+.016*sm(t,0,.078))*(1-sm(t/len,.55,1))+.001;
                const dx=(.087+.088*t/len)*Math.cos(a)-.032*t/len;
                const dz=(.082+.052*t/len)*Math.sin(a);
                const count=Math.max(6,Math.ceil(2*Math.PI*radius/step));
                for(let k=0;k<count;k++){
                    const c=Math.cos(k*2*Math.PI/count),s=Math.sin(k*2*Math.PI/count);
                    emit(dx+radius*c,1.659-t,sign*(dz+radius*s),1.49+sign*(.09+.018*s),.19+.23*t,
                        2,c,-.1,sign*s,9,step,1,sm(t,.11,.29),.46,-.28);
                }
            }
        }
        // Sweep the felt around the bend instead of stacking discs above
        // the eyes. Each section carries the corresponding front/back UV.
        const brim=[[.073,1.671],[.133,1.674],[.185,1.68],[.206,1.694],
            [.209,1.703],[.198,1.709],[.158,1.708],[.103,1.704]];
        const tip=[[0,1.696,.108,398,117],[.014,1.749,.10,390,90],
            [.048,1.803,.082,368,66],[.115,1.83,.054,336,55],
            [.18,1.816,.034,311,63],[.227,1.773,.021,293,87],
            [.262,1.742,.011,278,108],[.282,1.749,.005,267,101]];
        const spacing=step*(step<.009?.75:1);
        for(let i=1;i<brim.length;i++){
            const [r0,y0]=brim[i-1],[r1,y1]=brim[i];
            const rows=Math.ceil(Math.hypot(r1-r0,y1-y0)/spacing);
            for(let j=0;j<rows;j++){
                if(++rings%6===0)yield;
                const t=j/rows,r=r0+(r1-r0)*t,y=y0+(y1-y0)*t;
                const count=Math.ceil(2*Math.PI*r/spacing);
                for(let k=0;k<count;k++){
                    const angle=k*2*Math.PI/count,c=Math.cos(angle),s=Math.sin(angle);
                    const h=y+.017*s-.012*Math.cos(2*angle)*r/.21;
                    const u=c>0?.524-.09*s*r/.21:1.482+.085*s*r/.21;
                    const v=c>0?.111+.016*s+.032*s*s-.012*(1-r/.21):.14-.013*c-.006*s;
                    emit(c*r*1.03,h-.016,s*r,sample(u,v,c>0?.53:1.482),v,2,.4*c,i<4?-.85:.85,.4*s,
                        i===4&&j<Math.ceil(.004/spacing)?3:0,spacing,2,0,c>0?-.47:.47,-.19);
                }
            }
        }
        for(let i=1;i<tip.length;i++){
            const p=tip[i-1],q=tip[i],dz=q[0]-p[0],dy=q[1]-p[1],length=Math.hypot(dz,dy);
            const rows=Math.ceil(length/spacing);
            const tangent=k=>{
                const a=tip[Math.max(0,k-1)],b=tip[Math.min(tip.length-1,k+1)];
                return Math.atan2(b[0]-a[0],b[1]-a[1]);
            };
            const first=tangent(i-1),turn=tangent(i)-first;
            for(let j=0;j<rows;j++){
                if(++rings%6===0)yield;
                const t=j/rows,phi=first+turn*t,r=p[2]+(q[2]-p[2])*t;
                const count=Math.max(8,Math.ceil(2*Math.PI*r/spacing));
                for(let k=0;k<count;k++){
                    const a=k*Math.PI*2/count,c=Math.cos(a),s=Math.sin(a);
                    const sy=-s*Math.sin(phi),sz=s*Math.cos(phi);
                    const y=p[1]+dy*t+r*sy,z=p[0]+dz*t+r*sz;
                    const u=(p[3]+(q[3]-p[3])*t-362*r*sz)/768;
                    const v=(p[4]+(q[4]-p[4])*t-329*r*sy)/1024;
                    const mid=c>0?u:2-u;
                    emit(c*r-.29*z,y-.023,z,sample(mid,v,c>0?.51:1.49),v,2,c,sy,sz,0,spacing,2,0,c>0?-.52:.52,-.4);
                }
            }
        }
    }
    // Rounded shoulder, bicep, elbow, forearm, cuff, wrist and palm.
    const arm=[[-.081,.011],[-.065,.056],[-.027,.085],[.038,.093],[.12,.084],
        [.201,.077],[.274,.064],[.317,.059],[.364,.063],[.454,.051],
        [.527,.038],[.57,.034],[.609,.042],[.65,.037],[.697,.026],[.72,.006]];
    for(const sign of pair)for(let t=-.081,dy;t<(wizard?.568:.721);t+=dy){
        if(++rings%6===0)yield;
        const hand=t>.56;
        dy=step*(hand&&step<.009?.76:1);
        profile(arm,t,form);
        const r=form[0]*(wizard?1+.13*sm(t,.156,.224)*(1-sm(t,.27,.31)):1-.14*sm(t,.09,.21));
        const u=(wizard?.508:.5)-sign*(.134+.471*t);
        const count=Math.max(9,Math.ceil(2*Math.PI*r/dy));
        const mid=wizard?.27-.015*sm(t,.25,.55):shoulder;
        const upper=sign<0?3:5;
        let lo=1,hi=0;
        for(let j=-38;j<=38;j++){
            const v=mid+.002*j;
            if(body(u,v)){lo=Math.min(lo,v);hi=Math.max(hi,v);}
        }
        if(hi<=lo){lo=mid-.009;hi=mid+.009;}
        const spread=.43*(hi-lo);
        for(let k=0;k<count;k++){
            const theta=k*Math.PI*2/count,c=Math.cos(theta),s=Math.sin(theta);
            const v=.5*(lo+hi)+s*spread;
            const rear=c<0&&wizard,su=rear?2-u:u;
            const fingers=hand?sm(t,.577,.624):0;
            const z=sign*(.198+.058*sm(t,-.072,.53)+s*r*(1-.39*fingers));
            const x=c*r*(hand?1.12:1)+.007*Math.sin(6*t);
            const shoulderBlend=1-sm(t,-.084,.022);
            const grip=fingers*.008*Math.cos(c*12);
            emit(x,1.33-t+grip,z,su,v,upper,c,-.07,sign*s,wizard&&t>.304?7:hand?1:0,dy,
                shoulderBlend>0?1:upper+1,shoulderBlend||sm(t,.253,.378),
                (rear?-1:1)*sign*.471,sign*spread/r);
        }
    }
    // The wrist stays skinned. For glove points the two spare texture
    // derivatives store the grip pose in the broom's saddle coordinates.
    // Z spans the bar in both poses. Fingers wrap a 23 mm handle.
    if(wizard)for(const sign of pair){
        const joint=sign<0?4:6,pitch=Math.min(.012,step*.94);
        for(let finger=-1;finger<=4;finger++){
            const palm=finger<0,thumb=finger===4;
            const length=palm?.094:thumb?.074:[.075,.083,.079,.066][finger];
            const rows=Math.max(6,Math.ceil(length/pitch));
            for(let j=0;j<=rows;j++){
                if(++rings%6===0)yield;
                const t=j/rows,round=Math.sqrt(1-sm(t,.78,1)*.99);
                const width=palm?.041*sm(.98-t*.74,0,.36):thumb?.013:.0105;
                const depth=palm?.027:thumb?.012:.0106;
                const count=Math.max(8,Math.ceil(Math.PI*(width+depth)/pitch));
                for(let k=0;k<count;k++){
                    const c=Math.cos(k*2*Math.PI/count),s=Math.sin(k*2*Math.PI/count);
                    const lane=palm?0:thumb?-.043:(finger-1.5)*.021;
                    const z=sign*(.248+lane+width*s*round);
                    const x=(palm?0:thumb?.021:-.021*t*t)+c*depth*round;
                    const y=(palm?.782:thumb?.751:.708)-length*t;
                    // Wrap the heel of the glove around the near side of the
                    // 23 mm bar. A straight loft cuts through its centre.
                    const a=palm?-2.49+2.01*t:thumb?-1.31-1.58*t:-.48+3.98*t;
                    const radius=palm?.041+.049*(1-t)**2+c*.017*round:.035+c*depth*round;
                    const gx=.315+Math.sin(a)*radius,gy=1.341+Math.cos(a)*radius;
                    emit(x,y,z,.508-sign*(.4+.044*t),.254+.008*s,joint,c,-.15,sign*s,8,
                        Math.max(.0026,pitch),joint,0,gx*side,gy);
                }
            }
        }
    }
    const g=new T.BufferGeometry(),buf=new T.InterleavedBuffer(
        used<cloud.length*.72?cloud.slice(0,used):cloud.subarray(0,used),stride);
    for(const [name,start,count] of [['position',0,3],['partInfo',3,4],['surface',7,4],['binding',11,4]])
        g.setAttribute(name,new T.InterleavedBufferAttribute(buf,count,start));
    g.boundingSphere=new T.Sphere(new T.Vector3(0,1,0),1.43);
    return g;
}

// All poses use the same parent indices, local pivots and metre scale.
// Matrices are relative to the bind pose, not to the current camera.
const parents=[-1,0,1,1,3,1,5,0,7,0,9];
const pivots=[[0,.91],[0,.91],[0,1.441],[0,1.33],[0,1.012],[0,1.33],[0,1.012],
    [0,.91],[0,.506],[0,.91],[0,.506]];
const temp=new T.Matrix4(),local=new T.Matrix4();
export function poseFigure(joints,gait,clock,mode){
    const [stride,speed,wave]=gait;
    const beat=Math.sin(stride)*Math.min(1,speed),seated=mode==='broom'||wave===-4;
    const jump=wave<0&&wave> -2?-wave:0;
    for(let i=0;i<11;i++){
        const [x,y]=pivots[i],sgn=i===3||i===4||i===7||i===8?-1:1;
        const swing=beat*sgn;
        let a=0;
        if(i===0){
            joints[i].makeTranslation(0,seated?(mode==='broom'?0:.214):.027*Math.abs(beat)+.004*Math.sin(2.4*clock),0);
            continue;
        }
        if(i===1)a=seated?(mode==='broom'?.28:-.24):-.043*speed;
        if(i===2)a=seated?(mode==='broom'?-.24:.22):.027*Math.sin(clock*1.4);
        if(i===3||i===5)a=seated?(mode==='broom'?.54:.71):-.33*swing+.07+jump*.69+(sgn>0?Math.max(0,wave)*1.44:0);
        if(i===4||i===6)a=seated?(mode==='broom'?1.64:1.46):.21+.17*speed+(sgn>0?Math.max(0,wave)*(.79+.23*Math.sin(clock*6)):0);
        if(i===7||i===9)a=seated?(mode==='broom'?1.59:1.4):.38*swing+.11*speed+jump*(sgn>0?.89:.39);
        if(i===8||i===10)a=seated?(mode==='broom'?-1.75:-1.57):-.59*Math.max(0,Math.cos(stride)*sgn)*speed-.64*jump;
        const spread=i===7||i===9?sgn*(mode==='broom'?.064:seated?.045:0):0;
        const resting=mode==='merlin'&&!seated&&!jump;
        if(resting){
            if(i===1)a+=.012*Math.sin(1.81*clock);
            if(i===3||i===5)a+=-.16+.04*sgn+.026*Math.sin(clock*1.81+.7*sgn);
            if(i===4||i===6)a+=.044-.038*sgn;
        }
        local.makeTranslation(x,y,spread).multiply(temp.makeRotationZ(a));
        if(resting&&i===2)local.multiply(temp.makeRotationY(.058*Math.sin(.82*clock)));
        local.multiply(temp.makeTranslation(-x,-y,0));
        joints[i].multiplyMatrices(joints[parents[i]],local);
    }
}

const finishVaryings=`
    varying vec4 localScale;
    varying vec3 dxSkin,dySkin;
    varying float finish;
`;
const rig=deckFrame+`
    uniform mat4 joints[11];
    uniform float seaLevel;
    uniform vec3 solarVector,hullPose,hullAnchor;
    uniform mat3 hullBasis;
    uniform vec2 pilotAttitude;
    uniform float action,projectionScale,clockS;
    attribute vec4 partInfo,surface,binding;
    void main(){
        mat4 pose=joints[int(partInfo.z+.5)]*(1.-binding.y)+joints[int(binding.x+.5)]*binding.y;
        vec3 p=(pose*vec4(position,1.)).xyz;
        vec3 n=mat3(pose)*surface.xyz;
`;
const pointInputs=finishVaryings+`
    varying vec4 footprint;
    varying float sheen;
    varying vec2 tile;
    varying vec3 light;
    varying float cloth;
    varying vec2 slope;
`;
const deform=rig+`
        #ifdef ASTRONOMER
        if(surface.w==12.){
            vec3 lid=vec3(mix(position.xy,binding.zw,blink),position.z);
            lid.x+=.00185*blink*(1.-blink);
            p=(pose*vec4(lid,1.)).xyz;
        }
        // Same joint pose and clock in the colour, reflection and shadow passes.
        // Airflow moves only the loose lower locks, keeping the roots attached.
        if((partInfo.w==12.||partInfo.w==6.)&&position.x<.104){
            float loose=1.-smoothstep(1.315,1.549,position.y);
            float wind=(action== -5.||action== -4.)?.062:.005;
            p.x-=wind*loose*(.84+.16*sin(clockS*4.1+position.z*19.));
            p.z+=loose*.006*sin(clockS*2.9+position.y*22.);
        }
        #endif
        if(surface.w==6.){
            float loose=clamp((1.36-position.y)/1.02,0.,1.);
            float trail=action== -5.||action== -4.?1.:0.;
            float ripple=sin(clockS*3.1-9.*loose+position.z*8.);
            p.x-=loose*(.78*trail+.021*ripple);
            p.y+=loose*(.015*ripple+trail*(.765+.058*ripple));
        }
        if(surface.w==8.){
            if(action== -5.)p.xy=binding.zw;
            else p.z-=sign(p.z)*.018*(1.-smoothstep(.625,.718,position.y));
        }
        if(surface.w==11.&&action== -5.){
            // Cloth bends over the thighs and drops past the knees. Unlike
            // the two legs this is one continuous surface across the lap.
            float d=.91-position.y;
            float wrap=smoothstep(.307,.51,d);
            float r=1.56*(1.-wrap);
            vec3 lap=vec3(min(d,.4)+position.x*cos(r),.911-max(0.,d-.4)+position.x*sin(r),
                position.z*(1.+.26*smoothstep(0.,.39,d)));
            float weight=smoothstep(0.,.17,d);
            p=mix(p,lap,weight);
            n=mix(n,vec3(cos(r)*surface.x,sin(r)*surface.x,surface.z),weight);
        }
        if(action== -4.||action== -5.||action== -6.){
            float b=pilotAttitude.x,a=pilotAttitude.y;
            mat2 roll=mat2(cos(b),sin(b),-sin(b),cos(b));
            mat2 pitch=mat2(cos(a),sin(a),-sin(a),cos(a));
            p.y-=.97;p.yz=roll*p.yz;p.xy=pitch*p.xy;p.y+=.97;
            n.yz=roll*n.yz;n.xy=pitch*n.xy;
        }
        vec3 world=(modelMatrix*vec4(p,1.)).xyz;
        n=normalize(mat3(modelMatrix)*n);
        if(action== -3.){
            mat3 tilt=hullBasis*deckAttitude(hullPose)*transpose(hullBasis);
            world=hullAnchor+tilt*(world-hullAnchor)+hullBasis[1]*hullPose.y;
            n=tilt*n;
        }
        vec4 v=viewMatrix*vec4(world,1.);
        gl_Position=projectionMatrix*v;
`;
const vertexShader=pointInputs+deform+`
        float px=partInfo.w*projectionScale*projectionMatrix[1][1]*length(modelMatrix[0].xyz)/max(.03,-v.z);
        bool casting=projectionMatrix[3][3]>0.;
        if(casting){
            gl_PointSize=1.35;
            return;
        }
        vec3 eye=normalize(cameraPosition-world);
        // Keep grazing splats and both faces of the brim. Opaque trunk
        // and limb rings need no shading on the far side.
        if(position.y<1.63&&surface.w!=6.&&surface.w<8.&&dot(n,eye)<-.32){
            gl_Position=vec4(0.,0.,2.,1.);gl_PointSize=1.;return;
        }
        // The outer folds and the toe bend stretch the sample grid most.
        // Overlap there while keeping the face and its detail unexpanded.
        float stretch=surface.w==6.?1.22:position.y<.15?1.26:surface.w==11.?1.12:1.;
        gl_PointSize=clamp(3.362*px*stretch,2.296,78.72);
        tile=partInfo.xy;
        // Project a flattened Gaussian tangent to the reconstructed
        // skin. The minor axis stays finite along a silhouette.
        slope=(mat3(viewMatrix)*n).xy;
        mat3 basis=mat3(modelViewMatrix)*mat3(pose);
        vec2 across=normalize(basis[2]).xy,along=normalize(basis[1]).xy;
        bool sleeve=partInfo.z==3.||partInfo.z==5.;
        footprint=surface.w==8.?vec4(0.):vec4((sleeve?along:across)*binding.z,(sleeve?across:along)*binding.w)
            *(partInfo.w*gl_PointSize/max(.1,px));
        vec3 up=normalize(modelMatrix[1].xyz);
        float day=smoothstep(-.19,.25,dot(up,solarVector));
        finish=surface.w;
        float scatter=max(0.,dot(-n,solarVector))*.14*float(finish==1.);
        float sun=max(0.,.14+.86*dot(n,solarVector));
        float edge=pow(1.-abs(dot(n,eye)),3.);
        vec3 local=world-vec3(0.,seaLevel,0.);
        float shade=canopyShade(local);
        sheen=pow(max(0.,dot(n,normalize(solarVector+eye))),24.)*day*shade;
        light=mix(vec3(.24,.27,.39),vec3(.62,.69,.79),day)
            +vec3(1.34,1.13,.91)*(sun+scatter+edge*.43)*day*shade+vec3(.22,.15,.08);
        if(cityCentre.w>0.)light+=marketLight(local-cityCentre.xyz,up,n,day);
        cloth=float(finish==0.||finish==6.||finish==11.)*smoothstep(.06,.32,position.y);
        // Back-project the fragment footprint onto the bind pose. Fine
        // detail then moves with the skin, including at a UV seam.
        float pitch=partInfo.w/max(.01,px);
        localScale=vec4(position,pitch);
        mat3 skin=transpose(basis)*(gl_PointSize*pitch/max(.001,length(basis[1])));
        dxSkin=skin[0];dySkin=skin[1];
    }
`;
const fragmentShader=`
    ${finishVaryings}
    uniform mat4 projectionMatrix;
    uniform sampler2D portrait,closeup;
    uniform bool hasCloseup;
    uniform highp sampler2DArray faceAtlas;
    uniform float outfit;
    uniform vec3 dye;
    varying vec4 footprint;
    varying float sheen;
    varying vec2 tile;
    varying vec3 light;
    varying float cloth;
    varying vec2 slope;
    void main(){
        if(projectionMatrix[3][3]>0.){gl_FragColor=vec4(1.);return;}
        vec2 d=gl_PointCoord-.5;
        float tangent=dot(d*vec2(1.,-1.),slope);
        // Inverse Gaussian at the solid coverage threshold (opacity 0.59).
        if(dot(d,d)+.54*tangent*tangent>.2436)discard;
        vec2 p=d*vec2(1.,-1.);
        vec2 uv=tile+vec2(dot(p,footprint.xy),dot(p,footprint.zw));
        vec3 c=textureLod(portrait,uv,0.).rgb;
        vec3 q=localScale.xyz+dxSkin*p.x+dySkin*p.y;
        if((outfit==29.||outfit==5.)&&finish==1.&&q.x>.036&&textureSize(faceAtlas,0).x>1){
            // The T-pose has only a few dozen pixels between the ears.
            // Register the existing portrait by its pupils and chin, leaving
            // the helmet, cheek guards and hair on their original atlas.
            bool guard=outfit==29.;
            vec2 f=vec2(.259-2.03*q.z,.209+2.55*((guard?1.563:1.602)-q.y));
            float mask=(1.-smoothstep(guard?.092:.113,guard?.131:.146,abs(f.x-.259)))
                *smoothstep(.062,.134,f.y)*(1.-smoothstep(.416,.465,f.y));
            float lod=log2(max(1.,localScale.w*2330.));
            f=clamp(f,.006,.494);
            if(guard)f.y+=.49;
            c=mix(c,textureLod(faceAtlas,vec3(f,0.),lod).rgb,mask);
        }
        if(hasCloseup&&(finish==4.||finish==5.||finish==9.||finish==10.)){
            // Orthographic portrait pair, registered at the eyes. Sample
            // in the rest pose so looking round never moves the features.
            bool mage=outfit==72.;
            float scale=mage?2030.:2420.;
            float y=(mage?285.:328.)+(1.6-q.y)*scale;
            float u=(mage?416.:410.)-q.z*scale;
            float v=(mage?1150.:1122.)+q.x*scale;
            float side=finish==5.?0.:1.-smoothstep(-.032,.039,q.x-.14*abs(q.z));
            if(finish==9.){
                // Sweep a patch of hair from the side plate around the back.
                // A lock must not pick up a second eye, ear or eyeglass arm.
                v=1040.+820.*q.x+650.*(abs(q.z)-.103)+13.*sin(55.*q.y+17.*q.z);
                y=218.+1480.*(1.65-q.y)+74.*q.z;
                u=q.z>0.?clamp(u,104.,257.):clamp(u,577.,682.);
                side=1.-smoothstep(-.02,.05,q.x);
            }
            if(finish==10.){
                v=clamp(1015.+q.x*950.+178.*(q.y-1.6),918.,1088.);
                y=clamp(y,112.,925.);
                side=1.;
            }
            vec2 size=vec2(1536.,1024.);
            float lod=log2(max(1.,localScale.w*scale*.72));
            vec3 front=textureLod(closeup,vec2(clamp(u,92.,699.),y)/size,lod).rgb;
            vec3 profile=textureLod(closeup,vec2(clamp(v,839.,mage?1439.:1462.),y)/size,lod).rgb;
            vec3 face=mix(front,profile,side);
            c=mix(c,face,smoothstep(.022,.14,max(face.r,face.g)));
        }
        if(finish==7.||finish==8.){
            // Suppress pale background pixels at the glove edges.
            float leather=clamp(dot(c,vec3(.48,.4,.12)),.14,.42);
            if(finish==8.)leather=.21+.28*leather+.028*cos(173.*q.y+32.*q.z);
            c=leather*vec3(1.,.693,.472);
        }
        bool plated=finish==2.||finish==3.;
        if(plated){
            float band=sin(dot(localScale.xz,vec2(67.,-49.))+localScale.y*85.);
            float reflectance=.74+.49*dot(c,vec3(.3,.55,.15))+.105*band;
            c=(finish>2.5?vec3(.75,.51,.21):vec3(.47,.45,.43))*reflectance;
        }
        float metal=plated?1.:smoothstep(.04,.31,c.r-c.b)*smoothstep(.42,.88,c.r)*cloth;
        float detail=1.-smoothstep(.0012,.0048,localScale.w);
        if(detail>0.){
            vec3 cell=floor(q*318.);
            vec3 seed=fract(cell*vec3(.1031,.1030,.0973));
            seed+=dot(seed,seed.yzx+33.33);
            float grain=fract((seed.x+seed.y)*seed.z)-.5;
            float weave=sin(q.y*969.)*sin(dot(q.xz,vec2(711.,817.)));
            float fibre=cloth*(1.-metal);
            c*=1.+detail*(grain*(.113+.062*metal)+.079*fibre*weave);
        }
        vec3 colour=c*c*light*mix(vec3(1.),dye,cloth);
        gl_FragColor=vec4(colour+sheen*(.022+.43*metal)*c,1.);
    }
`;

// One pose per actor. Reuse an outfit's vertex buffer between all actors
// of that size. The palette and joint matrices are the only per-frame data.
const dyes=[[1,1,1],[1.13,.79,.74],[.77,.93,1.17],[.78,1.12,.86],
    [1.18,1.04,.71],[1.06,.81,1.18],[.81,.86,.92],[1.13,1.08,1.02]];
export function castSprites(scene,uniforms,shadeShader){
    const root=new T.Group(),cache=new Map(),pool=[],viewport=new T.Vector4();
    const empty=new T.BufferGeometry();
    root.name='cast';scene.add(root);
    let used=0,camera,detached,player;
    const residents=[],outfits=[];
    let visible=0;
    function create(skin=false,resident=false){
        const material=new T.ShaderMaterial({
            defines:resident?{CITIZEN:1}:skin?{ASTRONOMER:1}:{},
            vertexShader:shadeShader+(skin?skinInputs+deform+skinLighting+'}':vertexShader),
            fragmentShader:resident?surfaceShader+skinFragment:skin?skinFragment:fragmentShader,depthWrite:true,
            side:skin?T.DoubleSide:T.FrontSide,
            uniforms:{joints:{value:parents.map(()=>new T.Matrix4())},
                botany:uniforms.botany??{value:null},measure:{value:new T.Vector4()},cuff:{value:0},
                sideView:{value:null},materials:{value:null},blink:{value:0},
                clockS:uniforms.clockS,closeup:{value:null},hasCloseup:{value:false},
                faceAtlas:uniforms.specimenMaps??{value:null},outfit:{value:0},
                seaLevel:uniforms.seaLevel,grovePV:uniforms.grovePV,groveActive:uniforms.groveActive,
                groveMap:{value:null},cityCentre:uniforms.cityCentre,streetEast:uniforms.streetEast,
                solarVector:uniforms.solarVector,portrait:{value:null},action:{value:0},
                dye:{value:new T.Vector3()},projectionScale:{value:360},
                pilotAttitude:uniforms.pilotAttitude,hullPose:uniforms.hullPose,
                hullAnchor:uniforms.hullAnchor,hullBasis:uniforms.hullBasis}});
        const model=skin?new T.Mesh(resident?empty:uniforms.astronomer??astronomerSkin(),material):new T.Points(empty,material);
        if(skin)model.userData.mainShape=model.geometry;
        model.onBeforeRender=(renderer,scene,view)=>{
            // The depth attachment cannot be sampled while writing it.
            material.uniforms.groveMap.value=view.isOrthographicCamera?null:uniforms.groveMap.value;
            material.uniforms.projectionScale.value=.5*(renderer.getCurrentViewport(viewport).w||renderer.domElement.height);
        };
        root.add(model);
        if(resident)residents.push(model);
        else if(!skin)pool.push(model);
        return model;
    }
    let cacheBytes=0,progressive=false,job=null,next=null;
    function remember(key,g){
        cache.set(key,g);
        cacheBytes+=g.attributes.position.data.array.buffer.byteLength;
    }
    function geometry(key,image,id,step){
        let g=cache.get(key);
        if(g){cache.delete(key);cache.set(key,g);}
        else{
            g=pointFigure(image,id,step);
            remember(key,g);
        }
        return g;
    }
    // At 132 m across a 1024 px sun map a shadow texel is 129 mm.
    // Reuse the distant shape with the current skeletal pose.
    function castShadows(renderer,sun){
        try{
            for(let i=0;i<used;i++){
                const item=pool[i],u=item.material.uniforms,id=u.outfit.value;
                item.geometry=geometry(id+':0.041',u.portrait.value.image,id,.041);
            }
            for(let i=0;i<visible;i++){
                const m=residents[i];
                m.geometry=astronomerLevel(m.userData.mainShape,Infinity);
            }
            renderer.render(root,sun);
        }finally{
            for(let i=0;i<visible;i++)residents[i].geometry=residents[i].userData.level;
            for(let i=0;i<used;i++)pool[i].geometry=pool[i].userData.mainShape;
        }
    }
    function begin(lens,pilot,live=false){
        camera=lens;detached=pilot;root.visible=false;
        if(player)player.visible=false;
        for(let i=0;i<visible;i++)residents[i].visible=false;
        visible=0;
        for(let i=0;i<used;i++){
            pool[i].visible=false;
            pool[i].geometry=pool[i].userData.mainShape=empty;
        }
        used=0;
        // Only refine visible costumes. Never schedule one builder per NPC,
        // or compete with the simulation on another timer. Stills finish
        // synchronously, since they may not get a second frame.
        progressive=live;
        if(!live||!job?.visible)job=null;
        if(live&&!job&&next&&!cache.has(next.key)){
            job={key:next.key,work:buildFigure(next.image,next.id,next.step)};
        }
        next=null;
        if(job){
            const stop=performance.now()+1.6;
            job.visible=false;
            do{
                const slice=job.work.next();
                if(slice.done){remember(job.key,slice.value);job=null;break;}
            }while(performance.now()<stop);
        }
        while(cache.size>48||cacheBytes>64*1024*1024){
            const key=cache.keys().next().value;
            const g=cache.get(key);
            cacheBytes-=g.attributes.position.data.array.buffer.byteLength;
            g.dispose();cache.delete(key);
        }
    }
    function pointModel(distance,id,texture){
        // The flight camera sees the rider from behind. Around its normal
        // 3.3 m chase distance a 9 mm sample spans under two pixels at 720p.
        // Keep the full ring density when the pilot zooms in.
        let step=distance>25?.041:distance>10?.022:distance>5?.011:distance>(detached?2.65:4.15)?.009:
            distance<2.35?(id===72?.0028:.0034):(id===72?.0044:.0053);
        let key=id+':'+step;
        if(progressive&&step<.009&&!cache.has(key)){
            if(job?.key===key)job.visible=true;
            if(!next||distance<next.distance)next={distance,key,id,step,image:texture.image};
            const medium=id===72?.0044:.0053;
            step=cache.has(id+':'+medium)?medium:.011;
            key=id+':'+step;
        }
        const g=geometry(key,texture.image,id,step);
        const item=pool[used]??create();
        used++;item.geometry=item.userData.mainShape=g;
        return item;
    }
    function draw(kind,transform,gait){
        const costume=gait?.[3]??5;
        const id=kind==='broom'||kind==='merlin'?72:costume%72;
        const texture=uniforms.portraits?.[Math.floor(id/8)];
        if(!texture||!camera||!gait)return false;
        const skin=id===72&&uniforms.portraits[10]&&uniforms.portraits[12]&&uniforms.portraits[13];
        const distance=camera.position.distanceTo(transform.position);
        // Full skin at conversation distance, decimated index buffer for
        // passers-by. Beyond 22 m the full head spans under seven pixels.
        const citizen=id!==72&&distance<22&&uniforms.portraits[14]&&uniforms.portraits[13];
        const item=citizen?(residents[visible++]??create(true,true)):
            skin?(player??=create(true)):pointModel(distance,id,texture);
        if(skin)item.geometry=astronomerLevel(item.userData.mainShape,distance,item.geometry);
        item.visible=true;root.visible=!detached;
        const u=item.material.uniforms;
        if(skin){
            u.sideView.value=uniforms.portraits[12];u.materials.value=uniforms.portraits[13];
            u.blink.value=eyelids(uniforms.clockS.value);
        }
        item.position.copy(transform.position);item.quaternion.copy(transform.quaternion);
        item.scale.copy(transform.scale);
        u.portrait.value=texture;u.action.value=gait[2];u.outfit.value=id;
        u.closeup.value=id===72?uniforms.portraits[10]:id===53?uniforms.portraits[11]:null;
        if(citizen){
            const {shape,measure,cuff}=outfits[id]??=wardrobe(id);
            item.userData.mainShape=shape;
            item.geometry=item.userData.level=astronomerLevel(shape,distance*.57,item.geometry);
            u.measure.value.fromArray(measure);
            u.measure.value.w=residentFace(id,measure[3],Math.floor(costume/72));
            u.cuff.value=cuff;
            u.closeup.value=uniforms.portraits[14];
            u.materials.value=uniforms.portraits[13];
            u.blink.value=eyelids(uniforms.clockS.value+id*.683+costume*.0037);
        }
        u.hasCloseup.value=!!u.closeup.value;
        u.dye.value.fromArray(dyes[Math.floor(costume/72)%dyes.length]);
        poseFigure(u.joints.value,gait,uniforms.clockS.value,kind);
        return true;
    }
    return {root,draw,begin,castShadows};
}
