/* GG guest platform for pinned PureDOOM (GPL-2.0; see PureDOOM-LICENSE.txt).
 * This code runs inside the geometric RV32IM machine. Mutable state, heap,
 * software registers and WAD cache reside in guest RAM, never host objects.
 * Only the documented ecall device boundary reaches the host presentation.
 */
typedef unsigned int u32;
typedef unsigned char u8;
typedef unsigned int usize;

static inline u32 device(u32 service,u32 x0,u32 x1,u32 x2,u32 x3,u32 x4) {
    register u32 a0 __asm__("a0")=x0;
    register u32 a1 __asm__("a1")=x1;
    register u32 a2 __asm__("a2")=x2;
    register u32 a3 __asm__("a3")=x3;
    register u32 a4 __asm__("a4")=x4;
    register u32 a7 __asm__("a7")=service;
    __asm__ volatile("ecall" : "+r"(a0) : "r"(a1),"r"(a2),"r"(a3),"r"(a4),"r"(a7) : "memory");
    return a0;
}
void *memcpy(void *to,const void *from,usize count) { u8 *a=to;const u8 *b=from;for(usize i=0;i<count;i++)a[i]=b[i];return to; }
void *memset(void *to,int value,usize count) { u8 *a=to;for(usize i=0;i<count;i++)a[i]=(u8)value;return to; }
void *memmove(void *to,const void *from,usize count) { u8 *a=to;const u8 *b=from;if(a<b)for(usize i=0;i<count;i++)a[i]=b[i];else for(usize i=count;i;i--)a[i-1]=b[i-1];return to; }
int memcmp(const void *a0,const void *b0,usize count) { const u8 *a=a0,*b=b0;for(usize i=0;i<count;i++)if(a[i]!=b[i])return (int)a[i]-(int)b[i];return 0; }

#ifdef GG_GEOMETRIC_RASTER
/* One bounded virtual-device command replaces the interpreted inner pixel
 * loop. The descriptor itself is guest stack RAM; the coordinate kernel still
 * observes every texture/colormap/output access through its XYZ memory. */
static void gg_raster_column(u32 destination,u32 count,u32 source,u32 map,u32 fraction,u32 step) {
    u32 request[6]={destination,count,source,map,fraction,step};
    device(9,(u32)request,0,0,0,0);
}
static void gg_raster_span(u32 destination,u32 count,u32 source,u32 map,u32 x,u32 y,u32 xstep,u32 ystep) {
    u32 request[8]={destination,count,source,map,x,y,xstep,ystep};
    device(10,(u32)request,0,0,0,0);
}
#endif

#define DOOM_IMPLEMENTATION
#ifdef GG_PRESENT60
static u32 gg_defer_display;
#endif
/* Commands4096/4097/4098 are guest device controls, never Doom keyboard keys.
 * Mode is architectural guest RAM and survives pause/checkpoint/reload. */
static u32 gg_execution_mode,gg_preview_requested,gg_frame_kind,gg_resume_display;
/* Doom's tic commands use plain char for signed movement. The RV32 ABI
 * otherwise makes backward/left commands positive; enforce the guest ABI. */
_Static_assert((char)-1 == -1, "PureDOOM requires signed char");
#include "PureDOOM.h"

#ifdef GG_VERIFY_INDEXED_PRESENT
static void guest_print(const char *text);
static void guest_exit(int code);
#endif

static void guest_observation(void);
/* Format 1 presents the engine's actual indexed screen and current RGB palette.
 * Palette expansion belongs to the display device, not the simulated CPU.
 * Neither Doom's simulation nor its software renderer moves to the host.
 * Preserve upstream's optional crosshair overlay without modifying screens[0].
 */
static void guest_present(void) {
    extern doom_boolean menuactive;
    extern gamestate_t gamestate;
    extern doom_boolean automapactive;
    extern int crosshair;
    static const u32 geometry_marker=0xff000000u;
    const u8 *indices=gg_frame_kind?(const u8 *)&geometry_marker:screens[0];
    if(!gg_frame_kind&&crosshair&&!menuactive&&gamestate==GS_LEVEL&&!automapactive)
        indices=doom_get_framebuffer(1);
#ifdef GG_VERIFY_INDEXED_PRESENT
    /* Diagnostic build only: compare this exact rendered state to upstream's
     * real RGBA conversion, not to a frame from another instruction clock.
     */
    if(!gg_frame_kind) {
    static u32 verified;
    const u8 *reference=doom_get_framebuffer(4);
    for(u32 i=0;i<SCREENWIDTH*SCREENHEIGHT;i++) {
        u32 palette=(u32)indices[i]*3u,pixel=i*4u;
        if(reference[pixel]!=screen_palette[palette]||
           reference[pixel+1]!=screen_palette[palette+1]||
           reference[pixel+2]!=screen_palette[palette+2]||reference[pixel+3]!=255u) {
            guest_print("GG_INDEXED_PRESENT_VERIFY: FAIL\n");
            guest_exit(3);
        }
    }
    if(!verified) {
        verified=1;
        guest_print("GG_INDEXED_PRESENT_VERIFY: PASS\n");
    }
    }
#endif
    guest_observation();
    register u32 a0 __asm__("a0")=(u32)indices;
    register u32 a1 __asm__("a1")=gg_frame_kind?1u:SCREENWIDTH;
    register u32 a2 __asm__("a2")=gg_frame_kind?1u:SCREENHEIGHT;
    register u32 a3 __asm__("a3")=gg_frame_kind?4u:SCREENWIDTH;
    register u32 a4 __asm__("a4")=gg_frame_kind?0u:1u;
    register u32 a5 __asm__("a5")=gg_frame_kind?0u:(u32)screen_palette;
    register u32 a6 __asm__("a6")=(u32)gametic;
    register u32 a7 __asm__("a7")=2;
    __asm__ volatile("ecall" : "+r"(a0) : "r"(a1),"r"(a2),"r"(a3),"r"(a4),"r"(a5),"r"(a6),"r"(a7) : "memory");
}

extern u8 __heap_start[];
typedef struct Block { u32 size;struct Block *next;u32 free;u32 reserved; } Block;
static Block *heap;
static void *guest_malloc(int requested) {
    if(requested<=0)requested=1;
    if((u32)requested>0x00e00000u)return 0;
    u32 need=((u32)requested+15u)&~15u;
    if(!heap) {
        heap=(Block *)__heap_start;
        /* The top2MiB is the same machine's persistent save volume. */
        heap->size=0x00e00000u-(u32)__heap_start-sizeof(Block);
        heap->next=0;heap->free=1;
    }
    for(Block *block=heap;block;block=block->next)if(block->free&&block->size>=need) {
        if(block->size>=need+sizeof(Block)+16u) {
            Block *tail=(Block *)((u8 *)(block+1)+need);
            tail->size=block->size-need-sizeof(Block);tail->next=block->next;tail->free=1;
            block->next=tail;block->size=need;
        }
        block->free=0;return block+1;
    }
    return 0;
}
static void guest_free(void *pointer) {
    if(!pointer)return;
    /* A caller can free only an exact allocated block, not an interior byte. */
    Block *found=0;for(Block *block=heap;block;block=block->next)if(block+1==pointer){found=block;break;}
    if(!found)return;
    found->free=1;
    for(Block *block=heap;block&&block->next;) {
        if(block->free&&block->next->free) { block->size+=sizeof(Block)+block->next->size;block->next=block->next->next; }
        else block=block->next;
    }
}
static u32 length(const char *text) { u32 n=0;if(text)while(text[n])n++;return n; }
static void guest_print(const char *text) { device(5,(u32)text,length(text),0,0,0); }
static void guest_exit(int code) { device(1,(u32)code,0,0,0,0);for(;;)device(0,0,0,0,0,0); }
static char *observation_text(char *to,const char *text) { while(*text)*to++=*text++;return to; }
static char *observation_unsigned(char *to,u32 value) {
    char digits[10];u32 count=0;do { digits[count++]=(char)('0'+value%10u);value/=10u; } while(value);
    while(count)*to++=digits[--count];return to;
}
static char *observation_signed(char *to,int value) {
    if(value<0) { *to++='-';return observation_unsigned(to,0u-(u32)value); }
    return observation_unsigned(to,(u32)value);
}
/* Local spatial senses, not a route planner or a map-wide target oracle.
 * Five engine line traces report the first wall/low opening/step/ledge from
 * the current pose. Targets are either a nearby special line reached by a
 * forward trace, or an actually projected object with engine line of sight.
 * The fixed cache is refreshed once per real game tic/pose/map/view, so the
 * 60Hz presentation does not repeat the five traces for an unchanged35Hz tic.
 */
