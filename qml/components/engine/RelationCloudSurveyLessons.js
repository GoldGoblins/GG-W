// Local, decoded survey only. Source ordinals distinguish observations with
// identical rounded values. The answer uses exactly the quantity in the prompt.
const exercise=(key,value)=>({group:'geometry',input:'@x:'+key+'=',target:String(Math.round(value))});

// Two sparse prefix tables give random access without a list of questions.
// Keep whole groups in one split, including siblings around a common host.
function deck(name,groups,size,question,bytes=0,held=i=>i%11===10){
    const pages=Math.ceil(groups/32),train=new Uint32Array(pages+1),quiz=new Uint32Array(pages+1);
    for(let page=0;page<pages;page++){
        train[page+1]=train[page];quiz[page+1]=quiz[page];
        for(let i=page*32;i<Math.min(groups,(page+1)*32);i++)(held(i)?quiz:train)[page+1]+=size(i);
    }
    return {name,train:{length:train[pages]},quiz:{length:quiz[pages]},bytes:bytes+train.byteLength+quiz.byteLength,
        question(index,test=false){
            const prefix=test?quiz:train;
            if(!Number.isInteger(index)||index<0||index>=prefix[pages])throw RangeError('SURVEY_LESSON_INDEX');
            let lo=0,hi=pages;
            while(lo+1<hi){
                const mid=(lo+hi)>>1;
                if(prefix[mid]<=index)lo=mid;else hi=mid;
            }
            let offset=index-prefix[lo];
            for(let i=lo*32;i<groups;i++){
                if(held(i)!==Boolean(test))continue;
                const n=size(i);
                if(offset<n)return question(i,offset);
                offset-=n;
            }
            throw Error('SURVEY_LESSON_INDEX');
        }};
}

// Inverse-parallax estimate, not a posterior distance or a precision claim.
function parallax(key,mas){
    const p=Number(mas.toPrecision(4)),pc=1000/p,step=pc<999.5?1:pc<9995?10:100;
    return exercise(key+':'+p+'mas>'+(step===1?'':step)+'pc',pc/step);
}

export const desiTileHeld=(dr,tile)=>tile%dr.stride%11===10;
function desi(survey){
    const dr=survey.dr1,direct=dr.direct.length,tiles=dr.prefix.length-1;
    // One question per nonempty angular cell in each class/distance layer.
    // Repeated catalogue members of a cell are counts, not measured positions.
    const filled=new Uint8Array(tiles);
    for(let tile=0;tile<tiles;tile++){
        if(dr.prefix[tile+1]===dr.prefix[tile])continue;
        for(let i=0;i<16;i++)if(dr.count(tile*16+i))filled[tile]++;
    }
    return deck('DESI DR1',direct+tiles,i=>i<direct?1:filled[i-direct],(i,offset)=>{
        if(i<direct){
            // A linked object's preferred measurement can be CF4 or SDSS.
            // Read only the DESI-labelled value from the decoder's public row.
            const {info}=survey.read(survey.baseCount+dr.direct[i]);
            const z=/DESI (?:DR1|\d+) · z ([\d.e+-]+)/.exec(info);
            if(z){
                // Observed wavelength of a hypothetical 100 nm rest line.
                // Integer picometres preserve half-nm ties in the printed z.
                const shiftPm=Math.round(Number(z[1])*100000);
                return exercise('dz'+(i+1)+':100nm@z'+shiftPm/100000,(100000+shiftPm)/1000);
            }
            const star=/DESI DR1 · stjärna · parallax ([\d.e+-]+) mas/.exec(info);
            if(star)return parallax('dp'+(i+1),Number(star[1]));
            throw Error('SURVEY_DESI_MEASUREMENT');
        }
        const tile=i-direct,total=dr.prefix[tile+1]-dr.prefix[tile];
        for(let cell=tile*16;cell<(tile+1)*16;cell++){
            const n=dr.count(cell);
            if(n&&offset--===0)return exercise('dc'+cell+':'+n+'/'+total+'%',100*n/total);
        }
        throw Error('SURVEY_DESI_CELL');
    },filled.byteLength,i=>i<direct?i%11===10:desiTileHeld(dr,i-direct));
}

function gaia(survey){
    // Only named DR3 stars. HYG and illustrative stars also have type 1.
    const {words,f,baseCount}=survey,mask=new Uint32Array(Math.ceil(baseCount/32));
    for(let i=0;i<baseCount;i++){
        if((words[i*7+5]&255)===1&&survey.read(i).name.startsWith('Gaia DR3 '))mask[i>>>5]|=1<<(i&31);
    }
    const size=i=>{
        let n=0;
        for(let bits=mask[i];bits;bits&=bits-1)n++;
        return n;
    };
    return deck('Gaia DR3',mask.length,size,(block,offset)=>{
        let bits=mask[block];
        while(offset-->0)bits&=bits-1;
        const row=block*32+31-Math.clz32(bits&-bits),k=7*row;
        // build_distance_atlas.py stores the reciprocal-parallax distance in ly.
        return parallax('g'+row,3261.563777/Math.hypot(f[k],f[k+1],f[k+2]));
    },mask.byteLength);
}

function planets(survey){
    const hosts=Object.values(survey.systems);
    return deck('NASA Exoplanet Archive',hosts.length,i=>hosts[i].length,(host,j)=>{
        // Light time across the catalogued semimajor axis, independent of
        // orbital phase, inclination or the availability of a measured period.
        const au=Number(hosts[host][j][1].toPrecision(5)),seconds=au*149597870700/299792458;
        const [unit,scale]=seconds<999.5?['s',1]:seconds<999.5*60?['min',60]:seconds<999.5*3600?['h',3600]:['d',86400];
        return exercise('p'+host+'.'+j+':'+au+'AU/c>'+unit,seconds/scale);
    },hosts.length*8);
}

export function surveyLessons(survey){
    if(!survey)return [];
    const decks=[];
    if(survey.dr1)decks.push(desi(survey));
    if(survey.baseCount&&survey.words&&survey.f&&survey.read)decks.push(gaia(survey));
    if(survey.systems)decks.push(planets(survey));
    return decks.filter(d=>d.train.length&&d.quiz.length);
}
