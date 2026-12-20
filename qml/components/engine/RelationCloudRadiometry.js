// Wavelength-domain photometry. A sample i represents a 1 nm bin at 360+i nm.
// RGB only appears at the sensor. All energy fractions use the incident SPD,
// not the observer's photopic luminosity function or the display tone curve.
import {cmf,daylight} from './RelationCloudCieData.js';
import {solarIrradiance,solarError,nk,discs,measured} from './RelationCloudSpectralData.js';

export const nm=Object.freeze(cmf[0].map((_,i)=>360+i));
const H=6.62607015e-34,C=299792458,K=1.380649e-23;
const sum=values=>values.reduce((s,x)=>s+x,0);
const dot=(a,b)=>{let r=0;for(let i=0;i<a.length;i++)r+=a[i]*b[i];return r;};
const ones=nm.map(()=>1);
const clamp=(v,lo=0,hi=1)=>Math.min(hi,Math.max(lo,v));

// Selected neutral emission components from the NIST Handbook. Relative
// line weights illustrate the tabulation, not an LTE excitation solver.
export const lamps={
    väte:[[388.9049,6],[397.0072,8],[410.174,15],[434.0462,30],[486.12786,30],
        [486.12870,10],[486.13615,60],[656.27110,90],[656.27248,30],[656.28518,180]],
    natrium:[[588.995,1000],[589.5924,500]],
    helium:[[447.1479,200],[447.168,25],[501.5678,100],[587.56148,500],[587.56404,250],
        [587.59663,120],[667.81517,200],[706.51771,100],[706.52153,60]],
    kvicksilver:[[404.6563,400],[435.8328,1000],[546.0735,500],[576.9598,50],[579.0663,60]]
};
export function planckRadiance(wavelengthNM,kelvin){
    // W m^-2 sr^-1 nm^-1, per unit projected emitting area.
    if(!(wavelengthNM>0&&kelvin>=0&&Number.isFinite(wavelengthNM+kelvin)))throw RangeError('Planck');
    const m=wavelengthNM*1e-9;
    if(!kelvin||H*C/(m*K*kelvin)>709)return 0;
    return 2*H*C*C*1e-9/(m**5*Math.expm1(H*C/(m*K*kelvin)));
}
function lines(entries){
    const value=nm.map(()=>0);
    for(const [w,power] of entries){
        const i=Math.floor(w)-360,f=w-360-i;
        if(i<0||w>830)throw RangeError('360–830 nm');
        value[i]+=(1-f)*power;
        if(f)value[i+1]+=f*power;
    }
    return value;
}
export function xyzToLinear([x,y,z]){
    return [3.24096994*x-1.53738318*y-.49861076*z,
        -.96924364*x+1.87596750*y+.04155506*z,.05563008*x-.20397696*y+1.05697151*z];
}
export function toSRGB(rgb){
    return rgb.map(v=>Math.round(255*clamp(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055)));
}
function trim(rgb,gain=1){
    return rgb.map(v=>Math.max(0,v)*gain);
}
const illuminants=new Map();
export function illuminant(key='sol'){
    if(illuminants.has(key))return illuminants.get(key);
    let values,label,uncertainty,unit='rel.';
    if(key==='sol'){
        values=solarIrradiance;label='TSIS-1 · sol utanför atmosfären vid 1 au';
        uncertainty=solarError;unit='W/m²/nm';
    }else if(key==='d65'){
        values=daylight;label='CIE D65 · dagsljus';
    }else if(Object.hasOwn(lamps,key)){
        values=lines(lamps[key]);label='NIST · '+key+' · valda emissionslinjer';
    }else if(key.startsWith('nm:')){
        const wave=Number(key.slice(3));
        if(!Number.isFinite(wave))throw RangeError('nm');
        values=lines([[wave,1]]);label=wave+' nm';
    }else if(key.startsWith('K:')){
        const T=Number(key.slice(2));
        values=nm.map(w=>planckRadiance(w,T));
        label=T+' K · svartkropp';unit='W/m²/sr/nm';
    }else throw RangeError('Okänd spektralkälla');
    const total=sum(values),xyz=cmf.map(c=>dot(c,values)),rgb=xyzToLinear(xyz);
    // Relative exposure per light source. A perfect diffuser just reaches
    // display white in the strongest channel. No auto gain per material.
    const gain=1/Math.max(...rgb,1e-8); // finite dark limit even for subnormals at very low T
    const out={values,unit,label,key,uncertainty,xyz,total,gain,white:trim(rgb,gain)};
    if(illuminants.size>=16)illuminants.delete(illuminants.keys().next().value);
    illuminants.set(key,out);
    return out;
}
export function tristimulus(source,response=ones){
    const spd=typeof source==='string'?illuminant(source):source;
    let x=0,y=0,z=0;
    for(let i=0;i<nm.length;i++){
        const w=spd.values[i]*response[i];
        x+=w*cmf[0][i];y+=w*cmf[1][i];z+=w*cmf[2][i];
    }
    const den=x+y+z;
    const linear=trim(xyzToLinear([x,y,z]),spd.gain);
    return {xyz:[x,y,z],xy:den?[x/den,y/den]:null,linear,rgb:toSRGB(linear)};
}

