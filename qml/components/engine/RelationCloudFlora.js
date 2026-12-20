// Botanical assets share the atlas' block reader. The botanical names are
// those of the source forms. Placement is an ecological illustration, not
// a surveyed occurrence of any of these species at a particular coordinate.
import {herbarium} from './RelationCloudPlants.js';
import {compressed} from './RelationCloudForecastAtlas.js';

export {herbarium};
const names={
    gräs:'meadow',gräsmatta:'lawn',majs:'maize',vete:'wheat',havre:'oats',korn:'barley',raps:'rapeseed',
    solros:'sunflower',potatis:'potato',beta:'beet',råg:'rye',lin:'flax',bovete:'buckwheat',
    ärta:'pea',ärt:'pea',böna:'bean',lupin:'lupin',vallmo:'poppy',blåklint:'cornflower',
    nässla:'nettle',brännässla:'nettle',vass:'reeds',salvia:'sage',jordgubbe:'strawberry',
    havsgräs:'turtleGrass',sjögräs:'turtleGrass',sköldpaddsgräs:'turtleGrass',alg:'seaFeather',
    blåbär:'blueberry',hallon:'raspberry',tomat:'tomato',lök:'onion',vitlök:'garlic',morot:'carrot',
    spenat:'spinach',lavendel:'lavender',ros:'shrubRose',maskros:'dandelion',tusensköna:'daisy',
    rödklöver:'redClover',vitklöver:'whiteClover',prästkrage:'oxeyeDaisy',klöver:'whiteClover',
    näckros:'whiteWaterLily','vit näckros':'whiteWaterLily','gul näckros':'yellowPondLily',
    ormbunke:'woodFern',örnbräken:'bracken',ramslök:'wildGarlic',vitsippa:'woodAnemone',
    murgröna:'ivy',kaveldun:'cattail',svärdslilja:'yellowIris',älggräs:'meadowsweet',äng:'meadow',
    bladvass:'reeds',andmat:'duckweed',starr:'sedge',fackelblomster:'purpleLoosestrife'
};
const clean=x=>String(x??'').normalize('NFC').toLowerCase().replace(/[-_ ]+/g,'');
const aliases=new Map();
for(const [id,p] of Object.entries(herbarium)){
    for(const word of [id,p.label,p.nameScope==='species'&&p.scientificName])
        if(word)aliases.set(clean(word),id);
}
for(const [sv,id] of Object.entries(names))if(id)aliases.set(clean(sv),id);

export function plantNamed(input){
    return herbarium[aliases.get(clean(input))]??null;
}
export function plantLabel(p){
    return p.label+(p.scientificName?' · '+p.scientificName:'')+' · '+Math.round(100*p.height)+' cm';
}

// Position and attachment are stored as signed 16-bit integers. Keep the
// normal and leaf data at byte precision on the GPU. The two UV components
// are deliberately distinct from the leaf's hinge and the flex of the stem.
export async function plantBlock(spec,variant=0,lod=0){
    const row=spec?.blocks[3*variant+lod];
    if(!row||!Number.isInteger(variant)||!Number.isInteger(lod)||lod<0||lod>2)
        throw new RangeError('Okänd växtvariant');
    const [offset,length,triangles]=row;
    const b=await compressed('Herbarium',offset,offset+length);
    const v=new DataView(b.buffer,b.byteOffset,b.byteLength);
    const n=v.getUint32(0,true),m=v.getUint32(4,true),scale=v.getFloat32(8,true);
    if(!(n>0&&n<=65536&&scale>0&&scale<.001)||m!==3*triangles||12+22*n+2*m!==b.length)
        throw new RangeError('Skadat växtblock');
    const position=new Float32Array(3*n),joint=new Float32Array(3*n),normal=new Int8Array(3*n);
    const colour=new Uint8Array(4*n),tissue=new Uint8Array(3*n);
    let extent=0;
    for(let i=0,k=12;i<n;i++,k+=22){
        for(let j=0;j<3;j++){
            const x=v.getInt16(k+2*j,true)*scale;
            position[3*i+j]=x;
            extent=Math.max(Math.abs(x),extent);
            joint[3*i+j]=v.getInt16(k+6+2*j,true)*scale;
            normal[3*i+j]=v.getInt8(k+12+j);
            colour[4*i+j]=b[k+15+j];
            tissue[3*i+j]=b[k+19+j];
        }
        colour[4*i+3]=b[k+18];
    }
    const indices=new Uint16Array(m);
    for(let i=0,k=12+22*n;i<m;i++,k+=2){
        indices[i]=v.getUint16(k,true);
        if(indices[i]>=n)throw new RangeError('Skadat växtindex');
    }
    return {position,joint,normal,colour,tissue,indices,extent};
}

export function fieldNoise(i,j,salt=0){
    let h=Math.imul(i,198491317)^Math.imul(j,6542989)^Math.imul(salt+17,281117381);
    h=Math.imul(h^(h>>>16),0x7feb352d);h=Math.imul(h^(h>>>15),0x846ca68b);
    return ((h^(h>>>16))>>>0)/4294967296;
}

const palette={
    lagoon:['turtleGrass','turtleGrass','turtleGrass','seaFeather'],
    reef:['antlerAlga','reefRose','coralWeed','scrollAlga','redOgo','seaCactus','blueFork','cushionSponge'],
    shore:['meadow','meadow','meadow','sedge','sedge','stonecrop'],
    grove:['woodFern','hartsTongue','fiddlehead','woodFern','ostrichFern'],
    damp:['sedge','sedge','rush','rush','meadowsweet','purpleLoosestrife'],
    wood:['woodFern','woodFern','bracken','woodAnemone','sorrel','wildGarlic','blueberry'],
    boreal:['blueberry','woodFern','woodAnemone','fiddlehead','bracken'],
    savanna:['meadow','meadow','meadow','dryStems','hay'],
    arid:['dryStems','thistle','stonecrop','sage'],
    pasture:['meadow','meadow','whiteClover','plantain','daisy','dandelion','redClover'],
    meadow:['meadow','meadow','meadow','oxeyeDaisy','brownKnapweed','greatBurnet','yarrow','redClover'],
    field:['cornflower','chamomile','poppy','corncockle','charlock'],
    lawn:['lawn','lawn','lawn','lawn','whiteClover','daisy','plantain','dandelion'],
    marsh:['reeds','rush','cattail','sedge','yellowIris','floweringRush'],
    bank:['sedge','meadowsweet','purpleLoosestrife','marshMarigold','butterbur'],
    pool:['whiteWaterLily','yellowPondLily','frogbit']
};

export function community(key,s){
    const list=palette[key];
    return list?list[Math.max(0,Math.min(list.length-1,Math.floor(s*list.length)))]:null;
}

// The same plant keeps its seed across every camera level and through
// rewind. Smoothly taper subpixel shoots rather than pop a whole patch.
export function plantDetail(spec,metres,scale=1,zoom=1){
    const d=Math.max(0,metres)/(scale*zoom);
    return d<spec.distances[1]?2:d<spec.distances[0]?1:0;
}
