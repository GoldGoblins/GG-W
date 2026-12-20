// Reference regimes use their own local units. No offsets in ångströms are
// added to a planetary radius, and no microscopic sites enter the atlas.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {earthSea} from './RelationCloudCosmos.js';
import {localPhase,clusterTime,chargeReference,stringRadius,stringAt} from './RelationCloudMicro.js';
import {momentumSeries,hbarC,coupling} from './RelationCloudQuarks.js';
import {waterSample} from './RelationCloudBonds.js';
import {bohrRadius,planckLength,widthText} from './RelationCloudScale.js';

function clusterView(){
    const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,60);
    camera.position.z=20;
    scene.background=new T.Color(0x07121e);
    const key=new T.DirectionalLight(0xfff0d9,3),rim=new T.DirectionalLight(0x84e8ff,3);
    key.position.set(-4,6,3);rim.position.set(1,-2,-3);
    scene.add(key,rim,new T.HemisphereLight(0xcbeaff,0x8294cd,1.3));
    const sphere=new T.SphereGeometry(1,36,24),rod=new T.CylinderGeometry(.063,.063,1,12);
    const materials=[0xed443a,0xe6faff,0x9576f1,0x66cc8a,0x668496].map(color=>new T.MeshPhongMaterial({color}));
    const atoms=[0,1,1,0,1,1,2,3].map(type=>{
        const atom=new T.Mesh(sphere,materials[type]);
        atom.scale.setScalar([.39,.23,.49,.56][type]);
        scene.add(atom);
        return atom;
    });
    const bonds=[1,2,4,5].map(i=>{
        const line=new T.Mesh(rod,materials[4]);
        scene.add(line);
        return {line,a:atoms[i<3?0:3].position,b:atoms[i].position};
    });
    const axis=new T.Vector3(0,1,0),d=new T.Vector3();
    let track;
    function update(space,t){
        const {material}=earthSea(space).reach;
        const T0=material.T,salt=material.diagram.S>0&&material.liquid>0;
        if(!track||track.kelvin!==T0||track.salt!==salt||material.ice!==track.ice||
            material.vapour!==track.vapour)track=waterSample(Math.min(1000,T0),salt,material);
        const {positions:p,stride,duration}=track;
        // 10 fs per scene second, then replay the same samples in reverse.
        const elapsed=clusterTime(space,t,duration);
        const fs=duration-Math.abs(T.MathUtils.euclideanModulo(elapsed,2*duration)-duration);
        const frame=fs/duration*(p.length/stride-1),lo=Math.floor(frame)*stride;
        const hi=Math.min(p.length-stride,lo+stride);
        for(const [i,atom] of atoms.entries()){
            atom.visible=i*3<stride;
            if(atom.visible)atom.position.fromArray(p,lo+3*i).lerp(d.fromArray(p,hi+3*i),frame%1);
        }
        for(const {line,a,b} of bonds){
            line.position.lerpVectors(a,b,.5);
            line.scale.y=d.subVectors(b,a).length();
            line.quaternion.setFromUnitVectors(axis,d.normalize());
        }
        const w=space.span*1e10;
        camera.position.set(salt?.35:track.separation*.5,salt?-.95:0,20).lerp(atoms[0].position,1-T.MathUtils.smoothstep(w,3,9));
        camera.position.z=20;
        camera.left=-w/2;camera.right=w/2;camera.top=w*9/32;camera.bottom=-camera.top;
        camera.updateProjectionMatrix();
    }
    return {update,render(renderer){renderer.render(scene,camera);}};
}

