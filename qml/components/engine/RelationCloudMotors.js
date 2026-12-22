// SI units. Game setups inspired by rallycross, Rally1 and two street builds.
// rev limits set by the final drive. Peak power in kW, mass includes driver.
// https://www.media.stellantis.com/em-en/peugeot-sport/press/updated-peugeot-208-wrx-2018-technical-data-sheet-june-2018
// https://toyotagazooracing.com/wrc/cars/2025/
export const garage=[
    // id, label, axle spacing, length, mass, power, gear limits (km/h), paint, motif, contrast
    ['focus','Ford Focus RS RX',2.65,4.39,1300,447,[64,96,129,160,187,209],0xd7dfe2,0x283546,0xff4816],
    ['ds3','Citroën DS3 RX',2.46,3.98,1280,425,[59,89,119,150,178,203],0xf3eeeb,0xb70c13,0xffbc13],
    ['208','Peugeot 208 WRX',2.49,3.965,1300,447,[62,95,126,157,184,210],0x143180,0xe90a19,0xe9eff5],
    ['yaris','Toyota GR Yaris Rally1',2.63,4.225,1260,276,[72,109,144,177,205],0xf2f2ee,0xd80915,0x11151c],
    ['natt','Nattfalk GT · turbo',2.68,4.58,1430,380,[78,115,157,199,241,284],0x41129d,0x0ae7d1,0x79ffff],
    ['volt','Volt S · turbo',2.57,4.42,1370,329,[74,112,150,193,234,264],0xff5508,0x232131,0xc0ff15]
].map(([id,name,axle,length,mass,power,gears,paint,motif,accent],i)=>
    ({id,name,axle,length,mass,power,gears,paint,motif,accent,street:i>=4}));
export const surfaces={
    asfalt:[1.19,.015],grus:[.77,.034],sand:[.54,.092],gräs:[.65,.054],snö:[.37,.043],is:[.18,.023]
};
const limit=(v,a,b)=>Math.max(a,Math.min(v,b));
const ease=(a,b,k)=>a+(b-a)*Math.min(1,k);
export function gearbox(a,car,h,turn,gas,brake,terrain,slope,pace=1){
    const [grip,loss]=surfaces[terrain],g=9.81;
    const v=a.velocity,speed=Math.abs(v),kmh=speed*3.6;
    const bike=car.kind==='motorcykel'||car.kind==='cross';
    const off=car.kind==='cross',paved=terrain==='asfalt';
    const wet=limit(a.wet||0,0,1);
    const tyre=bike?(off?(paved?.82:1.16):(paved?1.04:.75)):1;
    const mu=grip*tyre*(car.street?(terrain==='asfalt'?1:.79):car.id==='yaris'&&terrain!=='asfalt'?1.09:1)*(1-.24*wet);
    const max=mu*g*Math.cos(slope),wheel=Math.sign(v),stopping=v*gas<0;
    let gear=a.gear||1;
    if(kmh>car.gears[gear-1]&&gear<car.gears.length)gear++;
    else if(gear>1&&kmh<car.gears[gear-2]*.83)gear--;
    a.cut=gear!==a.gear?.076:Math.max(0,a.cut-h);
    a.gear=gear;
    const rev=kmh/(v<0?43:car.gears[gear-1]);
    a.rpm=Math.round(limit(rev*7900,gas&&!stopping?3650:1030,8050));
    a.turbo=ease(a.turbo,gas>0&&!stopping&&!brake?1:0,h*(gas?6:11));
    const power=car.power*1000*(bike?.94:.57+.43*a.turbo)*.86*(1-.65*(rev-.86)**2);
    const throttle=gas*pace*(a.cut||brake?0:1);
    const thrust=stopping?-wheel*max:throttle*power/(car.mass*Math.max(7,speed));
    const drag=(bike?(off?.365:.218):car.street?.39:.65)*v*speed/car.mass;
    const drive=limit(thrust,-max,max);
    const retard=loss*g+(brake?max:!gas?.55:0);
    const next=v+(drive-drag-g*Math.sin(slope))*h;
    const forward=Math.sign(next)*Math.max(0,Math.abs(next)-retard*h);
    a.velocity=limit(stopping&&next*v<=0?0:forward,-43/3.6,car.gears.at(-1)/3.6);
    a.brake=brake||stopping;
    if(bike){
        // Steering requests a path curvature at low speed, then a lean angle.
        // Combined tyre forces leave less lateral grip under acceleration.
        const load=limit((a.velocity-v)/h/Math.max(.1,max),-1,1);
        const grip=max*Math.sqrt(Math.max(.12,1-.87*load*load));
        const leanLimit=off?.79:1.01;
        const request=turn*Math.min(leanLimit,Math.atan(.46*v*v/(g*car.axle)));
        const target=limit(request,-Math.atan(grip/g),Math.atan(grip/g));
        const decaying=Math.abs(target)<Math.abs(a.bank);
        a.bank+=(target-a.bank)*(1-Math.exp(-h*(decaying?8:off?7:5.7)));
        const side=limit(g*Math.tan(a.bank),-grip,grip);
        const curve=limit(side/Math.max(.6,v*v),-.48/car.axle,.48/car.axle);
        a.steer=ease(a.steer,speed<1?.41*turn:Math.atan(car.axle*curve),h*11);
        a.spin=v*curve;
        a.slip=ease(a.slip,turn*load*(paved?.012:.068)*Math.min(1,speed/7),h*8);
        const travel=off?.11:.069;
        a.trim=ease(a.trim,slope+travel*load,h*12);
        a.stride=(a.stride-a.velocity*h/car.tyreRadius)%(Math.PI*2);
        a.surface=terrain;
        return a.spin*h;
    }
    a.steer=ease(a.steer,turn*.56/(1+.0029*v*v),h*(turn?6.7:10));
    // Bicycle model. Combined acceleration consumes tyre grip, so a turn
    // under power can rotate the chassis faster than the direction of travel.
    const wanted=v*Math.tan(a.steer)/car.axle;
    const lateral=max*Math.sqrt(Math.max(.12,1-(.84*drive/max)**2));
    const bound=lateral/Math.max(1,speed);
    const rate=limit(wanted,-bound,bound);
    a.spin=ease(a.spin,rate+(wanted-rate)*(brake?.65:.085),h*(brake?7:10));
    const drift=(brake?.32:.06)*a.steer*speed+(a.spin-rate)*.31;
    a.slip=ease(a.slip,limit(drift,-.85,.85),h*(brake?4.7:6*mu+2));
    a.bank=ease(a.bank,limit(v*rate*.006,-.085,.085),h*9);
    a.trim=ease(a.trim,slope+limit((a.velocity-v)*.0035/h,-.045,.045),h*10);
    a.stride=(a.stride-a.velocity*h/.337)%(Math.PI*2);
    a.surface=terrain;
    return a.spin*h;
}