// Unpolarised air-to-bulk interface, eta=n+i k. h is the normal
// wavevector in units of the incident wavenumber. This form does not
// need a complex asin, and also covers absorbing metals at grazing angles.
export function fresnel(n,k,cosine){
    const c=clamp(cosine),a=n*n-k*k,b=2*n*k,x=a-1+c*c,d=Math.hypot(x,b);
    const u=Math.sqrt(Math.max(0,(d+x)/2)),v=u?b/(2*u):Math.sqrt(d);
    const ratio=(r,i)=>((r-u)**2+(i-v)**2)/((r+u)**2+(i+v)**2);
    return n===1&&!k?0:clamp(.5*(ratio(c,0)+ratio(a*c,b*c)));
}
export function extinction(key,i){
    return 4*Math.PI*nk[key][1][i]/(nm[i]*1e-9);
}
export function transport(key,path=1,degrees=0){
    if(!(Object.hasOwn(nk,key)&&path>=0&&Number.isFinite(path)&&degrees>=0&&degrees<=90))
        throw RangeError('Kontrollera material, väg och infallsvinkel');
    // Path is the travelled distance in the absorbing medium, not its
    // vertical thickness. Account for the first interface once only.
    const [n,k]=nk[key],cosine=Math.cos(degrees*Math.PI/180);
    const reflected=nm.map((_,i)=>fresnel(n[i],k[i],cosine));
    const passed=reflected.map((r,i)=>(1-r)*Math.exp(-path*extinction(key,i)));
    const absorbed=reflected.map((r,i)=>Math.max(0,1-r-passed[i]));
    return {reflected,passed,absorbed,n,k};
}

const names={
    sand:'sand',torrsand:'sand',våtsand:'wet','våt sand':'wet',kvarts:'quartz',kalcit:'calcite',hematit:'hematite',
    gräs:'grass',snö:'snow',tall:'pine',trä:'pine',hav:'sea',vatten:'water',is:'ice',guld:'gold',silver:'silver',
    järn:'iron',koppar:'copper',grafit:'graphite',merkurius:'mercury',jorden:'earth',månen:'moon',saturnus:'saturn',
    neptunus:'neptune',ganymedes:'ganymede',kallisto:'callisto'
};
const materialName=name=>Object.hasOwn(names,name)?names[name]:name;
const valid=(map,key)=>Object.hasOwn(map,key);
const format=v=>v.toLocaleString('sv-SE',{maximumSignificantDigits:5});
const percent=v=>format(v*100)+' %';