typedef struct {
    u32 valid,tic,angle,object,episode,map,automap,mode;
    fixed_t x,y,z;
    int clearance[5],enemy_bearing,enemy_distance,target_kind,target_bearing,target_distance;
    u32 target_id;
} SpatialObservation;
static SpatialObservation spatial;
static mobj_t *spatial_player;
static int spatial_ray,spatial_hit;
static fixed_t spatial_ray_z;
static int nav_actor_pose(mobj_t *player,fixed_t x,fixed_t y0,mobj_t **hit);
static int nav_actor_sweep(mobj_t *player,fixed_t ax,fixed_t ay,fixed_t bx,fixed_t by,mobj_t **hit,float *fraction);
static const int spatial_ray_degrees[5]={90,45,0,-45,-90};
static const angle_t spatial_ray_angles[5]={ANG90,ANG45,0,0u-ANG45,0u-ANG90};
static int spatial_line_kind(line_t *line) {
    switch(line->special) {
        case 11:case 51:case 52:case 124:return 2; /* actual exit triggers */
        case 1:case 26:case 27:case 28:case 31:case 32:case 33:case 34:
        case 29:case 50:case 61:case 63:case 103:
        case 111:case 112:case 113:case 114:case 115:case 116:case 117:case 118:return 1;
        default:return 0;
    }
}
static doom_boolean spatial_trace(intercept_t *in) {
    int distance=(int)(FixedMul(1024*FRACUNIT,in->frac)>>FRACBITS);
    if(distance<0)distance=0;if(distance>1024)distance=1024;
    if(!in->isaline) {
        mobj_t *thing=in->d.thing;
        if(thing==spatial_player||!(thing->flags&MF_SOLID))return true;
        if(distance<spatial_hit)spatial_hit=distance;return false;
    }
    if(distance>spatial_hit)return false;
    line_t *line=in->d.line;
    /* A line behind a prior occluder is never reached. Only the local forward
     * 90-degree field can supply a door/exit target; side rays are clearance. */
    int kind=spatial_line_kind(line);
    if(spatial_ray>=1&&spatial_ray<=3&&kind&&distance<=256
        &&(kind==2||!P_PointOnLineSide(spatial_player->x,spatial_player->y,line))
        &&(!spatial.target_kind||distance<spatial.target_distance)) {
        spatial.target_kind=kind;spatial.target_bearing=spatial_ray_degrees[spatial_ray];
        spatial.target_distance=distance;spatial.target_id=(u32)(line-lines)+1u;
    }
    int blocked=!line->backsector||(line->flags&ML_BLOCKING);
    if(!blocked) {
        P_LineOpening(line);
        /* Ordered crossings follow the reachable floor, rather than treating
         * a whole staircase as one step from the original player height.
         * Match P_TryMove's opening/step/drop rules for this actor. */
        blocked=openrange<spatial_player->height||opentop-spatial_ray_z<spatial_player->height
            ||openbottom-spatial_ray_z>24*FRACUNIT
            ||(!(spatial_player->flags&(MF_DROPOFF|MF_FLOAT))&&openbottom-lowfloor>24*FRACUNIT);
        if(!blocked) {
            sector_t *far=P_PointOnLineSide(spatial_player->x,spatial_player->y,line)?line->frontsector:line->backsector;
            spatial_ray_z=far->floorheight;
        }
    }
    if(blocked) { spatial_hit=distance;return false; }
    return true;
}
static int spatial_ray_clearance(mobj_t *player,fixed_t tx,fixed_t ty) {
    /* These features are point-ray distances for both walls and actors. Full
     * player-radius clearance belongs to nav_pose/nav_edge, not this input. */
    spatial_player=player;spatial_hit=1024;spatial_ray_z=player->z;
    P_PathTraverse(player->x,player->y,tx,ty,PT_ADDLINES|PT_ADDTHINGS,spatial_trace);
    return spatial_hit;
}
static int spatial_item_kind(mobj_t *thing) {
    if(!(thing->flags&MF_SPECIAL))return 0;
    switch(thing->sprite) {
        case SPR_BKEY:case SPR_YKEY:case SPR_RKEY:case SPR_BSKU:case SPR_YSKU:case SPR_RSKU:return 3;
        case SPR_STIM:case SPR_MEDI:case SPR_BON1:case SPR_SOUL:case SPR_MEGA:return 4;
        case SPR_CLIP:case SPR_AMMO:case SPR_ROCK:case SPR_BROK:case SPR_CELL:case SPR_CELP:
        case SPR_SHEL:case SPR_SBOX:case SPR_BPAK:return 5;
        default:return 0;
    }
}
typedef struct { mobj_t *thing;int distance,kind; } SpatialCandidate;
static void spatial_candidate(SpatialCandidate *list,mobj_t *thing,int distance,int kind) {
    for(int i=0;i<4;i++)if(!list[i].thing||distance<list[i].distance) {
        for(int j=3;j>i;j--)list[j]=list[j-1];
        list[i]=(SpatialCandidate){thing,distance,kind};break;
    }
}
static int spatial_bearing(mobj_t *thing) {
    /* R_PointToAngle2 temporarily writes renderer view origins. Restore both
     * immediately so this observation cannot change the pending image/view. */
    fixed_t saved_x=viewx,saved_y=viewy;
    angle_t angle=R_PointToAngle2(spatial_player->x,spatial_player->y,thing->x,thing->y);
    viewx=saved_x;viewy=saved_y;
    return (((int)(angle-spatial_player->angle))>>16)*180/32768;
}
static void spatial_collect(SpatialCandidate *enemies,SpatialCandidate *items,mobj_t *thing,int check_fov) {
    if(!thing||thing==spatial_player)return;
    int distance=P_AproxDistance(thing->x-spatial_player->x,thing->y-spatial_player->y)>>FRACBITS;
    if(distance<0||distance>2048)return;
    if(check_fov) { int bearing=spatial_bearing(thing);if(bearing<-45||bearing>45)return; }
    if((thing->flags&MF_SHOOTABLE)&&((thing->flags&MF_COUNTKILL)||thing->type==MT_SKULL)&&thing->health>0)
        spatial_candidate(enemies,thing,distance,0);
    else { int kind=spatial_item_kind(thing);if(kind)spatial_candidate(items,thing,distance,kind); }
}
static void guest_spatial(int enabled,int automap,mobj_t *player) {
    if(!enabled||!player) { spatial.valid=0;spatial.angle=player?player->angle:0;
        for(int i=0;i<5;i++)spatial.clearance[i]=0;spatial.enemy_distance=-1;spatial.target_kind=0;return; }
    if(spatial.valid&&spatial.tic==(u32)gametic&&spatial.object==(u32)player&&spatial.angle==player->angle
        &&spatial.x==player->x&&spatial.y==player->y&&spatial.z==player->z
        &&spatial.episode==(u32)gameepisode&&spatial.map==(u32)gamemap&&spatial.automap==(u32)automap
        &&spatial.mode==gg_execution_mode)return;
    spatial.valid=1;spatial.tic=(u32)gametic;spatial.object=(u32)player;spatial.angle=player->angle;
    spatial.x=player->x;spatial.y=player->y;spatial.z=player->z;
    spatial.episode=(u32)gameepisode;spatial.map=(u32)gamemap;spatial.automap=(u32)automap;spatial.mode=gg_execution_mode;
    spatial.enemy_distance=-1;spatial.target_kind=0;spatial_player=player;
    for(spatial_ray=0;spatial_ray<5;spatial_ray++) {
        unsigned fine=(player->angle+spatial_ray_angles[spatial_ray])>>ANGLETOFINESHIFT;
        fixed_t tx=player->x+FixedMul(1024*FRACUNIT,finecosine[fine]),ty=player->y+FixedMul(1024*FRACUNIT,finesine[fine]);
        spatial.clearance[spatial_ray]=spatial_ray_clearance(player,tx,ty);
    }
    if(automap&&!gg_execution_mode)return; /* an old renderer list is not current vision */
    SpatialCandidate enemies[4]={{0}},items[4]={{0}};
    if(gg_execution_mode) {
        // A renderer-free view must not dereference a prior frame's sprites:
        // actors and entire levels can have been removed since that image.
        int seen=0;for(thinker_t *thinker=thinkercap.next;thinker!=&thinkercap&&seen<8192;thinker=thinker->next,seen++)
            if(thinker->function.acp1==(actionf_p1)P_MobjThinker)spatial_collect(enemies,items,(mobj_t *)thinker,1);
    }else for(vissprite_t *vis=vissprites;vis<vissprite_p&&vis<vissprites+MAXVISSPRITES;vis++)
        spatial_collect(enemies,items,vis->gg_observed_thing,0);
    /* At most four enemy and four item LOS tests; no unbounded entity scan. */
    for(int i=0;i<4;i++)if(enemies[i].thing&&P_CheckSight(player,enemies[i].thing)) {
        spatial.enemy_bearing=spatial_bearing(enemies[i].thing);spatial.enemy_distance=enemies[i].distance;break;
    }
    for(int i=0;i<4;i++)if(items[i].thing&&P_CheckSight(player,items[i].thing)) {
        if(!spatial.target_kind||items[i].distance<spatial.target_distance) {
            spatial.target_kind=items[i].kind;spatial.target_bearing=spatial_bearing(items[i].thing);
            spatial.target_distance=items[i].distance;spatial.target_id=(u32)items[i].thing;
        }break;
    }
}
/* Authoritative current-level references use the engine's own sector/line and
 * thinker lists. These are bounded search labels, never a copied world map.
 * Sector connectivity is a coarse portal hint: nonconvex/disconnected sectors,
 * lifts, remote switches and a player's swept body are not solved by this BFS.
 */
