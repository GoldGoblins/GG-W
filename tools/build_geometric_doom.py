#!/usr/bin/env python3
"""Build the pinned, real PureDOOM RV32IM guest; never control the desktop.

Downloads and the compiler live only in an owned 512 MiB scratch directory.
Only the selected guest image, manifest and upstream license are retained.
Game data is separate: this command neither downloads nor bundles a WAD.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.test_artifact_budget import ArtifactBudget

ZIG_VERSION = '0.13.0'
ZIG_URL = 'https://ziglang.org/download/0.13.0/zig-windows-x86_64-0.13.0.zip'
ZIG_BYTES = 79163968
ZIG_SHA256 = 'd859994725ef9402381e557c60bb57497215682e355204d754ee3df75ee3c158'
PUREDOOM_COMMIT = '355cfbd16fac119718879239336ee2ea408886bd'
PUREDOOM_BASE = 'https://raw.githubusercontent.com/Daivuk/PureDOOM/' + PUREDOOM_COMMIT + '/'
PUREDOOM_SHA256 = 'ec16ce721436bf3fa4c338320afedd56a93c0b563a94ebf283718503c71ca780'
LICENSE_SHA256 = '8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643'
WAD_BYTES = 4196020
WAD_SHA256 = '1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771'
RAM_BYTES = 16 * 1024**2
ENTRY = 0x1000
GUEST = ROOT / 'qml/components/engine/guest'
MAX_IMAGE_BYTES = 4 * 1024**2
KERNEL_INITIAL_MEMORY_BYTES = 4 * 1024**2


def patch_geometric_raster(source: str) -> str:
    """Pinned renderer and word-memory hooks; scalar bodies stay in #else.

    The downloaded header is never a retained vendor fork. Its complete digest
    and each unique original inner loop are required before transformation.
    """
    if hashlib.sha256(source.encode('utf-8')).hexdigest() != PUREDOOM_SHA256:
        raise RuntimeError('GEOMETRIC_RASTER_SOURCE_MISMATCH')
    column = '''    do
    {
        // Re-map color indices from wall texture column
        //  using a lighting/special effects LUT.
        *dest = dc_colormap[dc_source[(frac >> FRACBITS) & 127]];

        dest += SCREENWIDTH;
        frac += fracstep;

    } while (count--);'''
    span = '''    do
    {
        // Current texture index in u,v.
        spot = ((yfrac >> (16 - 6)) & (63 * 64)) + ((xfrac >> 16) & 63);

        // Lookup pixel from flat texture tile,
        //  re-index using light/colormap.
        *dest++ = ds_colormap[ds_source[spot]];

        // Next step in u,v.
        xfrac += ds_xstep;
        yfrac += ds_ystep;

    } while (count--);'''
    hooks = [(column, '    gg_raster_column((u32)dest,(u32)(count+1),(u32)dc_source,(u32)dc_colormap,(u32)frac,(u32)fracstep);'),
             (span, '    gg_raster_span((u32)dest,(u32)(count+1),(u32)ds_source,(u32)ds_colormap,(u32)xfrac,(u32)yfrac,(u32)ds_xstep,(u32)ds_ystep);')]
    for original, hook in hooks:
        if source.count(original) != 1:
            raise RuntimeError('GEOMETRIC_RASTER_HOOK_MISMATCH')
        source = source.replace(original, '#ifdef GG_GEOMETRIC_RASTER\n' + hook + '\n#else\n' + original + '\n#endif', 1)
    memory_hooks = [(
        '''void doom_memset(void* ptr, int value, int num)
{
    unsigned char* p = ptr;
    for (int i = 0; i < num; ++i, ++p)
    {
        *p = (unsigned char)value;
    }
}''',
        '''typedef unsigned int gg_doom_word __attribute__((may_alias));
typedef char gg_doom_word_must_be_32_bits[sizeof(gg_doom_word) == 4 ? 1 : -1];
void doom_memset(void* ptr, int value, int num)
{
    if (num <= 0) return;
    unsigned char* p = ptr;
    unsigned int repeated = (unsigned char)value * 0x01010101u;
    while (num > 0 && ((__UINTPTR_TYPE__)p & 3u)) { *p++ = (unsigned char)value; num--; }
    while (num >= 4) { *(gg_doom_word*)p = repeated; p += 4; num -= 4; }
    while (num-- > 0) *p++ = (unsigned char)value;
}'''), (
        '''void* doom_memcpy(void* destination, const void* source, int num)
{
    unsigned char* dst = destination;
    const unsigned char* src = source;

    for (int i = 0; i < num; ++i, ++dst, ++src)
    {
        *dst = *src;
    }

    return destination;
}''',
        '''void* doom_memcpy(void* destination, const void* source, int num)
{
    unsigned char* dst = destination;
    const unsigned char* src = source;
    if (num <= 0) return destination;
    __UINTPTR_TYPE__ d = (__UINTPTR_TYPE__)dst, s = (__UINTPTR_TYPE__)src;
    /* Preserve the original forward byte semantics for destructive overlap. */
    if (!((d | s) & 3u) && (d <= s || d - s >= (unsigned int)num))
        while (num >= 4) { *(gg_doom_word*)dst = *(const gg_doom_word*)src; dst += 4; src += 4; num -= 4; }
    while (num-- > 0) *dst++ = *src++;
    return destination;
}''')]
    for original, hook in memory_hooks:
        if source.count(original) != 1:
            raise RuntimeError('GEOMETRIC_MEMORY_HOOK_MISMATCH')
        source = source.replace(original, '#ifdef GG_GEOMETRIC_RASTER\n' + hook + '\n#else\n' + original + '\n#endif', 1)
    display = '''        // Update display, next frame, with current state.
        D_Display();'''
    if source.count(display) != 1:
        raise RuntimeError('GEOMETRIC_DISPLAY_HOOK_MISMATCH')
    source = source.replace(display, '''        // Update display, next frame, with current state.
#ifdef GG_PRESENT60
        if (!gg_defer_display) D_Display();
#else
        D_Display();
#endif''', 1)
    net_update = 'void NetUpdate(void)\n{'
    if source.count(net_update) != 1:
        raise RuntimeError('GEOMETRIC_INPUT_TIC_HOOK_MISMATCH')
    source = source.replace(net_update, net_update + '''
#ifdef GG_PRESENT60
    if (singletics) return;
#endif''', 1)
    save_write = '    M_WriteFile(name, savebuffer, length);'
    if source.count(save_write) != 1:
        raise RuntimeError('GEOMETRIC_SAVE_RESULT_HOOK_MISMATCH')
    source = source.replace(save_write, '''    if (!M_WriteFile(name, savebuffer, length))
    {
        gameaction = ga_nothing;
        savedescription[0] = 0;
        players[consoleplayer].message = "SAVE FAILED";
        R_FillBackScreen();
        return;
    }''', 1)
    load_read = '    length = M_ReadFile(savename, &savebuffer);'
    if source.count(load_read) != 1:
        raise RuntimeError('GEOMETRIC_LOAD_RESULT_HOOK_MISMATCH')
    source = source.replace(load_read, load_read + '''
    if (length < SAVESTRINGSIZE + VERSIONSIZE + 10 || length > SAVEGAMESIZE
        || savebuffer[length - 1] != 0x1d)
    {
        if (length > 0) Z_Free(savebuffer);
        players[consoleplayer].message = "LOAD FAILED";
        return;
    }''', 1)
    # Bind rendered candidates to their actual guest object. This is a fixed
    # 128-pointer array overhead, not a second map/entity database. The spatial
    # observer still checks line of sight before exposing a candidate.
    spatial_hooks = [('    int mobjflags;\n} vissprite_t;',
                      '    int mobjflags;\n    mobj_t* gg_observed_thing;\n} vissprite_t;'),
                     ('    vis->mobjflags = thing->flags;',
                      '    vis->mobjflags = thing->flags;\n    vis->gg_observed_thing = thing;')]
    for original, hook in spatial_hooks:
        if source.count(original) != 1:
            raise RuntimeError('GEOMETRIC_SPATIAL_SOURCE_HOOK_MISMATCH')
        source = source.replace(original, hook, 1)
    return source


def download(url: str, target: Path, expected: str, maximum: int, budget: ArtifactBudget, *, deadline_seconds=180):
    request = urllib.request.Request(url, headers={'User-Agent': 'GG-Geometric-Guest-Build/1'})
    digest, total, deadline = hashlib.sha256(), 0, time.monotonic() + deadline_seconds
    with urllib.request.urlopen(request, timeout=30) as response, target.open('xb') as out:
        if response.geturl().split('/')[2] not in {'ziglang.org', 'raw.githubusercontent.com'}:
            raise RuntimeError('UNEXPECTED_DOWNLOAD_REDIRECT')
        size = response.headers.get('Content-Length')
        if size and int(size) > maximum:
            raise RuntimeError('DOWNLOAD_TOO_LARGE')
        while chunk := response.read(1024**2):
            if time.monotonic() >= deadline:
                raise RuntimeError('DOWNLOAD_DEADLINE')
            total += len(chunk)
            if total > maximum:
                raise RuntimeError('DOWNLOAD_TOO_LARGE')
            digest.update(chunk)
            out.write(chunk)
            budget.check_budget()
    if digest.hexdigest() != expected:
        raise RuntimeError('DOWNLOAD_DIGEST_MISMATCH')
    return total


def extract_compiler(archive: Path, dest: Path, budget: ArtifactBudget):
    """Only the compiler, its library and license; reject aliases/traversal."""
    with zipfile.ZipFile(archive) as source:
        entries = []
        for info in source.infolist():
            path = PurePosixPath(info.filename)
            if path.is_absolute() or '..' in path.parts or '\\' in info.filename:
                raise RuntimeError('UNSAFE_COMPILER_ARCHIVE_PATH')
            mode = info.external_attr >> 16
            if mode & 0o170000 == 0o120000:
                raise RuntimeError('COMPILER_ARCHIVE_LINK_REJECTED')
            relative = path.parts[1:]
            if not relative or relative[0] not in {'zig.exe', 'lib', 'LICENSE'}:
                continue
            entries.append((info, Path(*relative)))
        projected = sum(info.file_size for info, _ in entries)
        current = budget.check_budget()['artifact_bytes']
        # Leave room for code, compiler scratch and its generated runtime.
        if current + projected + 48 * 1024**2 > budget.byte_cap:
            raise RuntimeError('COMPILER_EXTRACTION_EXCEEDS_BUDGET')
        for index, (info, relative) in enumerate(entries):
            target = dest / relative
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open(info) as inp, target.open('xb') as out:
                while chunk := inp.read(1024**2):
                    out.write(chunk)
            if index % 256 == 0:
                budget.check_budget()
    budget.check_budget()
    archive.unlink()
    return dest / 'zig.exe'


def flat_image(elf: bytes):
    if len(elf) < 52 or elf[:7] != b'\x7fELF\x01\x01\x01':
        raise RuntimeError('GUEST_ELF32_REQUIRED')
    header = struct.unpack_from('<16sHHIIIIIHHHHHH', elf)
    if header[2] != 243 or header[4] != ENTRY or header[9] != 32:
        raise RuntimeError('GUEST_RISCV_ENTRY_INVALID')
    offset, count, loads = header[5], header[10], []
    if count > 32 or offset + count * 32 > len(elf):
        raise RuntimeError('GUEST_PROGRAM_HEADERS_INVALID')
    for index in range(count):
        kind, at, address, physical, size, memory, flags, alignment = struct.unpack_from('<8I', elf, offset + index * 32)
        if kind != 1:
            continue
        if address < ENTRY or physical != address or size > memory or address + memory > RAM_BYTES - 65536 or at + size > len(elf):
            raise RuntimeError('GUEST_LOAD_SEGMENT_INVALID')
        loads.append((address, elf[at:at + size], memory))
    if not loads or min(address for address, _, _ in loads) != ENTRY:
        raise RuntimeError('GUEST_LOAD_BASE_INVALID')
    end = max(address + len(data) for address, data, _ in loads)
    if end - ENTRY > MAX_IMAGE_BYTES:
        raise RuntimeError('GUEST_IMAGE_TOO_LARGE')
    output = bytearray(end - ENTRY)
    for address, data, _ in loads:
        output[address - ENTRY:address - ENTRY + len(data)] = data
    return bytes(output), max(address + memory for address, _, memory in loads)


def compile_command(command, source, env, scratch):
    # Poll while compiling so artifact limits are explicit during the job.
    with tempfile.TemporaryFile(dir=scratch.path) as stdout, tempfile.TemporaryFile(dir=scratch.path) as stderr:
        process = subprocess.Popen(command, cwd=source, env=env, stdout=stdout, stderr=stderr)
        try:
            deadline = time.monotonic() + 180
            while process.poll() is None:
                if time.monotonic() >= deadline:
                    raise RuntimeError('GUEST_COMPILER_TIMEOUT')
                scratch.check_budget()
                time.sleep(.25)
        finally:
            if process.poll() is None:
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=10)
                process.wait(timeout=10)
        if process.returncode:
            stderr.seek(0)
            raise RuntimeError('GUEST_COMPILE_FAILED\n' + stderr.read(16000).decode('utf-8', 'replace'))


def verify_navigation(executable, source, env, scratch):
    """Compile the actual bounded C search against a tiny directed graph.

    Geometry stubs isolate the late-candidate regression; production support,
    finite-crossing, health utility and spatial stair/drop checks are extracted
    unchanged too. Spatial probes use the pinned engine's own P_LineOpening.
    This uses the already pinned build compiler and retains no extra artifact.
    It is not a game-completion proof or a substitute for the original engine.
    """
    platform = (GUEST/'doom_platform.c').read_text(encoding='utf-8')
    def function(name, text=platform):
        match = re.search(r'\n(?:static )?(?:int|void|doom_boolean|fixed_t|WorldGoal|WorldWitness|sector_t\s*\*|line_t\s*\*)\s*'+re.escape(name)+r'\s*\([^;{}]*\)\s*\{', text)
        if not match:
            raise RuntimeError('NAVIGATION_PROOF_SOURCE_MISSING:'+name)
        opening = match.end()-1
        depth, end = 1, opening+1
        while depth and end < len(text):
            depth += (text[end]=='{')-(text[end]=='}')
            end += 1
        if depth:
            raise RuntimeError('NAVIGATION_PROOF_SOURCE_UNCLOSED:'+name)
        return text[match.start()+1:end]
    start = platform.index('#define NAV_NODES ')
    end = platform.index('\n', platform.index('_Static_assert(sizeof(nav)', start))
    labels = platform[start:end]
    goal = re.search(r'typedef struct \{[^\n]+\} WorldGoal;', platform).group()
    fixture = r'''
typedef unsigned int u32;typedef unsigned char u8;typedef int fixed_t;typedef int doom_boolean;
#define FRACBITS 16
#define FRACUNIT 65536
#define true 1
#define false 0
#define ML_BLOCKING 1
#define ML_TWOSIDED 4
#define DOOM_MAXINT 0x7fffffff
#define DOOM_MININT (-DOOM_MAXINT-1)
#define NULL ((void*)0)
#define GG_WORLD_SECTORS 4096
#define MF_DROPOFF 0x400
#define MF_FLOAT 0x4000
#define MF_SPECIAL 1
#define MF_SOLID 2
#define MF_NOCLIP 0x1000
#define MAXRADIUS (32*FRACUNIT)
#define MAPBLOCKSHIFT 23
#define BOXTOP 0
#define BOXBOTTOM 1
#define BOXLEFT 2
#define BOXRIGHT 3
#define PT_ADDLINES 1
#define PT_ADDTHINGS 2
__WORLD_CONSTANTS__
typedef struct {fixed_t x,y;} vertex_t;
typedef struct sector_s sector_t;typedef struct line_s line_t;typedef struct mobj_s mobj_t;
struct sector_s {fixed_t floorheight,ceilingheight;int tag,linecount;line_t **lines;void *specialdata;int special;vertex_t soundorg;mobj_t *thinglist;};
typedef struct {sector_t *sector;} subsector_t;
struct mobj_s {fixed_t x,y,radius;int sprite;subsector_t *subsector;fixed_t z,height;int flags;mobj_t *snext;};
struct line_s {vertex_t *v1,*v2;fixed_t dx,dy;sector_t *frontsector,*backsector;int flags,special,sidenum[2],tag;};
typedef struct {fixed_t frac;int isaline;union {line_t *line;mobj_t *thing;} d;} intercept_t;
typedef struct {fixed_t x,y,dx,dy;} divline_t;
static sector_t sectors[8];static subsector_t sub={&sectors[0]};
typedef void (*actionf_p1)(void*);typedef struct {union {actionf_p1 acp1;} function;} thinker_t;
typedef struct {thinker_t thinker;sector_t *sector;fixed_t topheight;int direction;} vldoor_t;
static int gameepisode=1,gamemap=1,gametic;
static void T_VerticalDoor(void *p){(void)p;}static void T_PlatRaise(void *p){(void)p;}
static vertex_t vertexes[3]={{7*FRACUNIT,6*FRACUNIT},{8*FRACUNIT,6*FRACUNIT},{10*FRACUNIT,6*FRACUNIT}};
static line_t blockers[3];
__NAV_QUERY__
static int calls[5][5],total_calls,world_navigation_incomplete,actor_mode,actor_count;
static int production_plane,production_plane_pose_checks,production_plane_line_queries;
static mobj_t *actor_items[16];
static mobj_t *candidate_probe_actor;
static fixed_t bmaporgx=-1024*FRACUNIT,bmaporgy=-1024*FRACUNIT;static int bmapwidth=16,bmapheight=16;
static int absolute(int x){return x<0?-x:x;}
static int doom_abs(int x){return absolute(x);}
static int P_AproxDistance(int dx,int dy){dx=absolute(dx);dy=absolute(dy);return dx>dy?dx+dy/2:dy+dx/2;}
static subsector_t *R_PointInSubsector(int x,int y){(void)x;(void)y;return &sub;}
static int P_PointOnLineSide(int x,int y,line_t *line){return (long long)line->dx*(y-line->v1->y)-(long long)line->dy*(x-line->v1->x)>0;}
static int nav_actor_pose(mobj_t *player,fixed_t x,fixed_t y0,mobj_t **hit);
static int nav_actor_sweep(mobj_t *player,fixed_t ax,fixed_t ay,fixed_t bx,fixed_t by,mobj_t **hit,float *fraction);
static int nav_pose(mobj_t *player,int x,int y,int z,int *floor){(void)z;*floor=0;
 if(production_plane){production_plane_pose_checks++;nav_query.hit=0;nav_query.thing=0;return nav_actor_pose(player,x,y,&nav_query.thing);}
 if(actor_mode){nav_query.hit=0;nav_query.thing=0;return nav_actor_pose(player,x,y,&nav_query.thing);}
 if(candidate_probe_actor)nav_query.thing=candidate_probe_actor;
 return y==0&&(x==FRACUNIT||x==2*FRACUNIT||x==4*FRACUNIT);}
static int nav_edge(mobj_t *player,int ax,int ay,int bx,int by){
 if(actor_mode){nav_query.hit=0;nav_query.thing=0;return nav_actor_sweep(player,ax,ay,bx,by,&nav_query.thing,0);}
 int a=ax/FRACUNIT,b=bx/FRACUNIT;nav_query.thing=0;
 if(a<0||a>4||b<0||b>4)return 0;calls[a][b]++;total_calls++;nav_query.hit=0;
 if(a==0&&b==3)nav_query.hit=&blockers[0];
 if(a==1&&b==3)nav_query.hit=&blockers[1];
 return (a==0&&(b==1||b==2))||(a==2&&(b==3||b==1));
}
#define NAV_FAILURE(reason,player,tx,ty,edges,expansion) 0
__LABELS__
__SEARCH__
__POSE__
__GOAL__
__WORLD_TYPES__
enum {SPR_STIM,SPR_MEDI,SPR_SOUL,SPR_MEGA,SPR_BON1,SPR_BKEY,SPR_BSKU,SPR_YKEY,SPR_YSKU,SPR_RKEY,SPR_RSKU};
static int numsectors=2,numlines;static unsigned short world_queue[8],world_depth[8],world_first[8];static u8 world_missing[8];
static unsigned short world_gate_control[8];
static struct {u32 valid,keys;} world;
static WorldFailedPortal world_failed[8];static int world_failed_cursor;
__HEALTH__
static fixed_t opentop,openbottom,openrange,lowfloor,spatial_ray_z;
static struct {int target_kind,target_bearing,target_distance;u32 target_id;} spatial;
static mobj_t *spatial_player;static int spatial_ray,spatial_hit;
static const int spatial_ray_degrees[5]={90,45,0,-45,-90};
static line_t *lines;
static fixed_t FixedMul(fixed_t a,fixed_t b){return (fixed_t)(((long long)a*b)>>FRACBITS);}
static divline_t trace;static intercept_t point_intercepts[64],*intercept_p;
static int earlyout,point_line_count,point_math_error;static line_t *point_lines[16];
static void I_Error(const char *message,...){(void)message;point_math_error=1;}
__POINT_INTERCEPTS__
static int P_PathTraverse(fixed_t ax,fixed_t ay,fixed_t bx,fixed_t by,int flags,doom_boolean (*callback)(intercept_t *)){
 /* Owned finite point-trace facade: actual upstream line/thing intersection
  * and fixed arithmetic below, without copying an engine map or blockmap. */
 trace=(divline_t){ax,ay,bx-ax,by-ay};intercept_p=point_intercepts;earlyout=0;
 if(flags&PT_ADDLINES)for(int i=0;i<point_line_count;i++)PIT_AddLineIntercepts(point_lines[i]);
 if(flags&PT_ADDTHINGS)for(int i=0;i<actor_count;i++)PIT_AddThingIntercepts(actor_items[i]);
 int count=(int)(intercept_p-point_intercepts);
 for(int i=0;i<count;i++)for(int j=i+1;j<count;j++)if(point_intercepts[j].frac<point_intercepts[i].frac){
  intercept_t swap=point_intercepts[i];point_intercepts[i]=point_intercepts[j];point_intercepts[j]=swap;}
 for(int i=0;i<count;i++)if(point_intercepts[i].frac<=FRACUNIT&&!callback(&point_intercepts[i]))return 0;
 return 1;
}
static int P_BlockThingsIterator(int x,int y0,doom_boolean (*callback)(mobj_t *)){
 for(int i=0;i<actor_count;i++){mobj_t *thing=actor_items[i];
  if(((thing->x-bmaporgx)>>MAPBLOCKSHIFT)==x&&((thing->y-bmaporgy)>>MAPBLOCKSHIFT)==y0&&!callback(thing))return 0;}
 return 1;
}
__ACTOR_TYPES__
static NavActorQuery nav_actor_query;
__ACTORS__
static doom_boolean nav_swept_line(line_t *line){(void)line;return true;}
static int nav_blocks(doom_boolean (*callback)(line_t *)){(void)callback;production_plane_line_queries++;return 1;}
#define nav_edge nav_edge_production
__PRODUCTION_EDGE__
#undef nav_edge
__SPATIAL__
static int *y;static u8 *wipe_scr_start,*wipe_scr_end,*wipe_scr;
__WIPE__
__MECHANISMS__
static sector_t stair_sectors[9];static vertex_t stair_vertices[16];static line_t stair_lines[8];
static void stair_reset(mobj_t *player,int near_floor,int far_floor,int ceiling,int flags){
 spatial_player=player;player->x=player->y=0;player->z=near_floor*FRACUNIT;player->height=56*FRACUNIT;player->flags=flags;
 spatial_ray=2;spatial_hit=1024;spatial_ray_z=player->z;spatial.target_kind=0;lines=stair_lines;
 stair_sectors[0]=(sector_t){near_floor*FRACUNIT,ceiling*FRACUNIT};stair_sectors[1]=(sector_t){far_floor*FRACUNIT,ceiling*FRACUNIT};
 stair_vertices[0]=(vertex_t){16*FRACUNIT,-128*FRACUNIT};stair_vertices[1]=(vertex_t){16*FRACUNIT,128*FRACUNIT};
 stair_lines[0]=(line_t){&stair_vertices[0],&stair_vertices[1],0,256*FRACUNIT,&stair_sectors[1],&stair_sectors[0],0,0,{0,0}};
}
static int stair_cross(int index){intercept_t hit={(16+32*index)*FRACUNIT/1024,1,{&stair_lines[index]}};return spatial_trace(&hit);}
static int stairs(int down){
 mobj_t player={0};stair_reset(&player,down?64:0,down?56:8,128,MF_DROPOFF);
 for(int i=0;i<9;i++)stair_sectors[i]=(sector_t){(down?64-8*i:8*i)*FRACUNIT,128*FRACUNIT};
 for(int i=0;i<8;i++){
  stair_vertices[2*i]=(vertex_t){(16+32*i)*FRACUNIT,-128*FRACUNIT};stair_vertices[2*i+1]=(vertex_t){(16+32*i)*FRACUNIT,128*FRACUNIT};
  stair_lines[i]=(line_t){&stair_vertices[2*i],&stair_vertices[2*i+1],0,256*FRACUNIT,&stair_sectors[i+1],&stair_sectors[i],0,0,{0,0}};
  if(!stair_cross(i))return i+1;
 }
 return spatial_hit!=1024||spatial_ray_z!=(down?0:64*FRACUNIT)?9:0;
}
int stairs_up(void){return stairs(0);}
int stairs_down(void){return stairs(1);}
int step_limit(void){
 mobj_t player={0};stair_reset(&player,0,32,128,MF_DROPOFF);
 if(stair_cross(0)||spatial_hit!=16||spatial_ray_z!=0)return 1;
 stair_reset(&player,0,24,128,MF_DROPOFF);if(!stair_cross(0)||spatial_ray_z!=24*FRACUNIT)return 2;
 return 0;
}
int headroom(void){
 mobj_t player={0};stair_reset(&player,0,0,48,MF_DROPOFF);if(stair_cross(0)||spatial_hit!=16)return 1;
 stair_reset(&player,0,0,96,MF_DROPOFF);player.z=spatial_ray_z=64*FRACUNIT;
 if(stair_cross(0)||spatial_hit!=16)return 2;
 return 0;
}
int drop_direction(void){
 mobj_t player={0};stair_reset(&player,64,0,128,MF_DROPOFF);if(!stair_cross(0)||spatial_ray_z!=0)return 1;
 stair_reset(&player,0,64,128,MF_DROPOFF);if(stair_cross(0)||spatial_hit!=16)return 2;
 stair_reset(&player,64,0,128,0);if(stair_cross(0)||spatial_hit!=16)return 3;
 stair_reset(&player,64,0,128,MF_FLOAT);if(!stair_cross(0)||spatial_ray_z!=0)return 4;
 return 0;
}
int spatial_walls(void){
 mobj_t player={0};stair_reset(&player,0,0,128,MF_DROPOFF);stair_lines[0].flags=ML_BLOCKING;
 if(stair_cross(0)||spatial_hit!=16)return 1;
 stair_reset(&player,0,0,128,MF_DROPOFF);stair_lines[0].backsector=0;stair_lines[0].sidenum[1]=-1;
 if(stair_cross(0)||spatial_hit!=16)return 2;
 return 0;
}
static line_t mechanism_lines[8];static line_t *mechanism_sector_lines[8][8];
static vertex_t mechanism_vertices[16];
static void mechanism_reset(int count){
 numsectors=count;numlines=0;lines=mechanism_lines;sub.sector=&sectors[0];
 world_navigation_incomplete=0;world.keys=0;gametic=0;world_failed_cursor=0;
 actor_mode=actor_count=0;
 production_plane=production_plane_pose_checks=production_plane_line_queries=0;
 point_line_count=point_math_error=0;
 for(int i=0;i<8;i++){sectors[i]=(sector_t){0,128*FRACUNIT};sectors[i].lines=mechanism_sector_lines[i];world_gate_control[i]=0;world_failed[i]=(WorldFailedPortal){0};}
}
static line_t *mechanism_line(int front,int back,int special,int tag){
 int i=numlines++;mechanism_vertices[2*i]=(vertex_t){(16+32*i)*FRACUNIT,-128*FRACUNIT};
 mechanism_vertices[2*i+1]=(vertex_t){(16+32*i)*FRACUNIT,128*FRACUNIT};
 line_t *line=&lines[i];*line=(line_t){&mechanism_vertices[2*i],&mechanism_vertices[2*i+1],0,256*FRACUNIT,&sectors[front],back<0?0:&sectors[back],back<0?0:4,special,{0,back<0?-1:0},tag};
 sectors[front].lines[sectors[front].linecount++]=line;
 if(back>=0&&back!=front)sectors[back].lines[sectors[back].linecount++]=line;
 return line;
}
static mobj_t mechanism_player(void){mobj_t player={0};player.height=56*FRACUNIT;player.radius=16*FRACUNIT;player.flags=MF_DROPOFF;player.subsector=&sub;return player;}
static void platform_setup(void){
 mechanism_reset(3);sectors[0].floorheight=64*FRACUNIT;sectors[0].tag=11;
 sectors[1].ceilingheight=96*FRACUNIT;sectors[2].floorheight=64*FRACUNIT;
 mechanism_line(1,0,62,11);mechanism_line(0,2,88,11);
}
int platform_potential(void){
 platform_setup();mobj_t player=mechanism_player();int required;
 if(world_traverse(&lines[0],&sectors[0],&sectors[1],&player,&required,0))return 1;
 world_gate_control[0]=1;if(!world_traverse(&lines[0],&sectors[0],&sectors[1],&player,&required,1))return 2;
 if(!world_traverse(&lines[0],&sectors[1],&sectors[0],&player,&required,1))return 3;
 sectors[1].ceilingheight=48*FRACUNIT;if(world_traverse(&lines[0],&sectors[0],&sectors[1],&player,&required,1))return 4;
 sectors[1].ceilingheight=96*FRACUNIT;lines[0].flags|=ML_BLOCKING;if(world_traverse(&lines[0],&sectors[0],&sectors[1],&player,&required,1))return 5;
 lines[0].flags&=~ML_BLOCKING;world_gate_control[0]=0;if(world_traverse(&lines[0],&sectors[0],&sectors[1],&player,&required,1))return 6;
 return 0;
}
int control_modes(void){
 platform_setup();mobj_t player=mechanism_player();player.x=32*FRACUNIT;
 if(world_platform_activation(&lines[0],&player)!=&lines[0]||!world_use_control(&lines[0]))return 1;
 player.x=0;if(world_platform_activation(&lines[0],&player)!=&lines[1]||world_use_control(&lines[1]))return 2;
 lines[1].special=0;if(world_platform_activation(&lines[0],&player))return 3;
 lines[1].special=103;if(!world_use_control(&lines[1]))return 4;
 return 0;
}
static void remote_setup(int switch_front){
 mechanism_reset(4);sectors[1].ceilingheight=0;sectors[1].tag=12;
 mechanism_line(0,1,0,0);mechanism_line(1,2,0,0);mechanism_line(switch_front,-1,103,12);mechanism_line(2,-1,11,0);
}
int remote_prerequisite(void){
 remote_setup(0);mobj_t player=mechanism_player();WorldGoal exit={0};
 if(!world_bfs(&player,0,0,0))return 1;world_exits(&exit,&player,1);if(exit.kind)return 2;
 WorldGoal control=world_exit_prerequisite(&player,0);
 if(control.kind!=2||control.id!=3||control.first!=0||control.hops!=0||control.required)return 3;
 if(!world_use_control(&lines[control.id-1])||world_depth[2]!=65535)return 4;
 if(sectors[1].ceilingheight!=0)return 5;
 sectors[0].ceilingheight=56*FRACUNIT;world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);if(control.kind)return 6;
 return 0;
}
int remote_guards(void){
 mobj_t player=mechanism_player();WorldGoal control;
 remote_setup(0);lines[2].special=0;world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);if(control.kind)return 1;
 remote_setup(0);lines[2].tag=13;world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);if(control.kind)return 2;
 remote_setup(3);world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);if(control.kind)return 3;
 remote_setup(2);world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);if(control.kind)return 4;
 remote_setup(0);lines[0].flags|=ML_BLOCKING;world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);if(control.kind)return 5;
 return 0;
}
int remote_snapshot(void){
 mechanism_reset(6);sectors[1].ceilingheight=0;sectors[1].tag=12;sectors[3].ceilingheight=0;sectors[3].tag=13;sectors[5].ceilingheight=0;sectors[5].tag=14;
 mechanism_line(0,1,0,0);mechanism_line(1,2,0,0);mechanism_line(0,-1,103,13);mechanism_line(2,-1,11,0);
 mechanism_line(0,3,0,0);mechanism_line(3,4,0,0);mechanism_line(4,-1,103,12);mechanism_line(0,-1,103,14);
 mobj_t player=mechanism_player();world_bfs(&player,0,0,0);
 if(world_depth[4]!=65535)return 1;
 WorldGoal control=world_exit_prerequisite(&player,0);
 if(control.kind!=2||control.id!=3||world_depth[4]!=65535)return 2;
 if(sectors[1].ceilingheight||sectors[3].ceilingheight)return 3;
 /* Model the actual engine's first opening, then replan from fresh geometry. */
 sectors[3].ceilingheight=124*FRACUNIT;world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);
 if(control.kind!=2||control.id!=7)return 4;
 sectors[1].ceilingheight=124*FRACUNIT;world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);
 if(control.kind!=2||control.id!=4)return 5;
 return 0;
}
int mutual_cycle(void){
 mechanism_reset(5);sectors[1].ceilingheight=0;sectors[1].tag=12;sectors[3].ceilingheight=0;sectors[3].tag=13;
 mechanism_line(0,1,0,0);mechanism_line(1,2,0,0);mechanism_line(2,-1,103,13);
 mechanism_line(0,3,0,0);mechanism_line(3,4,0,0);mechanism_line(4,-1,103,12);mechanism_line(2,-1,11,0);
 mobj_t player=mechanism_player();world_bfs(&player,0,0,0);return world_exit_prerequisite(&player,0).kind?1:0;
}
int key_dependency(void){
 mechanism_reset(5);sectors[1].ceilingheight=0;sectors[1].tag=13;sectors[3].ceilingheight=0;
 mechanism_line(0,1,0,0);mechanism_line(1,2,0,0);mechanism_line(0,3,28,0);mechanism_line(3,4,0,0);
 mechanism_line(0,-1,103,13);mechanism_line(4,-1,11,0);
 subsector_t key_sub={&sectors[2]};mobj_t key={0};key.sprite=SPR_RKEY;key.flags=MF_SPECIAL;key.subsector=&key_sub;sectors[2].thinglist=&key;
 mobj_t player=mechanism_player();world_bfs(&player,0,0,0);WorldGoal control=world_exit_prerequisite(&player,0);
 if(control.kind!=2||control.id!=5)return 1;
 sectors[1].ceilingheight=124*FRACUNIT;world_bfs(&player,0,0,0);control=world_exit_prerequisite(&player,0);
 if(control.kind!=3||control.id!=(u32)&key)return 2;
 sectors[2].thinglist=0;world_bfs(&player,0,0,0);if(world_exit_prerequisite(&player,0).kind)return 3;
 world_bfs(&player,4,0,0);control=world_exit_prerequisite(&player,4);if(control.kind!=2||control.id!=3)return 4;
 if(sizeof(world_first[0])!=2||world_line_keys(&lines[2])!=4)return 5;
 return 0;
}
int query_budget(void){
 mechanism_reset(2);WorldWork work={0};work.work=WORLD_QUERY_WORK;
 if(world_charge(&work)||!world_navigation_incomplete)return 1;return 0;
}
int pose_retry(void){
 platform_setup();mobj_t player=mechanism_player();world_note_failed_portal(1,&player,0,0,0);
 if(!world_portal_failed(&lines[0],&sectors[0],&player))return 1;
 player.x=16*FRACUNIT;if(world_portal_failed(&lines[0],&sectors[0],&player))return 2;player.x=0;
 sectors[0].floorheight--;if(world_portal_failed(&lines[0],&sectors[0],&player))return 3;sectors[0].floorheight++;
 gametic=36;if(world_portal_failed(&lines[0],&sectors[0],&player))return 4;
 gametic=0;world.keys=1;if(world_portal_failed(&lines[0],&sectors[0],&player))return 5;
 return 0;
}
int portal_detour_binding(void){
 /* Declared three-sector poses isolate binding; real engine detour/movement
  * is verified separately. The detour crosses the extension, not the finite
  * committed portal, then arrives in its actual far sector by another edge. */
 mechanism_reset(3);mechanism_line(1,0,0,0);mechanism_line(2,0,0,0);
 mechanism_vertices[2].y=-256*FRACUNIT;mechanism_vertices[3].y=256*FRACUNIT;lines[1].dy=512*FRACUNIT;
 mobj_t player=mechanism_player();WorldGoal goal={0};goal.id=77;
 nav.episode=gameepisode;nav.map=gamemap;nav.keys=world.keys;nav.goal=goal.id;
 nav.bound=nav.valid=1;nav.portal=1;nav.side=1;nav.previous_x=0;nav.previous_y=200*FRACUNIT;
 player.y=200*FRACUNIT;nav_refresh_binding(&player,&goal);if(!nav.bound||!nav.valid||nav.portal!=1)return 1;
 sub.sector=&sectors[2];player.x=64*FRACUNIT;
 if(nav_crossed(&lines[0],0,200*FRACUNIT,player.x,player.y,1))return 2;
 nav_refresh_binding(&player,&goal);if(!nav.bound||!nav.valid||nav.portal!=1)return 3;
 sub.sector=&sectors[1];player.y=0;nav_refresh_binding(&player,&goal);
 if(nav.bound||nav.valid)return 4;
 return 0;
}
int mechanism_decoder(void){
 mechanism_reset(2);line_t *line=mechanism_line(0,1,0,1);
 int specials[7]={103,63,2,86,90,62,88},expected[7]={WORLD_USE|WORLD_DOOR,WORLD_USE|WORLD_DOOR,
  WORLD_CROSS|WORLD_DOOR,WORLD_CROSS|WORLD_DOOR,WORLD_CROSS|WORLD_DOOR,WORLD_USE|WORLD_PLATFORM,WORLD_CROSS|WORLD_PLATFORM};
 for(int i=0;i<7;i++){line->special=specials[i];if(world_control(line)!=expected[i])return i+1;}
 line->special=46;if(world_control(line))return 8;line->special=76;if(world_control(line))return 9;
 line->special=97;mobj_t player=mechanism_player();int required;
 if(!world_unknown_warp(line)||world_traverse(line,&sectors[0],&sectors[1],&player,&required,0))return 10;
 return 0;
}
int wipe_bulk_finish(void){
 /* Actual upstream melt, with two valid columns and its worst initial delay.
  * A bulk call finishes pixels but its sticky done flag still returns false. */
 int positions[2]={-15,0};short start[64],end[64],screen[64];y=positions;
 wipe_scr_start=(u8*)start;wipe_scr_end=(u8*)end;wipe_scr=(u8*)screen;
 for(int i=0;i<64;i++){start[i]=(short)(1000+i);end[i]=(short)(2000+i);screen[i]=0;}
 if(wipe_doMelt(4,32,32+16))return 1;
 if(positions[0]!=32||positions[1]!=32)return 2;
 for(int row=0;row<32;row++)for(int col=0;col<2;col++)if(screen[row*2+col]!=end[col*32+row])return 3;
 if(!wipe_doMelt(4,32,1))return 4;
 if(positions[0]!=32||positions[1]!=32)return 5;
 return 0;
}
int actor_collision(void){
 mechanism_reset(2);actor_mode=1;mobj_t player=mechanism_player(),pickup={0},solid={0};mobj_t *hit=0;
 actor_items[actor_count++]=&player;player.flags|=MF_SOLID;
 pickup.flags=MF_SPECIAL;pickup.radius=16*FRACUNIT;actor_items[actor_count++]=&pickup;
 if(!nav_actor_pose(&player,0,0,&hit)||hit)return 1;
 solid.flags=MF_SOLID;solid.radius=16*FRACUNIT;solid.x=64*FRACUNIT;solid.z=1024*FRACUNIT;actor_items[actor_count++]=&solid;
 if(nav_actor_pose(&player,40*FRACUNIT,0,&hit)||hit!=&solid||nav_actor_query.hit)return 2;
 if(!nav_actor_pose(&player,32*FRACUNIT,0,0)||!nav_actor_pose(&player,64*FRACUNIT,32*FRACUNIT,0))return 3;
 player.flags|=MF_NOCLIP;if(!nav_actor_pose(&player,64*FRACUNIT,0,0))return 4;
 return 0;
}
int actor_sweep(void){
 mechanism_reset(2);actor_mode=1;mobj_t player=mechanism_player(),solid={0};mobj_t *hit=0;float fraction=2;
 solid.flags=MF_SOLID;solid.radius=16*FRACUNIT;solid.x=64*FRACUNIT;actor_items[actor_count++]=&solid;
 if(nav_actor_sweep(&player,0,0,128*FRACUNIT,0,&hit,&fraction)||hit!=&solid||fraction!=.25f||nav_actor_query.hit)return 1;
 if(!nav_actor_sweep(&player,0,32*FRACUNIT,128*FRACUNIT,32*FRACUNIT,0,0))return 2;
 if(nav_actor_sweep(&player,0,31*FRACUNIT,128*FRACUNIT,31*FRACUNIT,0,0))return 3;
 if(!nav_actor_sweep(&player,0,0,128*FRACUNIT,128*FRACUNIT,0,0))return 4;
 solid.y=64*FRACUNIT;if(nav_actor_sweep(&player,0,0,128*FRACUNIT,128*FRACUNIT,0,0))return 5;
 return 0;
}
int actor_corner_route(void){
 /* Empty-plane facade isolates the actual actor sweep/corner/search code;
  * original map lines, actor placement and movement are separate real proofs. */
 mechanism_reset(2);actor_mode=1;mobj_t player=mechanism_player(),solid={0};
 solid.flags=MF_SOLID;solid.radius=16*FRACUNIT;solid.x=64*FRACUNIT;actor_items[actor_count++]=&solid;
 if(!nav_plan(&player,128*FRACUNIT,0,123)||nav.path_count<3||nav.count>48)return 1;
 fixed_t x=player.x,y0=player.y;
 for(int i=0;i<nav.path_count;i++){NavNode *next=&nav.nodes[nav.path[i]];
  if(!nav_actor_sweep(&player,x,y0,next->x,next->y,0,0))return 2;x=next->x;y0=next->y;}
 if(x!=128*FRACUNIT||y0!=0)return 3;
 return 0;
}
int actor_portal_retry(void){
 mechanism_reset(2);actor_mode=1;mechanism_line(1,0,0,0);line_t *alternate=mechanism_line(1,0,0,0);
 alternate->v1->x=64*FRACUNIT;alternate->v1->y=64*FRACUNIT;alternate->v2->x=-64*FRACUNIT;alternate->v2->y=64*FRACUNIT;
 alternate->dx=-128*FRACUNIT;alternate->dy=0;
 mobj_t player=mechanism_player(),solid={0};solid.flags=MF_SOLID;solid.radius=16*FRACUNIT;solid.x=64*FRACUNIT;actor_items[actor_count++]=&solid;
 world_note_failed_portal(1,&player,40*FRACUNIT,0,1);
 if(!world_portal_failed(&lines[0],&sectors[0],&player))return 1;
 fixed_t x,y0;nav_line_pose(alternate,0,player.radius,&x,&y0);if(!nav_actor_pose(&player,x,y0,0))return 2;
 world_bfs(&player,0,0,0);if(world_first[1]!=2)return 3;
 solid.x=128*FRACUNIT;if(world_portal_failed(&lines[0],&sectors[0],&player))return 4;
 solid.x=64*FRACUNIT;solid.flags=0;if(world_portal_failed(&lines[0],&sectors[0],&player))return 5;
 solid.flags=MF_SOLID;actor_count=0;if(world_portal_failed(&lines[0],&sectors[0],&player))return 6;
 return 0;
}
int actor_ray_intercepts(void){
 mechanism_reset(2);mobj_t player=mechanism_player(),solid={0},pickup={0};spatial_player=&player;spatial_ray=2;
 spatial_hit=1024;intercept_t hit={FRACUNIT/16,0,{0}};hit.d.thing=&player;
 if(!spatial_trace(&hit)||spatial_hit!=1024)return 1;
 pickup.flags=MF_SPECIAL;hit.d.thing=&pickup;if(!spatial_trace(&hit)||spatial_hit!=1024)return 2;
 solid.flags=MF_SOLID;hit.d.thing=&solid;if(spatial_trace(&hit)||spatial_hit!=64)return 3;
 return 0;
}
int point_ray_body_contract(void){
 mechanism_reset(2);actor_mode=1;mobj_t player=mechanism_player(),solid={0};
 player.x=38*FRACUNIT;player.y=-38*FRACUNIT;solid.flags=MF_SOLID;solid.radius=16*FRACUNIT;
 actor_items[actor_count++]=&solid;
 /* This is an actual generated actor-corner margin: summed radii32 + gap6.
  * A vertical next segment at x38 is body-clear. Features retain point-ray
  * semantics; expanding these rays by player.radius would apply it twice. */
 if(!nav_actor_sweep(&player,player.x,player.y,player.x,80*FRACUNIT,0,0))return 1;
 int dx[5]={-1024,-724,0,724,1024},dy[5]={0,724,1024,724,0},actor[5],wall[5];
 for(int i=0;i<5;i++){spatial_ray=i;actor[i]=spatial_ray_clearance(&player,player.x+dx[i]*FRACUNIT,player.y+dy[i]*FRACUNIT);}
 if(actor[1]<52||actor[1]>55||actor[2]<48||actor[1]<24||actor[3]<24)return 2;
 float fraction=2;
 if(nav_actor_sweep(&player,player.x,player.y,player.x-724*FRACUNIT,player.y+724*FRACUNIT,0,&fraction)||1024*fraction>=24)return 3;
 /* A wall face at the same actor boundary uses the same unexpanded point
  * convention: its inward diagonal is about31, also above the24 input gate. */
 actor_count=0;vertex_t a={16*FRACUNIT,-256*FRACUNIT},b={16*FRACUNIT,256*FRACUNIT};
 line_t face={&a,&b,0,512*FRACUNIT,&sectors[0],0,ML_BLOCKING,0,{0,-1},0};
 point_lines[point_line_count++]=&face;
 for(int i=0;i<5;i++){spatial_ray=i;wall[i]=spatial_ray_clearance(&player,player.x+dx[i]*FRACUNIT,player.y+dy[i]*FRACUNIT);}
 if(wall[1]<30||wall[1]>32||wall[2]<48||wall[1]<24||wall[3]<24||point_math_error)return 4;
 return 0;
}
int production_edge_sample_budget(void){
 /* Execute actual nav_edge against an explicitly empty flat plane. Only the
  * line/height environment is a facade; the production guard is not copied. */
 mechanism_reset(2);production_plane=1;mobj_t player=mechanism_player();
 if(!nav_edge_production(&player,0,0,4096*FRACUNIT,0)||production_plane_pose_checks!=513
     ||production_plane_line_queries!=1||world_navigation_incomplete)return 1;
 production_plane_pose_checks=production_plane_line_queries=0;
 if(nav_edge_production(&player,0,0,4097*FRACUNIT,0)||production_plane_pose_checks
     ||production_plane_line_queries!=1||!world_navigation_incomplete)return 2;
 /* A known solid obstruction remains a proven rejection before the sample
  * cap, rather than being mislabeled as unexamined height/headroom work. */
 world_navigation_incomplete=0;production_plane_pose_checks=0;
 mobj_t solid={0};solid.flags=MF_SOLID;solid.radius=16*FRACUNIT;solid.x=64*FRACUNIT;actor_items[actor_count++]=&solid;
 if(nav_edge_production(&player,0,0,4097*FRACUNIT,0)||production_plane_pose_checks
     ||world_navigation_incomplete||nav_query.thing!=&solid)return 3;
 for(int i=0;i<8;i++)if(world_failed[i].line)return 4;
 return 0;
}
int candidate_query_receipt(void){
 /* The actual nav_link wall receipt precedes candidate-pose queries. Those
  * queries deliberately overwrite shared scratch with an unrelated actor;
  * none of that actor's otherwise acceptable corners may be seeded. */
 mechanism_reset(2);mobj_t player=mechanism_player(),unrelated={0};player.radius=0;
 vertex_t saved=vertexes[0];vertexes[0]=(vertex_t){100*FRACUNIT,100*FRACUNIT};
 blockers[0].v1=blockers[0].v2=&vertexes[0];
 unrelated.x=7*FRACUNIT;unrelated.y=6*FRACUNIT;candidate_probe_actor=&unrelated;
 nav.count=2;nav.nodes[0]=(NavNode){0,0};nav.nodes[1]=(NavNode){3*FRACUNIT,0};
 for(int i=0;i<NAV_EDGE_BYTES;i++)nav.tested[i]=nav.clear[i]=0;
 int edges=0,result=nav_link(&player,0,1,&edges);
 candidate_probe_actor=0;vertexes[0]=saved;nav_query.thing=0;
 if(result||edges!=1||nav.count!=2)return 1;
 return 0;
}
static int selected_manual_reference(mobj_t *player,WorldGoal *goal,u32 *id){
 fixed_t x,y0;int kind=0;if(!world_navigate(player,goal,&x,&y0,id,&kind))return 0;return kind;
}
int manual_door_wait(void){
 /* Actual world_navigate selects the original manual surface; the empty
  * actor plane isolates reference/mover state, not native door movement.
  * The independent real two-arm USE contrast proves engine actuation. */
 mechanism_reset(2);actor_mode=1;nav.valid=nav.bound=0;
 sectors[0].ceilingheight=72*FRACUNIT;sectors[1].ceilingheight=0;
 line_t *line=mechanism_line(0,1,1,0);mobj_t player=mechanism_player();player.x=32*FRACUNIT;
 WorldGoal goal={0};goal.kind=2;goal.id=goal.first=1;
 vldoor_t door={0};door.thinker.function.acp1=T_VerticalDoor;door.sector=&sectors[1];door.direction=1;door.topheight=68*FRACUNIT;
 u32 id=0;if(selected_manual_reference(&player,&goal,&id)!=1||id!=1)return 1;
 sectors[1].specialdata=&door;
 if(selected_manual_reference(&player,&goal,&id)!=7||id!=1)return 2;
 sectors[1].ceilingheight=54*FRACUNIT;
 if(selected_manual_reference(&player,&goal,&id)!=7)return 3;
 door.direction=-1;if(selected_manual_reference(&player,&goal,&id)!=1)return 4;
 door.direction=0;if(selected_manual_reference(&player,&goal,&id)!=1)return 5;
 door.direction=1;door.topheight=54*FRACUNIT;if(selected_manual_reference(&player,&goal,&id)!=1)return 6;
 door.topheight=68*FRACUNIT;sectors[0].ceilingheight=54*FRACUNIT;
 if(selected_manual_reference(&player,&goal,&id)!=1)return 7;sectors[0].ceilingheight=72*FRACUNIT;
 door.thinker.function.acp1=T_PlatRaise;if(selected_manual_reference(&player,&goal,&id)!=1)return 8;
 door.thinker.function.acp1=T_VerticalDoor;door.sector=&sectors[0];if(selected_manual_reference(&player,&goal,&id)!=1)return 9;
 door.sector=&sectors[1];player.x=96*FRACUNIT;if(selected_manual_reference(&player,&goal,&id)!=6)return 10;
 player.x=32*FRACUNIT;sectors[1].ceilingheight=56*FRACUNIT;
 if(selected_manual_reference(&player,&goal,&id)!=6||world_manual_wait(&player,line))return 11;
 sectors[1].ceilingheight=0;player.x=0;if(world_manual_wait(&player,line))return 12;
 player.x=32*FRACUNIT;player.z=64*FRACUNIT;if(world_manual_wait(&player,line))return 13;
 player.z=0;sectors[1].floorheight=25*FRACUNIT;if(world_manual_wait(&player,line))return 14;
 sectors[1].floorheight=0;line->special=62;if(world_manual_wait(&player,line))return 15;
 return 0;
}
int graph(void){
 for(int i=0;i<3;i++)blockers[i].v1=blockers[i].v2=&vertexes[i];
 mobj_t player={0,0,0,0,&sub};
 if(!nav_plan(&player,3*FRACUNIT,0,99))return 1;
 if(nav.count!=4||nav.path_count!=2||nav.nodes[nav.path[0]].x!=2*FRACUNIT||nav.path[1]!=1)return 2;
 for(int a=0;a<5;a++)for(int b=0;b<5;b++)if(calls[a][b]>1)return 3;
 return 0;
}
int directed(void){
 mobj_t player={0,0,0,0,&sub};int edges=total_calls,before=total_calls;
 nav_query.hit=&blockers[2];
 if(nav_link(&player,2,3,&edges)!=0||nav.count!=4||total_calls!=before)return 1;
 if(nav_link(&player,3,2,&edges)!=1||total_calls!=before+1)return 2;
 if(nav_link(&player,3,2,&edges)!=1||nav_link(&player,2,3,&edges)!=0||total_calls!=before+1)return 3;
 return 0;
}
int support(void){
 int slopes[7]={-128,-90,-32,0,32,90,128};vertex_t a={500*FRACUNIT,500*FRACUNIT},b;line_t line={&a,&b,0,0};
 for(int i=0;i<7;i++)for(int j=0;j<7;j++)if(i!=3||j!=3){
  line.dx=slopes[i]*FRACUNIT;line.dy=slopes[j]*FRACUNIT;b.x=a.x+line.dx;b.y=a.y+line.dy;
  for(int side=0;side<2;side++){
   int x,y;nav_line_pose(&line,side,16*FRACUNIT,&x,&y);
   long long cross=(long long)line.dx*(y-a.y)-(long long)line.dy*(x-a.x);if(cross<0)cross=-cross;
   if(P_PointOnLineSide(x,y,&line)!=side||cross<(long long)(16*FRACUNIT)*(absolute(line.dx)+absolute(line.dy)))return 1;
  }
 }return 0;
}
int crossing(void){
 vertex_t a={0,0},b={128*FRACUNIT,0};line_t line={&a,&b,128*FRACUNIT,0,&sectors[0],&sectors[1]};
 if(!nav_crossed(&line,64*FRACUNIT,-10*FRACUNIT,64*FRACUNIT,40*FRACUNIT,0))return 1;
 if(nav_crossed(&line,256*FRACUNIT,-10*FRACUNIT,256*FRACUNIT,40*FRACUNIT,0))return 2;
 if(nav_crossed(&line,64*FRACUNIT,10*FRACUNIT,64*FRACUNIT,-40*FRACUNIT,0))return 3;
 mobj_t player={256*FRACUNIT,40*FRACUNIT,0,0,&sub};nav.side=0;nav.previous_x=256*FRACUNIT;nav.previous_y=-10*FRACUNIT;
 sub.sector=&sectors[1];if(!nav_portal_done(&player,&line))return 4;
 sub.sector=&sectors[0];if(nav_portal_done(&player,&line))return 5;
 player.x=64*FRACUNIT;nav.previous_x=64*FRACUNIT;if(!nav_portal_done(&player,&line))return 6;
 return 0;
}
int life(void){
 mobj_t player={0,0,0,0,&sub};nav.valid=nav.bound=1;
 if(!nav_live(&player,0)||!nav.valid||!nav.bound)return 1;
 if(nav_live(&player,1)||nav.valid||nav.bound)return 2;
 nav.valid=nav.bound=1;if(nav_live(0,0)||nav.valid||nav.bound)return 3;
 if(!nav_live(&player,0)||nav.valid||nav.bound)return 4;
 return 0;
}
int healing(void){
 mobj_t player={0,0,16*FRACUNIT,0,&sub},stim={10*FRACUNIT,0,0,SPR_STIM,&sub},medi={20*FRACUNIT,0,0,SPR_MEDI,&sub},bonus={0,0,0,SPR_BON1,&sub};
 if(world_health_benefit(&stim,6)!=10||world_health_benefit(&medi,6)!=25||world_health_benefit(&medi,95)!=5||world_health_benefit(&bonus,6)!=0)return 1;
 WorldGoal best={0};world_depth[0]=1;world_offer_health(&best,&bonus,&player,6);if(best.kind)return 2;
 world_offer_health(&best,&stim,&player,6);world_offer_health(&best,&medi,&player,6);if(best.benefit!=25)return 3;
 world_depth[0]=20;WorldGoal far={0};world_offer_health(&far,&medi,&player,6);world_depth[0]=1;
 world_offer_health(&far,&stim,&player,6);if(far.benefit!=10)return 4;
 return 0;
}
'''
    actor_functions=('nav_clip','nav_actor_solid','nav_actor_pose_thing','nav_actor_swept_thing','nav_actor_blocks','nav_actor_pose','nav_actor_sweep')
    point_functions=('FixedDiv2','FixedDiv','P_PointOnDivlineSide','P_InterceptVector','P_MakeDivline','PIT_AddThingIntercepts','PIT_AddLineIntercepts')
    mechanism_functions=('world_line_keys','world_manual_door','world_control','world_unknown_warp','world_door_sector',
        'world_platform_walk','world_use_control','world_platform_activation','world_portal_failed','world_note_failed_portal',
        'world_traverse','world_bfs','world_offer','world_exits','world_key_color','world_charge','world_witness','world_has_witness',
        'world_first_witness','world_enqueue','world_control_source','world_control_witness','world_exit_prerequisite','nav_refresh_binding',
        'world_manual_wait','nav_surface_reference','world_navigate')
    world_types='\n'.join(re.search(r'^typedef struct[^\n]+\b'+name+r';',platform,re.M).group()
                          for name in ('WorldFailedPortal','WorldWitness','WorldKey','WorldWork'))
    replacements = {'__LABELS__':labels, '__GOAL__':goal,'__WORLD_TYPES__':world_types,
                    '__NAV_QUERY__':re.search(r'^static struct \{ mobj_t \*player,\*thing;[^\n]+\} nav_query;',platform,re.M).group(),
                    '__WORLD_CONSTANTS__':'\n'.join(re.findall(r'^#define WORLD_[^\n]+',platform,re.M)),
                    '__SEARCH__':'\n'.join(function(name) for name in ('nav_add_corners','nav_add_actor_corners','nav_link','nav_plan')),
                    '__POSE__':'\n'.join(function(name) for name in ('nav_line_pose','nav_crossed','nav_portal_done','nav_live')),
                    '__HEALTH__':'\n'.join(function(name) for name in ('world_route_cost','world_health_benefit','world_offer_health')),
                    '__SPATIAL__':'\n'.join([*(function(name,(source/'PureDOOM.h').read_text(encoding='utf-8')) for name in
                                             ('P_LineOpening','getNextSector','P_FindLowestFloorSurrounding','P_FindLowestCeilingSurrounding')),
                                           function('spatial_line_kind'),function('spatial_trace'),function('spatial_ray_clearance')]),
                    '__WIPE__':function('wipe_doMelt',(source/'PureDOOM.h').read_text(encoding='utf-8')),
                    '__ACTOR_TYPES__':re.search(r'^typedef struct[^\n]+\bNavActorQuery;',platform,re.M).group(),
                    '__ACTORS__':'\n'.join(function(name) for name in actor_functions),
                    '__PRODUCTION_EDGE__':function('nav_edge'),
                    '__POINT_INTERCEPTS__':'\n'.join(function(name,(source/'PureDOOM.h').read_text(encoding='utf-8')) for name in point_functions),
                    '__MECHANISMS__':'\n'.join(function(name) for name in mechanism_functions)}
    for token,value in replacements.items():
        fixture = fixture.replace(token,value)
    path,obj,module = scratch.path/'nav-proof.c',scratch.path/'nav-proof.o',scratch.path/'nav-proof.wasm'
    path.write_text(fixture,encoding='utf-8',newline='')
    compile_command([str(executable),'cc','-target','wasm32-freestanding','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector',
                     '-nostdlib','-c',str(path),'-o',str(obj)],source,env,scratch)
    cases = ['graph','directed','support','crossing','life','healing',
             'stairs_up','stairs_down','step_limit','headroom','drop_direction','spatial_walls',
             'platform_potential','control_modes','remote_prerequisite','remote_guards','remote_snapshot',
             'mutual_cycle','key_dependency','query_budget','pose_retry','mechanism_decoder','portal_detour_binding','wipe_bulk_finish',
             'actor_collision','actor_sweep','actor_corner_route','actor_portal_retry','actor_ray_intercepts','point_ray_body_contract',
             'production_edge_sample_budget','candidate_query_receipt','manual_door_wait']
    compile_command([str(executable),'wasm-ld',str(obj),'--no-entry',*[f'--export={case}' for case in cases],'-o',str(module)],source,env,scratch)
    script = "const fs=require('node:fs');WebAssembly.instantiate(fs.readFileSync(process.argv[1]),{}).then(({instance})=>{for(const name of JSON.parse(process.argv[2])){const code=instance.exports[name]();if(code)throw Error(name+':'+code);}console.log('PASS');}).catch(e=>{console.error(String(e));process.exitCode=1;});"
    checked = subprocess.run(['node','-e',script,str(module),json.dumps(cases)],capture_output=True,text=True,timeout=30,env=env)
    scratch.check_budget()
    if checked.returncode or checked.stdout.strip()!='PASS':
        raise RuntimeError('NAVIGATION_C_MICROPROOF_FAILED\n'+checked.stdout[-2000:]+'\n'+checked.stderr[-2000:])
    return {'status':'PASS','cases':cases,'sourceFunctions':20+len(mechanism_functions)+len(actor_functions)+len(point_functions),'workspaceBytesCap':2048,
            'limits':{'nodes':48,'freshDirectedEdges':512,'expansions':96,'queryWork':262144,
                      'effectReferenceBytesCap':8192,'failedPortalEntries':8},'gameCompletionProof':False}


def build(output: Path, *, with_kernel=False, wait_kernel_seconds=0, verify_indexed=False, present60=False, verify_files=False):
    if os.name != 'nt':
        raise RuntimeError('PINNED_WINDOWS_X64_BUILD_REQUIRED')
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        archive, compiler = scratch.path / 'zig.zip', scratch.path / 'compiler'
        print('Downloading pinned build-only compiler into owned scratch.', file=sys.stderr, flush=True)
        # The pinned79MiB original server may sustain only300KiB/s. Allow a
        # finite compiler-only transfer window without changing its hash/size,
        # scratch budget, compile bound or any runtime-test acceptance bound.
        download(ZIG_URL, archive, ZIG_SHA256, ZIG_BYTES, scratch, deadline_seconds=600)
        executable = extract_compiler(archive, compiler, scratch)
        source = scratch.path / 'source'
        source.mkdir()
        download(PUREDOOM_BASE + 'PureDOOM.h', source / 'PureDOOM.h', PUREDOOM_SHA256, 2 * 1024**2, scratch)
        header=source/'PureDOOM.h'
        header.write_text(patch_geometric_raster(header.read_text(encoding='utf-8')),encoding='utf-8',newline='')
        download(PUREDOOM_BASE + 'LICENSE', source / 'LICENSE', LICENSE_SHA256, 65536, scratch)
        elf = scratch.path / 'doom.elf'
        command = [str(executable), 'cc', '-DGG_GEOMETRIC_RASTER', '-target', 'riscv32-freestanding', '-mcpu=generic_rv32+m', '-mabi=ilp32',
                   '-O2', '-fsigned-char', '-ffreestanding', '-fno-builtin', '-fno-stack-protector', '-fno-pic', '-msmall-data-limit=0',
                   '-nostdlib', '-rtlib=compiler-rt', '-Wl,--build-id=none', '-Wl,--gc-sections', '-Wl,-T,' + str(GUEST / 'doom.ld'),
                   '-I', str(source), str(GUEST / 'doom_platform.c'), '-o', str(elf)]
        if verify_indexed:
            command.insert(2, '-DGG_VERIFY_INDEXED_PRESENT')
        if present60:
            command.insert(2, '-DGG_PRESENT60')
        env = dict(os.environ, TEMP=str(scratch.path), TMP=str(scratch.path),
                   ZIG_GLOBAL_CACHE_DIR=str(scratch.path / 'cache'), ZIG_LOCAL_CACHE_DIR=str(scratch.path / 'local-cache'))
        navigation_proof = verify_navigation(executable,source,env,scratch)
        print(f"Actual C navigation/spatial microproof passed ({len(navigation_proof['cases'])} bounded cases).",file=sys.stderr,flush=True)
        print('Compiling the pinned PureDOOM RV32IM guest.', file=sys.stderr, flush=True)
        compile_command(command, source, env, scratch)
        image, memory_end = flat_image(elf.read_bytes())
        manifest = {'schema': 'gg.geometric-guest.image.v1', 'title': 'PureDOOM RV32IM', 'isa': 'RV32IM',
                    'abi': 'gg.geometric-guest.ecall.v1', 'entry': ENTRY, 'loadAddress': ENTRY, 'ramBytes': RAM_BYTES,
                    'clockHz': 1000000, 'imageFile': 'doom.bin',
                    'tickMode': 'active-clock-35hz-present-60hz' if present60 else 'force-update-per-present',
                    'pixelFormat': 'indexed8-rgb24',
                    'rasterABI': 'gg.geometric-raster.v1',
                    'imageBytes': len(image), 'memoryImageEnd': memory_end, 'sha256': hashlib.sha256(image).hexdigest(),
                    'assetName': 'doom1.wad', 'assetBytes': WAD_BYTES, 'assetSha256': WAD_SHA256,
                    'assetSource': PUREDOOM_BASE + 'doom1.wad', 'wadIncluded': False, 'upstream': PUREDOOM_BASE,
                    'upstreamCommit': PUREDOOM_COMMIT, 'compiler': 'Zig ' + ZIG_VERSION, 'signedChar': True,
                    'platformSourceSha256': hashlib.sha256((GUEST/'doom_platform.c').read_bytes()).hexdigest(),
                    'observation': {'schema':'gg.guest-doom.observation.v4','transport':'console-line',
                                    'prefix':'GG_DOOM_OBS:','maximumBytes':768},
                    'licenseFile': 'PureDOOM-LICENSE.txt'}
        if present60:
            manifest.update(logicHz=35,presentationHz=60,clockService=11)
        manifest.update(fileSystem={'schema':'gg.guest-doom.files.v1','base':0xE00000,'bytes':0x200000,
                                    'slots':6,'maxFileBytes':0x2c000,'commitService':12})
        if not with_kernel:
            # Rebuilding only the guest must retain its binding to the existing
            # independently verified kernel. No compiler/kernel replacement.
            kernel_path, kernel_info = output/'geometry_cpu.wasm', output/'geometry_cpu.json'
            if kernel_path.is_file() and kernel_info.is_file():
                kernel_bytes=kernel_path.read_bytes()
                kernel_description=json.loads(kernel_info.read_text(encoding='utf-8'))
                if (len(kernel_bytes)!=kernel_description['bytes']
                    or hashlib.sha256(kernel_bytes).hexdigest()!=kernel_description['sha256']
                    or hashlib.sha256((GUEST/'geometry_cpu.c').read_bytes()).hexdigest()!=kernel_description['sourceSha256']):
                    raise RuntimeError('EXISTING_COORDINATE_KERNEL_UNVERIFIED')
                manifest.update(kernelFile='geometry_cpu.wasm',kernelBytes=len(kernel_bytes),kernelSha256=kernel_description['sha256'])
        # Output is an explicit build artifact, never a user's model/checkpoint.
        for name, data in [('doom.bin', image), ('doom.json', (json.dumps(manifest, indent=2) + '\n').encode()),
                           ('PureDOOM-LICENSE.txt', (source / 'LICENSE').read_bytes())]:
            (output / name).write_bytes(data)
        print('Verified Doom guest output is ready.', file=sys.stderr, flush=True)
        kernel_manifest = None
        if with_kernel:
            kernel_source=GUEST/'geometry_cpu.c'
            wait_deadline=time.monotonic()+wait_kernel_seconds
            if not kernel_source.is_file() and wait_kernel_seconds:
                print('Waiting within the explicit build bound for the coordinate CPU source.', file=sys.stderr, flush=True)
            while not kernel_source.is_file() and time.monotonic()<wait_deadline:
                scratch.check_budget()
                time.sleep(2)
            if not kernel_source.is_file():
                raise RuntimeError('COORDINATE_KERNEL_SOURCE_MISSING')
            kernel=scratch.path/'geometry_cpu.wasm'
            kernel_object=scratch.path/'geometry_cpu.o'
            kernel_digest=hashlib.sha256(kernel_source.read_bytes()).hexdigest()
            kernel_command=[str(executable),'cc','-target','wasm32-freestanding','-O3','-ffreestanding','-fno-builtin',
                            '-fno-fast-math','-ffp-contract=off','-fno-math-errno','-fno-stack-protector','-nostdlib',
                            '-c',str(kernel_source),'-o',str(kernel_object)]
            # Use pinned Zig's genuine wasm-ld dispatch. Its cc frontend has
            # a narrower -Wl parser and does not admit --export-all.
            kernel_link=[str(executable),'wasm-ld',str(kernel_object),'--no-entry','--export-all','--export-memory',
                         '--initial-memory='+str(KERNEL_INITIAL_MEMORY_BYTES),'--max-memory=134217728','--stack-first','-z','stack-size=1048576',
                         '-o',str(kernel)]
            print('Compiling the coordinate CPU kernel without fast math or floating contraction.', file=sys.stderr, flush=True)
            compile_command(kernel_command,source,env,scratch)
            compile_command(kernel_link,source,env,scratch)
            if hashlib.sha256(kernel_source.read_bytes()).hexdigest()!=kernel_digest:
                raise RuntimeError('COORDINATE_KERNEL_SOURCE_CHANGED_DURING_BUILD')
            kernel_bytes=kernel.read_bytes()
            if not 8<=len(kernel_bytes)<=1024*1024 or kernel_bytes[:8]!=b'\0asm\x01\0\0\0':
                raise RuntimeError('COORDINATE_KERNEL_WASM_INVALID')
            kernel_manifest={'schema':'gg.geometric-cpu.kernel.v1','sourceFile':'geometry_cpu.c','sourceSha256':kernel_digest,
                             'file':'geometry_cpu.wasm','sha256':hashlib.sha256(kernel_bytes).hexdigest(),'bytes':len(kernel_bytes),
                             'compiler':'Zig '+ZIG_VERSION,'initialMemoryBytes':KERNEL_INITIAL_MEMORY_BYTES,'maxMemoryBytes':134217728,
                             'fastMath':False,'floatingContract':'off','mathErrno':False}
            (output/'geometry_cpu.wasm').write_bytes(kernel_bytes)
            (output/'geometry_cpu.json').write_text(json.dumps(kernel_manifest,indent=2)+'\n',encoding='utf-8')
            manifest.update(kernelFile='geometry_cpu.wasm',kernelBytes=len(kernel_bytes),kernelSha256=kernel_manifest['sha256'])
            (output/'doom.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        if verify_files:
            proof_elf=scratch.path/'doom-files-proof.elf'
            proof_command=[*command];proof_command.insert(2,'-DGG_VERIFY_FILES');proof_command[-1]=str(proof_elf)
            print('Compiling the original-engine save/load/reopen proof in owned scratch.',file=sys.stderr,flush=True)
            compile_command(proof_command,source,env,scratch)
            proof_image,proof_end=flat_image(proof_elf.read_bytes())
            proof_manifest={**manifest,'imageFile':'doom-files-proof.bin','imageBytes':len(proof_image),
                            'memoryImageEnd':proof_end,'sha256':hashlib.sha256(proof_image).hexdigest()}
            (output/'doom-files-proof.bin').write_bytes(proof_image)
            (output/'doom-files-proof.json').write_text(json.dumps(proof_manifest,indent=2)+'\n',encoding='utf-8')
        reclaimed = scratch.check_budget()['artifact_bytes']
    if scratch.path.exists():
        raise RuntimeError('BUILD_SCRATCH_NOT_CLEANED')
    return {'status': 'PASS', 'imageBytes': len(image), 'memoryImageEnd': memory_end, 'ramBytes': RAM_BYTES,
            'entry': ENTRY, 'output': str(output), 'ownedScratchCleaned': True,
            'ownedScratchBytesReclaimed': reclaimed, 'elapsedSeconds': round(time.monotonic() - began, 3), 'wadIncluded': False,
            'coordinateKernelBytes':kernel_manifest['bytes'] if kernel_manifest else None,'navigationProof':navigation_proof}


def install_shareware():
    """Explicit active game-asset installation, separate from model storage."""
    from backend.application_paths import STATE_ROOT
    assets = STATE_ROOT / 'geometric-guest-assets'
    assets.mkdir(parents=True, exist_ok=True)
    assets = assets.resolve()
    target = assets / 'doom1.wad'
    if target.exists():
        if not target.is_file() or target.stat().st_size != WAD_BYTES or hashlib.sha256(target.read_bytes()).hexdigest() != WAD_SHA256:
            raise RuntimeError('EXISTING_DOOM_ASSET_DIFFERS')
        return {'status': 'PASS', 'installed': False, 'assetBytes': WAD_BYTES, 'assetPath': str(target)}
    with ArtifactBudget(assets) as scratch:
        staged = scratch.path / 'doom1.wad'
        download(PUREDOOM_BASE + 'doom1.wad', staged, WAD_SHA256, WAD_BYTES, scratch)
        if staged.stat().st_size != WAD_BYTES or staged.read_bytes()[:4] != b'IWAD':
            raise RuntimeError('SHAREWARE_IWAD_INVALID')
        # Another process cannot silently replace an asset selected meanwhile.
        if target.exists():
            raise RuntimeError('DOOM_ASSET_APPEARED_DURING_INSTALL')
        staged.replace(target)
    return {'status': 'PASS', 'installed': True, 'assetBytes': WAD_BYTES, 'assetPath': str(target), 'ownedScratchCleaned': not scratch.path.exists()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=GUEST)
    parser.add_argument('--install-shareware', action='store_true', help='Explicitly install the verified active doom1.wad game asset.')
    parser.add_argument('--asset-only', action='store_true', help='Install/verify the asset without downloading a compiler or rebuilding.')
    parser.add_argument('--with-kernel',action='store_true',help='Compile the coordinate CPU WASM kernel in the same owned compiler session.')
    parser.add_argument('--wait-kernel-seconds',type=int,default=0,help='Development-only finite wait (0..1200) for the kernel source to arrive.')
    parser.add_argument('--present60',action='store_true',help='Opt-in prototype: guest-owned35Hz simulation clock and60Hz presentation steps; physical pacing remains the caller\'s responsibility.')
    args = parser.parse_args()
    if args.asset_only and not args.install_shareware:
        parser.error('--asset-only requires --install-shareware')
    if not 0<=args.wait_kernel_seconds<=1200 or args.wait_kernel_seconds and not args.with_kernel or args.asset_only and args.with_kernel:
        parser.error('Kernel build/wait options are inconsistent')
    if args.asset_only and args.present60:
        parser.error('--present60 requires a guest build')
    result = {'status': 'PASS'} if args.asset_only else build(args.output,with_kernel=args.with_kernel,wait_kernel_seconds=args.wait_kernel_seconds,present60=args.present60)
    if args.install_shareware:
        result['asset'] = install_shareware()
    print(json.dumps(result))


if __name__ == '__main__':
    main()
