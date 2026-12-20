// Optically thin 3D Gaussian emission, in units of the parent radius.
// Dust extinction and extended low frequencies stay in the ray integrator.
// No sample below is a catalogue source or an independent distance estimate.
import * as T from '../../knowledge-cell/vendor/three.module.js';

const smooth=T.MathUtils.smoothstep;
const vertexShader=`
    attribute vec3 offset,light;
    attribute vec4 shape;
    uniform mat3 toField;
    uniform vec3 centre;
    uniform vec2 pixel;
    uniform float strength,spread,limit;
    varying vec2 gaussian;
    varying vec3 radiance;
    void main(){
        mat3 cam=mat3(viewMatrix);
        mat3 local=cam*transpose(toField);
        vec3 p=cam*centre+local*offset;
        float z=-p.z;
        if(z<max(.0001,shape.x*.65)){
            gl_Position=vec4(2.,2.,2.,1.);return;
        }
        // Jacobian of perspective, then J R diag(sigma^2) R^T J^T.
        vec2 f=vec2(projectionMatrix[0][0],projectionMatrix[1][1])/z;
        vec2 screen=f*p.xy;
        mat3 axes=local*mat3(shape.z,shape.w,0.,-shape.w,shape.z,0.,0.,0.,1.);
        vec3 size=vec3(shape.xy,shape.y*.85)*spread;
        vec3 dx=(vec3(f.x,0.,screen.x/z)*axes)*size;
        vec3 dy=(vec3(0.,f.y,screen.y/z)*axes)*size;
        float a=dot(dx,dx),b=dot(dx,dy),c=dot(dy,dy);
        float det=max(0.,a*c-b*b);
        a+=pixel.x*pixel.x;c+=pixel.y*pixel.y;
        float v=sqrt(a),w=b/v;
        mat2 ellipse=mat2(v,w,0.,sqrt(max(0.,c-w*w)));
        // A near-eye kernel crossing the camera plane has no finite linear
        // projection. Let the volume integral handle that diffuse component.
        float sigma=max(sqrt(a),sqrt(c));
        float coverage=limit<.049?1.-smoothstep(limit,1.8*limit,sigma):1.;
        if(coverage<=0.){gl_Position=vec4(2.,2.,2.,1.);return;}
        ellipse*=min(1.,limit/sigma);
        gaussian=position.xy*3.;
        gl_Position=vec4(screen+ellipse*gaussian,0.,1.);
        radiance=light*strength*coverage*recovery(normalize(p*cam))*sqrt(det/max(1.e-24,a*c-b*b));
    }`;
const fragmentShader=`
    varying vec2 gaussian;
    varying vec3 radiance;
    void main(){
        float q=dot(gaussian,gaussian);
        if(q>9.)discard;
        gl_FragColor=vec4(radiance*exp(-.5*q),0.);
    }`;

// Registration for the CPU analysis of the reference plates.
// GLSL matrices are column-major. Keep the same sky axes for every filter.
const filters={
    5:[.5,.5,.1087,.99407,-.99407,.1087],
    49:[.676,.400,.922,.441,-.601,.765],
    50:[.630,.650,1.133,.701,-.706,1.275],
    15:[.492,.820,1.781,-.182,.187,1.964]
};
export function projection(field,plate){
    const [ox,oy,sx,sy]=plate;
    const [u,v,a,b,c,d]=filters[field]??[.5,.5,1,0,0,1];
    const det=a*d-b*c;
    const k=field===5?.043307:field===14?.047994:field===48?.02182:field===52?.01396:field===55||field===56?0:.39;
    return {
        k,
        local(x,y){
            const i=x-u,j=y-v;
            return [(.5+(d*i-c*j)/det-ox)/sx,(.5+(a*j-b*i)/det-oy)/sy];
        },
        uv(x,y,z){
            const i=ox+sx*x/(1-k*z)-.5,j=oy+sy*y/(1-k*z)-.5;
            return [u+a*i+c*j,v+b*i+d*j];
        }
    };
}

