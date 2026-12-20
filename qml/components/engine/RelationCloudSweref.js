// SWEREF 99 TM, GRS80. EPSG method 9807, fourth order.
// For metre-scale cartography we neglect datum epoch and plate motion.
const f=1/298.257222101,e=Math.sqrt(f*(2-f)),n=f/(2-f);
const A=.9996*6378137/(1+n)*(1+n*n/4+n**4/64),rad=Math.PI/180;
const forward=[n/2-2*n*n/3+5*n**3/16+41*n**4/180,13*n*n/48-3*n**3/5+557*n**4/1440,
    61*n**3/240-103*n**4/140,49561*n**4/161280];
const reverse=[n/2-2*n*n/3+37*n**3/96-n**4/360,n*n/48+n**3/15-437*n**4/1440,
    17*n**3/480-37*n**4/840,4397*n**4/161280];
export function toGrid(lon,lat,out={},meridian=15){
    const phi=lat*rad;
    const q=Math.asinh(Math.tan(phi))-e*Math.atanh(e*Math.sin(phi));
    const beta=Math.atan(Math.sinh(q)),eta=Math.atanh(Math.cos(beta)*Math.sin((lon-meridian)*rad));
    const xi=Math.asin(Math.sin(beta)*Math.cosh(eta));
    let x=eta,y=xi;
    for(let i=0;i<4;i++){
        const a=2*(1+i);
        x+=forward[i]*Math.cos(a*xi)*Math.sinh(a*eta);
        y+=forward[i]*Math.sin(a*xi)*Math.cosh(a*eta);
    }
    out.x=A*x+500000;out.y=A*y;
    return out;
}
export function fromGrid(x,y,meridian=15){
    const u=(x-500000)/A,v=y/A;
    let eta=u,xi=v;
    for(let i=0;i<4;i++){
        const a=2*(1+i);
        eta-=reverse[i]*Math.cos(a*v)*Math.sinh(a*u);
        xi-=reverse[i]*Math.sin(a*v)*Math.cosh(a*u);
    }
    const beta=Math.asin(Math.sin(xi)/Math.cosh(eta));
    const q=Math.asinh(Math.tan(beta));
    let t=q;
    for(let i=0;i<5;i++)t=q+e*Math.atanh(e*Math.tanh(t));
    return {lon:meridian+Math.asin(Math.tanh(eta)/Math.cos(beta))/rad,lat:Math.atan(Math.sinh(t))/rad};
}
