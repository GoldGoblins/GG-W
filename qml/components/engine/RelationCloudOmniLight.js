// Pulses use the geometric computer’s live position buffer.
import {omni,topics} from './RelationCloudOmniBrain.js';

const layers=['Indata','Dolt lager','Projektion','Inlärt','Svar'];
const layer=i=>i<16?0:i<112?1:i<160?2:i<352?3:4;
const peak=[3,16,48,129,129];
const palette=['#63bdff','#48e7db','#bc91ff','#ff997d','#ffd17a','#65efbb','#ffe493','#ff8dd3'];
const fmt=x=>x.toLocaleString('sv-SE');
const signalValue=(s,i)=>i<16?s.input[i]:i<112?s.h[i-16]:i<160?s.response[i-112]:i<352?s.values[i-160]:s.scores[i-352];

// The clock only moves the highlights. A route is admitted by a real
// directed link. Old routes keep their own endpoints during the short fade.
export function createPulseFlow(limit=512){
    const paths=new Map();
    let tick=0,last=null,epoch=0,moving=false;
    function begin(){epoch++;}
    function add(a,b,weight,strength){
        const id=a*16384+b;
        let p=paths.get(id);
        if(!p){
            const h=Math.imul(id^(id>>>11),0x9e3779b1)>>>0;
            const phase=(h&65535)/65536;
            p={a,b,phase,speed:.74+.5*((h>>>16)&255)/255,
                bend:((h>>>31)?1:-1)*(.10+.19*((h>>>24)&127)/127),
                born:moving?tick:-1,until:0};
            paths.set(id,p);
        }
        p.epoch=epoch;p.until=0;
        p.power=(weight>0?1:-1)*strength;
    }
    function finish(){
        for(const [id,p] of paths){
            if(p.epoch===epoch)continue;
            if(!moving)paths.delete(id);
            else if(!p.until)p.until=tick+.36;
        }
        if(paths.size>limit)for(const [id,p] of paths){
            if(p.until)paths.delete(id);
            if(paths.size<=limit)break;
        }
    }
    function frame(stamp,enabled,emit){
        if(enabled&&last!==null)tick+=Math.max(0,Math.min(.10,(stamp-last)*.001));
        moving=enabled;last=enabled?stamp:null;
        for(const [id,p] of paths){
            if(p.until&&(!moving||tick>=p.until)){paths.delete(id);continue;}
            const fade=moving?Math.min(1,(tick-p.born)/.145,p.until?(p.until-tick)/.36:1):1;
            const t=(tick*p.speed+p.phase)%1;
            emit(p.a,p.b,t,p.bend,p.power*fade*fade*(3-2*fade));
        }
    }
    return {begin,add,finish,frame,reset(){paths.clear();last=null;moving=false;},hold(){last=null;},
        get count(){return paths.size;},get clock(){return tick;}};
}