function measured(data,field,plate,galaxy,put,cloud){
    const project=projection(field,plate),[ox,,sx,sy]=plate;
    const width=384,height=320,stride=3072*4;
    const base=4*((field%8)*width+Math.floor(field/8)*height*3072);
    const scale=1/Math.sqrt(width*height*Math.abs(sx*sy));
    const intensity=i=>data[i]+data[i+1]+data[i+2];
    for(let j=1;j<height-1;j++)for(let i=1;i<width-1;i++){
        const at=base+j*stride+4*i;
        const r=data[at]/255,g=data[at+1]/255,b=data[at+2]/255;
        const peak=Math.max(r,g,b);
        if(peak<.052)continue;
        const u=(i+.5)/width,v=(j+.5)/height;
        const [x,y]=project.local(u,v);
        if(x*x+y*y>=1)continue;
        const t=Math.sin(8*x+7*y)+.45*Math.sin(30*y-18*x)+.22*Math.cos(88*x+34*y);
        let z=.19*y+.074*t;
        if([8,15,49,50].includes(field)){
            const far=(1-smooth(x-.23*y,-.4,-.23))*smooth(y,-.16,.19);
            z=.15+.22*smooth(y,-.44,.55)-.67*far+.038*t;
        }else if(cloud&&![10,11,14,34,35,46,47,55,56].includes(field)){
            // Sample depth, instead of folding a single luminous sheet.
            // A stable pixel seed keeps the distribution fixed on revisits.
            let h=Math.imul(1+i+j*width,0x9e3779b1);
            h=Math.imul(h^(h>>>16),0x7feb352d);
            const depth=((h^(h>>>15))>>>0)/4294967296-.5;
            z=depth*1.32+.11*t+.13*y;
        }else if(field===5){
            const depth=4.33148*(.788011*x+.615661*y);
            z=(depth+.036*t)/(1+project.k*depth);
        }else if(field===14)z=.14*x-.024+.021*t;
        else if(field===56)z=.2*(.75*x-.66*y)+.027*t;
        else if(field===55)z=.1*t+.11*x;
        else if(field===53)z=.35*y+.027*t;
        else if(field===10||field===11)z=.38*(.6614*x+.75*y)+.025*t;
        else if(galaxy)z=.27*y+.026*t;
        const X=x*(1-project.k*z),Y=y*(1-project.k*z);
        const length=Math.hypot(X,Y,z);
        let mask=(1-smooth(length,.80,1))*smooth(Math.min(u,1-u,v,1-v),0,.085);
        if(cloud&&field!==14&&field!==56){
            // Only high-frequency emission needs a Gaussian supplement.
            // A second copy of the diffuse RGB would reveal the detector.
            const contrast=Math.abs(intensity(at)*4-intensity(at-4)-intensity(at+4)-
                intensity(at+stride)-intensity(at-stride))/255;
            mask*=Math.min(1,.035+contrast*2)*smooth(Math.min(u,1-u,v,1-v),.04,.24);
        }
        if(field===0||field===1){
            const dx=field===0?.246:.19,dy=field===0?.286:.012;
            mask*=1-smooth(((u-ox)*dx+(v-plate[1])*dy)*(ox>.5?-1:1)/(dx*dx+dy*dy),.15,.83);
        }
        if(field===14)
            mask*=1-smooth(Math.hypot(u-.5,v-.5)+.028*t,.31,.55);
        if(mask<.001)continue;
        // Longer axis follows the isophote. Narrower at sharp edges.
        const gx=intensity(at+4)-intensity(at-4),gy=intensity(at+stride)-intensity(at-stride);
        const angle=Math.atan2(gx*sx, -gy*sy);
        const elong=1+.8*smooth(Math.hypot(gx,gy),8,180);
        const q=scale*(1-project.k*z);
        const flux=mask*(.34+.16*peak);
        put(X,Y,z,q*.92*elong,q*.68/elong,angle,r*r*flux,g*g*flux,b*b*flux);
    }
}

// Where there is no registered image, distribute emission in a reproducible
// physical volume. Keep the stars in their own measured draw pass.
function model(o,put){
    let state=(o.index*2654435761+8191)>>>0;
    function random(){state=(Math.imul(state,1664525)+1013904223)>>>0;return state/4294967296;}
    const noise=()=>random()+random()+random()-1.5;
    const spiral=o.type===6,shell=o.type===10||o.type===11||o.name==='krabban';
    const tint=new T.Color(o.colour);
    const tilt=o.angle;
    for(let i=0;i<20000;i++){
        const angle=random()*6.283185,dy=2*random()-1,dx=Math.sqrt(1-dy*dy);
        const radius=shell?.69+noise()*.13:random()**.65;
        let x=radius*dx*Math.cos(angle),y=radius*dy,z=radius*dx*Math.sin(angle);
        let a=angle,wide=.018,thin=.009,power=.08,c=.5+.4*noise();
        if(spiral){
            const phi=(i%2)*Math.PI-(o.name==='vintergatan'?2.4:4.8)*Math.log(.15+radius)+noise()*.65;
            const X=radius*Math.cos(phi),Z=radius*Math.sin(phi),Y=noise()*.069;
            if(o.name==='vintergatan'){
                x=X;y=Y;z=Z;
            }else{
                const s=T.MathUtils.clamp((o.value||415)/1000,.08,.99),l=Math.sqrt(1-s*s);
                const projected=l*Y+s*Z;
                x=X*Math.cos(tilt)+projected*Math.sin(tilt);
                y=-X*Math.sin(tilt)+projected*Math.cos(tilt);
                z=l*Z-s*Y;
            }
            c=radius+.27*noise();power=.041*(1-radius);
        }else{
            const ridge=Math.sin(9*x+3*y)+Math.cos(14*y+8*z)+.45*Math.sin(25*z+23*x);
            power*=smooth(ridge,-1.7,1.55)*(1-smooth(radius,.58,1));
            if(shell)a=Math.atan2(y,x)+1.57;
            c=.55+.35*ridge;
        }
        c=T.MathUtils.clamp(c,0,1);
        put(x,y,z,wide,thin,a,power*(tint.r*(1-c)+.14*c),
            power*(tint.g*(1-c)+.62*c),power*(tint.b*(1-c)+c));
    }
}

