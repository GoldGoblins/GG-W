// Offline blocked validation. Load the packaged meteorological records
// through the same range reader and decoder as the live simulation.
// node tools/world/weather-validation.mjs [--fit] [--smhi | --annual YYYY]
import {openAsBlob} from 'node:fs';
import {writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {strict as assert} from 'node:assert';
import * as A from '../../qml/components/engine/RelationCloudWeatherArchive.js';
import * as F from '../../qml/components/engine/RelationCloudWeatherFit.js';
import * as G from '../../qml/components/engine/RelationCloudForecastAtlas.js';

const root=new URL('../../qml/components/engine/',import.meta.url);
globalThis.XMLHttpRequest=class{
    open(method,url){
        assert.equal(method,'GET');
        assert.ok(url.startsWith(root.href+'RelationCloud')&&url.endsWith('.bin'));
        this.path=fileURLToPath(url);
    }
    async send(){
        try{this.response=await openAsBlob(this.path);this.onload();}
        catch(e){this.onerror();}
    }
};
const training=process.argv.includes('--fit');
const keys=['air','humidity','east','north','pressure','cover'];
const units={air:1,humidity:100,wind:1,pressure:.01,cover:100};
const groups=Object.keys(units);
const zero=()=>Array(5).fill(0);
const trials=()=>Object.fromEntries(groups.map(k=>[k,F.widths.map(()=>({
    gram:Array.from({length:5},zero),n:0,errors:zero(),squared:zero(),slopes:zero(),dn:0,blocks:0
}))]));
function fit(stat){
    // Solve the four-column ridge regression with diagonal scaling.
    // The target is measured minus cubic. The intercept is constrained
    // to zero so the correction and derivative vanish at both anchors.
    const a=stat.gram.map(r=>r.slice());
    for(let i=0;i<4;i++)a[i][i]+=a[i][i]*.025+1e-10;
    for(let j=0;j<4;j++){
        const d=a[j][j];
        for(let l=j;l<=4;l++)a[j][l]/=d;
        for(let i=0;i<4;i++){
            if(i===j)continue;
            const q=a[i][j];
            for(let l=j;l<=4;l++)a[i][l]-=q*a[j][l];
        }
    }
    return a.slice(0,4).map(r=>Number(Math.min(1.3,Math.max(-.25,r[4])).toFixed(6)));
}
function solve(stats){
    return Object.fromEntries(groups.map(k=>[k,stats[k].map((s,i)=>{
        if(!s.n)return fit(stats[k][Math.max(0,i-1)]);
        return fit(s);
    })]));
}
function printStats(stats){
    console.log('variable | hidden hours | blocks | values | MAE linear / cubic / adjusted | RMSE adjusted | centred change MAE linear / adjusted');
    const f=x=>x.toFixed(4);
    for(const k of groups){
        for(let i=0;i<F.widths.length;i++){
            const st=stats[k][i];
            if(!st.n)continue;
            console.log(k,F.widths[i]-1,st.blocks,st.n,
                ...st.errors.slice(0,3).map(v=>f(v/st.n)),f(Math.sqrt(st.squared[2]/st.n)),
                ...[0,2].map(j=>st.dn?f(st.slopes[j]/st.dn):'–'));
        }
    }
}
function blocked(profile,near,bg,h0,h1,stats,coefs,strict=false){
    for(const k of keys){
        const full=profile.tracks[k];
        if(!full)continue;
        const rows=full.a.filter(r=>!strict||r.rank>=7).map(r=>({hour:r.hour,[k]:r.value,source:r.source,mask:strict?65535:0}));
        const name=F.group(k),q=units[name];
        if(rows.length<12)continue;
        for(let j=0;j<F.widths.length;j++){
            const h=F.widths[j];
            if(h>full.limit)continue;
            const stat=stats[name][j];
            let l=0;
            for(let base=h0+26;base<h1-25-h;base+=h+3){
                while(l<rows.length&&rows[l].hour<base-.001)l++;
                if(l>=rows.length-2||rows[l].hour>base+1.01)continue;
                let r=l+1;
                const a=rows[l];
                while(r<rows.length&&rows[r].hour<a.hour+h-.005)r++;
                const b=rows[r];
                if(!b||r<=l+1||Math.abs(b.hour-a.hour-h)>.01)continue;
                // The held block is absent even when computing endpoint
                // slopes and previous/next-day predictors.
                const track=F.timeTrack([...rows.slice(0,l+1),...rows.slice(r)],k);
                const one={[k]:track};
                stat.blocks++;
                for(let z=l+1;z<r;z++){
                    const sample=rows[z],t=sample.hour;
                    const v=F.evaluate(track,t);
                    assert.ok(v.twoSided&&v.left===a.hour&&v.right===b.hour);
                    const predictors=F.curvature(k,v,t,one,near,bg);
                    const corrected=F.constrain(k,F.gapValue(v,predictors,coefs?.[name]));
                    const design=predictors.map(a=>a[0]).concat(sample[k]-v.value);
                    for(let i=0;i<5;i++)for(let m=0;m<5;m++)stat.gram[i][m]+=design[i]*design[m];
                    const left=rows[z-1],right=rows[z+1];
                    const centred=right.hour-left.hour;
                    const check=h>2&&centred>=1.97&&centred<=2.03&&Math.abs((right.hour+left.hour)*.5-t)<.01;
                    const linear=(b[k]-a[k])/(b.hour-a.hour);
                    const values=[a[k]+(t-a.hour)*linear,v.value,corrected.value];
                    const rates=[linear,v.rate,corrected.rate];
                    for(let i=0;i<3;i++){
                        const err=q*(values[i]-sample[k]);
                        assert.ok(Number.isFinite(err));
                        stat.errors[i]+=Math.abs(err);stat.squared[i]+=err*err;
                        if(check)stat.slopes[i]+=q*Math.abs(rates[i]-(right[k]-left[k])/centred);
                    }
                    stat.n++;if(check)stat.dn++;
                }
            }
        }
    }
}

async function grid(h,n){
    const data=[];
    for(let z=h;z<=h+n;z+=3){
        const pair=G.selectForecast(z);
        if(!pair)continue;
        const row=pair.fraction===1?pair.r:pair.l;
        data.push([z,pair,await G.readFrame(pair,row)]);
    }
    return s=>F.backgroundTrack(data.map(([hour,p,buf])=>
        G.atForecast({...p,hour,fraction:0},buf,buf,s.lon,s.lat)));
}
async function airports(p,coefs){
    const [h,n]=A.periods[p],table=await A.metarIndex(),prior=await grid(h,n);
    const stats=trials(),use=new Set();
    for(let y=-90;y<90;y+=8){
        const places=[];
        for(const row of table.sites){
            const [code,lon,lat,elevation]=row;
            if(lat<y-2||lat>=y+10)continue;
            const rows=A.metarRows(table,row,h,h+n-1e-5);
            if(rows.length)places.push({code,lon,lat,elevation,source:'METAR',rows});
        }
        const all=F.profiles(places),plan=F.nearby(all);
        for(let i=0;i<all.length;i++){
            const s=all[i];
            if(s.lat<y||s.lat>=y+8)continue;
            use.add(s.code);
            blocked(s,plan[i],prior(s),h,h+n,stats,coefs);
        }
    }
    console.log(new Date(h*3600000).toISOString(),use.size,'airport codes');
    printStats(stats);
    return stats;
}
async function swedish(p,coefs){
    const stats=trials(),[h,n]=A.periods[p],prior=await grid(h,n);
    const domestic=F.profiles(A.stations.map(s=>({label:s.name,code:String(s.site),lon:s.lon,lat:s.lat,
        source:'SMHI',rows:s.runs[p].map((_,i)=>A.nationalRow(s,p,i)).filter(Boolean)})));
    const plan=F.nearby(domestic);
    domestic.forEach((s,i)=>blocked(s,plan[i],prior(s),h,h+n,stats,coefs,true));
    console.log('SMHI green',new Date(h*3600000).toISOString());
    printStats(stats);
    return stats;
}
async function annual(year,coefs){
    const survey=(await A.inventory())[year];
    if(!survey||survey.gaps?.length)throw Error('Missing annual GHCNh inventory or station files');
    // Predefined geographic and seasonal holdout, stratified by country
    // and latitude. Always include a site per reporting country. No GFS,
    // no later data vintage, no national or METAR duplicates as predictors.
    const countries=new Map(),stats=trials(),n=24*7;
    const sampled=new Set();
    for(const row of survey.sites){
        if(!row[14])continue;
        if(!countries.has(row[6]))countries.set(row[6],[]);
        countries.get(row[6]).push(row);
    }
    let trial=0,eligible=0;
    for(const list of countries.values()){
        list.sort((a,b)=>a[3]-b[3]||a[2]-b[2]||a[0].localeCompare(b[0]));
        const count=Math.ceil(list.length/35);
        for(let i=0;i<count;i++){
            const index=Math.floor((i+.5)*list.length/count);
            const [code,,lon,lat]=list[index];
            const weeks=[0,3,6,9].map(m=>Date.UTC(year,m,8)/3600000);
            trial++;
            let active=false;
            for(let w=0;w<weeks.length;w++){
                const h=weeks[w];
                const places=await A.localReports(lon,lat,h,{from:h,until:h+n-1e-5,only:'GHCNh'});
                const series=F.profiles(places);
                const j=series.findIndex(p=>p.codes.includes(code));
                if(j<0)continue;
                active=true;
                const near=F.nearby(series)[j];
                blocked(series[j],near,null,h,h+n,stats,coefs);
            }
            if(active){eligible++;sampled.add(list[index][6]);}
        }
    }
    console.log(year,'GHCNh',trial,'sampled,',eligible,'active stations in',sampled.size,'area codes');
    printStats(stats);
    return stats;
}

const file=new URL('RelationCloudWeatherWeights.js',root);
let {weights,coastWeights,bareWeights}=await import(file);
const domestic=process.argv.includes('--smhi');
const i=process.argv.indexOf('--annual');
const year=i<0?null:Number(process.argv[i+1]);
if(training){
    if(year!==null){
        assert.equal(year,2024,'Keep 2025 and 2026 outside training');
        bareWeights=solve(await annual(year,null));
    }else{
        if(!domestic)weights=solve(await airports(0,null));
        coastWeights=solve(await swedish(0,null));
    }
    const intro='// Ridge coefficients on masked blocks, 11–17 September 2026 UTC (METAR and SMHI).\n'+
        '// When present, bareWeights use GHCNh, 8–14 Jan, Apr, Jul, Oct 2024 without forecasts.\n'+
        '// Four gap widths by four predictors. tools/world/weather-validation.mjs --fit [--annual 2024]\n';
    await writeFile(file,intro+Object.entries({weights,coastWeights,bareWeights}).filter(([,w])=>w)
        .map(([k,w])=>'export const '+k+'='+JSON.stringify(w)+';\n').join(''));
}
// Match one nearest METAR with cloud information per site and IR frame.
// Reported layers at an airport and the column in a satellite pixel have
// different support. This estimates fractional cover, not optical depth.
// The holdouts below never enter the fit.
async function validateIR(){
    const IR=await import(new URL('RelationCloudThermalSky.js',root));
    const table=await A.metarIndex();
    const sigmoid=x=>1/(1+Math.exp(-x));
    function score(p,x){
        let s=0;for(let i=0;i<p.length;i++)s+=p[i]*x[i];
        return sigmoid(s);
    }
    function features(a,t){
        const d=(a.air-t)*.05;
        // A kelvin contrast alone also responds to warm dry land, humidity,
        // snow and terrain. Keep the forecast layer structure as predictors.
        return [1,a.cover,a.low,a.mid,a.high,Math.log1p(a.path*100)*.3,
            Math.max(-1,Math.min(1,(a.air-280)*.04)),Math.min(1,Math.max(-1,d)),
            Math.min(1,Math.max(0,d-1)),Math.min(1,Math.max(0,.5*d-1))];
    }
    async function sample(start,count){
        const examples=[],seen=new Set();
        for(let z=start;z<start+count;z+=3){
            const ir=IR.infraredPair(z),p=G.selectAnalysis(z);
            if(!ir||!p)continue;
            const fine=process.argv.includes('--fine')&&G.detailed(p);
            const grid=fine?{...p,width:1440,height:721}:p;
            const layer=row=>fine?G.detailFrame(p,row):G.readFrame(p,row);
            const [sky,left,right]=await Promise.all([IR.thermalFrame(ir.left),layer(p.l),layer(p.r)]);
            if(!left||!right)throw Error('Missing analysis guard');
            for(const place of table.sites){
                const [code,lon,lat]=place;
                if(Math.abs(lat)>69.5)continue;
                const y=A.metarRows(table,place,z-.25,z+.25).filter(x=>x.cover!=null)
                    .sort((a,b)=>Math.abs(a.hour-z)-Math.abs(b.hour-z))[0];
                if(!y)continue;
                const t=IR.readInfrared(sky,lon,lat);
                if(t==null)continue;
                const m=G.atForecast(grid,left,right,lon,lat);
                const x=features(m,t);
                if(!x.every(Number.isFinite))throw Error('Bad contrast');
                examples.push([x,y.cover]);
                seen.add(code);
            }
        }
        console.log('IR',new Date(start*3600000).toISOString(),seen.size,'sites',examples.length,'pairs');
        return examples;
    }
    // Penalized binomial quasi-likelihood for fractional targets.
    function train(rows,n){
        const p=Array(n).fill(0);
        const ridge=.0015*rows.length;
        for(let iter=0;iter<12;iter++){
            const H=p.map(()=>Array(n+1).fill(0));
            for(const [x,y] of rows){
                const f=score(p,x),v=f*(1-f);
                for(let i=0;i<n;i++){
                    H[i][n]+=(y-f)*x[i];
                    for(let j=0;j<n;j++)H[i][j]+=v*x[i]*x[j];
                }
            }
            for(let i=1;i<n;i++){H[i][i]+=ridge;H[i][n]-=ridge*p[i];}
            for(let i=0;i<n;i++){
                const v=H[i][i];assert.ok(v>1.e-10);
                for(let j=i;j<=n;j++)H[i][j]/=v;
                for(let k=0;k<n;k++)if(k!==i){
                    const a=H[k][i];
                    for(let j=i;j<=n;j++)H[k][j]-=a*H[i][j];
                }
            }
            for(let i=0;i<n;i++)p[i]+=H[i][n];
        }
        return p.map(v=>+v.toFixed(5));
    }
    const a=await sample(...A.periods[0]);
    const gfs=train(a,7),ir=train(a,10);
    console.log('GFS only',gfs.join(','),'GFS with infrared',ir.join(','));
    for(const rows of [a,await sample(...A.periods[1]),await sample(Date.UTC(2025,6,6)/3600000,24)]){
        const mae=[0,0,0,0],mse=[0,0,0,0],bias=[0,0,0,0];
        for(const [x,y] of rows){
            const t=score(ir,x);
            [x[1],score(gfs,x),t,.5*(x[1]+t)].forEach((q,i)=>{
                const d=100*(q-y);
                mae[i]+=Math.abs(d);mse[i]+=d*d;bias[i]+=d;
            });
        }
        const fmt=x=>x.map(v=>(v/rows.length).toFixed(3)).join(',');
        console.log('MAE pp',fmt(mae),'RMS pp',mse.map(v=>Math.sqrt(v/rows.length).toFixed(3)).join(','),'bias pp',fmt(bias));
    }
}
if(process.argv.includes('--satellite')){
    await validateIR();
}else if(year!==null){
    if(!training)await annual(year,bareWeights??weights);
}else{
    if(!domestic)await airports(1,weights);
    await swedish(1,coastWeights??weights);
}
