// A single metre frame for rider, hand grips, pegs and saddle. +X is forward.
// Share the face surface and walking joints with the townspeople.
import * as T from '../../knowledge-cell/vendor/three.module.js';

export function astronomer(flying,{part,branch,tube,oval,random,material,seat},mountOnly=false){
    const wool=0x143050,edge=0x20506a,brass=0xc58a42,boot=0x462315,hair=0xd5ccaf;
    const ring=(x,y,z,r,w=.003)=>part(new T.TorusGeometry(r,w,6,36),brass,x,y,z,0,Math.PI/2);
    // h, lateral radius, longitudinal radius and bend along the spine.
    function drape(rows,c,fold=0){
        const g=new T.LatheGeometry(rows.map(([y,r])=>new T.Vector2(r,y)),56);
        const p=g.attributes.position;
        for(let i=0;i<p.count;i++){
            const [y,r,d,x=0]=rows[i%rows.length],a=Math.atan2(p.getX(i),p.getZ(i));
            const wave=1+fold*(Math.sin(11*a+.8*y)+.45*Math.cos(17*a+2*y));
            p.setXYZ(i,x+d*wave*Math.sin(a),y+fold*.22*Math.cos(a*3+2*y),r*wave*Math.cos(a));
        }
        g.computeVertexNormals();part(g,c,0,0,0);
    }
    if(!mountOnly){
        material(50);
        const hem=flying?.816:.247;
        material(54);
        drape([[hem,.264,.245],[hem+.05,.263,.239],[.93,.204,.163],[1,.188,.161],[1.28,.222,.17],[1.39,.166,.117],[1.44,.081,.078]],wool,.049);
        drape([[1.16,.267,.194],[1.195,.299,.196],[1.32,.293,.177],[1.414,.139,.108],[1.435,.094,.084]],edge,.042);
        material(50);
        drape([[1.648,.095,.106],[1.679,.143,.151],[1.735,.137,.132],[1.83,.112,.105,-.016],
            [1.971,.083,.086,-.041],[2.046,.059,.068,-.084],[2.088,.041,.045,-.166],
            [2.068,.022,.03,-.235],[2.02,.002,.003,-.285]],wool,.046);
        const brim=new T.CylinderGeometry(.278,.281,.018,56,1);
        const v=brim.attributes.position;
        for(let i=0;i<v.count;i++){
            const x=v.getX(i),z=v.getZ(i);
            v.setXYZ(i,1.08*x,v.getY(i)+.46*z*z+.077*x-.024*Math.sin(13*z),z);
        }
        brim.computeVertexNormals();part(brim,wool,0,1.676,0);
        tube(boot,0,1.729,0,.15,.133,.056,36);
        oval(boot,0,1,0,.173,.042,.212,28);
        // Curving, tapered locks follow the cheek, chest and slipstream.
        function strand(points,width,c){
            const curve=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)));
            const lock=new T.TubeGeometry(curve,10,width,5,false);
            const p=lock.attributes.position,axis=new T.Vector3(),v=new T.Vector3();
            for(let j=0;j<=10;j++){
                curve.getPointAt(j/10,axis);
                for(let i=0;i<=5;i++){
                    const k=6*j+i;
                    v.fromBufferAttribute(p,k).sub(axis).multiplyScalar(1-.98*(j/10)**2).add(axis);
                    p.setXYZ(k,v.x,v.y,v.z);
                }
            }
            lock.computeVertexNormals();part(lock,c,0,0,0);
        }
        for(let i=0;i<106;i++){
            const t=2*i/105-1,z=.075*t,col=[hair,0xf6ebd0,0xb7aa93,0xe5ddcb][i%4];
            const d=.073*random(),end=1.044+.19*t*t+d;
            const path=Array.from({length:7},(_,j)=>{
                const f=j/6,twist=Math.sin(i*1.37+f*10);
                return [.11-.061*t*t+(d+.078)*Math.sin(f*1.8)+.013*twist,
                    (1-f)*(1.495+.057*t*t)+f*end,z*(1+.41*Math.sin(f*3))+.012*twist];
            });
            strand(path,.007+.009*random(),col);
            if(i%2===0)strand([[-.06,1.658,z],[-.139,1.503+d,z*1.54],
                [-.193-d,1.399+d,z*1.85],[-.197-d-(flying?.43:.049),flying?1.488+d:1.168+d,z*1.92]],.012+.014*random(),col);
        }
        for(const s of [-1,1]){
            oval(hair,.124,1.516,s*.033,.018,.014,.042,12,s*.34);
            oval(hair,.11,1.625,s*.04,.012,.009,.034,12,s*.19);
            seat(false);
            const z=s*.15;
            material(flying?50:42);
            if(flying){
                branch(wool,[0,.907,z],[.352,.868,z*1.27],.111,.087);
                branch(boot,[.352,.868,z*1.27],[.305,.496,z*1.39],.083,.058);
                oval(boot,.361,.475,z*1.39,.145,.063,.071,16,0,0,.02);
                oval(boot,.352,.868,z*1.27,.086,.084,.093,16);
                branch(brass,[.317,.603,z*1.37],[.315,.588,z*1.37],.075,.075);
            }else{
                tube(boot,0,.245,z*.69,.059,.078,.36,16);
                oval(boot,.047,.069,z*.69,.151,.067,.071,16);
            }
            material(flying?50:43);
            const elbow=flying?[.025,1.126,.273*s]:[0,1.048,.252*s];
            const grip=flying?[.315,1.341,.248*s]:[.104,.731,.256*s];
            branch(wool,[flying?-.149:0,1.303,.197*s],elbow,.116,.085);
            oval(edge,...elbow,.092,.091,.092,14);
            branch(edge,elbow,grip,.087,.059);
            oval(boot,...grip,.057,.055,.047,16);
            for(let i=-2;i<2;i++)oval(boot,grip[0]+.031,grip[1]-.026,grip[2]+i*.019,.035,.033,.011,9);
            for(const f of [.06,.21,.76,.81]){
                const p=elbow.map((x,j)=>x+(grip[j]-x)*f);
                branch(brass,p,p.map((x,j)=>x+.027*(grip[j]-elbow[j])),.091-f*.027,.09-f*.027);
            }
            material(51);
            seat(flying);
            ring(.129,1.589,.038*s,.031,.0036);
            branch(brass,[.128,1.59,.069*s],[.004,1.599,.094*s],.003,.002);

        }
        branch(brass,[.129,1.594,-.01],[.129,1.594,.01],.003,.003);
        for(const [x,y,z] of [[.135,1.73,.038],[-.202,1.27,0],[.175,1.003,0]]){
            ring(x,y,z,.044,.005);ring(x,y,z,.031,.002);
            oval(0x28bea8,x,y,z,.012,.018,.018,14);
        }
        drape([[hem+.022,.269,.247],[hem+.034,.268,.246]],brass,.049);
        tube(brass,0,1.707,0,.154,.152,.008,36);
        oval(brass,-.285,2.018,0,.017,.024,.016);
    }
    if(!flying)return;
    seat(false);
    material(51);
    for(const s of [-1,1]){
        branch(brass,[-.155,.748,.073*s],[.166,.404,.205*s],.016,.021);
        branch(brass,[.166,.404,.205*s],[.492,.404,.205*s],.018,.024);
        branch(brass,[.486,.403,.209*s],[.49,.733,.033*s],.014,.016);
        oval(brass,.351,.403,.205*s,.169,.018,.091,20);
        oval(boot,.351,.419,.205*s,.158,.011,.077,20);
        branch(boot,[.315,1.341,.166*s],[.315,1.341,.314*s],.023,.023);
    }
    material(50);
    oval(boot,-.035,.808,0,.291,.082,.141,24);
    oval(boot,-.255,.949,0,.081,.205,.157,18,0,0,.38);
    for(const x of [-.205,-.105,.075,.187])oval(brass,x,.804,.131,.011,.011,.011);
    // The splat rider carries its own mantle. Keep this one on the fallback only.
    if(!mountOnly){
        material(53);
        const cloak=new T.PlaneGeometry(1,1,32,14),p=cloak.attributes.position;
        for(let j=0;j<=14;j++)for(let i=0;i<=32;i++){
            const s=i/16-1,t=j/14,fold=Math.cos(5*Math.PI*s+1.6*t);
            p.setXYZ(j*33+i,-.21-t*(.76+.088*Math.cos(8*s)),
                1.399-.165*s*s-.271*t+.085*t*t+(.023+.042*t)*fold,.214*s*(1+.58*t));
        }
        cloak.computeVertexNormals();
        const idx=Array.from(cloak.index.array);
        cloak.setIndex(idx.concat([...idx].reverse()));
        for(let i=0;i<32;i++){
            const a=new T.Vector3().fromBufferAttribute(p,462+i),b=new T.Vector3().fromBufferAttribute(p,463+i);
            branch(brass,a.toArray(),b.toArray(),.006,.006);
        }
        part(cloak,edge,0,0,0);
    }
    material(50);
    branch(0x653419,[-1.03,.692,0],[.76,.729,0],.053,.037);
    branch(0x653419,[.73,.729,0],[1.12,.905,0],.04,.026);
    for(let i=0;i<113;i++){
        const theta=i*2.39996,r=.223*Math.sqrt((i+.5)/113);
        const dy=r*Math.sin(theta),dz=r*Math.cos(theta);
        const mid=[-1.09,.698+dy*.69,dz*.65];
        const straw=[0x865229,0x502e14,0xc1894e,0x975e21][i%4];
        branch(straw,[-.674,.687+dy*.19,dz*.19],mid,.011,.021);
        branch(straw,mid,[-1.37-.39*random(),.77+dy,dz],.022,.003);
    }
    material(51);
    for(const [x,r] of [[-.726,.074],[-.769,.081],[-.973,.141],[.518,.055],[.563,.054]]){
        tube(brass,x,.714+x*.02,0,r,r,.03,32,0,0,Math.PI/2);
    }
    branch(brass,[.604,.726,0],[.543,1.159,0],.033,.026);
    branch(brass,[.543,1.159,0],[.315,1.341,0],.026,.018);
    branch(brass,[.315,1.341,-.299],[.315,1.341,.299],.017,.017);
    branch(brass,[1.117,.917,0],[1.16,1.014,0],.013,.018);
    branch(brass,[1.16,1.014,0],[1.256,1.01,0],.018,.011);
    branch(brass,[1.256,1.01,0],[1.256,.915,0],.008,.005);
    for(const y of [.786,.914])tube(brass,1.256,y,0,.061,.055,.018,16);
    for(const z of [-.048,.048])tube(brass,1.256,.85,z,.005,.005,.13,8);
    material(52);oval(0xffad38,1.256,.85,0,.048,.069,.048,16);
}