export function fieldSamples(o,data,field,plate){
    const values=[];
    const put=(x,y,z,a,b,angle,r,g,blue)=>values.push(x,y,z,a,b,Math.cos(angle),Math.sin(angle),r,g,blue);
    if(field>=0)measured(data,field,plate,o.type===6,put,[7,10,11,23].includes(o.type));
    else model(o,put);
    return new Float32Array(values);
}

// Reduce the primary plate to spatial moments, once per visible field.
// Centroids and covariances constrain the two measured dimensions only.
// A nearby cloud core supplies a model depth, otherwise use a stratified
// depth prior. Alternate bands cannot change the cloud's geometry.
export function complexes(data,plate,cores){
    const [tile,cx=.5,cy=.5,sx=.49,sy=-.49]=plate;
    const project=projection(tile,[cx,cy,sx,sy]);
    const samples=[],cells=[];
    for(let y=0;y<320;y+=5)for(let x=0;x<384;x+=5){
        const [u,v]=project.local((x+2.5)/384,(y+2.5)/320);
        if(u*u+v*v>1.16)continue;
        let r=0,g=0,b=0;
        for(let j=0;j<5;j++){
            let k=4*((Math.floor(tile/8)*320+y+j)*3072+(tile%8)*384+x);
            for(let i=0;i<5&&x+i<384;i++,k+=4){
                r+=data[k]**2;g+=data[k+1]**2;b+=data[k+2]**2;
            }
        }
        const w=(r+g+b)/(3*25*255**2);
        if(w>.0008)samples.push({u,v,w,r:r/(25*255**2),g:g/(25*255**2),b:b/(25*255**2)});
    }
    // Weighted farthest-point initialisation, then Lloyd relaxation.
    for(let i=0;i<32&&samples.length;i++){
        let best=0,pick=null;
        const prev=cells[i-1];
        for(const s of samples){
            if(prev)s.dist=Math.min(s.dist,(s.u-prev.x)**2+(s.v-prev.y)**2);
            else s.dist=1;
            const score=s.dist*Math.sqrt(s.w);
            if(score>best){best=score;pick=s;}
        }
        if(!pick)break;
        cells.push({x:pick.u,y:pick.v});
    }
    for(let pass=0;pass<4;pass++){
        for(const c of cells)c.u=c.v=c.w=c.uu=c.uv=c.vv=c.r=c.g=c.b=0;
        for(const s of samples){
            let hit,best=Infinity;
            for(const c of cells){
                const d=(s.u-c.x)**2+(s.v-c.y)**2;
                if(d<best){best=d;hit=c;}
            }
            const m=s.w;
            hit.u+=m*s.u;hit.v+=m*s.v;hit.w+=m;
            hit.uu+=m*s.u*s.u;hit.vv+=m*s.v*s.v;hit.uv+=m*s.u*s.v;
            hit.r+=m*s.r;hit.g+=m*s.g;hit.b+=m*s.b;
        }
        for(const c of cells)if(c.w){c.x=c.u/c.w;c.y=c.v/c.w;}
    }
    return cells.filter(c=>c.w).map((c,i)=>{
        const {x,y,w}=c;
        const xx=c.uu/w-x*x,yy=c.vv/w-y*y,xy=c.uv/w-x*y;
        const theta=.5*Math.atan2(2*xy,xx-yy);
        const split=Math.hypot(xx-yy,2*xy);
        let z=.57*Math.sin((i+tile)*2.399963),best=.26;
        for(const core of cores){
            const d=(core.x-x)**2+(core.y-y)**2;
            if(d<best){z+=(1-d/best)*(core.z-z);best=d;}
        }
        const a=Math.sqrt(Math.max(.003,(xx+yy+split)*.91));
        const b=Math.sqrt(Math.max(.0016,(xx+yy-split)*.86));
        const scale=1-project.k*z;
        return {x:x*scale,y:y*scale,z,a,b,h:.10+.85*a,cs:Math.cos(theta),sn:Math.sin(theta),
            shear:.76*Math.sin(theta*3+i),rgb:[c.r/w,c.g/w,c.b/w]};
    });
}