export function cloudMaterial(THREE){
    const material=new THREE.PointsMaterial({size:2.6,sizeAttenuation:false,vertexColors:true,
        transparent:true,depthWrite:false,toneMapped:false});
    material.onBeforeCompile=shader=>{
        shader.vertexShader='attribute vec2 neuron; varying vec2 activity;\n'+shader.vertexShader.replace(
            '#include <project_vertex>', '#include <project_vertex>\n activity=neuron;').replace(
            'gl_PointSize = size;',`
            float core=mod(neuron.x,10.);
            float zoom=clamp(12.0/max(0.5,-mvPosition.z),0.77,2.4);
            float diameter=core>0.? (neuron.x>10.?40.0:20.0+12.0*neuron.y):6.0+1.55*abs(neuron.y);
            gl_PointSize=size*zoom*diameter/2.6;`);
        shader.fragmentShader='varying vec2 activity;\n'+shader.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>
            vec2 delta=gl_PointCoord*2.0-1.0;
            float d=dot(delta,delta);
            if(d>=1.0)discard;
            float k=mod(activity.x,10.);
            float a=activity.y;
            if(k<0.5){
                vec3 tint=mix(vec3(.13,.41,.92),vec3(1.,.51,.19),.5+.5*a);
                diffuseColor.rgb=mix(diffuseColor.rgb,tint,.14*abs(a));
                diffuseColor.a=(.12*exp(-4.4*d)+.60*exp(-15.0*d))*(.48+.38*abs(a));
            }else{
                vec3 hue=k<1.5?vec3(.11,.82,1.):k<2.5?vec3(1.,.61,.21):
                         k<3.5?vec3(.58,.34,1.):k<4.5?vec3(.17,1.,.61):vec3(1.,.26,.15);
                float pin=1.-smoothstep(.016,.052,d);
                float ring=activity.x>10.?1.-smoothstep(.01,.054,abs(d-.30)):0.;
                diffuseColor.rgb=mix(hue,vec3(1.,.98,.83),max(ring,pin*(.27+.62*a)));
                diffuseColor.a=min(1.,pin*(.66+.34*a)+(.24+.42*a)*exp(-5.3*d)+ring);
            }
            diffuseColor.a*=1.-smoothstep(.74,1.,d);`);
    };
    material.customProgramCacheKey=()=> 'gg-omni-field-1';
    return material;
}

// A single instanced strip draw. Bend the projected chord in CSS pixels
// so a path still reads as an arc when the camera rolls or zooms out.
function pulseMesh(THREE,group,limit){
    const geo=new THREE.InstancedBufferGeometry();
    const steps=24,vertices=[],indices=[];
    for(let i=0;i<=steps;i++){
        const k=2*i;
        vertices.push(i/steps,-1,0,i/steps,1,0);
        if(i<steps)indices.push(k,k+2,k+1,k+1,k+2,k+3);
    }
    geo.setIndex(indices);
    geo.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
    const ends=new THREE.InstancedInterleavedBuffer(new Float32Array(6*limit),6).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute('sourcePos',new THREE.InterleavedBufferAttribute(ends,3,0));
    geo.setAttribute('targetPos',new THREE.InterleavedBufferAttribute(ends,3,3));
    const pulse=new THREE.InstancedBufferAttribute(new Float32Array(limit*3),3).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute('pulse',pulse);
    const viewport=new THREE.Vector2(1,1);
    const mat=new THREE.ShaderMaterial({
        transparent:true,blending:THREE.AdditiveBlending,premultipliedAlpha:true,
        depthWrite:false,depthTest:false,toneMapped:false,
        uniforms:{viewport:{value:viewport}},
        vertexShader:`
            attribute vec3 sourcePos, targetPos, pulse;
            uniform vec2 viewport;
            varying vec4 vArc;
            void main(){
                mat4 vp=projectionMatrix*modelViewMatrix;
                vec4 a=vp*vec4(sourcePos,1.), b=vp*vec4(targetPos,1.);
                if(min(a.w,b.w)<.01){gl_Position=vec4(2.,2.,2.,1.);vArc=vec4(0.);return;}
                vec2 scale=.5*viewport;
                vec2 p=a.xy/a.w*scale, q=b.xy/b.w*scale;
                vec2 delta=q-p;
                float span=max(.01,length(delta));
                vec2 curve=vec2(-delta.y,delta.x)*pulse.y*min(1.,330./span);
                float t=position.x;
                vec2 tangent=delta+4.*(1.-2.*t)*curve;
                vec2 normal=vec2(-tangent.y,tangent.x)/max(.01,length(tangent));
                vec2 path=mix(p,q,t)+curve*(4.*t*(1.-t));
                float side=position.y*5.;
                gl_Position=vec4((path+normal*side)/scale,0.,1.);
                vArc=vec4((t-pulse.x)*span,side,t,pulse.z*smoothstep(2.,16.,span));
            }`,
        fragmentShader:`
            varying vec4 vArc;
            void main(){
                float x=vArc.x,y=vArc.y,t=vArc.z;
                float fade=smoothstep(0.,.07,min(t,1.-t));
                float tail=exp(-max(0.,-x)*.061-1.6*max(x,0.));
                float core=exp(-x*x*.35-y*y*.80);
                float halo=exp(-x*x*.035-y*y*.145);
                float plume=tail*(.62*exp(-2.*y*y)+.17*exp(-.2*y*y));
                float arc=.026*exp(-1.85*y*y);
                vec3 tint=vArc.w>0.?vec3(.18,.93,.91):vec3(.65,.47,1.);
                vec3 glow=tint*(arc+plume+.4*halo)+vec3(.88,.97,1.)*core;
                // The canvas is transparent. A constant alpha would paint dark
                // strips where the emitted light falls to zero.
                glow*=fade*abs(vArc.w);
                gl_FragColor=vec4(glow,max(glow.r,max(glow.g,glow.b)));
            }`
    });
    const mesh=new THREE.Mesh(geo,mat);
    mesh.visible=false;mesh.frustumCulled=false;mesh.renderOrder=-1;group.add(mesh);
    let count=0,xyz=null;
    function emit(a,b,t,bend,power){
        const k=count*6;
        for(let i=0;i<3;i++){
            ends.array[k+i]=xyz[3*a+i];
            ends.array[k+3+i]=xyz[3*b+i];
        }
        pulse.setXYZ(count++,t,bend,power);
    }
    function draw(flow,positions,stamp,enabled,rebind){
        xyz=positions;count=0;
        flow.frame(stamp,enabled,emit);
        if(rebind||geo.instanceCount!==count)ends.needsUpdate=true;
        geo.instanceCount=count;pulse.needsUpdate=true;
    }
    return {mesh,draw,viewport,bytes:ends.array.byteLength+pulse.array.byteLength+
        geo.index.array.byteLength+geo.attributes.position.array.byteLength};
}

export function createCloudLight(THREE,group,caption){
    const limit=512,flow=createPulseFlow(limit),ribbons=pulseMesh(THREE,group,limit);
    const temp=new THREE.Vector3(),rgb=new THREE.Color();
    let field=null,points=null,selected=-1,last=null,revision=-1,focus=-1,edgeCount=0,connected=0;
    let active=false,drawn=-1,slots=0,signal=null,total=0;
    function setPoints(buffer){
        points=buffer;
        points.setAttribute('neuron',new THREE.BufferAttribute(new Float32Array(buffer.attributes.position.count*2),2).setUsage(THREE.DynamicDrawUsage));
        if(field)field.positions=null;
        field=last=signal=null;selected=revision=focus=-1;active=ribbons.mesh.visible=false;flow.reset();caption.hidden=true;
    }
    function recolour(plain){
        const {color}=points.attributes;
        for(let i=0;i<color.count;i++){
            const cloud=Math.floor(i/field.size);
            rgb.set(plain?plain(cloud):cloud===field.centre?'#cff3ff':palette[(cloud+9-field.centre-1)%8]).toArray(color.array,3*i);
        }
        color.needsUpdate=true;
    }
    function point(k){return field.ids[k];}
    function select(id){
        selected=id===selected?-1:id;flow.reset();
        focus=-1;
    }
    function pick(cursor,camera,rect){
        if(!active)return -1;
        const xyz=points.attributes.position;
        let found=-1,best=49;
        for(let j=0;j<365;j++){
            if(j>=160+omni.units.length&&j<352)continue;
            temp.fromBufferAttribute(xyz,point(j)).project(camera);
            if(temp.z<-1||temp.z>1)continue;
            const d=((temp.x-cursor.x)*rect.width/2)**2+((temp.y-cursor.y)*rect.height/2)**2;
            if(d<best){found=point(j);best=d;}
        }
        return found;
    }
    function wire(a,b,w,strong,s){
        const source=Math.min(1,Math.abs(signalValue(s,a))/peak[layer(a)]);
        flow.add(point(a),point(b),w,source?(strong?1:.32)*(.51+.49*Math.sqrt(source)):0);
        edgeCount++;
    }
    function illuminate(s,focusNode){
        const light=points.attributes.neuron;
        const data=light.array;
        if(revision!==omni.revision||drawn!==selected){
            revision=omni.revision;
            slots=3072+64*omni.units.length;
            data.fill(0);
            for(let i=0;i<slots;i++){
                const j=field.point(i)*2+1;
                // Preserve visible zero weights as well as signed trits.
                data[j]=field.trits[i]||data[j]*.5;
            }
        }
        const fire=new Set();
        for(let i=0;i<365;i++){
            if(i>=160+omni.units.length&&i<352)continue;
            const kind=layer(i),strength=Math.min(1,Math.abs(signalValue(s,i))/peak[kind]);
            const k=2*point(i);
            data[k]=kind+1+(i===focusNode?10:0);
            data[k+1]=strength*(kind===3&&omni.units[i-160].lane!==s.lane ? .31 : 1);
        }
        // A projection from each teacher with the largest current response.
        for(let index=0;index<48;index+=16){
            let j=index;
            for(let i=j+1;i<index+16;i++)if(Math.abs(s.response[i])>Math.abs(s.response[j]))j=i;
            if(s.response[j])fire.add(112+j);
        }
        if(selected>=0&&focusNode<0){
            // A selected weight cell also gets a halo, without adding a neuron.
            data[selected*2]=11;data[selected*2+1]=1;
        }
        flow.begin();
        edgeCount=connected=total=0;
        omni.links((a,b,w,slot)=>{
            total++;
            if(focusNode>=0?(a===focusNode||b===focusNode):(slot>=0&&field.point(slot)===selected)){
                connected++;wire(a,b,w,true,s);
            }else if(selected<0&&fire.has(b)&&s.h[a-16])wire(a,b,w,false,s);
        });
        flow.finish();
        light.needsUpdate=true;
        const addr=selected>=0?selected:point(focusNode);
        const info=focusNode<0?'Tritar '+weightText(addr):focusNode>=352?omni.labels[focusNode-352]:
            'N'+focusNode+' · '+layers[layer(focusNode)];
        const label=selected<0?topics[s.lane]+'  ·  '+omni.labels[s.pred]+'  /  '+info:
            'P'+fmt(addr)+'  ·  '+info+(focusNode<0?'':'  ·  '+signalValue(s,focusNode))+'  ·  '+connected+' länkar';
        if(label!==caption.textContent)caption.textContent=label;
        focus=focusNode;last=s;
    }
    function weightText(id){
        const values=[];
        for(let k=field.slot(id);k<slots;k+=field.count)values.push(['−1','0','+1'][field.trits[k]+1]);
        return values.length?values.join(' '):'—';
    }
    function advance(stamp,running,rebind=false){
        if(!ribbons.mesh.visible){flow.hold();return;}
        ribbons.draw(flow,points.attributes.position.array,stamp,running,rebind);
    }
    function update(g,enabled,visible,plain,stamp=0,running=false){
        const next=enabled?omni.bind(g):null;
        if(!next){
            if(active){
                field.positions=null;
                recolour(plain);
                points.attributes.neuron.array.fill(0);points.attributes.neuron.needsUpdate=true;
            }
            active=ribbons.mesh.visible=false;flow.reset();caption.hidden=true;return;
        }
        if(!active||field!==next){
            flow.reset();field=next;selected=focus=revision=-1;active=true;signal=last=null;
            recolour();
        }
        field.positions=points.attributes.position.array;
        signal=omni.signal??(revision===omni.revision&&signal?signal:omni.current());
        let node=selected<0?160+signal.win:field.ids.indexOf(selected);
        if(node>=160+omni.units.length&&node<352)node=-1;
        if(last!==signal||node!==focus||selected!==drawn){
            illuminate(signal,node);
            drawn=selected;
        }
        ribbons.mesh.visible=visible&&edgeCount>0;
        advance(stamp,running,true);
        caption.hidden=false;
    }
    function status(){
        return active?{points:field.count,neurons:173+omni.units.length,trits:slots,links:total,
            focus,point:selected>=0?selected:point(focus),connections:connected,
            drawnLinks:ribbons.mesh.visible?edgeCount:0,subject:topics[signal.lane],
            pulseTime:flow.clock,streams:ribbons.mesh.visible?flow.count:0}:null;
    }
    const changed=()=>active&&(revision!==omni.revision||!!omni.signal&&omni.signal!==last);
    return {setPoints,select,pick,update,status,changed,advance,bytes:ribbons.bytes,
        get active(){return active;},get visible(){return ribbons.mesh.visible;},
        resize(w,h){ribbons.viewport.set(w,h);},hold:flow.hold,
        refreshColours(){if(active)recolour();}};
}
