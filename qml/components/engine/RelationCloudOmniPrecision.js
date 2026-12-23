// A precision readout beside the ternary distance units. Training order is
// deterministic, so the v1 replay counters suffice to rebuild it on resume.
// No held-out labels, user text or catalogue identifiers enter the fit.
export function createPrecision(decks,base,truth,diagram){
    const weights=new Float64Array(59),stage=new Uint8Array(6);
    // Both layouts occupy the same 384 bytes. Refine in a private buffer,
    // then atomically exchange precision per coefficient for more support.
    const fine=new Float32Array(weights.buffer,11*8,96);
    const salts=[0,10,20,40],spacing=Math.log(40)/11;
    const anchors=[5,9,16,29,53,95,145,200],pressure=anchors.map(Math.log);
    let accepted=0,rejected=0,comparison=null;
    function coordinate(lane,[,a,b,c]){
        if(lane===5)return a+b;
        const x=lane===0?Math.abs(a):lane===2?b:a;
        const y=lane===0?Math.abs(b):lane===2?c:b;
        const delta=y-x;
        return Math.sign(delta)*(1+Math.abs(delta)/Math.max(1,Math.abs(x),Math.abs(y)));
    }
    // Fit two maximum-margin planes in T, log(P), salinity. The label
    // separates the training sets, never used when reading out a sample.
    function fitWater(rows){
        const log=rows.map(r=>Math.log(r[2]/100));
        for(let cut=1;cut<=2;cut++){
            let best=-Infinity;
            for(let i=0;i<=50;i++)for(let j=-5;j<=5;j++){
                let low=-Infinity,high=Infinity;
                for(let k=0;k<rows.length;k++){
                    const [phase,t,,s]=rows[k],value=t-i*log[k]+j*s/40;
                    if(phase<cut)low=Math.max(low,value);
                    else high=Math.min(high,value);
                }
                const gap=(high-low)/Math.hypot(1,i/50,j/5);
                if(gap>best){best=gap;weights.set([i,j,(low+high)/2],cut===1?5:8);}
            }
        }
    }
    function interpolate(index,p,s){
        // Local cubic interpolation in log-pressure, quadratic in salinity.
        // Always bracket the query, including both ends of the domain.
        const x=Math.log(p),v=s/20;
        let k=0;
        while(k<4&&x>pressure[k+2])k++;
        const at=11+index+2*k;
        function mix(j){
            return weights[j]*(v-1)*(v-2)/2+weights[j+16]*v*(2-v)+weights[j+32]*v*(v-1)/2;
        }
        let value=0;
        for(let i=k;i<k+4;i++){
            let term=mix(at+2*(i-k));
            for(let j=k;j<k+4;j++)if(j!==i)term*=(x-pressure[j])/(pressure[i]-pressure[j]);
            value+=term;
        }
        return value;
    }
    function refined(data,index,p,s){
        const x=Math.log(p/5)/spacing,start=Math.max(0,Math.min(6,Math.floor(x)-2));
        let value=0;
        // The depression of the freezing point per unit of salt is
        // interpolated in sqrt(S). The vapour boundary is smooth in S.
        for(let i=start;i<start+6;i++){
            let term=data[i*8+index];
            for(let j=1;j<=3;j++){
                const delta=data[i*8+2*j+index]-data[i*8+index];
                let blend=s/salts[j];
                for(let k=1;k<=3;k++)if(j!==k){
                    blend*=index?(s-salts[k])/(salts[j]-salts[k]):
                        (Math.sqrt(s)-Math.sqrt(salts[k]))/(Math.sqrt(salts[j])-Math.sqrt(salts[k]));
                }
                term+=delta*blend;
            }
            for(let j=start;j<start+6;j++)if(j!==i)term*=(x-j)/(i-j);
            value+=term;
        }
        return value;
    }
    function predict(lane,row,mode=stage[lane],data=fine){
        if(!mode)return null;
        const [,t,p,s]=row;
        if(lane!==1)return base[lane]+Number(coordinate(lane,row)>=weights[lane===0?0:lane-1]);
        if(!(t>=150&&t<=470&&p>=5&&p<=200&&s>=0&&s<=40))return null;
        if(mode===3)return base[1]+Number(t>refined(data,0,p,s))+Number(t>=refined(data,1,p,s));
        if(mode===2)return base[1]+Number(t>interpolate(0,p,s))+Number(t>=interpolate(1,p,s));
        const lp=Math.log(p/100);
        const above=i=>Number(t-weights[i]*lp+weights[i+1]*s/40>weights[i+2]);
        return base[1]+above(5)+above(8);
    }
    function update(lane,n){
        let candidate=null;
        // The fit has a private slot until every control passes. The second
        // water branch learns the simulator's continuous phase boundaries
        // from 24 reference states, not by reading answers at inference.
        if(n===64){
            const rows=decks[lane].slice(0,64);
            if(lane===1)fitWater(rows);
            else{
                let low=-Infinity,high=Infinity;
                for(const row of rows){
                    const value=coordinate(lane,row);
                    if(truth(lane,row)===base[lane])low=Math.max(low,value);
                    else high=Math.min(high,value);
                }
                weights[lane===0?0:lane-1]=lane===5?high:(low+high)/2;
            }
        }else if(lane===1&&n>=65&&n<=88){
            const k=n-65,state=diagram(anchors[k%8]*1000,Math.floor(k/8)*20);
            weights.set([state.freeze,state.boil],11+2*k);
            if(k<23)return;
        }else if(lane===1&&n===128&&stage[1]===2){
            candidate=new Float32Array(96);
            for(let k=0;k<48;k++){
                const state=diagram(5000*Math.exp((k>>2)*spacing),salts[k%4]);
                candidate[2*k]=state.freeze;candidate[2*k+1]=state.boil;
            }
            // Compare both surfaces on new pressures between the anchors.
            // No synthetic quiz cases enter these controls.
            let oldError=0,newError=0;
            for(let i=0;i<11;i++){
                const p=5*Math.exp((i+.5)*spacing),s=(i*13+3)%40,d=diagram(p*1000,s);
                for(const [j,t] of [d.freeze,d.boil].entries()){
                    oldError+=Math.abs(interpolate(j,p,s)-t);
                    newError+=Math.abs(refined(candidate,j,p,s)-t);
                }
            }
            comparison={before:oldError/22,after:newError/22};
            if(!(newError<oldError)){rejected++;return;}
        }else return;
        const mode=candidate?3:n===64?1:2;
        for(let i=64;i<80;i++){
            const r=decks[lane][i];
            if(predict(lane,r,mode,candidate)!==truth(lane,r)){rejected++;return;}
        }
        if(candidate)fine.set(candidate);
        stage[lane]=mode;accepted++;
    }
    function restore(replay){
        weights.fill(0);stage.fill(0);accepted=rejected=0;comparison=null;
        for(let l=0;l<6;l++)for(let n=64;n<=Math.min(replay[l],l===1?128:64);n++)update(l,n);
    }
    function stats(){
        return {active:stage.reduce((a,b)=>a+Number(b>0),0),water:stage[1],accepted,rejected,comparison};
    }
    return {predict,update,restore,stats,bytes:weights.byteLength+stage.byteLength};
}