// One trilinear volume per active layer. No image texture, projected UVs or
// screen-facing slices. Accumulate emissivity in RGB, material support in A.
export const resolution=48;
export function mediumVolume(cells,stars,matrix,out){
    const n=resolution,k=n/2.5,mid=(n-1)/2;
    out.fill(0);
    for(const c of cells){
        const w=3*c.a,depth=3*c.h+w*Math.abs(c.shear);
        const base=c.rgb,peak=Math.max(...base);
        const gain=1.6/(.12+peak);
        const lo=t=>Math.max(0,Math.floor(mid+t*k)),hi=t=>Math.min(n-1,Math.ceil(mid+t*k));
        const x0=lo(c.x-w),x1=hi(c.x+w),y0=lo(c.y-w),y1=hi(c.y+w);
        const z0=lo(c.z-depth),z1=hi(c.z+depth);
        for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
            const u=(x-mid)/k-c.x,v=(y-mid)/k-c.y;
            const along=c.cs*u+c.sn*v;
            const d=(along/c.a)**2+((c.cs*v-c.sn*u)/c.b)**2;
            if(d>10)continue;
            for(let z=z0;z<=z1;z++){
                const r2=d+(((z-mid)/k-c.z-along*c.shear)/c.h)**2;
                if(r2>11)continue;
                const f=161*Math.exp(-.5*r2)*Math.sqrt(peak);
                const j=4*(x+n*(y+n*z));
                for(let l=0;l<3;l++)out[j+l]=Math.min(255,out[j+l]+f*base[l]*gain);
                out[j+3]=Math.min(255,out[j+3]+f);
            }
        }
    }
    if(!stars)return;
    // Cloud-in-cell deposition of the very same objects used by the picker.
    // Log compression is for rendering. No synthetic source is catalogued.
    const {pos,light,count}=stars,e=matrix.elements;
    const stride=Math.max(1,Math.ceil(count/32768));
    for(let i=0;i<count;i+=stride){
        const j=3*i,x=pos[j],y=pos[j+1],z=pos[j+2];
        const u=mid+k*(e[0]*x+e[3]*y+e[6]*z),v=mid+k*(e[1]*x+e[4]*y+e[7]*z);
        const w=mid+k*(e[2]*x+e[5]*y+e[8]*z);
        if(Math.min(u,v,w)<0||Math.max(u,v,w)>=n-1)continue;
        const heat=smooth(light[j],.61,1.56);
        const gain=Math.min(170,Math.log1p(light[j+1]**2)*94);
        for(let a=0;a<8;a++){
            const X=(u|0)+(a&1),Y=(v|0)+((a>>1)&1),Z=(w|0)+(a>>2);
            const l=4*(X+n*(Y+n*Z));
            const power=gain*(1-Math.abs(X-u))*(1-Math.abs(Y-v))*(1-Math.abs(Z-w));
            out[l]=Math.min(255,out[l]+power*(1-.59*heat));
            out[l+1]=Math.min(255,out[l+1]+power*(.48+.23*heat));
            out[l+2]=Math.min(255,out[l+2]+power*(.26+.74*heat));
            out[l+3]=Math.min(255,out[l+3]+.8*power);
        }
    }
}

// Deterministically sample 3D ellipsoids for the thin scattering component.
// The diagnostic @splat view uses the same parcels as normal flight.
function parcels(cells){
    const out=new Float32Array(10*16384);
    let s=771;
    const rnd=()=>((s=Math.imul(s,1664525)+1013904223>>>0)+.5)/4294967296;
    const gaussian=()=>Math.sqrt(-2*Math.log(rnd()))*Math.cos(6.283185*rnd());
    for(let i=0;i<16384;i++){
        const c=cells[i%cells.length],a=gaussian()*c.a,b=gaussian()*c.b;
        const l=.007+.012*rnd();
        out.set([c.x+c.cs*a-c.sn*b,c.y+c.sn*a+c.cs*b,c.z+c.shear*a+c.h*gaussian(),
            l,l*.61,c.cs,c.sn,c.rgb[0]*.39,c.rgb[1]*.39,c.rgb[2]*.39],10*i);
    }
    return out;
}