#define GG_WORLD_SECTORS 4096
#define GG_WORLD_THINKERS 8192
static unsigned short world_queue[GG_WORLD_SECTORS],world_depth[GG_WORLD_SECTORS],world_first[GG_WORLD_SECTORS];
static u8 world_missing[GG_WORLD_SECTORS];
/* Query-only actuator references, never copied map geometry. */
static unsigned short world_gate_control[GG_WORLD_SECTORS];
static int world_navigation_incomplete;
#define WORLD_USE 1
#define WORLD_CROSS 2
#define WORLD_DOOR 4
#define WORLD_PLATFORM 8
#define WORLD_LOCAL 16
#define WORLD_QUEUED 64
#define WORLD_SCANNED 128
#define WORLD_QUERY_WORK 262144
typedef struct { int kind,sector,hops,required;u32 id,first;fixed_t x,y;int benefit; } WorldGoal;
static struct { u32 valid,episode,map,tic,keys,sector,values[9];WorldGoal goal; } world;
typedef struct { u32 episode,map,keys,tic;unsigned short line,sector;fixed_t x,y,z,heights[4],endpoint_x,endpoint_y;int actor; } WorldFailedPortal;
static WorldFailedPortal world_failed[8];static int world_failed_cursor;
static int world_portal_failed(line_t *line,sector_t *from,mobj_t *player) {
    int current=(int)(player->subsector->sector-sectors);if(from!=&sectors[current])return 0;
    for(int i=0;i<8;i++) {
        WorldFailedPortal *failed=&world_failed[i];
        if(failed->line!=(u32)(line-lines)+1||failed->sector!=current||failed->episode!=(u32)gameepisode
            ||failed->map!=(u32)gamemap||failed->keys!=world.keys||(u32)(gametic-failed->tic)>35u
            ||P_AproxDistance(player->x-failed->x,player->y-failed->y)>=player->radius||player->z!=failed->z)continue;
        if(line->frontsector->floorheight==failed->heights[0]&&line->frontsector->ceilingheight==failed->heights[1]
            &&line->backsector&&line->backsector->floorheight==failed->heights[2]&&line->backsector->ceilingheight==failed->heights[3]) {
            if(!failed->actor||!nav_actor_pose(player,failed->endpoint_x,failed->endpoint_y,0))return 1;
        }
    }
    return 0;
}
static void world_note_failed_portal(u32 id,mobj_t *player,fixed_t endpoint_x,fixed_t endpoint_y,int actor) {
    if(!id||id>(u32)numlines)return;line_t *line=&lines[id-1];if(!line->backsector)return;
    world_failed[world_failed_cursor++%8]=(WorldFailedPortal){(u32)gameepisode,(u32)gamemap,world.keys,(u32)gametic,
        (unsigned short)id,(unsigned short)(player->subsector->sector-sectors),player->x,player->y,player->z,
        {line->frontsector->floorheight,line->frontsector->ceilingheight,line->backsector->floorheight,line->backsector->ceilingheight},endpoint_x,endpoint_y,actor};
    world.valid=0;
}
static int world_line_keys(line_t *line) {
    switch(line->special) {
        case 26:case 32:case 99:case 133:return 1;
        case 27:case 34:case 136:case 137:return 2;
        case 28:case 33:case 134:case 135:return 4;
        default:return 0;
    }
}
static int world_manual_door(line_t *line) {
    switch(line->special) {
        case 1:case 26:case 27:case 28:case 31:case 32:case 33:case 34:case 117:case 118:return 1;
        default:return 0;
    }
}
static int world_control(line_t *line) {
    if(world_manual_door(line))return WORLD_USE|WORLD_DOOR|WORLD_LOCAL;
    switch(line->special) {
        case 103:case 63:return WORLD_USE|WORLD_DOOR;
        case 2:case 86:case 90:return WORLD_CROSS|WORLD_DOOR;
        case 62:return WORLD_USE|WORLD_PLATFORM;
        case 88:return WORLD_CROSS|WORLD_PLATFORM;
        default:return 0;
    }
}
static int world_unknown_warp(line_t *line) {
    return line->special==39||line->special==97||line->special==125||line->special==126;
}
static int world_door_sector(sector_t *sector,int *required) {
    for(int i=0;i<sector->linecount;i++) {
        line_t *line=sector->lines[i];
        if(line->backsector==sector&&world_manual_door(line)) { *required=world_line_keys(line);return 1; }
    }
    if(sector->specialdata&&((thinker_t *)sector->specialdata)->function.acp1==(actionf_p1)T_VerticalDoor) {
        *required=0;return 1;
    }
    return 0;
}
static line_t *world_platform_walk(sector_t *sector,mobj_t *player) {
    if(!sector->tag)return 0;
    for(int i=0;i<sector->linecount;i++) {
        line_t *line=sector->lines[i];
        if(line->special!=88||line->tag!=sector->tag||!line->backsector||(line->flags&ML_BLOCKING))continue;
        sector_t *other=line->frontsector==sector?line->backsector:line->frontsector;
        P_LineOpening(line);
        if(openrange>=player->height&&other->floorheight-sector->floorheight<=24*FRACUNIT)return line;
    }
    return 0;
}
static int world_use_control(line_t *line) { return (world_control(line)&WORLD_USE)!=0; }
static line_t *world_platform_activation(line_t *line,mobj_t *player) {
    sector_t *affected=line->frontsector->tag==line->tag?line->frontsector:line->backsector;
    return !P_PointOnLineSide(player->x,player->y,line)?line:world_platform_walk(affected,player);
}
static int world_traverse(line_t *line,sector_t *from,sector_t *to,mobj_t *player,int *required,int potential) {
    *required=0;
    if(!to||(line->flags&ML_BLOCKING)||world_unknown_warp(line)||world_portal_failed(line,from,player))return 0;
    fixed_t ff=from->floorheight,tf=to->floorheight,fc=from->ceilingheight,tc=to->ceilingheight;
    if(potential) {
        sector_t *pair[2]={from,to};fixed_t *floors[2]={&ff,&tf},*ceilings[2]={&fc,&tc};
        for(int i=0;i<2;i++) {
            int index=(int)(pair[i]-sectors);u32 control=index>=0&&index<numsectors?world_gate_control[index]:0;
            if(!control)continue;
            int effect=world_control(&lines[control-1]);
            if(effect&WORLD_DOOR)*ceilings[i]=P_FindLowestCeilingSurrounding(pair[i])-4*FRACUNIT;
            if(effect&WORLD_PLATFORM)*floors[i]=P_FindLowestFloorSurrounding(pair[i]);
        }
    }
    fixed_t top=fc<tc?fc:tc,bottom=ff>tf?ff:tf;
    return tf-ff<=24*FRACUNIT&&top-bottom>=player->height;
}
static int world_bfs(mobj_t *player,int keys,int allow_locked,int open_tag) {
    if(numsectors<=0||numsectors>GG_WORLD_SECTORS||numlines>65535)return 0;
    int start=(int)(player->subsector->sector-sectors),head=0,tail=0;
    for(int i=0;i<numsectors;i++) { world_depth[i]=65535;world_first[i]=0;world_missing[i]=0; }
    world_depth[start]=0;world_queue[tail++]=(unsigned short)start;
    while(head<tail) {
        int current=world_queue[head++];sector_t *sector=&sectors[current];
        for(int i=0;i<sector->linecount;i++) {
            line_t *line=sector->lines[i];sector_t *next=line->frontsector==sector?line->backsector:line->frontsector;
            if(!next||next==sector)continue;
            int other=(int)(next-sectors),required=0;
            if(other<0||other>=numsectors||world_depth[other]!=65535||!world_traverse(line,sector,next,player,&required,open_tag))continue;
            required&=~keys;if(required&&!allow_locked)continue;
            world_depth[other]=world_depth[current]+1;world_missing[other]=world_missing[current]|required;
            world_first[other]=current==start?(unsigned short)((line-lines)+1):world_first[current];
            world_queue[tail++]=(unsigned short)other;
        }
    }
    return 1;
}
static void world_offer(WorldGoal *best,int kind,u32 id,int sector,fixed_t x,fixed_t y,mobj_t *player) {
    if(sector<0||sector>=numsectors||world_depth[sector]==65535)return;
    int hops=world_depth[sector];
    if(!best->kind||hops<best->hops||(hops==best->hops&&P_AproxDistance(x-player->x,y-player->y)<P_AproxDistance(best->x-player->x,best->y-player->y)))
        *best=(WorldGoal){kind,sector,hops,world_missing[sector],id,world_first[sector],x,y};
}
static int world_route_cost(WorldGoal *goal,mobj_t *player) {
    /* A bounded coarse estimate, not a claim about a collision-valid route. */
    return 1+goal->hops*256+(P_AproxDistance(goal->x-player->x,goal->y-player->y)>>FRACBITS);
}
static int world_health_benefit(mobj_t *thing,int health) {
    int amount=thing->sprite==SPR_STIM?10:thing->sprite==SPR_MEDI?25:
        thing->sprite==SPR_SOUL?100:thing->sprite==SPR_MEGA?200:0,missing=100-health;
    /* +1 bonuses remain ordinary opportunistic pickups. They do not justify
     * abandoning an exit route during an emergency for a one-point detour. */
    if(missing<0)missing=0;return amount<missing?amount:missing;
}
static void world_offer_health(WorldGoal *best,mobj_t *thing,mobj_t *player,int health) {
    int sector=(int)(thing->subsector->sector-sectors),benefit=world_health_benefit(thing,health);
    if(!benefit||sector<0||sector>=numsectors||world_depth[sector]==65535)return;
    WorldGoal candidate={4,sector,world_depth[sector],world_missing[sector],(u32)thing,world_first[sector],thing->x,thing->y,benefit};
    if(!best->kind||benefit*world_route_cost(best,player)>best->benefit*world_route_cost(&candidate,player))*best=candidate;
}
static int world_exits(WorldGoal *best,mobj_t *player,int search) {
    int count=0,limit=numlines<65535?numlines:65535;
    for(int i=0;i<limit;i++)if(spatial_line_kind(&lines[i])==2) {
        line_t *line=&lines[i];count++;
        if(search)world_offer(best,2,(u32)i+1,(int)(line->frontsector-sectors),
            line->v1->x+(line->dx/2),line->v1->y+(line->dy/2),player);
    }
    // Episode1 finale exits through a damaging sector, not an exit linedef.
    for(int i=0;i<numsectors&&i<GG_WORLD_SECTORS;i++)if(sectors[i].special==11) {
        count++;if(search)world_offer(best,2,0x80000000u|(u32)(i+1),i,sectors[i].soundorg.x,sectors[i].soundorg.y,player);
    }
    return count;
}
typedef struct { unsigned short action;u8 keys,pad; } WorldWitness;
typedef struct { WorldWitness witness;mobj_t *thing;int available; } WorldKey;
typedef struct { int head,tail,count,work; } WorldWork;
static int world_key_color(mobj_t *thing);
static int world_charge(WorldWork *work) {
    if(++work->work<=WORLD_QUERY_WORK)return 1;world_navigation_incomplete=1;return 0;
}
static WorldWitness world_witness(int sector) {
    return (WorldWitness){world_first[sector],(u8)(world_missing[sector]&7),0};
}
static int world_has_witness(WorldWitness witness) { return witness.action||witness.keys; }
static WorldWitness world_first_witness(WorldWitness first,WorldWitness next) { return world_has_witness(first)?first:next; }
static void world_enqueue(WorldWork *work,int sector) {
    if(sector<0||sector>=numsectors||world_depth[sector]==65535||(world_missing[sector]&WORLD_QUEUED))return;
    world_queue[work->tail]=(unsigned short)sector;work->tail=(work->tail+1)%numsectors;work->count++;
    world_missing[sector]|=WORLD_QUEUED;
}
static int world_control_source(line_t *line,mobj_t *player,int potential) {
    int mode=world_control(line),front=(int)(line->frontsector-sectors),back=line->backsector?(int)(line->backsector-sectors):-1;
    if(!mode)return -1;
    if(mode&WORLD_USE)return front>=0&&front<numsectors&&world_depth[front]!=65535?front:-1;
    int candidates[2]={front,back},best=-1;
    for(int i=0;i<2;i++)if(candidates[i]>=0&&candidates[i]<numsectors&&world_depth[candidates[i]]!=65535) {
        int required=0;sector_t *other=i?line->frontsector:line->backsector;
        if(!world_traverse(line,&sectors[candidates[i]],other,player,&required,potential))continue;
        int next_witness=world_has_witness(world_witness(candidates[i])),best_witness=best>=0?world_has_witness(world_witness(best)):0;
        if(best<0||(!next_witness&&best_witness)||(next_witness==best_witness&&world_depth[candidates[i]]<world_depth[best]))best=candidates[i];
    }
    return best;
}
static int world_control_witness(line_t *line,mobj_t *player,int owned,WorldKey *keys,WorldWitness *result) {
    int source=world_control_source(line,player,1);if(source<0)return 0;
    WorldWitness witness=world_witness(source);int needed=world_line_keys(line)&~owned;
    for(int color=0;color<3;color++)if(needed&(1<<color)) {
        if(!keys[color].available)return 0;witness=world_first_witness(witness,keys[color].witness);
    }
    *result=world_has_witness(witness)?witness:(WorldWitness){(unsigned short)((line-lines)+1),0,0};return 1;
}
static WorldGoal world_exit_prerequisite(mobj_t *player,int owned) {
    WorldKey keys[3]={{0}};WorldWork work={0};WorldGoal result={0};
    /* Baseline labels were computed from current geometry. Potential labels
     * carry the FIRST action/pickup that can actually be performed now. */
    for(int s=0;s<numsectors;s++) {
        world_gate_control[s]=0;world_first[s]=0;world_missing[s]=0;world_enqueue(&work,s);
    }
    while(work.count&&!world_navigation_incomplete) {
        int current=world_queue[work.head];work.head=(work.head+1)%numsectors;work.count--;world_missing[current]&=~WORLD_QUEUED;
        sector_t *sector=&sectors[current];
        if(!(world_missing[current]&WORLD_SCANNED)) {
            world_missing[current]|=WORLD_SCANNED;
            for(mobj_t *thing=sector->thinglist;thing;thing=thing->snext) {
                if(!world_charge(&work))break;
                int color=world_key_color(thing);if(!(thing->flags&MF_SPECIAL)||!color||(owned&color))continue;
                for(int k=0;k<3;k++)if(color==(1<<k)&&(!keys[k].available
                    ||(!world_has_witness(world_witness(current))&&(keys[k].witness.action||keys[k].witness.keys!=color)))) {
                    WorldWitness witness=world_witness(current);
                    keys[k]=(WorldKey){world_has_witness(witness)?witness:(WorldWitness){0,(u8)color,0},thing,1};
                    /* A newly reachable key can admit a previously examined
                     * keyed controller. Revisit labels, not copied geometry. */
                    for(int s=0;s<numsectors;s++)if(world_depth[s]!=65535) { world_missing[s]&=~WORLD_SCANNED;world_enqueue(&work,s); }
                }
            }
            for(int i=0;i<sector->linecount&&!world_navigation_incomplete;i++) {
                if(!world_charge(&work))break;
                line_t *line=sector->lines[i];int mode=world_control(line);WorldWitness control;
                if(!mode||!world_control_witness(line,player,owned,keys,&control))continue;
                for(int s=0;s<numsectors;s++) {
                    if(!world_charge(&work))break;
                    sector_t *affected=&sectors[s];
                    if(world_gate_control[s]||((mode&WORLD_LOCAL)?line->backsector!=affected:line->tag<=0||affected->tag!=line->tag))continue;
                    fixed_t floor=(mode&WORLD_PLATFORM)?P_FindLowestFloorSurrounding(affected):affected->floorheight,
                        ceiling=(mode&WORLD_DOOR)?P_FindLowestCeilingSurrounding(affected)-4*FRACUNIT:affected->ceilingheight;
                    if(ceiling-floor<player->height)continue;
                    world_gate_control[s]=(unsigned short)((line-lines)+1);world_enqueue(&work,s);
                    for(int j=0;j<affected->linecount;j++) {
                        line_t *edge=affected->lines[j];sector_t *other=edge->frontsector==affected?edge->backsector:edge->frontsector;
                        if(other)world_enqueue(&work,(int)(other-sectors));
                    }
                }
            }
        }
        for(int i=0;i<sector->linecount&&!world_navigation_incomplete;i++) {
            if(!world_charge(&work))break;
            line_t *line=sector->lines[i];sector_t *next=line->frontsector==sector?line->backsector:line->frontsector;
            if(!next||next==sector)continue;int other=(int)(next-sectors),required=0;
            if(other<0||other>=numsectors||world_depth[other]!=65535||!world_traverse(line,sector,next,player,&required,1))continue;
            WorldWitness witness=world_witness(current);
            if(!world_traverse(line,sector,next,player,&required,0)) {
                int pair[2]={current,other};
                for(int j=0;j<2;j++)if(world_gate_control[pair[j]]) {
                    WorldWitness control;
                    if(world_control_witness(&lines[world_gate_control[pair[j]]-1],player,owned,keys,&control))witness=world_first_witness(witness,control);
                }
                if(!world_has_witness(witness))continue;
            }
            world_depth[other]=world_depth[current]+1;world_first[other]=witness.action;world_missing[other]=witness.keys;world_enqueue(&work,other);
        }
    }
    WorldGoal exit={0};if(!world_navigation_incomplete)world_exits(&exit,player,1);
    WorldWitness witness=exit.kind?world_witness(exit.sector):(WorldWitness){0};
    mobj_t *key=0;for(int k=0;k<3;k++)if(witness.keys&(1<<k)) { key=keys[k].thing;break; }
    /* Rebuild actual labels before constructing the next physical goal. No
     * future label may authorize its own switch, pickup or crossing. */
    if(!world_bfs(player,owned,0,0)||!exit.kind||world_navigation_incomplete)return result;
    if(key)world_offer(&result,3,(u32)key,(int)(key->subsector->sector-sectors),key->x,key->y,player);
    else if(witness.action) {
        line_t *line=&lines[witness.action-1];int source=world_control_source(line,player,0);
        if(source>=0)world_offer(&result,2,witness.action,source,line->v1->x+line->dx/2,line->v1->y+line->dy/2,player);
    }else world_exits(&result,player,1);
    return result;
}
static int world_key_color(mobj_t *thing) {
    switch(thing->sprite) {
        case SPR_BKEY:case SPR_BSKU:return 1;
        case SPR_YKEY:case SPR_YSKU:return 2;
        case SPR_RKEY:case SPR_RSKU:return 4;
        default:return 0;
    }
}
static int world_ammo_kind(mobj_t *thing,int ready_ammo) {
    switch(thing->sprite) {
        case SPR_CLIP:case SPR_AMMO:return ready_ammo==am_clip;
        case SPR_SHEL:case SPR_SBOX:return ready_ammo==am_shell;
        case SPR_ROCK:case SPR_BROK:return ready_ammo==am_misl;
        case SPR_CELL:case SPR_CELP:return ready_ammo==am_cell;
        case SPR_BPAK:return ready_ammo>=0&&ready_ammo<NUMAMMO;
        default:return 0;
    }
}
static void guest_world(int enabled,player_t *player) {
    mobj_t *mo=player->mo;
    if(!enabled||!mo) { world.valid=0;world.goal.kind=0;for(int i=0;i<9;i++)world.values[i]=0;
        world.values[2]=0xffffffffu;world.values[8]=(u32)gametic;return; }
    u32 keys=0;for(int i=0;i<NUMCARDS;i++)if(player->cards[i])keys|=1u<<i;
    u32 current=(u32)(mo->subsector->sector-sectors)+1;
    if(world.valid&&world.episode==(u32)gameepisode&&world.map==(u32)gamemap&&world.keys==keys&&world.sector==current
        &&(u32)((u32)gametic-world.tic)<7u)return;
    world.valid=1;world.episode=(u32)gameepisode;world.map=(u32)gamemap;world.tic=(u32)gametic;world.keys=keys;world.sector=current;
    world_navigation_incomplete=0;
    int owned=(int)((keys&7u)|((keys>>3)&7u)),bfs=world_bfs(mo,owned,0,0),enemies=0,items=0,visited=0;
    int ready=(int)player->readyweapon,rounds=-1,ready_ammo=-1;
    if(ready>=0&&ready<NUMWEAPONS) { ready_ammo=(int)weaponinfo[ready].ammo;
        if(ready_ammo>=0&&ready_ammo<NUMAMMO)rounds=player->ammo[ready_ammo]; }
    WorldGoal exit={0},health={0},ammo={0},key_goal[3]={{0}};
    int exit_count=world_exits(&exit,mo,bfs),seen=0;thinker_t *thinker=thinkercap.next;
    for(;thinker!=&thinkercap&&seen<GG_WORLD_THINKERS;thinker=thinker->next,seen++) {
        if(thinker->function.acp1!=(actionf_p1)P_MobjThinker)continue;
        mobj_t *thing=(mobj_t *)thinker;
        if((thing->flags&MF_SHOOTABLE)&&((thing->flags&MF_COUNTKILL)||thing->type==MT_SKULL)&&thing->health>0)enemies++;
        if(!(thing->flags&MF_SPECIAL))continue;items++;
        if(!bfs)continue;
        int kind=spatial_item_kind(thing),sector=(int)(thing->subsector->sector-sectors);
        if(kind==3) { int color=world_key_color(thing);for(int i=0;i<3;i++)if(color==(1<<i))
            world_offer(&key_goal[i],3,(u32)thing,sector,thing->x,thing->y,mo); }
        else if(kind==4)world_offer_health(&health,thing,mo,player->health);
        else if(kind==5&&world_ammo_kind(thing,ready_ammo))world_offer(&ammo,5,(u32)thing,sector,thing->x,thing->y,mo);
    }
    if(bfs)for(int i=0;i<numsectors;i++)if(world_depth[i]!=65535)visited++;
    // Prefer a currently available route. Otherwise derive the first actual
    // pickup/control prerequisite from the query-only dependency closure.
    if(bfs&&!exit.kind)exit=world_exit_prerequisite(mo,owned);
    // P_PlayerInSpecialSector intentionally lowers health to finish E1M8.
    // A health/ammunition detour there would contradict that real exit rule.
    int seek_health=player->health<40&&health.kind&&(player->health<15||!exit.kind||world_route_cost(&health,mo)<=world_route_cost(&exit,mo));
    world.goal=mo->subsector->sector->special==11?exit:
        seek_health?health:rounds>=0&&rounds<5&&ammo.kind?ammo:exit;
    if(!world.goal.kind)for(int i=0;i<3;i++)if(key_goal[i].kind&&!(owned&(1<<i))) {
        world.goal=key_goal[i];world.goal.required=1<<i;break;
    }
    world.values[0]=(u32)numsectors;world.values[1]=(u32)numlines;world.values[2]=current-1;
    world.values[3]=(u32)enemies;world.values[4]=(u32)items;world.values[5]=(u32)exit_count;world.values[6]=keys;
    world.values[7]=(numlines<=65535&&numsectors<=GG_WORLD_SECTORS?1u:0u)|(thinker==&thinkercap?2u:0u)|(bfs&&!world_navigation_incomplete?4u:0u);
    world.values[8]=(u32)gametic;(void)visited;
}
/* A sector is not a convex navigation cell. Resolve the next coarse portal
 * through original wall vertices with a small visibility search, not through
 * a second map. Every emitted movement waypoint has a current body-clear edge.
 * Labels/path below are bounded to48 nodes (<2KiB); edge queries use the
 * original blockmap, and never invoke mutating P_CheckPosition/P_TryMove. */
