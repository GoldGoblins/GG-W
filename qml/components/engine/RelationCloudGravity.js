// Cell-centred, isolated patch of gas. Lengths in pc, mass in solar masses,
// velocities in km/s. The potential is in (km/s)^2. No display units here.
const G=4.30091e-3;

// Interpolate the parent potential, including at the boundary of a refined
// box. A nested solve replaces the parent solution inside it, never adds it.
function prolong(parent,{size,step,centre},phi){
    const [w,h,d]=size,[W,H,D]=parent.size,f=parent.phi;
    const axes=size.map((n,j)=>Array.from({length:n},(_,i)=>{
        const x=(centre[j]-parent.centre[j]+(i+.5-n/2)*step)/parent.step+(parent.size[j]-1)/2;
        const a=Math.max(0,Math.min(parent.size[j]-2,Math.floor(x)));
        return [a,Math.max(0,Math.min(1,x-a))];
    }));
    for(let z=0,k=0;z<d;z++){
        const [c,t]=axes[2][z];
        for(let y=0;y<h;y++){
            const [b,v]=axes[1][y];
            for(let x=0;x<w;x++,k++){
                const [a,u]=axes[0][x],i=a+W*(b+H*c),j=i+W*H;
                phi[k]=(1-t)*((1-v)*((1-u)*f[i]+u*f[i+1])+v*((1-u)*f[i+W]+u*f[i+W+1]))+
                    t*((1-v)*((1-u)*f[j]+u*f[j+1])+v*((1-u)*f[j+W]+u*f[j+W+1]));
            }
        }
    }
}

// Nested iteration for ∇²Φ = 4πGρ. Restrict by volume averaging, then
// relax the seven-point Laplacian. This is a bounded approximation, not
// a convergence criterion. The outermost box has zero boundary potential.
function potential(box,rho,parent){
    const {size,centre,step}=box,[w,h,d]=size,s=w*h;
    const refine=size.every(n=>n%2===0&&n>=16);
    const phi=new Float32Array(rho.length);
    if(refine){
        const low=new Float32Array(rho.length/8);
        for(let z=0,l=0;z<d;z+=2)for(let y=0;y<h;y+=2)for(let x=0;x<w;x+=2){
            const i=x+w*y+s*z,j=i+s;
            low[l++]=(rho[i]+rho[i+1]+rho[i+w]+rho[i+w+1]+
                rho[j]+rho[j+1]+rho[j+w]+rho[j+w+1])*.125;
        }
        const coarse={size:size.map(n=>n/2),step:step*2,centre};
        prolong(potential(coarse,low,parent),box,phi);
    }else if(parent)prolong(parent,box,phi);
    const factor=4*Math.PI*G*step*step;
    // Alternate sweep direction to reduce bias from the update order.
    for(let pass=0;pass<(refine?6:32);pass++){
        for(let z=1;z<d-1;z++)for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
            const k=x+w*y+s*z,i=pass%2?rho.length-1-k:k;
            const next=(phi[i-1]+phi[i+1]+phi[i-w]+phi[i+w]+phi[i-s]+phi[i+s]-factor*rho[i])/6;
            phi[i]+=1.45*(next-phi[i]);
        }
    }
    return {...box,phi};
}

// Cloud-in-cell deposition. Each accepted source contributes its mass
// once. Keep stellar mass out of the fluid transported across the faces.
function deposit(box,rho,sources){
    const {size,centre,step}=box,[w,h]=size;
    let count=0;
    for(const {p,mass} of sources){
        const u=p.map((v,j)=>(v-centre[j])/step+(size[j]-1)/2);
        if(!u.every((v,j)=>v>=1&&v<size[j]-2)||!(mass>0))continue;
        const [x,y,z]=u.map(Math.floor);
        const a=u[0]-x,b=u[1]-y,c=u[2]-z;
        for(let k=0;k<=1;k++)for(let j=0;j<=1;j++)for(let i=0;i<=1;i++)
            rho[x+i+w*(y+j+h*(z+k))]+=mass/step**3*(i?a:1-a)*(j?b:1-b)*(k?c:1-c);
        count++;
    }
    return count;
}

// One prediction from rest. Face displacement = ½ a dt² with local
// P = ρ cs². The same signed flux leaves one cell and enters the next.
// Limiting each of six outgoing faces keeps the donor non-negative.
export function settleGas(box,density,sources,parent,years,soundSpeed){
    const {size,step}=box,[w,h,d]=size,s=w*h;
    const total=density.slice(),count=deposit(box,total,sources);
    const field=potential(box,total,parent),phi=field.phi;
    const dt=years*31557600/3.08567758149e13;
    // Scalar sound speed (km/s) or one squared speed per cell (km²/s²).
    const variable=ArrayBuffer.isView(soundSpeed),cs2=variable?soundSpeed:null;
    if(variable&&cs2.length!==density.length)throw RangeError('thermal field dimensions');
    const scale=.5*(dt/step)**2,pressure=variable?0:soundSpeed**2;
    let before=0,after=0,shift=0,limited=0;
    const moved=density.slice();
    for(let axis=0;axis<3;axis++){
        const stride=axis===0?1:axis===1?w:s;
        for(let z=0;z<d-(axis===2);z++)for(let y=0;y<h-(axis===1);y++)for(let x=0;x<w-(axis===0);x++){
            const i=x+y*w+z*s,j=i+stride,a=density[i],b=density[j];
            if(!(a+b))continue;
            const dp=variable?a*cs2[i]-b*cs2[j]:pressure*(a-b);
            const force=(phi[i]-phi[j])*.5*(a+b)+dp;
            const flux=Math.max(-.16*b,Math.min(.16*a,scale*force));
            if(flux!==scale*force)limited++;
            moved[i]-=flux;moved[j]+=flux;
        }
    }
    for(let i=0;i<density.length;i++){
        before+=density[i];after+=moved[i];shift+=Math.abs(density[i]-moved[i]);
    }
    return {field,moved,stats:{count,before:before*step**3,after:after*step**3,
        redistributed:.5*shift*step**3,limited,years,soundSpeed:variable?null:soundSpeed}};
}
