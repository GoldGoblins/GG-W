// Same position buffer as the geometric computer. No second constellation,
// simulated activity clock or position jitter. Only the active neighbourhood
// needs line vertices. All weights remain accessible through point addresses.
import {omni,topics} from './RelationCloudOmniBrain.js';

const layers=['Indata','Dolt lager','Projektion','Inlärt','Svar'];
const layer=i=>i<16?0:i<112?1:i<160?2:i<352?3:4;
const peak=[3,16,48,129,129];
const palette=['#63bdff','#48e7db','#bc91ff','#ff997d','#ffd17a','#65efbb','#ffe493','#ff8dd3'];
const fmt=x=>x.toLocaleString('sv-SE');
const signalValue=(s,i)=>i<16?s.input[i]:i<112?s.h[i-16]:i<160?s.response[i-112]:i<352?s.values[i-160]:s.scores[i-352];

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

export function createCloudLight(THREE,group,caption){
    const geometry=new THREE.BufferGeometry(),cap=384;
    const pos=new THREE.BufferAttribute(new Float32Array(6*cap),3).setUsage(THREE.DynamicDrawUsage);
    const color=new THREE.BufferAttribute(new Float32Array(8*cap),4).setUsage(THREE.DynamicDrawUsage);
    geometry.setAttribute('position',pos);geometry.setAttribute('color',color);
    const lines=new THREE.LineSegments(geometry,new THREE.LineBasicMaterial({
        transparent:true,vertexColors:true,depthTest:false,depthWrite:false,toneMapped:false}));
    lines.visible=false;lines.frustumCulled=false;lines.renderOrder=-1;group.add(lines);
    const temp=new THREE.Vector3(),rgb=new THREE.Color(),warm=[1,.62,.20],cool=[.12,.73,1];
    const neighbours=new Uint16Array(cap*2);
    let field=null,points=null,selected=-1,last=null,revision=-1,focus=-1,edgeCount=0,connected=0;
    let active=false,drawn=-1,slots=0,signal=null,total=0;
    function setPoints(buffer){
        points=buffer;
        points.setAttribute('neuron',new THREE.BufferAttribute(new Float32Array(buffer.attributes.position.count*2),2).setUsage(THREE.DynamicDrawUsage));
        if(field)field.positions=null;
        field=last=signal=null;selected=revision=focus=-1;active=lines.visible=false;caption.hidden=true;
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
        selected=id===selected?-1:id;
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
    function wire(a,b,w,strong){
        if(edgeCount===cap)return;
        const k=edgeCount++*2;
        neighbours[k]=point(a);neighbours[k+1]=point(b);
        const c=w>0?warm:cool;
        const alpha=strong ? .47 : .09;
        color.setXYZW(k,...c,alpha);color.setXYZW(k+1,...c,alpha*.8);
    }
    function illuminate(s,focusNode){
        const light=points.attributes.neuron;
        const data=light.array;
        if(revision!==omni.revision){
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
        edgeCount=connected=total=0;
        omni.links((a,b,w,slot)=>{
            total++;
            if(focusNode>=0?(a===focusNode||b===focusNode):(slot>=0&&field.point(slot)===selected)){
                connected++;wire(a,b,w,true);
            }else if(selected<0&&fire.has(b)&&s.h[a-16])wire(a,b,w,false);
        });
        light.needsUpdate=color.needsUpdate=true;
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
    function update(g,enabled,visible,plain){
        const next=enabled?omni.bind(g):null;
        if(!next){
            if(active){
                field.positions=null;
                recolour(plain);
                points.attributes.neuron.array.fill(0);points.attributes.neuron.needsUpdate=true;
            }
            active=lines.visible=false;caption.hidden=true;return;
        }
        if(!active||field!==next){
            field=next;selected=focus=revision=-1;active=true;signal=last=null;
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
        lines.visible=visible&&edgeCount>0;
        if(lines.visible){
            const xyz=points.attributes.position;
            for(let i=0;i<edgeCount*2;i++)pos.copyAt(i,xyz,neighbours[i]);
            geometry.setDrawRange(0,edgeCount*2);pos.needsUpdate=true;
        }
        caption.hidden=false;
    }
    function status(){
        return active?{points:field.count,neurons:173+omni.units.length,trits:slots,links:total,
            focus,point:selected>=0?selected:point(focus),connections:connected,
            drawnLinks:lines.visible?edgeCount:0,subject:topics[signal.lane]}:null;
    }
    const changed=()=>active&&(revision!==omni.revision||!!omni.signal&&omni.signal!==last);
    return {setPoints,select,pick,update,status,changed,bytes:pos.array.byteLength+color.array.byteLength+neighbours.byteLength,
        refreshColours(){if(active)recolour();}};
}
