import * as T from '../../knowledge-cell/vendor/three.module.js';

// Bodies in the local solver are expressed in metres. Only their render
// transform differs between the island and a body-fixed planetary site.
export function stoneView(scene){
    const material=new T.ShaderMaterial({
        vertexShader:`
            varying vec3 n;
            void main(){
                n=normalMatrix*normal;
                gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);
            }`,
        fragmentShader:`
            varying vec3 n;
            void main(){
                float key=max(0.,dot(normalize(n),normalize(vec3(-.6,.7,.5))));
                gl_FragColor=vec4(vec3(.21,.17,.13)*(.18+.82*key),1.);
            }`
    });
    const rocks=new T.InstancedMesh(new T.IcosahedronGeometry(1,1),material,32);
    rocks.frustumCulled=false;scene.add(rocks);
    const m=new T.Matrix4(),p=new T.Vector3(),v=new T.Vector3(),inverse=new T.Matrix3();
    return (b,axes=null,up=null,range=0)=>{
        rocks.count=b?.stones.length??0;
        rocks.visible=!!rocks.count;
        if(!rocks.count)return;
        if(axes)inverse.copy(axes).transpose();
        for(const [i,s] of b.stones.entries()){
            if(axes){
                p.fromArray(b.normal).multiplyScalar(b.radius+s.y)
                    .addScaledVector(v.fromArray(b.east),s.x).addScaledVector(v.fromArray(b.north),s.z)
                    .applyMatrix3(inverse).addScaledVector(up,-range);
            }else p.set(s.x,s.y,s.z);
            rocks.setMatrixAt(i,m.makeScale(s.r,s.r,s.r).setPosition(p));
        }
        rocks.instanceMatrix.needsUpdate=true;
    };
}