function drawRuler(canvas,width){
    // Full logarithmic context even if the request is far outside a model.
    const ctx=canvas.getContext('2d'),power=Math.log10(width);
    const lo=Math.min(-36,Math.floor(power)-1),hi=Math.max(1,Math.ceil(power)+1);
    const x=p=>70+(p-lo)*884/(hi-lo);
    ctx.fillStyle='#061322';ctx.fillRect(0,0,1024,576);
    ctx.textAlign='center';ctx.fillStyle='#a5c1d4';ctx.font='16px sans-serif';
    ctx.fillText('STORLEKSJÄMFÖRELSE   /   LOGARITMISK SKALA',512,153);
    ctx.font='bold 34px serif';ctx.fillStyle='#ffde9a';ctx.fillText(widthText(width),512,201);
    ctx.fillStyle='#7393a6';ctx.fillRect(70,301,884,2);
    ctx.font='14px sans-serif';
    const step=Math.ceil((hi-lo)/12);
    for(let i=lo;i<=hi;i++){
        const big=i%step===0;
        ctx.fillRect(x(i),big?288:295,1,big?27:13);
        if(big)ctx.fillText('1e'+i,x(i),338);
    }
    ctx.fillStyle='#ffcf73';ctx.fillRect(x(power)-2,254,4,64);
    ctx.beginPath();ctx.moveTo(x(power)-8,250);ctx.lineTo(x(power)+8,250);
    ctx.lineTo(x(power),262);ctx.fill();
    ctx.fillStyle='#9ddbd8';
    const references=[[planckLength,'Plancklängd'],[bohrRadius,'Bohrradie'],[.001,'Millimeter']];
    for(const [m,name] of references){
        const at=x(Math.log10(m));
        ctx.fillRect(at,308,1,65);
        ctx.fillText(name,at,398);
    }
    ctx.fillStyle='#b1c2d0';ctx.fillText('Referensmått i meter   ·   Ingen lokal struktur upplöst vid vald bredd',512,451);
}

function loopView(){
    const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,10);
    camera.position.set(1.25,1.3,4);camera.lookAt(0,0,0);
    scene.background=new T.Color(0x061322);
    const count=384,position=new T.BufferAttribute(new Float32Array(3*count),3),
        color=new T.BufferAttribute(new Float32Array(3*count),3);
    const line=new T.BufferGeometry();
    line.setAttribute('position',position);line.setAttribute('color',color);
    const tube=new T.LineLoop(line,new T.LineBasicMaterial({vertexColors:true}));
    tube.frustumCulled=false;scene.add(tube);
    const spark=new T.Points(line,new T.PointsMaterial({vertexColors:true,size:3.5,sizeAttenuation:false}));
    spark.frustumCulled=false;scene.add(spark);
    const marker=new T.Mesh(new T.SphereGeometry(.027,24,16),new T.MeshBasicMaterial({color:0xffffff}));
    scene.add(marker);
    function update(space,t){
        const phase=localPhase(space,t,true),width=space.span/stringRadius;
        for(let i=0;i<count;i++){
            const {p,velocity}=stringAt(i*2*Math.PI/count,phase);
            const v=Math.hypot(...velocity);
            position.setXYZ(i,...p);
            color.setXYZ(i,.025+.92*v**4,.85-.5*v,1-.93*v**3);
            if(!i)marker.position.set(...p);
        }
        position.needsUpdate=color.needsUpdate=true;
        camera.left=-width/2;camera.right=width/2;
        camera.top=width*9/32;camera.bottom=-camera.top;
        camera.updateProjectionMatrix();
    }
    return {update,render(renderer){renderer.render(scene,camera);}};
}

function drawMomentum(canvas,width){
    const g=canvas.getContext('2d'),Q=hbarC/width,series=momentumSeries(Q);
    const text=(s,x,y,style='18px sans-serif',color='#bcd4dd',align='left')=>{
        g.textAlign=align;g.fillStyle=color;g.font=style;g.fillText(s,x,y);
    };
    const x=t=>102+856*(1+Math.log10(t)/4),y=v=>448-351*v;
    g.fillStyle='#061322';g.fillRect(0,0,1024,576);
    text('PROTON   /   CT18LO',102,60,'bold 24px sans-serif','#d7ecf6');
    text('Q ≈ '+Number(Q.toPrecision(5))+' GeV     αₛ ≈ '+coupling(Q).toFixed(4),
        955,59,'21px sans-serif','#a5c4d4','right');
    const max=Math.max(...series.map(q=>Math.max(q.uv,q.dv)));
    const top=Math.max(.4,Math.ceil(max*10)*.1);
    g.strokeStyle='#284154';g.lineWidth=1;
    for(let i=0;i<=4;i++){
        const X=x(10**(i-4)),Y=y(i/4);
        g.beginPath();g.moveTo(X,97);g.lineTo(X,448);
        g.moveTo(102,Y);g.lineTo(958,Y);g.stroke();
        text(['0,0001','0,001','0,01','0,1','1'][i],X,477,'18px sans-serif','#a1b5c5','center');
        text((top*i/4).toFixed(3).replace('.',','),88,Y+6,'18px sans-serif','#a1b5c5','right');
    }
    g.save();g.beginPath();g.rect(102,96,856,353);g.clip();
    for(const [key,color] of [['uv','#78dcec'],['dv','#ffc069']]){
        g.beginPath();
        for(const row of series)g.lineTo(x(row.x),y(row[key]/top));
        g.strokeStyle=color;g.lineWidth=4;g.stroke();
    }
    g.restore();
    text('x(u − ū)',113,137,'bold 21px sans-serif','#78dcec');
    text('x(d − d̄)',113,168,'bold 21px sans-serif','#ffc069');
    text('Andel av protonens rörelsemängd  x    ·    logaritmisk skala',530,525,
        '20px sans-serif','#c6dce5','center');
}