export function sampleMaterial(name,source='sol',path=1,angle=0){
    const key=materialName(name),s=illuminant(source);
    if(valid(nk,key)){
        const t=transport(key,path,angle),glass=key==='water'||key==='ice';
        const energy=[t.reflected,t.passed,t.absorbed].map(a=>s.total?dot(s.values,a)/s.total:null);
        return {...t,energy,key,shape:glass?'path':'interface',...tristimulus(s,glass?t.passed:t.reflected)};
    }
    if(valid(measured,key))return {key,shape:'sample',factor:measured[key],...tristimulus(s,measured[key])};
    const disc=discs[key];
    if(valid(discs,key)){
        const [ref,first,last,factor]=disc;
        return {key,shape:'disc',ref,first,last,factor,...tristimulus(s,factor)};
    }
    if(key==='ljus')return {key,shape:'source',...tristimulus(s)};
    return null;
}

const stellar=new Map();
export function blackbodyColour(T){
    // Interpolate a log grid instead of reintegrating all 471 bins per star.
    if(!(T>0))return [0,0,0];
    const x=64*Math.log2(clamp(T,1,1e10)),i=Math.floor(x);
    function row(j){
        if(!stellar.has(j))stellar.set(j,illuminant('K:'+2**(j/64)).white);
        return stellar.get(j);
    }
    const a=row(i),b=row(i+1);
    return a.map((v,k)=>v+(b[k]-v)*(x-i));
}
const planets=new Map();
export function discColour(name){
    if(!planets.has(name)){
        const key=materialName(name);
        if(!valid(discs,key))return null;
        const s=illuminant('sol'),r=tristimulus(s,discs[key][3]);
        planets.set(name,{rgb:r.linear,albedo:r.xyz[1]/s.xyz[1]});
    }
    return planets.get(name);
}

const stations=128,reach=32;
const attenuation=nm.map((w,i)=>extinction('water',i));
const molecular=nm.map(w=>.00193*(550/w)**4.32);
// One homogeneous shallow-water column, plus the moving local sediment and
// bubble fields in the worker. Suspended matter and CDOM are assumptions
// for the island, not measured properties of other shores. The returned
// arrays are linear light, split into the bed and volume terms before texture.
export function coastSpectrum(key='sol'){
    const s=illuminant(key),white=s.white;
    const manual=key!=='sol';
    // The camera stage restores the lab illuminant for unsampled surfaces.
    // Avoid applying that illuminant twice to measured materials.
    const film=(a,scale=1)=>tristimulus(s,a).linear.map((v,i)=>
        scale*(manual?v/Math.max(.02,white[i]):v));
    const sand=nm.map((_,i)=>.68*measured.sand[i]+.22*measured.quartz[i]+.10*measured.calcite[i]);
    const wet=nm.map((_,i)=>sand[i]*(measured.wet[i]+measured.wetb[i]+measured.wetd[i])/
        (measured.sand[i]+measured.dryb[i]+measured.dryd[i]));
    const beam=nm.map((w,i)=>attenuation[i]+molecular[i]+.015*Math.exp(-.014*(w-440))+.27*(550/w)**.7);
    const scatter=nm.map((w,i)=>(.5*molecular[i]+.044*(550/w)**2.5)/beam[i]);
    // The shallow reef is modelled as carbonate-rich, unlike the sandy bank.
    // Keep the measured wet/dry ratio and interpolate the two substrates.
    const reef=wet.map((v,i)=>.54*(.65*measured.calcite[i]+.20*measured.quartz[i]+.15*measured.sand[i])*v/sand[i]);
    const pixels=new Float32Array(4*stations*3);
    const returned=nm.map(()=>0),volume=nm.map(()=>0),mineral=nm.map(()=>0);
    for(let j=0;j<stations;j++){
        // d is total down- and up-path within the water, concentrated near shore.
        const d=reach*(j/(stations-1))**2;
        for(let i=0;i<nm.length;i++){
            const t=Math.exp(-d*beam[i]);
            returned[i]=wet[i]*t;
            mineral[i]=reef[i]*t;
            volume[i]=scatter[i]*(1-t);
        }
        pixels.set([...film(returned,3.8),1],4*j);
        pixels.set([...film(volume,2.25),1],4*(stations+j));
        pixels.set([...film(mineral,3.8),1],4*(2*stations+j));
    }
    const ice=nm.map((w,i)=>measured.snow[i]*Math.exp(-2.2*extinction('ice',i)));
    // A circular pupil sees all polarisations. Refraction follows the mean
    // phase index weighted by Y, while the probe exposes wavelength dispersion.
    const energy=cmf[1].map((v,i)=>v*s.values[i]),y=sum(energy);
    return {white,dry:film(sand,2.46),wet:film(wet,2.46),quartz:film(measured.quartz,2.2),
        ice:film(ice),grass:film(measured.grass,3),bulk:film(measured.sea,3.3),
        index:y?dot(energy,nk.water[0])/y:1.333,stations,reach,pixels};
}