// A seed describes one recipe, not a stored mesh. Numeric suffixes let a
// player share a design without shipping geometries or touching the save.
export const families=['rally','tuner','bil','lastbil','truck','motorcykel','cross','cykel','skateboard','inlines',
    'surfbräda','kite','båt','skepp','fartyg','svävare','flygplan','glidare','fallskärm','rymdskepp','satellit','tåg'];
const chassis={
    motorcykel:[1.42,260,131,256],cross:[1.49,179,42,133],cykel:[1.12,93,.63,55],
    inlines:[.42,83,.36,36],skateboard:[.65,87,.39,38],truck:[1.43,3350,44,26],
    tåg:[7,32000,670,123],surfbräda:[1.66,84,.8,33],kite:[1.4,87,2.1,70],
    båt:[2.6,730,88,68],fartyg:[6.5,12400,433,44],skepp:[6,8900,121,29]
};
export const watercraft=['surfbräda','kite','båt','skepp','fartyg'];
export const airborne=['svävare','flygplan','fallskärm','glidare','satellit','rymdskepp'];
export function vehicle(code){
    const fixed=garage.find(c=>c.id===code);
    if(fixed)return {...fixed,kind:fixed.street?'tuner':'rally',code,wing:1,track:.847,spokes:fixed.id==='focus'?10:8};
    const [kind,seed='1']=code.split(':');
    if(!families.includes(kind)||!/^\d{1,32}$/.test(seed))throw new RangeError('Ogiltigt fordon');
    let z=1337;
    for(const c of code)z=Math.imul(z^c.charCodeAt(0),16777619)>>>0;
    function next(){
        z=(Math.imul(z,1664525)+1013904223)>>>0;
        return z/4294967296;
    }
    const street=kind==='tuner',base=garage[Math.floor(next()*(street?2:4))+(street?4:0)];
    const truck=kind==='lastbil',road=kind==='bil',scale=.91+next()*.19;
    const axle=truck?3.9+next()*1.25:base.axle*scale;
    const length=truck?axle+3.18:axle+1.41+.42*next();
    const mass=Math.round(truck?6400+next()*5800:base.mass*(.86+.25*next())*scale);
    const power=Math.round(truck?230+next()*190:road?70+next()*126:base.power*(.78+.52*next()));
    const ratio=truck?.5:road?.91:.88+next()*.2;
    const paint=Math.floor(next()*0xffffff),accent=[0x79ffff,0xf33008,0xffd937,0x33f289,0xce39ff][Math.floor(next()*5)];
    const spec=chassis[kind],cross=kind==='cross',bike=kind==='motorcykel'||cross;
    return {...base,kind,code,seed,name:kind[0].toUpperCase()+kind.slice(1)+' · '+seed,
        length,axle,mass,power,paint,accent,motif:next()>.5?0x121523:0xe9f0f3,
        gears:base.gears.map(x=>Math.round(x*ratio)),shape:next(),track:.82+next()*.058,
        wing:road?0:.58+next()*.65,spokes:5+Math.floor(next()*8),scale,street,
        ...(spec?{axle:spec[0],mass:spec[1],power:spec[2]*scale,gears:[spec[3]*scale]}:{}),
        ...(bike?{length:spec[0]+(cross?.71:.634),track:0,tyreRadius:cross?.355:.317,
            gears:(cross?[.28,.45,.61,.8,1]:[.34,.51,.65,.79,.91,1]).map(q=>Math.round(q*spec[3]*scale))}:{})};
}