#define NAV_NODES 48
#define NAV_EDGES 512
#define NAV_EDGE_BYTES ((NAV_NODES*NAV_NODES+7)/8)
typedef struct { fixed_t x,y;u32 id;int cost;short parent;u8 closed,pad; } NavNode;
static struct {
    NavNode nodes[NAV_NODES];u8 path[NAV_NODES];int count,path_count,cursor,valid,bound;
    u32 episode,map,keys,goal,portal;int side;fixed_t target_x,target_y;
    fixed_t previous_x,previous_y;
    u8 tested[NAV_EDGE_BYTES],clear[NAV_EDGE_BYTES];
} nav;
_Static_assert(sizeof(nav)<=2048,"visibility search labels/path must remain below2KiB");
static struct { mobj_t *player,*thing;fixed_t ax,ay,bx,by,radius,box[4],floor,ceiling,z;line_t *hit;float first; } nav_query;
static int nav_clip(float value,float delta,float low,float high,float *enter,float *leave) {
    if(delta==0)return value>=low&&value<=high;
    float a=(low-value)/delta,b=(high-value)/delta;if(a>b) { float c=a;a=b;b=c; }
    if(a>*enter)*enter=a;if(b<*leave)*leave=b;return *enter<=*leave;
}
typedef struct { mobj_t *player,*hit;fixed_t ax,ay,bx,by,radius,box[4];float first; } NavActorQuery;
static NavActorQuery nav_actor_query;
static int nav_actor_solid(mobj_t *thing) {
    return thing!=nav_actor_query.player&&(thing->flags&MF_SOLID)&&!(nav_actor_query.player->flags&MF_NOCLIP);
}
static doom_boolean nav_actor_pose_thing(mobj_t *thing) {
    if(!nav_actor_solid(thing))return true;
    fixed_t radius=thing->radius+nav_actor_query.radius;
    if(doom_abs(thing->x-nav_actor_query.ax)>=radius||doom_abs(thing->y-nav_actor_query.ay)>=radius)return true;
    /* Normal player PIT_CheckThing has no vertical separation exception. */
    nav_actor_query.hit=thing;return false;
}
static doom_boolean nav_actor_swept_thing(mobj_t *thing) {
    if(!nav_actor_solid(thing))return true;
    float ax=(float)nav_actor_query.ax/FRACUNIT,ay=(float)nav_actor_query.ay/FRACUNIT,
        vx=(float)(nav_actor_query.bx-nav_actor_query.ax)/FRACUNIT,vy=(float)(nav_actor_query.by-nav_actor_query.ay)/FRACUNIT,
        x=(float)thing->x/FRACUNIT,y0=(float)thing->y/FRACUNIT,r=(float)(thing->radius+nav_actor_query.radius)/FRACUNIT,
        enter=0,leave=1;
    /* Exact tangency is allowed by the engine's strict AABB overlap. */
    if((vx==0&&(ax<=x-r||ax>=x+r))||(vy==0&&(ay<=y0-r||ay>=y0+r)))return true;
    if(nav_clip(ax,vx,x-r,x+r,&enter,&leave)&&nav_clip(ay,vy,y0-r,y0+r,&enter,&leave)
        &&enter<leave&&enter<nav_actor_query.first) { nav_actor_query.first=enter;nav_actor_query.hit=thing; }
    return true;
}
static int nav_actor_blocks(doom_boolean (*callback)(mobj_t *)) {
    int left=(nav_actor_query.box[BOXLEFT]-bmaporgx-MAXRADIUS)>>MAPBLOCKSHIFT,
        right=(nav_actor_query.box[BOXRIGHT]-bmaporgx+MAXRADIUS)>>MAPBLOCKSHIFT,
        bottom=(nav_actor_query.box[BOXBOTTOM]-bmaporgy-MAXRADIUS)>>MAPBLOCKSHIFT,
        top=(nav_actor_query.box[BOXTOP]-bmaporgy+MAXRADIUS)>>MAPBLOCKSHIFT;
    if(left<0)left=0;if(bottom<0)bottom=0;if(right>=bmapwidth)right=bmapwidth-1;if(top>=bmapheight)top=bmapheight-1;
    for(int y0=bottom;y0<=top;y0++)for(int x=left;x<=right;x++)if(!P_BlockThingsIterator(x,y0,callback))return 0;
    return 1;
}
static int nav_actor_pose(mobj_t *player,fixed_t x,fixed_t y0,mobj_t **hit) {
    nav_actor_query=(NavActorQuery){player,0,x,y0,x,y0,player->radius,
        {y0+player->radius,y0-player->radius,x-player->radius,x+player->radius},2};
    int clear=nav_actor_blocks(nav_actor_pose_thing);if(hit)*hit=nav_actor_query.hit;nav_actor_query.hit=0;return clear;
}
static int nav_actor_sweep(mobj_t *player,fixed_t ax,fixed_t ay,fixed_t bx,fixed_t by,mobj_t **hit,float *fraction) {
    nav_actor_query=(NavActorQuery){player,0,ax,ay,bx,by,player->radius,
        {(ay>by?ay:by)+player->radius,(ay<by?ay:by)-player->radius,(ax<bx?ax:bx)-player->radius,(ax>bx?ax:bx)+player->radius},2};
    nav_actor_blocks(nav_actor_swept_thing);int clear=nav_actor_query.hit==0;
    if(hit)*hit=nav_actor_query.hit;if(fraction)*fraction=nav_actor_query.first;nav_actor_query.hit=0;return clear;
}
static doom_boolean nav_swept_line(line_t *line) {
    if(nav_query.box[BOXRIGHT]<=line->bbox[BOXLEFT]||nav_query.box[BOXLEFT]>=line->bbox[BOXRIGHT]
        ||nav_query.box[BOXTOP]<=line->bbox[BOXBOTTOM]||nav_query.box[BOXBOTTOM]>=line->bbox[BOXTOP])return true;
    int solid=!line->backsector||(line->flags&ML_BLOCKING);
    if(!solid) { P_LineOpening(line);solid=openrange<nav_query.player->height; }
    if(!solid)return true;
    float ax=(float)nav_query.ax/FRACUNIT,ay=(float)nav_query.ay/FRACUNIT,
        vx=(float)(nav_query.bx-nav_query.ax)/FRACUNIT,vy=(float)(nav_query.by-nav_query.ay)/FRACUNIT,
        x=(float)line->v1->x/FRACUNIT,y0=(float)line->v1->y/FRACUNIT,
        dx=(float)line->dx/FRACUNIT,dy=(float)line->dy/FRACUNIT,r=(float)nav_query.radius/FRACUNIT,
        enter=0,leave=1,width=r*((dx<0?-dx:dx)+(dy<0?-dy:dy));
    if(nav_clip(ax,vx,(float)line->bbox[BOXLEFT]/FRACUNIT-r,(float)line->bbox[BOXRIGHT]/FRACUNIT+r,&enter,&leave)
        &&nav_clip(ay,vy,(float)line->bbox[BOXBOTTOM]/FRACUNIT-r,(float)line->bbox[BOXTOP]/FRACUNIT+r,&enter,&leave)
        &&nav_clip(dx*(ay-y0)-dy*(ax-x),dx*vy-dy*vx,-width,width,&enter,&leave)
        &&enter<nav_query.first) { nav_query.first=enter;nav_query.hit=line;nav_query.thing=0; }
    return true;
}
static doom_boolean nav_pose_line(line_t *line) {
    if(nav_query.box[BOXRIGHT]<=line->bbox[BOXLEFT]||nav_query.box[BOXLEFT]>=line->bbox[BOXRIGHT]
        ||nav_query.box[BOXTOP]<=line->bbox[BOXBOTTOM]||nav_query.box[BOXBOTTOM]>=line->bbox[BOXTOP]
        ||P_BoxOnLineSide(nav_query.box,line)!=-1)return true;
    if(!line->backsector||(line->flags&ML_BLOCKING)) { nav_query.hit=line;return false; }
    P_LineOpening(line);
    if(opentop<nav_query.ceiling)nav_query.ceiling=opentop;
    if(openbottom>nav_query.floor)nav_query.floor=openbottom;
    if(nav_query.ceiling-nav_query.floor<nav_query.player->height||nav_query.floor-nav_query.z>24*FRACUNIT)
        { nav_query.hit=line;return false; }
    return true;
}
static int nav_blocks(doom_boolean (*callback)(line_t *)) {
    int left=(nav_query.box[BOXLEFT]-bmaporgx)>>MAPBLOCKSHIFT,right=(nav_query.box[BOXRIGHT]-bmaporgx)>>MAPBLOCKSHIFT,
        bottom=(nav_query.box[BOXBOTTOM]-bmaporgy)>>MAPBLOCKSHIFT,top=(nav_query.box[BOXTOP]-bmaporgy)>>MAPBLOCKSHIFT;
    if(left<0)left=0;if(bottom<0)bottom=0;if(right>=bmapwidth)right=bmapwidth-1;if(top>=bmapheight)top=bmapheight-1;
    validcount++;for(int y0=bottom;y0<=top;y0++)for(int x=left;x<=right;x++)if(!P_BlockLinesIterator(x,y0,callback))return 0;
    return 1;
}
static int nav_pose(mobj_t *player,fixed_t x,fixed_t y0,fixed_t z,fixed_t *floor) {
    sector_t *sector=R_PointInSubsector(x,y0)->sector;fixed_t radius=player->radius;
    nav_query.player=player;nav_query.z=z;nav_query.floor=sector->floorheight;nav_query.ceiling=sector->ceilingheight;nav_query.hit=0;nav_query.thing=0;
    nav_query.box[BOXLEFT]=x-radius;nav_query.box[BOXRIGHT]=x+radius;
    nav_query.box[BOXBOTTOM]=y0-radius;nav_query.box[BOXTOP]=y0+radius;
    if(!nav_actor_pose(player,x,y0,&nav_query.thing)||!nav_blocks(nav_pose_line))return 0;
    if(nav_query.ceiling-nav_query.floor<player->height||nav_query.floor-z>24*FRACUNIT)return 0;
    *floor=nav_query.floor;return 1;
}
static int nav_edge(mobj_t *player,fixed_t ax,fixed_t ay,fixed_t bx,fixed_t by) {
    fixed_t radius=player->radius;nav_query.player=player;nav_query.ax=ax;nav_query.ay=ay;nav_query.bx=bx;nav_query.by=by;
    nav_query.radius=radius;nav_query.hit=0;nav_query.thing=0;nav_query.first=2;
    nav_query.box[BOXLEFT]=(ax<bx?ax:bx)-radius;nav_query.box[BOXRIGHT]=(ax>bx?ax:bx)+radius;
    nav_query.box[BOXBOTTOM]=(ay<by?ay:by)-radius;nav_query.box[BOXTOP]=(ay>by?ay:by)+radius;
    nav_blocks(nav_swept_line);
    mobj_t *thing=0;float fraction=2;
    if(!nav_actor_sweep(player,ax,ay,bx,by,&thing,&fraction)&&fraction<nav_query.first) { nav_query.hit=0;nav_query.thing=thing;nav_query.first=fraction; }
    if(nav_query.hit||nav_query.thing)return 0;
    int distance=P_AproxDistance(bx-ax,by-ay)>>FRACBITS,steps=(distance+7)/8;if(steps<1)steps=1;
    if(steps>512) { world_navigation_incomplete=1;return 0; }
    fixed_t z=R_PointInSubsector(ax,ay)->sector->floorheight,stepx=(bx-ax)/steps,stepy=(by-ay)/steps;
    for(int i=0;i<=steps;i++) { fixed_t x=i==steps?bx:ax+stepx*i,y0=i==steps?by:ay+stepy*i;
        if(!nav_pose(player,x,y0,z,&z))return 0; }
    return 1;
}
#ifdef GG_NAV_DIAGNOSTIC
/* Temporary proof builds only: bounded failure receipts, never a production
 * observation field or retained route trace. No guest state is changed. */
