// The atlas and compass use the same spherical frame as flight and walking.
// North is the axis through the polar gate. No screen-space background map.
import {terrain,visit,places,settlements,radius,localSite,localXZ,siteOffset,nearLagoon} from './RelationCloudPlanet.js';
import {townPlan,planAt,urban} from './RelationCloudCities.js';
import {islandHeight,pier,beaconPoint,cottages} from './RelationCloudSceneCamera.js';
import {legends} from './RelationCloudLegends.js';
import {harbours} from './RelationCloudFleet.js';
import {fieldGuide} from './RelationCloudFieldGuide.js';
import {equipment} from './RelationCloudEquipment.js';
import {surfaceLabel} from './RelationCloudSurface.js';
import {scaleText} from './RelationCloudScale.js';
import {current,groundRadius,lightSpeed,relative,measure,ly,screenRay,sightRadius} from './RelationCloudCosmos.js';
import {surveyStatus} from './RelationCloudSurvey.js';

const pole=places.find(s=>s.name==='nordpolen').up;
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const eastAtZero=[pole[2],0,-pole[0]];
export function coordinates(u){
    return [.5+Math.atan2(dot(u,eastAtZero),u[1])/(2*Math.PI),.5-Math.asin(Math.max(-1,Math.min(1,dot(u,pole))))/Math.PI];
}
export const pins=[];
for(const [id,title] of [
    ['nürnberg','Tryckeriet'],['barnen','Bönlyktorna'],['rödräv','Rävens jaktmark'],['lodjur','Lodjurets ravin'],['fennek','Ökenrävens sand'],['jaguar','Jaguarens stig'],
    ['savann','Savannen'],['djungel','Djungeln'],['stup','Stupet'],['ravin','Ravinen'],
    ['kyrkan','Kyrkans altare'],['grottan','Stjärngrottan'],['porten','Nordporten'],
    ['båt','Segelbåten'],['varg','Vargstigen'],['passet','Sandstenspasset'],['torget','Forum'],
    ['sommaräng','Sommaräng'],['vulkan','Kalderan'],['glaciär','Isvalvet'],['krater','Nedslaget'],['öar','Skärgården'],
    ...legends.map(r=>[r.key,r.title]),
    ...harbours.map(h=>[h.key,h.title]),
    ...places.map(s=>[s.name,s.name[0].toUpperCase()+s.name.slice(1)]),
    ...settlements.filter(s=>!['agartha','lyshamn','nürnberg'].includes(s.name)).map(s=>[s.name,s.city.title])
]){
    const up=visit(id).frame[1];
    pins.push({id,title,up,point:coordinates(up)});
}
const weights=[0,0,0,0,0];
function ink(up,ground){
    const lagoon=ground&&nearLagoon(up);
    if(lagoon){
        const x=up[0]*radius,z=up[2]*radius;
        if(x>pier.start&&x<pier.end&&Math.abs(z-pier.z)<pier.half)return '7';
        for(const [u,v,r] of cottages)if((x-u)**2+(z-v)**2<r*r)return '8';
    }
    const h=lagoon?islandHeight(ground,up[0]*radius,up[2]*radius)-ground[17]:terrain(up,weights);
    if(lagoon)return h<-.31?'1':h<=0?'2':h<.28?'3':'5';
    if(h<0)return h< -640?'0':h< -130?'1':'2';
    if(ground){
        const s=localSite(up),city=urban(s);
        if(city){
            const [x,z]=localXZ(s,up);
            const lane=planAt(townPlan(city),x,z);
            if(!s.city){
                // The Roman forum has its own temple, baths, arena and
                // two rows of stalls inside the common city road plan.
                const a=Math.abs(x),arena=Math.hypot(x-25,z+15);
                if(arena<17)return arena>11?'8':'3';
                if(a<8&&Math.abs(z+11)<9||Math.hypot(x+26,z+11)<8||
                    Math.abs(a-10.4)<2&&z>5&&z<22||a>15&&a<37&&z>4&&z<34)return '8';
                if(a<13&&z>-20&&z<33)return '3';
                return lane>150?'3':lane>90?'8':lane?'6':'5';
            }
            if(Math.abs(x)<11&&Math.abs(z+23)<10||Math.abs(Math.abs(x)-10)<2&&Math.abs(z-10)<2)return '8';
            return lane>150?'3':lane>90?'8':lane?'6':'5';
        }
    }
    return weights[3]>.48?'9':h>1580?'8':h>880?'7':weights[0]>.4?'3':weights[1]+weights[2]>.54?'6':h>350?'5':'4';
}
// Build in strips only on first map open, outside the render loop.
export async function atlasPixels(width=480){
    let out='';
    for(let i=0;i<width/2;i++){
        const a=Math.PI*(.5-(i+.5)*2/width),c=Math.cos(a),s=Math.sin(a);
        for(let j=0;j<width;j++){
            const l=((j+.5)/width-.5)*Math.PI*2;
            out+=ink([pole[0]*s+pole[2]*c*Math.sin(l),c*Math.cos(l),pole[2]*s-pole[0]*c*Math.sin(l)]);
        }
        if(i%4===3)await new Promise(r=>setTimeout(r,0));
    }
    return out;
}
export function instruments(send,getView,getScene,story,spatial=false){
    const destinations=pins.map(({id,title,point})=>({id,title,point,city:settlements.some(s=>s.name===id)}));
    for(const id of ['agartha','zeta1','zeta2','nara','lyshamn'])destinations.push({id,title:id[0].toUpperCase()+id.slice(1)});
    let tile,loading=false,timer,selected='',sent=0,serial;
    function paint(force=false){
        if(!send)return;
        const v=getView(),scene=getScene();
        if(!scene?.island||!v)return;
        const now=performance.now();
        if(!force&&v.visitId===serial&&now-sent<100){
            timer??=setTimeout(()=>{timer=null;paint(true);},101-(now-sent));return;
        }
        sent=now;serial=v.visitId;
        const [right,up,back]=v.frame;
        const site=localSite(up);
        const area=v.space?current(v.space).name:v.nara?'Lyshamn':v.inside?'Agartha':
            site?.city?.title??(site?.kind==='roman'?'Forum':site?.name)??(nearLagoon(up)?'Lagun':'Vildmark');
        const packet={area,walking:!!v.actor,space:!!v.space,inspecting:!!v.space?.span,mode:v.actor?.ride==='racer'?'Svävare':
            v.actor?.ride==='boat'?'Segling':v.actor?.flight?(v.actor.merlin?'Flygkvast':'Flyger'):v.actor?'Till fots':'Fri kamera'};
        if(v.space&&!v.space.band){
            const target=v.space.guide??v.space.course??v.space.preview;
            const throttle=Math.round((v.space.boostProgress||0)*100);
            const drive=v.space.fine?'Alt · finfart · sparat '+throttle+' %':
                throttle?'Gas '+throttle+' % · Alt finstyr':'Shift ökar · Alt finstyr';
            packet.sight=!!(v.space.steering||v.space.tracking||v.space.preview)&&!v.space.skimming&&!v.actor?.ride;
            if(packet.sight)packet.aperture=sightRadius(v.space)*(v.photo?.zoom??1);
            if(v.space.span){
                packet.sight=false;
                packet.route=scaleText(v.space)+' · Hjul zoomar · @skala av';
            }else if(v.space.captured){
                packet.sight=false;
                packet.route='Händelsehorisont · S återställer vyn utanför';
            }else if(v.space.whiteHole&&current(v.space).name==='sgr'){
                packet.route='Hypotetiskt vitt hål · omvänt flöde · S backar';
            }else if(target){
                const host=current(v.space);
                const inOrion=(host.root??host).name==='OMC-2'&&Math.hypot(...v.space.delta)<50*ly;
                packet.area=inOrion&&target.name!=='OMC-2'?'Orion A · '+target.name:target.name;
                const offset=relative(target,v.space),d=Math.hypot(...offset);
                if(packet.sight){
                    const f=screenRay(v),depth=dot(f,offset);
                    if(depth>0){
                        const u=screenRay(v,1,0),w=screenRay(v,0,1);
                        const y=.55/(v.photo?.zoom??1),x=y*16/9;
                        packet.aimX=(dot(u,offset)*Math.hypot(1,x)/depth-1)/(x*x);
                        packet.aimY=(dot(w,offset)*Math.hypot(1,y)/depth-1)/(y*y);
                    }
                }
                const label=target.lggs?'LGGS · modelldjup':target.root?'Modell':'Mål';
                packet.route=label+' · '+(target.type===1?measure(Math.max(0,d-target.radius))+' till ytan':measure(d))+' · '+drive;
            }else if(v.space.skimming)packet.route=surfaceLabel(current(v.space))+' · S backar · '+drive;
            else if(!v.actor?.ride){
                if(Math.hypot(...v.space.delta)>1e8*ly)packet.area='Kosmiska nätet';
                const action=packet.sight?'Söker ljuspunkt':'Högerdra mot en ljuspunkt';
                packet.route=surveyStatus==='failed'?'Stjärnkatalogen kunde inte läsas':
                    surveyStatus==='loading'?'Läser stjärnkatalogen…':action+' · '+drive;
            }
        }
        if(v.space?.whiteHole&&current(v.space).name==='sgr')packet.area='Vitt hål · hypotes';
        packet.kmh=Math.round(3.6*Math.hypot(v.actor?.velocity||0,v.actor?.climb||0));
        if(v.actor?.car){
            const a=v.actor;
            packet.mode=a.car.name;
            packet.route=packet.mode+' · '+(a.surface||'')+' · I ny · G kliv av';
            if(a.ride==='car'){
                packet.speedText=(a.velocity<0?'R':a.gear)+'  ·  '+packet.kmh+' km/h';
                packet.motor=a.brake?'BROMS':a.rpm+' varv/min';
            }
        }
        packet.boost=!!v.actor?.boost;
        packet.flying=!!v.actor?.flight;
        packet.riding=!!v.actor?.ride;
        if(v.actor?.ride==='racer'){
            const speed=Math.hypot(v.actor.velocity,v.actor.climb);
            packet.speedText=speed>=.01*lightSpeed?(speed/lightSpeed).toFixed(3)+' c':
                speed>=1e5?Math.round(speed/1000)+' km/s':packet.kmh+' km/h';
            if(v.space){
                const s=v.space,alt=Math.hypot(...s.delta)-groundRadius(current(s),s.delta,s);
                packet.altitude=alt>=1000?(alt/1000).toFixed(1)+' km':Math.round(alt)+' m';
            }
        }
        if((v.actor||force)&&!v.space){
            const north=pole.map((x,i)=>x-up[i]*dot(up,pole)),len=Math.hypot(...north);
            const n=len>1e-8?north.map(x=>x/len):back.map(x=>-x);
            const e=[up[1]*n[2]-up[2]*n[1],up[2]*n[0]-up[0]*n[2],up[0]*n[1]-up[1]*n[0]];
            const f=right.map((x,i)=>x*Math.sin(v.yaw)-back[i]*Math.cos(v.yaw));
            packet.yaw=Math.atan2(dot(f,e),dot(f,n));
            packet.markers=[];
            const altitude=Math.max(0,(v.y||0)-scene.ground[17]);
            const base=nearLagoon(up)?40:site?.kind==='roman'?58:site?.city?154:up[1]>.99999999?190:100;
            const r=Math.max(base,2**Math.ceil(Math.log2(altitude*1.6||1)),packet.kmh>190?400:0);
            if(!spatial&&(!tile||tile.r!==r||Math.hypot(...up.map((x,i)=>x-tile.up[i]))*radius>r*.14)){
                tile={up,r};
                let pixels='';
                const centre={up,east:e,south:n};
                // Overscan the moving dial so the rim remains filled between updates.
                for(let y=-31;y<=31;y++)for(let x=-31;x<=31;x++)
                    pixels+=ink(siteOffset(centre,x*r/26,-y*r/26),scene.ground);
                packet.pixels=pixels;
            }
            if(!spatial){packet.dx=dot(tile.up,e)*radius/r;packet.dy=-dot(tile.up,n)*radius/r;}
            packet.range=r;
            if(up[1]>.99999999&&scene.ground.length===42){
                for(let id=0;id<2;id++){
                    const [bx,bz]=beaconPoint(scene.ground,id);
                    const x=bx-up[0]*radius,z=bz-up[2]*radius;
                    if(Math.hypot(x,z)<r)packet.markers.push([(x*e[0]+z*e[2])/r,-(x*n[0]+z*n[2])/r,false,'fyr']);
                }
            }
            const target=selected||story.next();
            if(!v.inside&&!v.nara)for(const p of pins){
                if(dot(p.up,up)<0&&p.id!==target)continue;
                const x=dot(p.up,e)*radius,z=dot(p.up,n)*radius,d=Math.hypot(x,z);
                if(p.id===target){
                    packet.needle=Math.atan2(x,z);
                    packet.goal=p.title;
                    packet.metres=Math.round(radius*Math.atan2(d/radius,dot(p.up,up)));
                }
                if(d<r&&dot(p.up,up)>0)packet.markers.push([x/r,-z/r,p.id===target]);
            }
        }
        packet.point=v.space||v.inside||v.nara?null:coordinates(up);
        send(JSON.stringify(packet));
    }
    return {
        paint,
        action(kind,id){
            if(!send||!getScene()?.island)return;
            if(kind==='pin'){selected=pins.some(p=>p.id===id)?id:'';paint(true);return;}
            if(kind!=='panel')return;
            paint(true);
            send(JSON.stringify({society:id==='h'?story.society.info():undefined,fieldGuide:id==='l'?fieldGuide:undefined,entries:story.journal(),tokens:story.items(),destinations,gear:equipment.map(row=>row.slice(0,4))}));
            if(!spatial&&id==='m'&&!loading){
                loading=true;
                atlasPixels().then(world=>send(JSON.stringify({world})));
            }
        }
    };
}
