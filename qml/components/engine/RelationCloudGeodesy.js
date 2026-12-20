// WGS 84 reference ellipsoid. Coordinates in degrees east, north.
// Distances here are surface lengths, independent of elevation.
const a=6378137,f=1/298.257223563,b=a*(1-f),e2=f*(2-f),rad=Math.PI/180;
const {sin,cos,hypot,sqrt,atan2,abs,atan,tan,PI}=Math;
export function longitude(x){
    const t=x%360;
    return t>=180?t-360:t< -180?t+360:t;
}
export function metresPerDegree(lat,out={}){
    const c=cos(lat*rad),d=1-e2*(1-c*c),n=rad*a/sqrt(d);
    out.dx=n*c;
    out.dy=n*(1-e2)/d;
    return out;
}
// Vincenty (1975). Expand the distance integral on the auxiliary sphere.
function series(c){
    const u=c*e2/(1-e2);
    return {A:1+u/16384*(4096+u*(-768+u*(320-175*u))),
        B:u/1024*(256+u*(-128+u*(74-47*u)))};
}
function correction(B,x,y,z){
    return B*x*(z+B/4*(y*(2*z*z-1)-B*z/6*(4*x*x-3)*(4*z*z-3)));
}
function meridian(c,alpha,s,x,y,z){
    const k=f*c/16*(4+f*(4-3*c));
    return (1-k)*f*alpha*(s+k*x*(z+k*y*(2*z*z-1)));
}
function path(p,bearing){
    const u=atan((1-f)*tan(p.lat*rad)),su=sin(u),cu=cos(u);
    const ca=cos(bearing),sa=sin(bearing),alpha=cu*sa,c=Math.max(0,1-alpha*alpha);
    const {A,B}=series(c),origin=2*atan2(su,cu*ca);
    return distance=>{
        if(!distance)return {lon:longitude(p.lon),lat:p.lat};
        const t=distance/(b*A);
        let s=t;
        for(let i=0;i<10;i++){
            const ds=t+correction(B,sin(s),cos(s),cos(origin+s))-s;
            s+=ds;
            if(abs(ds)<2e-14)break;
        }
        const x=sin(s),y=cos(s),q=su*x-cu*y*ca;
        const lat=atan2(su*y+cu*x*ca,(1-f)*hypot(alpha,q));
        const dl=atan2(x*sa,cu*y-su*x*ca)-meridian(c,alpha,s,x,y,cos(origin+s));
        return {lon:longitude(p.lon+dl/rad),lat:lat/rad};
    };
}
export function destination(p,bearing,distance){
    return path(p,bearing*rad)(distance);
}
// Fixed point iteration becomes unreliable near antipodes. Shoot direct
// geodesics from several azimuths. Keep the shortest endpoint-certified
// solution. Residuals are projected onto the target tangent plane.
function antipodes(p,q){
    const lng=q.lon*rad,phi=q.lat*rad;
    function residual(point){
        const d=point.lon*rad-lng,u=point.lat*rad;
        return [cos(u)*sin(d),cos(phi)*sin(u)-sin(phi)*cos(u)*cos(d)];
    }
    let best=null;
    for(let i=0;i<12;i++){
        let angle=i*Math.PI/6,s=PI*(1-f/2);
        for(let j=0;j<20;j++){
            const ray=path(p,angle);
            const [x,y]=residual(ray(s*a));
            if(hypot(x,y)<2e-12){
                if(!best||s*a<best.distance)best={distance:s*a,angle};
                break;
            }
            const h=1e-6,[r,t]=residual(path(p,angle+h)(s*a)),[u,v]=residual(ray((s+h)*a));
            const det=(r-x)*(v-y)-(t-y)*(u-x);
            if(abs(det)<1e-26)break;
            angle-=Math.max(-.5,Math.min(.5,h*(v*x-u*y)/det));
            s-=Math.max(-.02,Math.min(.02,h*(r*y-t*x)/det));
        }
    }
    return best;
}
function inverse(p,q){
    if(abs(p.lat)===90&&p.lat===q.lat)return {distance:0,angle:0};
    const u=atan((1-f)*tan(p.lat*rad)),v=atan((1-f)*tan(q.lat*rad));
    const s1=sin(u),c1=cos(u),s2=sin(v),c2=cos(v);
    const L=longitude(q.lon-p.lon)*rad;
    let lon=L;
    for(let i=0;i<72;i++){
        const east=c2*sin(lon),north=c1*s2-s1*c2*cos(lon);
        const x=hypot(east,north),y=s1*s2+c1*c2*cos(lon);
        if(x<1e-15)return y>0?{distance:0,angle:0}:antipodes(p,q);
        const s=atan2(x,y),alpha=c1*east/x,c=Math.max(0,1-alpha*alpha);
        const z=c<1e-15?0:y-2*s1*s2/c;
        const next=L+meridian(c,alpha,s,x,y,z);
        if(abs(next-lon)<5e-14){
            const {A,B}=series(c);
            return {distance:b*A*(s-correction(B,x,y,z)),angle:atan2(east,north)};
        }
        lon=next;
    }
    return antipodes(p,q);
}
export function geodesic(p,q){
    if(![p,q].every(o=>o&&Number.isFinite(o.lon+o.lat)&&Math.abs(o.lat)<=90))return null;
    const r=inverse(p,q);
    if(!r)return null;
    const at=path(p,r.angle),distance=r.distance;
    return {distance,bearing:(r.angle/rad+360)%360,at};
}
