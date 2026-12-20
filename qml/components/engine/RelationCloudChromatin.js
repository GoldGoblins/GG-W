// Distances in ångströms, positions from the 1KX5 reference. ATOM sites
// only. The lines show short covalent-distance contacts, not bond orders.
import {referenceSite,siteGeometry} from './RelationCloudChromatinData.js';

let model;
export function nucleosome(){
    if(model)return model;
    const bytes=typeof Uint8Array.fromBase64==='function'?Uint8Array.fromBase64(siteGeometry):
        Uint8Array.from(atob(siteGeometry),c=>c.charCodeAt(0));
    const data=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
    const atoms=[],edges=[],strand=[[],[]],buckets=new Map();
    const cell=(x,y,z)=>x+512*y+262144*z;
    const radius={C:.76,N:.71,O:.66,S:1.05,P:1.07};
    const nearest={};
    for(let i=0;i<bytes.length;i+=8){
        const p=[0,2,4].map(j=>data.getInt16(i+j,true)/250);
        const s='CONPS'[bytes[i+6]],group=bytes[i+7],index=atoms.length;
        if(!s||group>9)throw Error('PDB');
        const a={s,group,p};
        const [x,y,z]=p.map(t=>Math.floor(t/2.5));
        const [xx,yy,zz]=p;
        for(let l=x-1;l<=x+1;l++)for(let m=y-1;m<=y+1;m++)for(let n=z-1;n<=z+1;n++){
            const others=buckets.get(cell(l,m,n));
            if(!others)continue;
            for(const k of others){
                const b=atoms[k];
                if(b.group!==group)continue;
                const d2=(xx-b.p[0])**2+(yy-b.p[1])**2+(zz-b.p[2])**2;
                if(d2>=1&&d2<=(radius[s]+radius[b.s]+.28)**2)edges.push([k,index]);
            }
        }
        const id=cell(x,y,z);
        if(!buckets.has(id))buckets.set(id,[]);
        buckets.get(id).push(index);
        if(group<=1&&s==='P')strand[group].push(p);
        if(nearest[s]==null||Math.hypot(...p)<Math.hypot(...atoms[nearest[s]].p))nearest[s]=index;
        atoms.push(a);
    }
    if(atoms[referenceSite]?.s!=='P'||nearest.P!==referenceSite)throw Error('PDB reference');
    return model={atoms,edges,strand,nearest,referenceSite};
}
export function localAtom(chosen,element='P'){
    const {atoms,nearest,referenceSite}=nucleosome();
    return chosen?.material==='leaf'&&atoms[chosen.index]?.s===element?chosen.index:
        nearest[element]??referenceSite;
}