export function splatRenderer(scene,format,lens='float recovery(vec3 direction){return 1.;}',optics={}){
    // Reuse a bounded set of geometries, including during filter changes.
    const slots=[];
    const base=new T.PlaneGeometry(2,2);
    const pixel=new T.Vector2(.72/format.width,.72/format.height);
    function allocate(){
        const geom=new T.InstancedBufferGeometry();
        geom.setIndex(base.index);geom.setAttribute('position',base.attributes.position);
        const uniforms={...optics,pixel:{value:pixel},strength:{value:0},spread:{value:1},limit:{value:.049},centre:{value:new T.Vector3()},toField:{value:new T.Matrix3()}};
        const mesh=new T.Mesh(geom,new T.ShaderMaterial({vertexShader:lens+vertexShader,fragmentShader,uniforms,
            depthTest:false,depthWrite:false,transparent:true,blending:T.AdditiveBlending,premultipliedAlpha:true}));
        mesh.frustumCulled=false;scene.add(mesh);
        return {mesh,geom,uniforms};
    }
    function begin(){for(const slot of slots)slot.mesh.visible=false;}
    function show(o,data,u,layer,only){
        const field=u.field.value,d=u.centre.value.length();
        const cells=u.resolvedMatter?.value?u.medium?.value?.userData.cells:null;
        if(!only&&!cells?.length)return;
        // Within our own disc the broad light is already integrated in
        // gasProjection. Use measured sources for the resolved points here.
        if(o.name==='vintergatan'&&d<=.56&&!only)return;
        // At sub-galaxy ranges a single large gas kernel can cover an
        // entire star field. Leave diffuse emission to the integral.
        const galaxy=o.type===6||o.type===22||o.type===14;
        const detail=only||o.name==='vintergatan'?1:galaxy?smooth(d,1.68,2.44):
            field>=0?smooth(d,.35,1.25):smooth(d,1.,2.2);
        if(!detail)return;
        if(!data||d>40||o.type>=17&&o.type<=21||o.type===25)return;
        const key=o.name+'|'+field;
        let slot=slots.find(item=>item.key===key);
        if(!slot){
            if(slots.length<4){slot=allocate();slots.push(slot);}
            else slot=slots.filter(item=>!item.mesh.visible).sort((a,b)=>a.age-b.age)[0];
            if(!slot)return;
            const values=cells?.length?parcels(cells):fieldSamples(o,data,-1,[]);
            if(!values.length)return;
            const geom=slot.geom;
            if(!slot.buffer||slot.buffer.array.length<values.length){
                geom.dispose();
                const buf=slot.buffer=new T.InstancedInterleavedBuffer(new Float32Array(values.length),10);
                for(const [name,n,k] of [['offset',3,0],['shape',4,3],['light',3,7]])
                    geom.setAttribute(name,new T.InterleavedBufferAttribute(buf,n,k));
            }
            slot.buffer.array.set(values);slot.buffer.needsUpdate=true;
            slot.count=values.length/10;
            slot.key=key;
        }
        slot.age=performance.now();
        const {uniforms,mesh}=slot;
        // The procedural sequence is stratified by radius and arm in
        // expectation. Thin subpixel kernels and preserve total flux by
        // increasing the footprint of the retained samples. Observed fields
        // always keep every sampled position.
        const count=field>=0?slot.count:Math.min(slot.count,Math.max(1200,Math.ceil(30000/(d*d))));
        slot.geom.instanceCount=count;
        uniforms.spread.value=Math.sqrt(slot.count/count);
        // The large, nearby kernels already contribute through the gas
        // integral. Bound only this extra diffuse pass, never star points.
        slot.only=only;
        const fade=1-smooth(d,16,40);
        const floor=field>=0&&(o.type===6||o.type===22)?.036:.22;
        const close=o.name==='vintergatan'?(only?.022+.978*smooth(d,.56,1.3):smooth(d,.56,1.3)):floor+(1-floor)*smooth(d,.02,1.3);
        uniforms.centre.value.copy(u.centre.value);
        uniforms.toField.value.copy(u.toField.value);
        uniforms.strength.value=u.gain.value*detail*fade*close*(only?1:.036);
        mesh.renderOrder=layer.renderOrder+.0001;
        mesh.visible=true;
        if(only&&d<=16)layer.visible=false;
    }
    return {begin,show,resize(w,h){
        pixel.set(.72/w,.72/h);
        for(const slot of slots)slot.uniforms.limit.value=slot.only?.049:Math.min(.032,22*pixel.y);
    }};
}
