// Compare two points along one world axis in a single observed scene.
// One integer unit = 1/1000 of a scene unit. No weights, labels or local
// point coordinates substitute for the cloud pose at observation time.
import {observeScene} from './RelationCloudLanguageScene.js';

const axes=3,pointLimit=8192,origin=16384,span=2*origin;
// Cap distinct values per axis, not pairs. Even the largest resulting
// deck has <51M questions, preserving exact integer strides in LabLessons.
const perAxis=4096;

function observations(scene){
    const {positions}=observeScene(scene);
    const {count,clouds,pointsPerCloud}=scene.geometry;
    const masks=new Uint8Array(span),point=new Uint16Array(axes*span);
    const distinct=new Uint16Array(axes*Math.min(count,perAxis)),sizes=[0,0,0];
    let used=0;
    // Visit clouds in turn. Keep a single genuine witness per value per
    // axis. The geometry bounds the centre norm by 8*sqrt(3), radius by 1.
    for(let i=0;i<count;i++){
        const id=(i%clouds)*pointsPerCloud+Math.floor(i/clouds);
        for(let axis=0;axis<axes;axis++){
            const v=Math.round(1000*positions[axes*id+axis])+origin;
            if(!(v>=0&&v<span))throw RangeError('RELATION_LESSON_COORDINATE');
            if(sizes[axis]>=perAxis||(masks[v]&(1<<axis)))continue;
            if(!masks[v])distinct[used++]=v;
            masks[v]|=1<<axis;
            point[axes*v+axis]=id;
            sizes[axis]++;
        }
    }
    // Partition points before taking pairs. The held subset is about a
    // third of point IDs. Both endpoints must belong to it for the quiz.
    const bins=Array.from({length:8*axes*2},()=>[]);
    for(let i=0;i<used;i++){
        const v=distinct[i],mask=masks[v];
        for(let axis=0;axis<axes;axis++)if(mask&(1<<axis)){
            const id=point[axes*v+axis];
            const held=(Math.imul(id,2654435761)>>>0)<0x55555555;
            bins[2*(axes*mask+axis)+Number(held)].push(id*span+v);
        }
    }
    return bins.map(b=>Uint32Array.from(b));
}

// Two distinct values can be compared on the first shared axis of their
// masks. A pair occurring on multiple axes therefore appears just once
// in each direction, even when the point witnesses differ between axes.
function partition(bins){
    const blocks=[[],[]],ends=[0,0];
    for(let a=1;a<8;a++)for(let b=a;b<8;b++){
        const common=a&b;
        if(!common)continue;
        const axis=31-Math.clz32(common&-common);
        for(let s=0;s<2;s++)for(let t=a===b?s:0;t<2;t++){
            const left=2*(axes*a+axis)+s,right=2*(axes*b+axis)+t;
            const n=bins[left].length,m=bins[right].length;
            const pairs=left===right?n*(n-1)/2:n*m;
            if(!pairs)continue;
            const part=s&t;
            ends[part]+=pairs;
            blocks[part].push(ends[part],left*64+right);
        }
    }
    return blocks.map(b=>Uint32Array.from(b));
}

export function relationLessons(model){
    const bins=observations(model.scene),[train,quiz]=partition(bins);
    const size=b=>2*(b.at(-2)??0);
    return {name:'Egna 3D-relationer',group:'geometry',
        train:{length:size(train)},quiz:{length:size(quiz)},
        bytes:bins.reduce((sum,b)=>sum+b.byteLength,train.byteLength+quiz.byteLength),
        question(i,test=false){
            const blocks=test?quiz:train;
            if(!Number.isInteger(i)||i<0||i>=size(blocks))throw RangeError('RELATION_LESSON_INDEX');
            const pair=Math.floor(i/2);
            let lo=0,hi=blocks.length/2;
            while(lo<hi){
                const mid=(lo+hi)>>1;
                if(blocks[mid*2]<=pair)lo=mid+1;else hi=mid;
            }
            const code=blocks[2*lo+1],offset=pair-(lo?blocks[2*lo-2]:0);
            const l=code>>6,r=code&63,left=bins[l],right=bins[r];
            // Diagonal blocks are triangles without the diagonal. Others
            // are Cartesian products. The low bit reverses the endpoints.
            const j=l===r?Math.floor((1+Math.sqrt(1+8*offset))/2):Math.floor(offset/left.length);
            const k=l===r?offset-j*(j-1)/2:offset%left.length;
            const a=i%2?right[j]:left[k],b=i%2?left[k]:right[j];
            const x=a%span-origin,y=b%span-origin;
            // Base-36 ID decodes into (axis, from, to) in radix 8192.
            const id=(((l>>1)%axes)*pointLimit+(a>>>15))*pointLimit+(b>>>15);
            return {group:'geometry',input:'@x:k'+id.toString(36)+','+x+','+y+'=',target:x>y?'1':'0'};
        }};
}