const guide='@ljus sol, d65, 2800 K, 532 nm, väte, helium, natrium eller kvicksilver · @ljus auto återställer';
const sampleGuide='@spektrum vatten 5 m 45° · @spektrum våt sand · @spektrum guld · @spektrum Europa · @kurva spektrum sol';
function sourceKey(input){
    if(['sol','auto','återställ','dagsljus','d65'].includes(input))
        return ['d65','dagsljus'].includes(input)?'d65':'sol';
    if(valid(lamps,input))return input;
    const m=/^(\d+(?:[.,]\d+)?)\s*(k|nm)$/.exec(input);
    if(!m)return;
    const x=Number(m[1].replace(',','.'));
    if(m[2]==='nm'&&x>=360&&x<=830)return 'nm:'+x;
    if(m[2]==='k'&&x<=1e10)return 'K:'+x;
}
const rgb=v=>'sRGB ('+v.join(', ')+')';
let rainbow;
export function spectrumCommand(name,view,here=''){
    const c=/^(ljus|(?:kurva +)?spektrum)(?:\s+(.+))?$/.exec(name);
    if(!c)return;
    const input=c[2]?.trim(),hereKey=view?.illumination??'sol';
    const probe=sourceKey(input??'');
    if(c[1]==='ljus'){
        if(input&&!probe)return {message:guide+' · 360–830 nm · 0–10¹⁰ K'};
        if(probe){
            if(!view||view.space)return {message:'Välj @strand för ljusprovet. Kurvorna kan läsas överallt.\n'+sampleGuide};
            if(probe==='sol')delete view.illumination;
            else view.illumination=probe;
        }
        const s=illuminant(probe??hereKey);
        return {changed:!!probe,message:[s.label+' · '+rgb(toSRGB(s.white)),
            'Relativ exponering i strandvyn · optiskt prov med oförändrad temperatur och tid',
            guide,sampleGuide].join('\n')};
    }
    const source=illuminant(probe??hereKey);
    const target=probe?'ljus':input||(valid(discs,materialName(here))?here:'vatten');
    const m=/^([a-zåäö]+(?: sand)?)(?:\s+(\d+(?:[.,]\d+)?)\s*(km|cm|mm|µm|nm|m)?)?(?:\s+(\d+(?:[.,]\d+)?)\s*°)?$/.exec(target);
    if(!m)return {message:sampleGuide};
    const material=materialName(m[1]);
    const inside=material==='water'||material==='ice';
    const depth=m[2]?+m[2].replace(',','.')*({km:1e3,m:1,cm:.01,mm:.001,µm:1e-6,nm:1e-9}[m[3]??'m']):inside?1:1e-3;
    const angle=m[4]?+m[4].replace(',','.'):0;
    if(!Number.isFinite(depth)||angle>90||((m[2]||m[4])&&!valid(nk,material)))return {message:sampleGuide};
    const a=sampleMaterial(m[1],source.key,depth,angle);
    if(!a)return {message:'Referensspektrum saknas för '+m[1]+'.\n'+sampleGuide};
    const message=[m[1]+' · '+source.label,'360–830 nm · CIE 1931 2° · '+rgb(a.rgb)+
        (a.xy?' · x '+format(a.xy[0])+' y '+format(a.xy[1]):' · inget mätbart synligt ljus')];
    const chart={title:'Våglängd · '+m[1],unit:'%',labels:nm.map(w=>w+' nm'),times:nm,
        selected:source.key.startsWith('nm:')?Math.round(+source.key.slice(3))-360:190,
        jumpLabel:'Prova våglängd',swatch:a.rgb};
    if(a.shape==='source'){
        chart.values=source.values;chart.primary='Källa';chart.unit=source.unit;
        if(source.uncertainty)chart.band={lower:source.values.map((v,i)=>v-source.uncertainty[i]),
            upper:source.values.map((v,i)=>v+source.uncertainty[i])};
        if(source.unit!=='rel.')message.push('Integrerat över intervallet · '+format(source.total)+' '+source.unit.slice(0,-3));
        if(valid(lamps,source.key))message.push('NIST · relativa linjestyrkor i luft, fördelade på närmaste 1 nm-intervall.');
    }else if(a.factor){
        chart.values=a.factor.map(v=>v*100);
        if(a.shape==='disc'){
            chart.primary='Geometriskt albedo';
            chart.values=chart.values.map((v,i)=>nm[i]>=a.first&&nm[i]<=a.last?v:null);
            message.push(a.ref+' m.fl. · hela skivan vid full fas · ej lokalt material');
            if(a.first>360||a.last<830)message.push('Kurvan visar tillgängligt intervall. Färg utanför det skattas från kanten.');
        }else{
            chart.primary='Reflektansfaktor';
            message.push('USGS 7 · enskilt prov · belysning och provgeometri påverkar utseendet.');
            if(a.key==='sand'||a.key==='wet'){
                chart.compareName=a.key==='sand'?'Vått prov':'Referensprov';
                chart.compare=measured[a.key==='sand'?'wet':'sand'].map(v=>v*100);
            }
        }
    }else{
        chart.primary='Reflekterat';chart.values=a.reflected.map(v=>v*100);
        chart.compareName='Kvar i strålen';chart.compare=a.passed.map(v=>v*100);
        message.push(format(depth)+' m ljusväg · infall '+format(angle)+'° från normalen · färg på '+
            (inside?'genomsläppt':'reflekterat')+' ljus');
        if(source.total>0)message.push(['Reflektion','Transmission','Absorption'].map((v,i)=>v+' '+percent(a.energy[i])).join(' · '));
        message.push('En gränsyta · Fresnel och Beer–Lambert · utan spridning, botten eller utträdesyta');
    }
    if(!rainbow)rainbow=nm.map((w,i)=>{
        const v=xyzToLinear(cmf.map(row=>row[i]));
        return 'rgb('+toSRGB(trim(v,1/Math.max(...v))).join(',')+')';
    });
    chart.wavelengths=rainbow;
    if(!view||view.space)chart.jumpLabel='Prova på @strand';
    message.push(guide);
    return {message:message.join('\n'),chart};
}

// For distant coasts use a darker, mixed bed and a clear-water column.
// Its diffuse asymptote comes from the USGS SW2 sample. The column length
// is an effective path: local layer density and both refracted angles enter
// in SurfaceView. A spatially homogeneous particle load is assumed.
export function shelfSpectrum(){
    const table=new Float32Array(257*4);
    const bed=nm.map((_,i)=>.85*measured.wetb[i]+.15*measured.quartz[i]);
    const beam=nm.map((w,i)=>attenuation[i]+molecular[i]+.023*(550/w)**.7+.012*Math.exp(-.014*(w-440)));
    const light=illuminant(),spectrum=nm.map(()=>0);
    for(let j=0;j<=256;j++){
        const d=800*(j/256)**2;
        for(let i=0;i<nm.length;i++){
            const t=Math.exp(-d*beam[i]);
            spectrum[i]=bed[i]*t+measured.sea[i]*(1-t);
        }
        table.set([...tristimulus(light,spectrum).linear,1],4*j);
    }
    return table;
}