static int nav_failure(int reason,mobj_t *player,fixed_t tx,fixed_t ty,int edges,int expansion) {
    static struct { int sector,reason;u32 goal; } seen[16];static int count;
    int sector=(int)(player->subsector->sector-sectors);
    for(int i=0;i<count;i++)if(seen[i].sector==sector&&seen[i].reason==reason&&seen[i].goal==world.goal.id)return 0;
    if(count>=16)return 0;
    seen[count].sector=sector;seen[count].reason=reason;seen[count++].goal=world.goal.id;
    int hit=nav_query.hit?(int)(nav_query.hit-lines)+1:0,reached=0,closed=0;
    for(int i=0;i<nav.count;i++)if(nav.nodes[i].cost<0x3fffffff) { reached++;if(nav.nodes[i].closed)closed++; }
    fixed_t floor=R_PointInSubsector(tx,ty)->sector->floorheight;
    int endpoint=nav_pose(player,tx,ty,floor,&floor),endpoint_hit=nav_query.hit?(int)(nav_query.hit-lines)+1:0;
    int values[]={gametic,sector,reason,(int)world.goal.id,(int)nav.portal,nav.side,
        player->x>>FRACBITS,player->y>>FRACBITS,player->z>>FRACBITS,
        tx>>FRACBITS,ty>>FRACBITS,(int)(R_PointInSubsector(tx,ty)->sector-sectors),
        nav.count,reached,closed,edges,expansion,hit,endpoint,endpoint_hit,
        nav_query.floor>>FRACBITS,nav_query.ceiling>>FRACBITS};
    char text[512],*at=observation_text(text,"GG_NAV_FAIL:[");
    for(unsigned int i=0;i<sizeof(values)/sizeof(values[0]);i++) { if(i)*at++=',';at=observation_signed(at,values[i]); }
    at=observation_text(at,"]\n");*at=0;guest_print(text);return 0;
}
#define NAV_FAILURE(reason,player,tx,ty,edges,expansion) nav_failure(reason,player,tx,ty,edges,expansion)
#else
#define NAV_FAILURE(reason,player,tx,ty,edges,expansion) 0
#endif
static void nav_add_corners(mobj_t *player,line_t *line) {
    if(!line)return;vertex_t *vertices[2]={line->v1,line->v2};fixed_t gap=player->radius+6*FRACUNIT;
    for(int v=0;v<2;v++)for(int q=0;q<4;q++) {
        u32 id=0x40000000u|((u32)(vertices[v]-vertexes)*4u+(u32)q+1u);int exists=0;
        for(int i=2;i<nav.count;i++)if(nav.nodes[i].id==id) { exists=1;break; }
        if(exists||nav.count>=NAV_NODES)continue;
        fixed_t x=vertices[v]->x+(q&1?gap:-gap),y0=vertices[v]->y+(q&2?gap:-gap),floor=R_PointInSubsector(x,y0)->sector->floorheight;
        if(nav_pose(player,x,y0,floor,&floor)) {
            nav.nodes[nav.count++]=(NavNode){x,y0,id,0x3fffffff,-1,0,0};
            /* New candidates can be visible only from a label expanded before
             * this wall was discovered. Its old finite path remains valid. */
            for(int i=0;i<nav.count;i++)if(nav.nodes[i].cost<0x3fffffff)nav.nodes[i].closed=0;
        }
    }
}
static void nav_add_actor_corners(mobj_t *player,mobj_t *thing) {
    if(!thing)return;fixed_t gap=player->radius+thing->radius+6*FRACUNIT;
    for(int q=0;q<4;q++) {
        /* Original guest addresses are aligned; these are opaque point labels,
         * never actor pointers dereferenced by a retained path or cache. */
        u32 id=0x20000000u|((u32)thing+(u32)q);int exists=0;
        for(int i=2;i<nav.count;i++)if(nav.nodes[i].id==id) { exists=1;break; }
        if(exists||nav.count>=NAV_NODES)continue;
        fixed_t x=thing->x+(q&1?gap:-gap),y0=thing->y+(q&2?gap:-gap),floor=R_PointInSubsector(x,y0)->sector->floorheight;
        if(nav_pose(player,x,y0,floor,&floor)) {
            nav.nodes[nav.count++]=(NavNode){x,y0,id,0x3fffffff,-1,0,0};
            for(int i=0;i<nav.count;i++)if(nav.nodes[i].cost<0x3fffffff)nav.nodes[i].closed=0;
        }
    }
    nav_query.thing=0;
}
static int nav_link(mobj_t *player,int from,int to,int *edges) {
    int index=from*NAV_NODES+to,byte=index>>3;u8 mask=(u8)(1u<<(index&7));
    if(!(nav.tested[byte]&mask)) {
        if(*edges>=NAV_EDGES)return -1;(*edges)++;
        int clear=nav_edge(player,nav.nodes[from].x,nav.nodes[from].y,nav.nodes[to].x,nav.nodes[to].y);
        nav.tested[byte]|=mask;
        if(clear)nav.clear[byte]|=mask;
        else { line_t *wall=nav_query.hit;mobj_t *thing=nav_query.thing;
            nav_add_corners(player,wall);nav_add_actor_corners(player,thing); }
    }
    /* Step-up/headroom tests are directed. A cached blocked edge has already
     * offered its real blocking wall; never reuse an unrelated nav_query.hit. */
    return (nav.clear[byte]&mask)!=0;
}
static int nav_plan(mobj_t *player,fixed_t target_x,fixed_t target_y,u32 target_id) {
    nav.count=2;nav.path_count=0;nav.cursor=0;
    for(int i=0;i<NAV_EDGE_BYTES;i++)nav.tested[i]=nav.clear[i]=0;
    nav.nodes[0]=(NavNode){player->x,player->y,0,0,-1,0,0};
    nav.nodes[1]=(NavNode){target_x,target_y,target_id,0x3fffffff,-1,0,0};
    int edges=0;
    for(int expansion=0;expansion<NAV_NODES*2&&edges<NAV_EDGES;expansion++) {
        int best=-1,best_score=0x7fffffff;
        for(int i=0;i<nav.count;i++)if(!nav.nodes[i].closed&&nav.nodes[i].cost<0x3fffffff) {
            int score=nav.nodes[i].cost+(P_AproxDistance(target_x-nav.nodes[i].x,target_y-nav.nodes[i].y)>>FRACBITS);
            if(score<best_score) { best_score=score;best=i; }
        }
        if(best<0) { if(nav.count>=NAV_NODES)world_navigation_incomplete=1;return NAV_FAILURE(1,player,target_x,target_y,edges,expansion); }
        NavNode *from=&nav.nodes[best];from->closed=1;
        if(nav_link(player,best,1,&edges)>0) {
            nav.nodes[1].parent=(short)best;
            for(int at=1;at>0&&nav.path_count<NAV_NODES;at=nav.nodes[at].parent)nav.path[nav.path_count++]=(u8)at;
            for(int i=0;i<nav.path_count/2;i++) { u8 value=nav.path[i];nav.path[i]=nav.path[nav.path_count-1-i];nav.path[nav.path_count-1-i]=value; }
            return nav.path_count>0;
        }
        for(int i=2;i<nav.count&&edges<NAV_EDGES;i++)if(i!=best) {
            int cost=from->cost+(P_AproxDistance(nav.nodes[i].x-from->x,nav.nodes[i].y-from->y)>>FRACBITS);
            if(cost>=nav.nodes[i].cost)continue;
            if(nav_link(player,best,i,&edges)>0) {
                nav.nodes[i].cost=cost;nav.nodes[i].parent=(short)best;nav.nodes[i].closed=0;
            }
        }
    }
    world_navigation_incomplete=1;return NAV_FAILURE(2,player,target_x,target_y,edges,NAV_NODES*2);
}
static void nav_line_pose(line_t *line,int side,fixed_t radius,fixed_t *x,fixed_t *y0) {
    /* Support of the player's axis-aligned body against this exact line.
     * Normalizing by AproxDistance alone can leave a diagonal pose overlapping
     * the closed door even when its nominal offset is radius+8. */
    float dx=(float)line->dx/FRACUNIT,dy=(float)line->dy/FRACUNIT,
        ax=dx<0?-dx:dx,ay=dy<0?-dy:dy,length=(float)P_AproxDistance(line->dx,line->dy)/FRACUNIT,
        square=dx*dx+dy*dy,support=(float)radius/FRACUNIT*(ax+ay)+8*length,
        scale=square?support/square:0;
    fixed_t nx=(fixed_t)(-dy*scale*FRACUNIT),ny=(fixed_t)(dx*scale*FRACUNIT);
    fixed_t mx=line->v1->x+line->dx/2,my=line->v1->y+line->dy/2;
    *x=mx+nx;*y0=my+ny;
    if(P_PointOnLineSide(*x,*y0,line)!=side) { *x=mx-nx;*y0=my-ny; }
}
static int nav_crossed(line_t *line,fixed_t ax,fixed_t ay,fixed_t bx,fixed_t by,int near_side) {
    if(P_PointOnLineSide(ax,ay,line)!=near_side||P_PointOnLineSide(bx,by,line)==near_side)return 0;
    float px=(float)(ax-line->v1->x)/FRACUNIT,py=(float)(ay-line->v1->y)/FRACUNIT,
        vx=(float)(bx-ax)/FRACUNIT,vy=(float)(by-ay)/FRACUNIT,
        dx=(float)line->dx/FRACUNIT,dy=(float)line->dy/FRACUNIT,den=vx*dy-vy*dx;
    if(!den)return 0;
    float time=(py*dx-px*dy)/den,along=(py*vx-px*vy)/den;
    return time>=0&&time<=1&&along>=0&&along<=1;
}
static int nav_portal_done(mobj_t *player,line_t *line) {
    sector_t *far=nav.side?line->frontsector:line->backsector;
    /* A collision-valid corner detour can enter this same coarse neighbor
     * through another portal. A finite crossing also handles a thin sector
     * completely traversed between two observations. */
    return (far&&player->subsector->sector==far)
        ||nav_crossed(line,nav.previous_x,nav.previous_y,player->x,player->y,nav.side);
}
static int nav_live(mobj_t *player,int dead) {
    if(!player||dead) { nav.valid=nav.bound=0;return 0; }return 1;
}
static void nav_refresh_binding(mobj_t *player,WorldGoal *goal) {
    if(nav.episode!=(u32)gameepisode||nav.map!=(u32)gamemap||nav.keys!=world.keys||nav.goal!=goal->id)nav.valid=nav.bound=0;
    if(nav.bound&&nav.portal&&nav_portal_done(player,&lines[nav.portal-1])) {
        nav.valid=nav.bound=0;
    }
}
static int world_manual_wait(mobj_t *player,line_t *line) {
    if(!world_manual_door(line)||!line->backsector||P_PointOnLineSide(player->x,player->y,line))return 0;
    sector_t *sector=line->backsector;
    if(!sector->specialdata||((thinker_t *)sector->specialdata)->function.acp1!=(actionf_p1)T_VerticalDoor)return 0;
    vldoor_t *door=(vldoor_t *)sector->specialdata;
    if(door->sector!=sector||door->direction!=1)return 0;
    P_LineOpening(line);
    if(openrange>=player->height&&opentop-player->z>=player->height&&openbottom-player->z<=24*FRACUNIT)return 0;
    fixed_t top=line->frontsector->ceilingheight<door->topheight?line->frontsector->ceilingheight:door->topheight;
    return top-openbottom>=player->height&&top-player->z>=player->height&&openbottom-player->z<=24*FRACUNIT;
}
static void nav_surface_reference(mobj_t *player,line_t *surface,u32 target_id,int target_kind,
    fixed_t *x,fixed_t *y0,u32 *id,int *kind) {
    if(!surface||(target_kind!=1&&target_kind!=2))return;
    fixed_t mx=surface->v1->x+surface->dx/2,my=surface->v1->y+surface->dy/2;
    if(P_AproxDistance(mx-player->x,my-player->y)<=64*FRACUNIT) {
        *x=mx;*y0=my;*id=target_id;
        /* Repeated USE reverses an opening manual door. This is native mover
         * state, not permission to walk through its still-blocked aperture. */
        if(target_kind==1&&world_manual_wait(player,surface))*kind=7;
    }else *kind=6;
}
static int world_navigate(mobj_t *player,WorldGoal *goal,fixed_t *x,fixed_t *y0,u32 *id,int *kind) {
    nav_refresh_binding(player,goal);
    if(!nav.bound) { nav.episode=(u32)gameepisode;nav.map=(u32)gamemap;nav.keys=world.keys;nav.goal=goal->id;
        nav.portal=goal->first;nav.side=0;
        if(nav.portal) { line_t *line=&lines[nav.portal-1];sector_t *near=player->subsector->sector;
            if(line->frontsector!=near&&line->backsector!=near)return 0;
            nav.side=line->frontsector==near?0:1;
        }nav.bound=1;
    }
    nav.previous_x=player->x;nav.previous_y=player->y;
    fixed_t tx=goal->x,ty=goal->y;u32 target_id=goal->id;int target_kind=goal->kind;line_t *surface=0;
    if(nav.portal) {
        surface=&lines[nav.portal-1];int required=0,door=world_manual_door(surface)||world_door_sector(surface->backsector?surface->backsector:surface->frontsector,&required);
        P_LineOpening(surface);int closed=door&&openrange<player->height;
        int platform=surface->special==62&&surface->tag>0
            &&(surface->frontsector->tag==surface->tag||(surface->backsector&&surface->backsector->tag==surface->tag)),
            platform_closed=platform&&(openrange<player->height||opentop-player->z<player->height||openbottom-player->z>24*FRACUNIT);
        nav_line_pose(surface,closed?nav.side:nav.side^1,player->radius,&tx,&ty);
        target_id=nav.portal;target_kind=closed&&world_manual_door(surface)&&nav.side==0?1:6;
        if(platform_closed) {
            line_t *control=world_platform_activation(surface,player);
            if(control) {
                /* Front-only switches request USE. Special88 instead needs a
                 * real body-valid crossing; SPACE cannot lower that lift. */
                int crossing=control->special==88,side=crossing?(P_PointOnLineSide(player->x,player->y,control)^1):0;
                nav_line_pose(control,side,player->radius,&tx,&ty);
                target_id=(u32)(control-lines)+1;target_kind=crossing?6:1;surface=control;
            }
        }
        /* A thin vestibule can be shorter than the player's radius. Its next
         * real closed door can occupy the nominal far-side portal pose. Use
         * that adjacent door from a body-valid near pose before crossing. */
        fixed_t floor=R_PointInSubsector(tx,ty)->sector->floorheight;nav_query.hit=0;
        if(!closed&&surface==&lines[nav.portal-1]&&!nav_pose(player,tx,ty,floor,&floor)) {
            line_t *blocked=nav_query.hit;sector_t *next=nav.side?surface->frontsector:surface->backsector;
            if(blocked&&blocked!=surface&&next&&blocked->frontsector==next
                &&world_manual_door(blocked)) {
                P_LineOpening(blocked);
                if(openrange<player->height) {
                    fixed_t use_x,use_y;nav_line_pose(blocked,0,player->radius,&use_x,&use_y);
                    floor=R_PointInSubsector(use_x,use_y)->sector->floorheight;nav_query.hit=0;
                    if(nav_pose(player,use_x,use_y,floor,&floor)) {
                        tx=use_x;ty=use_y;surface=blocked;target_id=(u32)(blocked-lines)+1;target_kind=1;
                    }
                }
            }
        }
    }else if(goal->kind==2&&goal->id<=((u32)numlines)) {
        surface=&lines[goal->id-1];int control=world_use_control(surface),use=control||surface->special==11||surface->special==51;
        nav_line_pose(surface,use?0:P_PointOnLineSide(player->x,player->y,surface)^1,player->radius,&tx,&ty);
        target_kind=control?1:use?2:6;
    }else if(goal->kind==2&&(goal->id&0x80000000u)) {
        int sector=(int)((goal->id&0x7fffffffu)-1u);fixed_t floor;
        if(player->subsector->sector==&sectors[sector]) { tx=player->x;ty=player->y; }
        else if(R_PointInSubsector(tx,ty)->sector!=&sectors[sector]||!nav_pose(player,tx,ty,sectors[sector].floorheight,&floor)) {
            int found=0;for(int i=0;i<sectors[sector].linecount&&i<48;i++) {
                line_t *line=sectors[sector].lines[i];nav_line_pose(line,line->frontsector==&sectors[sector]?0:1,player->radius,&tx,&ty);
                if(R_PointInSubsector(tx,ty)->sector==&sectors[sector]&&nav_pose(player,tx,ty,sectors[sector].floorheight,&floor)) { found=1;break; }
            }if(!found)return 0;
        }
    }
    /* A solid invalid destination is a failed attempt at this pose, not a
     * global claim that the portal is impossible. Search-budget failures are
     * never entered into this short-lived directed avoidance cache. */
    if(nav.portal) {
        fixed_t floor=R_PointInSubsector(tx,ty)->sector->floorheight;nav_query.hit=0;
        if(!nav_pose(player,tx,ty,floor,&floor)&&(nav_query.thing||(nav_query.hit
            &&(!nav_query.hit->backsector||(nav_query.hit->flags&ML_BLOCKING))))) {
            world_note_failed_portal(nav.portal,player,tx,ty,nav_query.thing!=0);nav_query.thing=0;nav.valid=nav.bound=0;return 0;
        }
    }
    if(!nav.valid||nav.target_x!=tx||nav.target_y!=ty) {
        nav.target_x=tx;nav.target_y=ty;if(!nav_plan(player,tx,ty,target_id)) { nav.valid=0;return 0; }nav.valid=1;
    }
    int chosen=-1;for(int i=nav.path_count-1;i>=nav.cursor;i--) {
        NavNode *point=&nav.nodes[nav.path[i]];if(nav_edge(player,player->x,player->y,point->x,point->y)) { chosen=i;break; }
    }
    if(chosen<0) { nav.valid=0;return NAV_FAILURE(3,player,tx,ty,0,0); }nav.cursor=chosen;
    NavNode *point=&nav.nodes[nav.path[chosen]];*x=point->x;*y0=point->y;*id=point->id;*kind=6;
    if(chosen==nav.path_count-1) {
        *kind=target_kind;
        nav_surface_reference(player,surface,target_id,target_kind,x,y0,id,kind);
    }
    return 1;
}
static char *world_reference(char *at,mobj_t *player,int dead) {
    WorldGoal *goal=&world.goal;if(!nav_live(player,dead)||!goal->kind)return observation_text(at,"null");
    fixed_t x=goal->x,y=goal->y;int kind=goal->kind;u32 id=goal->id;
    if(!world_navigate(player,goal,&x,&y,&id,&kind))return observation_text(at,"null");
    fixed_t saved_x=viewx,saved_y=viewy;angle_t angle=R_PointToAngle2(player->x,player->y,x,y);viewx=saved_x;viewy=saved_y;
    int bearing=(((int)(angle-player->angle))>>16)*180/32768,distance=P_AproxDistance(x-player->x,y-player->y)>>FRACBITS;
    if(distance<0)distance=0;if(distance>65535)distance=65535;
    u32 values[8]={(u32)kind,(u32)bearing,(u32)distance,id,(u32)goal->kind,goal->id,(u32)goal->required,(u32)goal->hops};
    *at++='[';for(int i=0;i<8;i++) { if(i)*at++=',';at=i==1?observation_signed(at,bearing):observation_unsigned(at,values[i]); }*at++=']';return at;
}
/* A fresh engine observation is one bounded console device write immediately
 * before its matching framebuffer. The sequence lives in guest RAM, so pause,
 * save and exact continuation retain its relation to the frame counter. */
