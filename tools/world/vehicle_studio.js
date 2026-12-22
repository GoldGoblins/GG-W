// CPU turntable for the self-contained WebView. Geometry, metres, paint
// observations and drivetrain are the same ones used by the desktop scene.
function studio(T,coachwork,vehicle,garage,gearbox,finish){
    let car,parts,driver,film,fitTime=0;
    const origin=new T.Object3D();
    const recipes=new Map();
    function part(g,color,x,y,z,rx=0,ry=0,rz=0){
        origin.position.set(x,y,z);origin.rotation.set(rx,ry,rz);origin.updateMatrix();
        g.applyMatrix4(origin.matrix);
        const {position,normal}=g.attributes;
        const count=position.count,indices=g.index?.array??Uint32Array.from({length:count},(_,i)=>i);
        parts.push({pos:position.array,norm:normal.array,screen:new Float32Array(count*4),color,role,indices});
        g.dispose();
    }
    let role;
    const box=(c,x,y,z,w,h,d,...angle)=>part(new T.BoxGeometry(w,h,d),c,x,y,z,...angle);
    const tube=(c,x,y,z,b,t,h,s=10,...angle)=>part(new T.CylinderGeometry(t,b,h,s),c,x,y,z,...angle);
    const oval=(c,x,y,z,a,b,d,s=9,...angle)=>part(new T.SphereGeometry(1,s,Math.max(4,s>>1)).scale(a,b,d),c,x,y,z,...angle);
    function branch(c,a,b,width,tip){
        const dir=new T.Vector3(...b).sub(new T.Vector3(...a));
        const l=dir.length(),q=new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),dir.normalize());
        part(new T.CylinderGeometry(tip,width,l,6).applyQuaternion(q),c,
            (a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2);
    }
    const material=r=>role=r;
    function open(cmd){
        const m=/^@(?:fordon\s+)?([a-z0-9]+)(?:\s+(\d{1,32}))?$/i.exec(cmd.trim().toLowerCase());
        if(!m)return false;
        const type=m[1],fixed=garage.find(c=>c.id===type);
        if(!fixed&&!['rally','tuner','bil','cross','motorcykel'].includes(type))return false;
        endTour();choose(10);keys.clear();
        const code=fixed?type:type+':'+(m[2]||1);
        car=vehicle(code);parts=[];role=55;
        coachwork(code,{T,part,material,box,branch,tube,oval});
        driver={velocity:0,steer:0,spin:0,gear:1,slip:0,bank:0,stride:0,trim:0,cut:0,turbo:0,rpm:1030};
        const names=finish.references(car);
        if(names)film=names.map((name,i)=>{
            if(!recipes.has(name))recipes.set(name,finish.fitPanel(finish.panels[name]));
            const m=recipes.get(name),dots=new Float32Array(14*m.bins.length);
            finish.project(car,i?-1:1,m,dots,0);
            return {dots,m};
        });
        fitTime=0;yaw=.78;tilt=.27;zoom=1;
        document.querySelector('h1').textContent=car.name;
        $('caption').textContent='Provrigg · Dra för att rotera · Rulla för att zooma';
        $('geom-context-status').textContent='Fordon · Esc till vyn';
        controls();dirty=true;
        return true;
    }
    function resetView(){yaw=.78;tilt=.27;zoom=1;dirty=true;}
    function close(){car=parts=driver=film=null;}
    function tools(add){
        add('Strand',()=>choose(10));add('Focus',()=>open('@focus'));
        add('Cross',()=>open('@cross 1'));add('MC',()=>open('@motorcykel 1'));
        add('GT',()=>open('@natt'));
        $('hint').textContent='W gas · S broms · A/D styr · R återställ';
    }
    function tick(dt){
        if(!car||!run||dt<=0)return;
        const gas=+keys.has('w'),brake=keys.has('s'),turn=Number(keys.has('d'))-Number(keys.has('a'));
        if(gas||brake||turn||driver.velocity||Math.abs(driver.bank)+Math.abs(driver.steer)+Math.abs(driver.trim)>.001){
            const n=Math.ceil(dt*180);
            for(let i=0;i<n;i++)gearbox(driver,car,dt/n,turn,gas,brake,'asfalt',0);
            dirty=true;
        }
        fitTime+=dt;
        if(film&&fitTime>=.25){
            fitTime=0;
            for(const m of new Set(film.map(f=>f.m)))if(m.learn())dirty=true;
        }
    }
    const projectPoint=new Float64Array(3);
    function draw(){
        if(!depth||depth.length!==W*H)depth=new Float32Array(W*H);
        depth.fill(0);
        const small=!!car.tyreRadius,mid=small?.84:.74;
        const f=min(W*.91,H*1.41),dist=(small?3.73:6.5)/zoom;
        const a=cos(yaw),b=sin(yaw),v=cos(tilt),s=sin(tilt);
        const bank=driver.bank,roll=cos(bank),lean=sin(bank),spin=cos(driver.stride),turn=sin(driver.stride);
        const steer=cos(driver.steer),track=sin(driver.steer);
        const xc=X+($('scene-composer').hidden?0:min(W*.14,H*.21));
        // Studio cove, contact shadows and warm key light.
        const pixels=new Uint32Array(buf.buffer);
        for(let y=0;y<H;y++){
            const l=y/H,hue=mix(0x152436,0xb7c4c6,min(1,l*1.55));
            const tone=l>.62?mix(hue,0x263440,(l-.62)*2.12):hue;
            pixels.fill((255<<24)|((tone&255)<<16)|(tone&65280)|(tone>>16),y*W,(y+1)*W);
        }
        const cy=Y+mid*v*f/(dist+s*mid),rx=f*(small?1.12:2.08)/dist;
        for(let y=max(0,Math.floor(cy-rx));y<min(H,ceil(cy+rx));y++){
            for(let x=max(0,Math.floor(xc-rx*1.4));x<min(W,ceil(xc+rx*1.4));x++){
                const m=(x-xc)/rx,n=(y-cy)/rx/max(.12,s),shadow=.74*Math.exp(-2*(m*a+n*b)**2-7*(n*a-m*b)**2);
                const o=(y*W+x)*4;
                for(let i=0;i<3;i++)buf[o+i]*=1-shadow;
            }
        }
        function project(x,y,z,out,k){
            const q=z*roll+y*lean;
            y=y*roll-z*lean-mid+x*driver.trim;
            const near=x*b+q*a,d=dist-v*near-s*y;
            out[k]=xc+(x*a-q*b)*f/d;out[k+1]=Y+(s*near-v*y)*f/d;
            out[k+2]=d>.04?1/d:0;
        }
        for(const {pos,norm,screen:P,color,role,indices:I} of parts){
            for(let i=0,k=0;i<pos.length;i+=3,k+=4){
                let x=pos[i],y=pos[i+1],z=pos[i+2];
                if(role===60||role===62){
                    const px=Math.sign(x)*car.axle/2,py=car.tyreRadius||.337,pz=Math.sign(z)*car.track;
                    const dx=x-px,dy=y-py,dz=z-pz;
                    const ax=role===60?dx*spin-dy*turn:dx;
                    y=py+(role===60?dx*turn+dy*spin:dy)-(car.tyreRadius?px*driver.trim:0);
                    x=px+(px>0?ax*steer-dz*track:ax);
                    z=pz+(px>0?ax*track+dz*steer:dz);
                }
                project(x,y,z,P,k);
                const nx=norm[i],ny=norm[i+1],nz=norm[i+2];
                const flip=nx*b*v+ny*s+nz*a*v<0?-1:1;
                const light=flip*(.43*nx+.83*ny+.35*nz);
                const glint=flip*((b*v+.43)*nx+(s+.83)*ny+(a*v+.35)*nz)/Math.hypot(b*v+.43,s+.83,a*v+.35);
                P[k+3]=.57+.56*max(light,0)+(role===56||role===57?.51:.14)*max(glint,0)**23;
            }
            for(let i=0;i<I.length;i+=3){
                const p=I[i]*4,q=I[i+1]*4,r=I[i+2]*4;
                if(!P[p+2]||!P[q+2]||!P[r+2])continue;
                const factor=(P[p+3]+P[q+3]+P[r+3])/3;
                const tone=role===58||role===59&&driver.brake?0xffefe0:shade(color,factor);
                raster(P[p],P[p+1],P[p+2],P[q],P[q+1],P[q+2],P[r],P[r+1],P[r+2],tone);
            }
        }
        if(film)for(const {dots:D,m} of film){
            for(let i=0,k=0;i<D.length;i+=14,k++){
                if(a*D[i+2]<0)continue;
                project(D[i],D[i+1],D[i+2],projectPoint,0);
                const [sx,sy,inv]=projectPoint;
                if(!inv)continue;
                const dx=max(.45,D[i+3]*f*inv*Math.abs(a)),dy=max(.45,D[i+4]*f*inv);
                for(let y=max(0,ceil(sy-2*dy));y<=min(H-1,sy+2*dy);y++){
                    for(let x=max(0,ceil(sx-2*dx));x<=min(W-1,sx+2*dx);x++){
                        const o=y*W+x;
                        if(depth[o]>inv+.004*inv*inv||!depth[o])continue;
                        const alpha=D[i+9]*Math.exp(-.5*(((sx-x)/dx)**2+((sy-y)/dy)**2));
                        for(let j=0;j<3;j++)buf[4*o+j]+=(m.weight[m.bins[k]+j]-buf[4*o+j])*alpha;
                    }
                }
            }
        }
        c.putImageData(F,0,0);
        const note=film?' · RGB-fel '+film[0].m.report().loss.toFixed(2):'';
        $('caption').textContent='Provrigg · '+Math.round(driver.velocity*3.6)+' km/h · växel '+driver.gear+note;
    }
    return {get active(){return !!car;},open,draw,tick,tools,resetView,close};
}