export function sampleView(plane){
    const camera=new T.Camera(),uniforms={widthInBohr:{value:0},chart:{value:null},regime:{value:0},beat:{value:0}};
    const mesh=new T.Mesh(plane,new T.ShaderMaterial({uniforms,depthTest:false,depthWrite:false,
        vertexShader:`
        varying vec2 coord;
        void main(){coord=uv;gl_Position=vec4(position.xy,0.,1.);}`,
        fragmentShader:`
        uniform float widthInBohr,regime,beat;
        uniform sampler2D chart;
        varying vec2 coord;
        void main(){
            if(widthInBohr==0.){gl_FragColor=texture2D(chart,coord);return;}
            vec2 p=(coord-.5)*vec2(1.,9./16.)*widthInBohr;
            float r=length(p);
            vec3 sky=vec3(.002,.006,.014),aqua=vec3(.39,.76,1.);
            if(regime==3.){
                // Gaussian charge with R_rms = 1. Circle marks R_rms.
                float rho=exp(-1.5*r*r);
                float circle=1.-smoothstep(0.,max(.004,1.3*fwidth(r)),abs(r-1.));
                gl_FragColor=vec4(sky+vec3(1.,.51,.18)*rho+vec3(.09,.21,.23)*circle,1.);
                return;
            }
            // Central plane. Wavefunctions in units (π a₀³)^(-1/2).
            float s=exp(-r),z=p.y*exp(-.5*r)/sqrt(32.);
            if(regime==0.){gl_FragColor=vec4(sky+aqua*s*s,1.);return;}
            // The cross term oscillates with the NIST energy splitting.
            float rho=regime==1.?z*z:.5*(s*s+z*z+2.*s*z*beat);
            float lum=regime==1.?rho*(8.*exp(2.)):log(1.+300.*max(rho,0.))/log(151.);
            gl_FragColor=vec4(sky+aqua*lum,1.);
        }`}));
    mesh.frustumCulled=false;
    let cluster,loop,alternate,lastKey;
    function update(mode,space,t){
        alternate=null;
        if(mode==='pair'||mode==='string'){
            alternate=mode==='pair'?(cluster??=clusterView()):(loop??=loopView());
            alternate.update(space,t);
            return;
        }
        const u=uniforms,key=mode+' '+space.span;
        u.regime.value=({orbital:0,excited:1,coherent:2,nuclear:3})[mode]??-1;
        u.beat.value=mode==='coherent'?Math.cos(localPhase(space,t)):0;
        u.widthInBohr.value=mode==='nuclear'?space.span/(chargeReference(space).r*1e-15):
            u.regime.value>=0?space.span/bohrRadius:0;
        if(u.regime.value===-1&&key!==lastKey){
            const texture=u.chart.value??=new T.CanvasTexture(new OffscreenCanvas(1024,576));
            texture.colorSpace=T.SRGBColorSpace;
            if(mode==='quarks')drawMomentum(texture.image,space.span);
            else drawRuler(texture.image,space.span);
            texture.needsUpdate=true;
            lastKey=key;
        }
    }
    return {update,render(renderer){
        if(alternate)alternate.render(renderer);
        else renderer.render(mesh,camera);
    }};
}