static void guest_observation(void) {
    static u32 sequence;
    extern doom_boolean menuactive,demoplayback,usergame,automapactive;
    extern gamestate_t gamestate;
    player_t *player=&players[consoleplayer];
    int health=player->health,kills=player->killcount,ammo=-1,x=0,y=0;
    int weapon=(int)player->readyweapon;
    if(weapon>=0&&weapon<NUMWEAPONS) {
        int kind=(int)weaponinfo[weapon].ammo;
        if(kind>=0&&kind<NUMAMMO)ammo=player->ammo[kind];
    }
    if(gamestate==GS_LEVEL&&player->mo) { x=player->mo->x;y=player->mo->y; }
    const char *phase=menuactive?"menu":gamestate==GS_INTERMISSION?"intermission":gamestate==GS_FINALE?"finale":
        (!usergame||demoplayback||gamestate!=GS_LEVEL)?"demo":"level";
    int dead=usergame&&!demoplayback&&gamestate==GS_LEVEL&&(player->playerstate==PST_DEAD||health<=0);
    int completed=usergame&&!demoplayback&&(gamestate==GS_INTERMISSION||gamestate==GS_FINALE||gameaction==ga_completed||gameaction==ga_victory);
    guest_spatial(phase[0]=='l',automapactive,gamestate==GS_LEVEL?player->mo:0);
    guest_world(phase[0]=='l',player);
    /* Local search can also exhaust its proof budget. Compute its reference
     * before serializing completeness, so this same observation is honest. */
    char reference[128],*reference_end=world_reference(reference,phase[0]=='l'?player->mo:0,dead);*reference_end=0;
    if(world_navigation_incomplete)world.values[7]&=~4u;
    if(sequence==0xffffffffu)guest_exit(3);
    char text[768],*at=text;
    at=observation_text(at,"GG_DOOM_OBS:{\"schema\":\"gg.guest-doom.observation.v4\",\"sequence\":");
    at=observation_unsigned(at,++sequence);at=observation_text(at,",\"gameTic\":");at=observation_unsigned(at,(u32)gametic);
    at=observation_text(at,",\"phase\":\"");at=observation_text(at,phase);at=observation_text(at,"\",\"episode\":");
    at=observation_unsigned(at,(u32)gameepisode);at=observation_text(at,",\"map\":");at=observation_unsigned(at,(u32)gamemap);
    at=observation_text(at,",\"health\":");at=observation_signed(at,health);at=observation_text(at,",\"ammo\":");at=observation_signed(at,ammo);
    at=observation_text(at,",\"kills\":");at=observation_signed(at,kills);at=observation_text(at,",\"dead\":");at=observation_text(at,dead?"true":"false");
    at=observation_text(at,",\"levelComplete\":");at=observation_text(at,completed?"true":"false");
    at=observation_text(at,",\"x\":");at=observation_signed(at,x);at=observation_text(at,",\"y\":");at=observation_signed(at,y);
    at=observation_text(at,",\"angle\":");at=observation_unsigned(at,spatial.angle);
    at=observation_text(at,",\"clearance\":[");
    for(int i=0;i<5;i++) { if(i)*at++=',';at=observation_unsigned(at,(u32)spatial.clearance[i]); }*at++=']';
    at=observation_text(at,",\"enemy\":");
    if(spatial.enemy_distance<0)at=observation_text(at,"null");
    else { *at++='[';at=observation_signed(at,spatial.enemy_bearing);*at++=',';
        at=observation_unsigned(at,(u32)spatial.enemy_distance);*at++=']'; }
    at=observation_text(at,",\"target\":");
    if(!spatial.target_kind)at=observation_text(at,"null");
    else { *at++='[';at=observation_unsigned(at,(u32)spatial.target_kind);*at++=',';
        at=observation_signed(at,spatial.target_bearing);*at++=',';at=observation_unsigned(at,(u32)spatial.target_distance);
        *at++=',';at=observation_unsigned(at,spatial.target_id);*at++=']'; }
    at=observation_text(at,",\"world\":[");for(int i=0;i<9;i++) { if(i)*at++=',';
        at=i==2?observation_signed(at,(int)world.values[i]):observation_unsigned(at,world.values[i]); }*at++=']';
    at=observation_text(at,",\"reference\":");at=observation_text(at,reference);
    at=observation_text(at,",\"execution\":[");at=observation_unsigned(at,gg_execution_mode);
    at=observation_text(at,",7,");at=observation_unsigned(at,gg_frame_kind);*at++=']';
    at=observation_text(at,"}\n");*at=0;guest_print(text);
}
#ifdef GG_PRESENT60
/* Active elapsed time is an external clock input stored in the same XYZ
 * device state. Pausing/exporting does not advance it. Frame rate is separate. */
static volatile u32 gg_present_clock_mode,gg_present_base_ms,gg_present_frame,gg_active_start_ms;
static u32 gg_elapsed_initialized,gg_elapsed_last,gg_elapsed_seconds,gg_elapsed_remainder;
#endif
/* ECALL11 returns the low32 milliseconds of the checked48-bit clock. Add its
 * unsigned modular delta instead of converting an absolute wrapped word to
 * seconds. Polling remains bounded to less than one raw-clock revolution;
 * this does not extend Doom's own signed32-bit tic-count lifetime. */
__attribute__((noinline)) static void guest_accumulate_ms(u32 previous,u32 current,u32 *seconds,u32 *remainder) {
    u32 delta=current-previous;
    *seconds+=delta/1000u;*remainder+=delta%1000u;
    if(*remainder>=1000u) { *remainder-=1000u;(*seconds)++; }
}
static int guest_verify_elapsed_clock(void) {
    /* Fixed independent expected values, executed by the real guest CPU once
     * at boot. Volatile inputs keep this a runtime RV32 arithmetic proof. */
    volatile u32 cases[8][6]={
        {0u,0u,0u,0u,0u,0u}, {0u,1u,0u,999u,1u,0u},
        {0xfffffff0u,184u,4294967u,280u,4294967u,480u},
        {0xfffffff0u,1000u,7u,990u,9u,6u},
        {100u,1000u,10u,300u,11u,200u},
        {1000u,0xfffffff0u,0u,0u,4294966u,280u},
        {0xffffffffu,0u,61u,999u,62u,0u},
        {0u,0xffffffffu,1u,900u,4294969u,195u}
    };
    for(int i=0;i<8;i++) { u32 seconds=cases[i][2],remainder=cases[i][3];
        guest_accumulate_ms(cases[i][0],cases[i][1],&seconds,&remainder);
        if(seconds!=cases[i][4]||remainder!=cases[i][5])return 0;
    }
    return 1;
}
static void guest_time(int *seconds,int *microseconds) {
#ifdef GG_PRESENT60
    if(gg_present_clock_mode) {
        u32 current=device(11,0,0,0,0,0);
        if(!gg_elapsed_initialized) { gg_elapsed_initialized=1;gg_elapsed_last=gg_active_start_ms;
            gg_elapsed_seconds=gg_present_base_ms/1000u;gg_elapsed_remainder=gg_present_base_ms%1000u; }
        guest_accumulate_ms(gg_elapsed_last,current,&gg_elapsed_seconds,&gg_elapsed_remainder);gg_elapsed_last=current;
        *seconds=(int)gg_elapsed_seconds;*microseconds=(int)gg_elapsed_remainder*1000;return;
    }
    u32 ms=device(3,0,0,0,0,0);
#else
    u32 ms=device(3,0,0,0,0,0);
#endif
    *seconds=(int)(ms/1000);*microseconds=(int)(ms%1000)*1000;
}
static char *guest_environment(const char *key) {
    /* A guest pathname only; never consult the host's environment. */
    return key&&key[0]=='H'&&key[1]=='O'&&key[2]=='M'&&key[3]=='E'&&!key[4]?"/":0;
}

/* Fixed virtual volume, carried by the existing coordinate RAM/checkpoint.
 * Each slot publishes one aligned32-bit descriptor only after copying to a
 * free extent. Interrupted/failed writes therefore retain the preceding file.
 * No pathname ever reaches the host filesystem. */
#define GG_FILES_BASE 0x00e00000u
#define GG_FILES_BYTES 0x00200000u
#define GG_FILES_MAGIC 0x31534647u
#define GG_FILE_MAX 0x0002c000u
_Static_assert(GG_FILE_MAX == SAVEGAMESIZE, "save volume must admit the engine's full save buffer");
typedef struct { u32 magic,version,entries[6]; } SaveVolume;
static volatile SaveVolume *const saves=(volatile SaveVolume *)GG_FILES_BASE;
static u32 save_length(u32 value) { return value&0x3ffffu; }
static u32 save_offset(u32 value) { return (value>>18)*512u; }
static u32 save_extent(u32 value) { return (save_length(value)+511u)&~511u; }
static int save_valid(void) {
    if(!saves->magic&&!saves->version) {
        for(u32 i=0;i<6;i++)if(saves->entries[i])return 0;
        return 1;
    }
    if(saves->magic!=GG_FILES_MAGIC||saves->version!=1)return 0;
    for(u32 i=0;i<6;i++)if(saves->entries[i]) {
        u32 value=saves->entries[i],offset=save_offset(value),size=save_length(value),end=offset+save_extent(value);
        if(!size||size>GG_FILE_MAX||offset<4096||end>GG_FILES_BYTES)return 0;
        for(u32 j=0;j<i;j++)if(saves->entries[j]) {
            u32 other=save_offset(saves->entries[j]),other_end=other+save_extent(saves->entries[j]);
            if(offset<other_end&&other<end)return 0;
        }
    }
    return 1;
}
static int save_slot(const char *base) {
    const char *prefix="doomsav";u32 n=0;
    for(;prefix[n];n++)if(base[n]!=prefix[n])return -1;
    if(base[n]<'0'||base[n]>'5'||base[n+1]!='.'||base[n+2]!='d'||base[n+3]!='s'||base[n+4]!='g'||base[n+5])return -1;
    return (int)(base[n]-'0');
}
typedef struct { u32 used,position,kind,slot,writable,reset; } AssetFile;
static AssetFile files[12];
static u32 wad_size;
static void *guest_open(const char *name,const char *mode) {
    if(!name||!mode||!((mode[0]=='r'||mode[0]=='w')&&(!mode[1]||(mode[1]=='b'&&!mode[2]))))return 0;
    const char *base=name;for(const char *p=name;*p;p++)if(*p=='/'||*p=='\\')base=p+1;
    const char *want="doom1.wad";u32 n=0;int wad=1;
    for(;want[n]&&base[n];n++){char c=base[n];if(c>='A'&&c<='Z')c+='a'-'A';if(c!=want[n]){wad=0;break;}}
    if(want[n]||base[n])wad=0;
    int slot=wad?-1:save_slot(base);
    if(wad&&mode[0]!='r')return 0;
    if(!wad&&(slot<0||!save_valid()||(mode[0]=='r'&&!saves->entries[slot])))return 0;
    for(u32 i=0;i<12;i++)if(!files[i].used){files[i]=(AssetFile){1,0,wad?0u:1u,(u32)slot,mode[0]=='w',mode[0]=='w'};return &files[i];}
    return 0;
}
static int file_valid(AssetFile *file) { u32 address=(u32)file,start=(u32)files;return address>=start&&address<start+sizeof(files)&&(address-start)%sizeof(AssetFile)==0&&file->used; }
static void guest_close(void *handle) { AssetFile *file=handle;if(file_valid(file))file->used=0; }
static int guest_read(void *handle,void *buffer,int count) {
    AssetFile *file=handle;if(!file_valid(file)||count<0)return 0;
    if(file->kind) {
        if(file->writable||!save_valid())return 0;
        u32 value=saves->entries[file->slot],size=save_length(value),n=(u32)count;
        if(file->position>size)return 0;if(n>size-file->position)n=size-file->position;
        memcpy(buffer,(const void *)(GG_FILES_BASE+save_offset(value)+file->position),n);file->position+=n;return (int)n;
    }
    if(file->position>wad_size)return 0;
    u32 available=wad_size-file->position,n=(u32)count;if(n>available)n=available;
    u32 got=device(6,file->position,(u32)buffer,n,0,0);if(got>n)return 0;
    file->position+=got;return (int)got;
}
static int guest_write(void *handle,const void *buffer,int count) {
    AssetFile *file=handle;
    if(!file_valid(file)||!file->kind||!file->writable||count<=0||!save_valid())return 0;
    u32 n=(u32)count,position=file->position,address=(u32)buffer;
    if(n>GG_FILE_MAX||position>GG_FILE_MAX-n||address>=GG_FILES_BASE||n>GG_FILES_BASE-address)return 0;
    u32 old=saves->entries[file->slot],old_size=save_length(old),size=position+n;
    if(!file->reset&&old_size>size)size=old_size;
    u32 extent=(size+511u)&~511u,offset=4096;
    while(offset<=GG_FILES_BYTES-extent) {
        u32 next=offset;
        for(u32 i=0;i<6;i++)if(saves->entries[i]) {
            u32 start=save_offset(saves->entries[i]),end=start+save_extent(saves->entries[i]);
            if(offset<end&&start<offset+extent&&end>next)next=end;
        }
        if(next==offset)break;offset=next;
    }
    if(offset>GG_FILES_BYTES-extent)return 0;
    if(!saves->magic){memset((void *)saves,0,4096);saves->version=1;saves->magic=GG_FILES_MAGIC;}
    u8 *destination=(u8 *)(GG_FILES_BASE+offset);memset(destination,0,extent);
    if(!file->reset&&old)memcpy(destination,(const void *)(GG_FILES_BASE+save_offset(old)),old_size);
    memcpy(destination+position,buffer,n);
    /* One RV32 word store publishes a complete file. */
    saves->entries[file->slot]=(offset/512u)<<18|size;
    file->position=position+n;file->reset=0;
    if(old)memset((void *)(GG_FILES_BASE+save_offset(old)),0,save_extent(old));
    device(12,file->slot,size,0,0,0); /* checkpoint boundary before success */
    return count;
}
static int guest_seek(void *handle,int offset,doom_seek_t origin) {
    AssetFile *file=handle;if(!file_valid(file))return -1;
    u32 size=wad_size;if(file->kind){if(!save_valid())return -1;size=file->reset?0:save_length(saves->entries[file->slot]);}
    int base=origin==DOOM_SEEK_SET?0:origin==DOOM_SEEK_CUR?(int)file->position:origin==DOOM_SEEK_END?(int)size:-1;
    long long next=(long long)base+offset;if(base<0||next<0||next>(file->writable?GG_FILE_MAX:size))return -1;
    file->position=(u32)next;return 0;
}
static int guest_tell(void *handle) { AssetFile *file=handle;return file_valid(file)?(int)file->position:-1; }
static int guest_eof(void *handle) { AssetFile *file=handle;if(!file_valid(file))return 1;return file->position>=(file->kind?save_length(saves->entries[file->slot]):wad_size); }

#ifdef GG_VERIFY_SIGNED_INPUT
/* Diagnostic only: exercise the pinned engine's actual command builder and
 * a volatile signed-byte load through the RV32 instruction implementation. */
__attribute__((noinline)) static int gg_forward_value(const volatile ticcmd_t *cmd) { return cmd->forwardmove; }
static void gg_verify_signed_input(void) {
    if(key_up!=173||key_down!=175||key_left!=172||key_right!=174||key_fire!=157)guest_exit(10);
    for(int running=0;running<2;running++)for(int direction=0;direction<8;direction++) {
        doom_memset(gamekeydown,0,sizeof(gamekeydown));doom_memset(&emptycmd,0,sizeof(emptycmd));
        doom_memset(mousearray,0,sizeof(mousearray));doom_memset(joyarray,0,sizeof(joyarray));
        mousex=mousey=joyxmove=joyymove=0;always_run=0;sendpause=sendsave=false;turnheld=SLOWTURNTICS;
        gamekeydown[key_speed]=running;
        int key=direction==0?key_up:direction==1?key_down:direction==2?key_strafeleft:direction==3?key_straferight:
                direction==4?key_left:direction==5?key_right:direction==6?key_fire:0;
        if(key)gamekeydown[key]=1;
        ticcmd_t cmd;G_BuildTiccmd(&cmd);
        int forward=running?50:25,side=running?40:24,turn=running?1280:640;
        int expected_forward=direction==0?forward:direction==1?-forward:0;
        int expected_side=direction==2?-side:direction==3?side:0;
        int expected_turn=direction==4?turn:direction==5?-turn:0;
        if(gg_forward_value(&cmd)!=expected_forward||cmd.sidemove!=expected_side||cmd.angleturn!=expected_turn
            ||!!(cmd.buttons&BT_ATTACK)!=(direction==6))guest_exit(11+direction);
    }
#ifdef GG_PRESENT60
    /* Render-side clock polling must not advance the synchronous input ring.
     * Exercise the real loop/ticker transfer, not only command construction. */
    singletics=true;demoplayback=demorecording=false;advancedemo=false;gameaction=ga_nothing;gamestate=GS_DEMOSCREEN;
    gametic=maketic=0;doom_memset(netcmds,0,sizeof(netcmds));doom_memset(localcmds,0,sizeof(localcmds));
    playeringame[consoleplayer]=true;players[consoleplayer].playerstate=PST_LIVE;
    for(int running=0;running<2;running++)for(int direction=0;direction<8;direction++) {
        doom_memset(gamekeydown,0,sizeof(gamekeydown));doom_memset(&emptycmd,0,sizeof(emptycmd));
        mousex=mousey=joyxmove=joyymove=0;always_run=0;sendpause=sendsave=false;turnheld=SLOWTURNTICS;
        advancedemo=false;pagetic=0x7fffffff;gamekeydown[key_speed]=running;
        int key=direction==0?key_up:direction==1?key_down:direction==2?key_strafeleft:direction==3?key_straferight:
                direction==4?key_left:direction==5?key_right:direction==6?key_fire:0;
        if(key)gamekeydown[key]=1;
        gametime=I_GetTime()-1;NetUpdate();if(maketic!=gametic)guest_exit(30);
        gg_defer_display=1;D_DoomLoop();gg_defer_display=0;
        ticcmd_t *cmd=&players[consoleplayer].cmd;
        int forward=running?50:25,side=running?40:24,turn=running?1280:640;
        if(gg_forward_value(cmd)!=(direction==0?forward:direction==1?-forward:0)
            ||cmd->sidemove!=(direction==2?-side:direction==3?side:0)
            ||cmd->angleturn!=(direction==4?turn:direction==5?-turn:0)
            ||!!(cmd->buttons&BT_ATTACK)!=(direction==6)||maketic!=gametic)guest_exit(31+direction);
    }
#endif
    guest_print("GG_SIGNED_INPUT_VERIFY: PASS\n");guest_exit(0);
}
#endif

#ifdef GG_VERIFY_FILES
/* Owned diagnostic build: exercise the pinned menu responder and real level
 * serializer, then reboot with only the coordinate save volume retained. */
static void gg_verify_files(void) {
    int reopened=save_valid()&&save_length(saves->entries[0])>0;
    if(!reopened) {
        G_InitNew(sk_medium,1,1);usergame=true;
        players[consoleplayer].health=87;
        M_ReadSaveStrings();M_SaveSelect(0);
        for(int key='1';key<='3';key++){event_t event={ev_keydown,key,0,0};M_Responder(&event);}
        event_t enter={ev_keydown,KEY_ENTER,0,0};M_Responder(&enter);
        G_DoSaveGame();
        if(!save_valid()||!save_length(saves->entries[0]))guest_exit(41);
    }
    M_ReadSaveStrings();
    if(memcmp(savegamestrings[0],"123",4)||!DOOM_LoadMenu[0].status)guest_exit(42);
    if(!reopened)players[consoleplayer].health=12;
    M_LoadSelect(0);G_DoLoadGame();
    if(players[consoleplayer].health!=87||gameepisode!=1||gamemap!=1)guest_exit(43);
    if(!reopened) {
        u32 previous=saves->entries[0];void *handle=guest_open("doomsav0.dsg","wb");
        if(!handle||guest_write(handle,"x",GG_FILE_MAX+1)!=0||saves->entries[0]!=previous)guest_exit(44);
        guest_close(handle);
        if(guest_open("doom1.wad","wb")||guest_open("other.dsg","wb")||guest_write((void *)1,"x",1))guest_exit(45);
        G_SaveGame(6,"bad");G_DoSaveGame();
        if(memcmp(players[consoleplayer].message,"SAVE FAILED",11)||saves->entries[0]!=previous)guest_exit(46);
    }
    guest_print(reopened?"GG_FILES_REOPEN_VERIFY: PASS\n":"GG_FILES_SAVE_LOAD_VERIFY: PASS\n");guest_exit(0);
}
#endif

#ifdef GG_PRESENT60
static void guest_finish_wipe(void) {
    if(!is_wiping_screen)return;
    /* Finish through upstream's public wipe owner. It frees its melt y-array
     * and resets its internal go flag; clearing is_wiping_screen alone leaks
     * that allocation and leaves the next wipe in a partially active state.
     * SCREENHEIGHT+16 bounds every possible initial melt-column delay. */
    /* doMelt's done flag stays false after any movement in that call. One
     * final scan observes the finished columns and lets the owner free y. */
    if(!wipe_ScreenWipe(wipe_Melt,0,0,SCREENWIDTH,SCREENHEIGHT,SCREENHEIGHT+16)
        &&!wipe_ScreenWipe(wipe_Melt,0,0,SCREENWIDTH,SCREENHEIGHT,1))guest_exit(3);
    is_wiping_screen=false;
}
#endif
__attribute__((used,noinline)) static void guest_main(void) {
    if(!guest_verify_elapsed_clock())guest_exit(3);
    wad_size=device(7,0,0,0,0,0);
    if(!wad_size||wad_size>32u*1024u*1024u) { guest_print("Doom: bounded doom1.wad asset required\n");guest_exit(2); }
    doom_set_print(guest_print);doom_set_malloc(guest_malloc,guest_free);
    doom_set_file_io(guest_open,guest_close,guest_read,guest_write,guest_seek,guest_tell,guest_eof);
    doom_set_gettime(guest_time);doom_set_exit(guest_exit);doom_set_getenv(guest_environment);
    char *args[]={"doom","-nosound","-nomusic",0};
    doom_init(3,args,0);
#ifdef GG_VERIFY_FILES
    gg_verify_files();
#endif
#ifdef GG_VERIFY_SIGNED_INPUT
    gg_verify_signed_input();
#endif
    for(;;) {
        for(u32 n=0;n<64;n++) {
            u32 event=device(4,0,0,0,0,0);if(!(event&0x80000000u))break;
            doom_key_t key=(doom_key_t)(event&65535u);
            if(key>=4096&&key<=4098) {
#ifdef GG_PRESENT60
                if(event&65536u) {
                    if(key==4096)gg_execution_mode=1;
                    else if(key==4097) { if(gg_execution_mode)gg_resume_display=1;gg_execution_mode=0; }
                    else gg_preview_requested=1;
                }
#endif
                continue;
            }
            if(event&65536u)doom_key_down(key);else doom_key_up(key);
        }
#ifdef GG_PRESENT60
        if(!gg_present_clock_mode) {
            /* Initialize the demo/display once before changing clock source. */
            doom_force_update();
            gg_present_base_ms=device(3,0,0,0,0,0);gg_present_frame=0;
            gg_active_start_ms=device(11,0,0,0,0,0);gg_present_clock_mode=1;
            last_update_time=I_GetTime();
        } else {
            gg_present_frame++;
            int due=I_GetTime()-last_update_time;
            /* Keep input/presentation reachable during catch-up. Unprocessed
             * tics stay due; no elapsed game time is silently discarded. */
            if(due>(gg_execution_mode?7:4))due=gg_execution_mode?7:4;
            if(gg_execution_mode)guest_finish_wipe();
            gg_defer_display=1;
            for(int i=0;i<due;i++) {
                if(is_wiping_screen)D_UpdateWipe();else D_DoomLoop();
                last_update_time++;
            }
            gg_defer_display=0;
            /* Catch up game logic, then render once. Intermediate tick images
             * would be overwritten before any presentation could show them. */
            if(!gg_execution_mode||gg_preview_requested) {
                if(gg_execution_mode||gg_resume_display) { guest_finish_wipe();wipegamestate=gamestate; }
                if(!is_wiping_screen)D_Display();
                gg_resume_display=0;
            }
        }
#else
        /* One genuine engine/wipe update per presented frame. PureDOOM's
         * pinned source already enables singletics. Avoid accumulating a
         * clock catch-up loop while this software CPU is still booting. */
        doom_force_update();
#endif
        gg_frame_kind=gg_execution_mode&&!gg_preview_requested;
        guest_present();gg_preview_requested=0;
        device(0,0,0,0,0,0);
    }
}

/* RAM admission zeroes the image's BSS. No dependency on host ABI/startup. */
__attribute__((naked,section(".text.start"),used)) void _start(void) {
    __asm__ volatile("li sp,0x00dffff0\ncall guest_main\nli a7,1\nli a0,0\necall\n1: j 1b");
}
