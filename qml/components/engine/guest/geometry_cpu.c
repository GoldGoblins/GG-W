/* Coordinate-authoritative RV32IM execution kernel, freestanding wasm32.
 *
 * Architectural values live in primary[] or sparse XYZ pages at every host
 * boundary. One atomic bounded run composes register/control transitions using
 * invocation-local operands, then commits their exact coordinate endpoint.
 * No decoded register bank or RAM observation survives run(). Small exact-tag
 * instruction/data observation tables are local to that invocation; every
 * run-owned RAM write immediately verifies XYZ, refreshes the data observation
 * and invalidates the instruction observation. A raster operation
 * may reuse provably read-only source words and compose writes to one
 * destination word. Other scalars describe immutable pose, allocation metadata
 * or the current host-I/O boundary.
 * A fatal result invalidates this private instance: callers must not adopt it.
 *
 * Build without fast-math or FP contraction. f64 operations and explicit f32
 * world/local projections follow the JS observation order. Radial projection
 * can differ by one Float32 ULP from Math.hypot; logical words are checked on
 * every write and independently admitted by the JS/native checkpoint readers.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int i32;
typedef unsigned long long u64;
typedef long long i64;
#define API __attribute__((visibility("default")))
#define MAX_RAM (16u*1024u*1024u)
#define PAGE_BYTES 4096u
#define PAGE_WORDS 1024u
#define PAGE_FLOATS 3072u
#define MAX_PAGES 4096u
#define IO_BYTES (1024u*1024u)
#define MAX_COUNT 0xffffffffffffull

static float primary[8192u*3u],centers[27],frames[81];
static double inverse[81];
/* Pose-only interval metadata. These are bounds, never decoded machine data. */
static double primary_margin[9],page_margin[9];
static i32 strict_decode;
/* Sparse physical backing for the fixed architectural RAM address space.
 * Offsets retain allocation metadata only, never decoded machine values. */
static u32 page_offsets[MAX_PAGES],heap_used;
extern u8 __heap_base;
static u8 present[MAX_PAGES],dirty[MAX_PAGES],io[IO_BYTES];
static u32 event_args[8],errors[4];
static u32 ram_size,points_per_cloud,neural_words,clock_hz,asset_size;
static i32 fatal,pending_asset,configured;
static u64 attempted_work;
static u64 slice_pixels;
static const double EPS=0x1p-52,U32_ERROR=0x1p-24,TINY=0x1p-150;

/* Compilers may lower structure/array copies to these freestanding routines.
 * Volatile destinations keep their own bodies from becoming recursive calls. */
void *memcpy(void *destination,const void *source,u32 length){
    volatile u8 *d=(volatile u8 *)destination;const u8 *s=(const u8 *)source;
    for(u32 i=0;i<length;i++)d[i]=s[i];return destination;
}
void *memset(void *destination,i32 value,u32 length){
    volatile u8 *d=(volatile u8 *)destination;
    for(u32 i=0;i<length;i++)d[i]=(u8)value;return destination;
}
static double absolute(double value){return value<0?-value:value;}
static double maximum(double a,double b){return a>b?a:b;}
static double max3(double a,double b,double c){return maximum(a,maximum(b,c));}
static i32 fail(i32 code,u32 word,u32 axis){
    if(!fatal){fatal=code;errors[0]=(u32)-code;errors[1]=word;errors[2]=axis;}
    return fatal;
}
static u32 mix(u32 value){value^=value>>16;value*=0x7feb352du;value^=value>>15;value*=0x846ca68bu;value^=value>>16;return value;}
static u32 primary_salt(u32 point,u32 axis){return mix((point*3u+axis+1u)*0x9e3779b1u)&4095u;}
static u32 page_salt(u32 word,u32 axis){return mix(word+(axis+1u)*0x9e3779b1u)&(axis==2?1023u:2047u);}

static void observed(const float *position,u32 cloud,double *local,double *uncertainty,i32 radial){
    u32 p=cloud*3u,f=cloud*9u;double world[3];
    for(u32 axis=0;axis<3;axis++){
        /* Explicit Float32 world observation, including its rounding. */
        float value=(float)((double)centers[p+axis]+(double)frames[f+axis]*position[0]
                    +(double)frames[f+3u+axis]*position[1]+(double)frames[f+6u+axis]*position[2]);
        world[axis]=value;
        if(!(absolute(world[axis])<=10.0)){fail(-2,cloud,axis);return;}
    }
    double mw=max3(absolute(world[0]),absolute(world[1]),absolute(world[2]));
    double mc=max3(absolute(centers[p]),absolute(centers[p+1]),absolute(centers[p+2]));
    for(u32 axis=0;axis<3;axis++){
        double value=0.0,error=0.0;
        for(u32 d=0;d<3;d++){
            double coefficient=inverse[f+axis*3u+d];
            value+=coefficient*(world[d]-(double)centers[p+d]);
            double common=radial?1.0+maximum(mw,mc):1.0+mw+mc;
            error+=absolute(coefficient)*(U32_ERROR*absolute(world[d])+TINY+128.0*EPS*common);
        }
        local[axis]=value;uncertainty[axis]=error;
    }
    double ml=max3(absolute(local[0]),absolute(local[1]),absolute(local[2]));
    for(u32 axis=0;axis<3;axis++)uncertainty[axis]+=256.0*EPS*(1.0+mw+mc+(radial?ml:absolute(local[axis])));
}
static void primary_decode_strict(const float *position,u32 point,u32 *fields){
    double local[3],error[3];observed(position,point%9u,local,error,1);if(fatal)return;
    double radius=__builtin_sqrt(local[0]*local[0]+local[1]*local[1]+local[2]*local[2]);
    double largest=max3(absolute(local[0]),absolute(local[1]),absolute(local[2])),cube[3];
    for(u32 axis=0;axis<3;axis++)cube[axis]=largest?local[axis]*radius/largest:0.0;
    double bound=5.196152422706632*max3(error[0],error[1],error[2])
                +128.0*EPS*(1.0+max3(absolute(cube[0]),absolute(cube[1]),absolute(cube[2])));
    for(u32 axis=0;axis<3;axis++){
        double value=cube[axis],q=__builtin_floor((value+1.0)*2048.0);
        if(!(q>=0.0&&q<4096.0)){fail(-2,point,axis);return;}
        double low=q/2048.0-1.0,high=(q+1.0)/2048.0-1.0;
        double distance=maximum(0.0,(value-low)<(high-value)?value-low:high-value);
        if(!(distance>=4.0*bound)){fail(-4,point,axis);return;}
        fields[axis]=((u32)q-primary_salt(point,axis))&4095u;
    }
}
static void primary_decode(const float *position,u32 point,u32 *fields){
    double margin=primary_margin[point%9u];
    if(!strict_decode&&margin>0.0){
        double x=position[0],y=position[1],z=position[2];
        double radius=__builtin_sqrt(x*x+y*y+z*z),largest=max3(absolute(x),absolute(y),absolute(z));
        if(radius<=1.01){
            double scale=largest?radius/largest:0.0;
            for(u32 axis=0;axis<3;axis++){
                double value=(double)position[axis]*scale,q=__builtin_floor((value+1.0)*2048.0);
                if(!(q>=0.0&&q<4096.0))goto fallback;
                double low=q/2048.0-1.0,high=(q+1.0)/2048.0-1.0;
                if(!(value-low>=margin&&high-value>=margin))goto fallback;
                fields[axis]=((u32)q-primary_salt(point,axis))&4095u;
            }
            return;
        }
    }
fallback:
    primary_decode_strict(position,point,fields);
}
static float *primary_position(u32 point){return primary+((point%9u)*points_per_cloud+point/9u)*3u;}
static void primary_encode(const u32 *fields,u32 point,float *position){
    double cube[3];for(u32 axis=0;axis<3;axis++)cube[axis]=(2.0*((fields[axis]+primary_salt(point,axis))&4095u)+1.0)/4096.0-1.0;
    double radius=__builtin_sqrt(cube[0]*cube[0]+cube[1]*cube[1]+cube[2]*cube[2]);
    double largest=max3(absolute(cube[0]),absolute(cube[1]),absolute(cube[2]));
    for(u32 axis=0;axis<3;axis++)position[axis]=(float)(radius?cube[axis]*largest/radius:0.0);
}
/* Decode a contiguous architectural value in one transaction. A 32/48-bit
 * value may share36-bit points; observing each point once avoids decoding
 * the same radial position two or three times for adjacent16-bit limbs. */
static u64 primary_value(u32 index,u32 bits){
    if(index+bits/16u>neural_words+200u){fail(-3,index,0);return 0;}
    u32 cursor=index*16u,written=0,value=0,previous=0xffffffffu,fields[3];
    u64 result=0;
    while(written<bits){
        u32 point=cursor/36u,axis=(cursor%36u)/12u,shift=cursor%12u,take=12u-shift;
        if(take>bits-written)take=bits-written;
        if(point!=previous){primary_decode(primary_position(point),point,fields);previous=point;if(fatal)return 0;}
        value=(fields[axis]>>shift)&((1u<<take)-1u);
        result|=(u64)value<<written;written+=take;cursor+=take;
    }
    return result;
}
static void primary_store_points(u32 index,u64 value,u32 bits,u32 force_points){
    if(fatal)return;if(index+bits/16u>neural_words+200u||(value>>bits)){fail(-3,index,0);return;}
    u32 cursor=index*16u,first=cursor/36u,last=(cursor+bits-1u)/36u,fields[3][3],old[3][3];
    float staged[3][3];u8 changed[3]={0,0,0};
    for(u32 point=first;point<=last;point++){
        primary_decode(primary_position(point),point,fields[point-first]);if(fatal)return;
        for(u32 axis=0;axis<3;axis++)old[point-first][axis]=fields[point-first][axis];
    }
    for(u32 written=0;written<bits;){
        u32 point=cursor/36u,axis=(cursor%36u)/12u,shift=cursor%12u,take=12u-shift;
        if(take>bits-written)take=bits-written;u32 mask=((1u<<take)-1u)<<shift;
        fields[point-first][axis]=(fields[point-first][axis]&~mask)|(((u32)(value>>written)&((1u<<take)-1u))<<shift);
        written+=take;cursor+=take;
    }
    for(u32 point=first;point<=last;point++){
        u32 at=point-first;
        changed[at]=((force_points>>at)&1u)||fields[at][0]!=old[at][0]||fields[at][1]!=old[at][1]||fields[at][2]!=old[at][2];
        if(changed[at]){
            u32 check[3];primary_encode(fields[at],point,staged[at]);primary_decode(staged[at],point,check);if(fatal)return;
            for(u32 axis=0;axis<3;axis++)if(check[axis]!=fields[at][axis]){fail(-5,point,axis);return;}
        }
    }
    /* Verify every changed point's complete36bits before any is published. */
    for(u32 point=first;point<=last;point++)if(changed[point-first]){
        float *to=primary_position(point);for(u32 axis=0;axis<3;axis++)to[axis]=staged[point-first][axis];
    }
}
static void primary_store(u32 index,u64 value,u32 bits){primary_store_points(index,value,bits,0u);}
static u32 p16(u32 index){return (u32)primary_value(index,16u);}
static void put16(u32 index,u32 value){primary_store(index,value,16u);}
static u32 p32(u32 index){return (u32)primary_value(index,32u);}
static void put32(u32 index,u32 value){primary_store(index,value,32u);}
static u64 retired(void){return primary_value(neural_words+69u,48u);}
/* A bounded run is one private composed transition: no host callback observes
 * its intermediate registers or controls. Lazily read register operands are
 * forwarded only within this invocation. Instruction/scalar-load observations
 * stay coherent with every exact-word write; first reads always use XYZ.
 * Raster accounting is composed only within this invocation and committed
 * before every nonfatal host boundary.
 * Every touched register/control point is committed before a nonfatal return,
 * including out-and-back writes which normalize a noisy initial coordinate.
 */
typedef struct {
    u32 pc,pc_points;
    u32 register_values[32],register_valid,register_dirty,register_points;
    u32 instruction_words[256],instruction_tags[256];
    u32 data_words[256],data_tags[256];
    u32 pixel_points,call_points;
    u64 count,initial_count;
    u64 pixels,initial_pixels,calls,initial_calls;
    u8 count_loaded,trap_checked,raster_loaded;
} RunControl;
static u32 changed_value_points(u32 word,u32 before,u32 after){
    u32 delta=before^after,first=36u-(word*16u)%36u;
    if(first>=32u)return delta?1u:0u;
    return (delta&((1u<<first)-1u)?1u:0u)|((delta>>first)?2u:0u);
}
static u32 run_reg(RunControl *control,u32 index){
    if(!index)return 0;
    u32 bit=1u<<index;
    if(!(control->register_valid&bit)){
        u32 value=p32(neural_words+index*2u);if(fatal)return 0;
        control->register_values[index]=value;control->register_valid|=bit;
    }
    return control->register_values[index];
}
static void set_run_reg(RunControl *control,u32 index,u32 value){
    if(!index)return;
    u32 previous=run_reg(control,index);if(fatal)return;
    if(previous!=value){
        u32 word=neural_words+index*2u,shift=(word*16u)/36u-(neural_words*16u)/36u;
        control->register_points|=changed_value_points(word,previous,value)<<shift;
        control->register_values[index]=value;control->register_dirty|=1u<<index;
    }
}
static u32 changed_counter_points(u32 word,u64 before,u64 after){
    u32 cursor=word*16u,remaining=48u,shift=0u,point=0u,result=0u;
    while(remaining){
        u32 take=36u-cursor%36u;if(take>remaining)take=remaining;
        /* Monotonic retirement also catches a low segment that changed and
         * returned to its original value after carrying into a higher one. */
        if((before>>shift)!=(after>>shift))result|=1u<<point;
        shift+=take;cursor+=take;remaining-=take;point++;
    }
    return result;
}
static u32 counter_delta_points(u32 word,u64 before,u64 after){
    u32 cursor=word*16u,remaining=48u,shift=0u,point=0u,result=0u;u64 delta=before^after;
    while(remaining){
        u32 take=36u-cursor%36u;if(take>remaining)take=remaining;
        if((delta>>shift)&((1ull<<take)-1ull))result|=1u<<point;
        shift+=take;cursor+=take;remaining-=take;point++;
    }
    return result;
}
static void finish_raster_counters(RunControl *control){
    if(fatal||!control->raster_loaded)return;
    /* Pixel and command counters can share a36-bit point with each other or
     * neighboring device words. Merge freshly observed neighbors in the same
     * pixel-then-call order as literal raster commands. Per-command XOR masks
     * normalize exactly touched points, even when low bits return home;
     * a multi-pixel jump must not normalize unchanged low fragments. */
    if(control->pixels!=control->initial_pixels){
        u32 word=neural_words+154u;
        primary_store_points(word,control->pixels,48u,control->pixel_points);
    }
    if(fatal)return;
    if(control->calls!=control->initial_calls){
        u32 word=neural_words+157u;
        primary_store_points(word,control->calls,48u,control->call_points);
    }
}
static i32 finish_control(RunControl *control,i32 reason){
    if(fatal)return fatal;
    /* A noisy but valid source point is normalized by an intermediate write
     * even if its final word returns to its starting value. Preserve exactly
     * those touched points, merging fresh neighboring register/device bits. */
    for(u32 index=1;index<32u;index++)if(control->register_dirty&(1u<<index)){
        u32 word=neural_words+index*2u,shift=(word*16u)/36u-(neural_words*16u)/36u;
        primary_store_points(word,control->register_values[index],32u,(control->register_points>>shift)&3u);
        if(fatal)return fatal;
    }
    if(control->pc_points)primary_store_points(neural_words+64u,control->pc,32u,control->pc_points);
    if(control->count_loaded&&control->count!=control->initial_count){
        u32 points=changed_counter_points(neural_words+69u,control->initial_count,control->count);
        primary_store_points(neural_words+69u,control->count,48u,points);
    }
    finish_raster_counters(control);
    return fatal?fatal:reason;
}
static u32 reg(u32 index){return index?p32(neural_words+index*2u):0u;}
static void set_reg(u32 index,u32 value){if(index)put32(neural_words+index*2u,value);}
static u32 device(u32 index){return p16(neural_words+72u+index);}
static u32 device32(u32 index){return p32(neural_words+72u+index);}
static void set_device(u32 index,u32 value){put16(neural_words+72u+index,value);}
static void set_device32(u32 index,u32 value){put32(neural_words+72u+index,value);}
static u64 device48(u32 index){return primary_value(neural_words+72u+index,48u);}
static void set_device48(u32 index,u64 value){primary_store(neural_words+72u+index,value,48u);}

static void page_encode(u32 value,u32 word,float *position){
    for(u32 axis=0;axis<3;axis++){
        u32 bits=axis==2?10u:11u,width=1u<<bits,shift=axis==2?22u:axis*11u;
        u32 q=(((value>>shift)&(width-1u))+page_salt(word,axis))&(width-1u);
        position[axis]=(float)(((double)q+0.5)/(double)width-0.5);
    }
}
static u32 page_decode_strict(const float *position,u32 word){
    for(u32 axis=0;axis<3;axis++)if(!(position[axis]>-0.5f&&position[axis]<0.5f)){fail(-2,word,axis);return 0;}
    double local[3],error[3];observed(position,word%9u,local,error,0);if(fatal)return 0;u32 result=0;
    for(u32 axis=0;axis<3;axis++){
        u32 width=axis==2?1024u:2048u,shift=axis==2?22u:axis*11u;
        double q=__builtin_floor((local[axis]+0.5)*width);
        if(!(q>=0.0&&q<width)){fail(-2,word,axis);return 0;}
        double low=q/width-0.5,high=(q+1.0)/width-0.5;
        double distance=(local[axis]-low)<(high-local[axis])?local[axis]-low:high-local[axis];
        if(!(distance>=4.0*error[axis])){fail(-4,word,axis);return 0;}
        result|=(((u32)q-page_salt(word,axis))&(width-1u))<<shift;
    }
    return result;
}
static u32 page_decode(const float *position,u32 word){
    double margin=page_margin[word%9u];
    if(!strict_decode&&margin>0.0){
        u32 result=0;
        for(u32 axis=0;axis<3;axis++){
            u32 width=axis==2?1024u:2048u,shift=axis==2?22u:axis*11u;
            double value=position[axis],q=__builtin_floor((value+0.5)*width);
            if(!(q>=0.0&&q<width))goto fallback;
            double low=q/width-0.5,high=(q+1.0)/width-0.5;
            if(!(value-low>=margin&&high-value>=margin))goto fallback;
            result|=(((u32)q-page_salt(word,axis))&(width-1u))<<shift;
        }
        return result;
    }
fallback:
    return page_decode_strict(position,word);
}
static i32 inside(u32 address,u32 length){return length<=ram_size&&address<=ram_size-length;}
static float *page_storage(u32 page){
    if(!page_offsets[page]){
        if(!heap_used)heap_used=((u32)(unsigned long)&__heap_base+15u)&~15u;
        u32 start=heap_used,end=start+PAGE_FLOATS*4u;
        if(end<start||end>128u*1024u*1024u){fail(-9,page,0);return (float *)0;}
        u32 available=__builtin_wasm_memory_size(0)*65536u;
        if(end>available&&__builtin_wasm_memory_grow(0,(end-available+65535u)/65536u)==(u32)-1){fail(-9,page,0);return (float *)0;}
        page_offsets[page]=start;heap_used=end;
    }
    return (float *)(unsigned long)page_offsets[page];
}
static u32 ram_word(u32 word){
    u32 page=word/PAGE_WORDS,offset=word%PAGE_WORDS;
    if(page>=ram_size/PAGE_BYTES){fail(-3,word,0);return 0;}
    if(present[page])return page_decode(page_storage(page)+offset*3u,word);
    float position[3];page_encode(0,word,position);return page_decode(position,word);
}
static void allocate_page(u32 page){
    if(present[page])return;
    float *coordinates=page_storage(page);if(fatal)return;
    for(u32 offset=0;offset<PAGE_WORDS;offset++)page_encode(0,page*PAGE_WORDS+offset,coordinates+offset*3u);
    present[page]=1;dirty[page]=1;
}
static void ram_put_word(u32 word,u32 value){
    if(fatal)return;u32 page=word/PAGE_WORDS;
    if(page>=ram_size/PAGE_BYTES){fail(-3,word,0);return;}
    float position[3];page_encode(value,word,position);u32 observed_value=page_decode(position,word);
    if(fatal)return;if(observed_value!=value){fail(-5,word,0);return;}
    if(!present[page]&&!value)return;allocate_page(page);if(fatal)return;
    float *to=page_storage(page)+(word%PAGE_WORDS)*3u;
    for(u32 axis=0;axis<3;axis++)to[axis]=position[axis];dirty[page]=1;
}
static u32 ram_value(u32 address,u32 width){
    u32 shift=(address&3u)*8u;u64 value=ram_word(address/4u);if(fatal)return 0;
    if(shift+width*8u>32u)value|=(u64)ram_word(address/4u+1u)<<32;
    value>>=shift;return width==4u?(u32)value:(u32)value&((1u<<(width*8u))-1u);
}
static void ram_store(u32 address,u32 width,u32 value){
    if(width==4u&&!(address&3u)){ram_put_word(address/4u,value);return;}
    u32 first=address/4u,last=(address+width-1u)/4u,old[2];
    old[0]=ram_word(first);if(last!=first)old[1]=ram_word(last);if(fatal)return;
    for(u32 i=0;i<width;i++){
        u32 at=address+i,index=at/4u-first,shift=(at&3u)*8u;
        old[index]=(old[index]&~(255u<<shift))|(((value>>(i*8u))&255u)<<shift);
    }
    ram_put_word(first,old[0]);if(last!=first)ram_put_word(last,old[1]);
}
static u32 run_instruction(RunControl *control,u32 word){
    u32 slot=word&255u;
    if(control->instruction_tags[slot]==word)return control->instruction_words[slot];
    u32 value=ram_word(word);if(fatal)return 0;
    control->instruction_words[slot]=value;control->instruction_tags[slot]=word;
    return value;
}
static u32 run_data_word(RunControl *control,u32 word){
    u32 slot=word&255u;
    if(control->data_tags[slot]==word)return control->data_words[slot];
    u32 value=ram_word(word);if(fatal)return 0;
    control->data_words[slot]=value;control->data_tags[slot]=word;
    return value;
}
static u32 run_data_value(RunControl *control,u32 address,u32 width){
    u32 shift=(address&3u)*8u;u64 value=run_data_word(control,address/4u);if(fatal)return 0;
    if(shift+width*8u>32u)value|=(u64)run_data_word(control,address/4u+1u)<<32;
    value>>=shift;return width==4u?(u32)value:(u32)value&((1u<<(width*8u))-1u);
}
static void run_put_word(RunControl *control,u32 word,u32 value){
    u32 slot=word&255u;
    if(control->instruction_tags[slot]==word)control->instruction_tags[slot]=0xffffffffu;
    ram_put_word(word,value);if(fatal)return;
    control->data_words[slot]=value;control->data_tags[slot]=word;
}
static void run_ram_store(RunControl *control,u32 address,u32 width,u32 value){
    /* Every store still immediately publishes verified XYZ. Reuse an already
     * observed current word only for its partial-write merge; retain aligned
     * 32-bit stores' original no-old-read behavior. Host write_bytes operates
     * between calls, after both invocation-local observation tables are gone. */
    if(width==4u&&!(address&3u)){run_put_word(control,address/4u,value);return;}
    u32 first=address/4u,last=(address+width-1u)/4u,old[2];
    old[0]=run_data_word(control,first);if(last!=first)old[1]=run_data_word(control,last);if(fatal)return;
    for(u32 i=0;i<width;i++){
        u32 at=address+i,index=at/4u-first,shift=(at&3u)*8u;
        old[index]=(old[index]&~(255u<<shift))|(((value>>(i*8u))&255u)<<shift);
    }
    run_put_word(control,first,old[0]);if(last!=first)run_put_word(control,last,old[1]);
}

/* Bounded virtual raster device. Descriptors, texels, colormaps and output
 * remain in the same XYZ RAM. A destination range disjoint from source/map
 * permits invocation-local source-word observations and one destination-word
 * accumulator. Otherwise literal byte-order execution preserves every alias.
 * Device82..84 counts pixels and85..87 counts commands, independently of
 * architectural retirement (one ECALL instruction per successful command).
 */
static i32 run_reject(RunControl *control,i32 code,u32 service,u32 detail){
    // Predictable request failures preserve prior completed raster-counter
    // writes without committing the run's unrelated deferred registers/PC.
    finish_raster_counters(control);return fatal?fatal:fail(code,service,detail);
}
static i32 run_clock_enabled(RunControl *control){
    u32 enabled=device(91u);if(fatal)return fatal;
    return enabled<=1u?(i32)enabled:run_reject(control,-7,91u,0);
}
static i32 raster(RunControl *control,u32 service,u32 descriptor){
    u32 fields=service==9u?6u:8u,args[8];
    if(!inside(descriptor,fields*4u))return run_reject(control,-7,service,0);
    for(u32 i=0;i<fields;i++){args[i]=ram_value(descriptor+i*4u,4u);if(fatal)return fatal;}
    u32 destination=args[0],count=args[1],source=args[2],map=args[3];
    if(count>(service==9u?200u:320u))return run_reject(control,-7,service,1);
    if(!control->raster_loaded){
        u64 pixels=device48(82u),calls=device48(85u);if(fatal)return fatal;
        control->pixels=control->initial_pixels=pixels;
        control->calls=control->initial_calls=calls;control->raster_loaded=1;
    }
    u64 pixels=control->pixels,calls=control->calls;
    if(pixels>MAX_COUNT-(u64)count||calls==MAX_COUNT)return run_reject(control,-6,service,0);
    if(count){
        u32 length=service==9u?(count-1u)*320u+1u:count;
        if(!inside(destination,length)||!inside(source,service==9u?128u:4096u)||!inside(map,256u))return run_reject(control,-7,service,2);
        u32 source_length=service==9u?128u:4096u,
            independent=(destination+length<=source||source+source_length<=destination)
                       &&(destination+length<=map||map+256u<=destination);
        u32 source_word=0xffffffffu,source_value=0,map_word=0xffffffffu,map_value=0,
            pending_word=0xffffffffu,pending_value=0;
        u32 x=args[4],y=args[5];
        for(u32 i=0;i<count;i++){
            u32 address=destination+(service==9u?i*320u:i),word=address/4u,
                index=service==9u?(x>>16u)&127u:((y>>10u)&4032u)+((x>>16u)&63u),texel,color;
            if(independent){
                if(pending_word!=0xffffffffu&&pending_word!=word){
                    run_ram_store(control,pending_word*4u,4u,pending_value);if(fatal)return fatal;
                    pending_word=0xffffffffu;
                }
                u32 at=source+index,next_word=at/4u;
                if(source_word!=next_word){source_value=ram_word(next_word);if(fatal)return fatal;source_word=next_word;}
                texel=(source_value>>((at&3u)*8u))&255u;
                at=map+texel;next_word=at/4u;
                if(map_word!=next_word){map_value=ram_word(next_word);if(fatal)return fatal;map_word=next_word;}
                color=(map_value>>((at&3u)*8u))&255u;
                if(pending_word==0xffffffffu){pending_value=ram_word(word);if(fatal)return fatal;pending_word=word;}
                u32 shift=(address&3u)*8u;pending_value=(pending_value&~(255u<<shift))|(color<<shift);
            }else{
                texel=ram_value(source+index,1u);if(fatal)return fatal;
                color=ram_value(map+texel,1u);if(fatal)return fatal;
                run_ram_store(control,address,1u,color);if(fatal)return fatal;
            }
            if(service==9u)x+=args[5];else{x+=args[6];y+=args[7];}
        }
        /* Always publish a touched destination word, even if its final bytes
         * equal the initial value: literal writes normalize valid noise. */
        if(pending_word!=0xffffffffu){run_ram_store(control,pending_word*4u,4u,pending_value);if(fatal)return fatal;}
    }
    control->pixel_points|=counter_delta_points(neural_words+154u,pixels,pixels+count);
    control->call_points|=counter_delta_points(neural_words+157u,calls,calls+1ull);
    control->pixels=pixels+count;control->calls=calls+1ull;
    if(!fatal)slice_pixels+=count;
    return fatal?fatal:(i32)count;
}

API u32 primary_ptr(void){return (u32)(unsigned long)primary;}
API u32 centers_ptr(void){return (u32)(unsigned long)centers;}
API u32 frames_ptr(void){return (u32)(unsigned long)frames;}
API u32 present_ptr(void){return (u32)(unsigned long)present;}
API u32 dirty_ptr(void){return (u32)(unsigned long)dirty;}
API u32 io_ptr(void){return (u32)(unsigned long)io;}
API u32 event_ptr(void){return (u32)(unsigned long)event_args;}
API u32 error_ptr(void){return (u32)(unsigned long)errors;}
API u32 page_ptr(u32 index){
    if(fatal)return 0;
    if(index>=ram_size/PAGE_BYTES){fail(-3,index,0);return 0;}
    float *coordinates=page_storage(index);if(fatal)return 0;
    present[index]=1;return (u32)(unsigned long)coordinates;
}
/* A conservative interval shortcut for the same world/inverse observation.
 * For source coordinates bounded by R, bound the Float32 world rounding,
 * inverse residual (B*A-I), and Float64 arithmetic, then also bound the strict
 * decoder's own uncertainty. Radial inverse projection is globally3*sqrt(3)
 * Lipschitz in the infinity norm. An8x margin exceeds both displacement to
 * the observed position and its required4x uncertainty margin. Points near
 * a boundary always use the full strict observation above. Thus no decoded
 * data is cached and no ambiguous cell can become admissible via this path.
 */
static void configure_margins(u32 cloud){
    u32 p=cloud*3u,f=cloud*9u;
    double mc=max3(absolute(centers[p]),absolute(centers[p+1u]),absolute(centers[p+2u]));
    for(u32 kind=0;kind<2u;kind++){
        double radius=kind?0.5:1.01,world[3],mw=0.0,bound=0.0;
        for(u32 axis=0;axis<3u;axis++){
            double row=absolute(frames[f+axis])+absolute(frames[f+3u+axis])+absolute(frames[f+6u+axis]);
            world[axis]=absolute(centers[p+axis])+row*radius;
            mw=maximum(mw,world[axis]);
        }
        if(!(mw<10.0)){if(kind)page_margin[cloud]=0.0;else primary_margin[cloud]=0.0;continue;}
        for(u32 axis=0;axis<3u;axis++){
            double rowsum=0.0,rounding=0.0,residual=0.0;
            for(u32 d=0;d<3u;d++){
                double coefficient=absolute(inverse[f+axis*3u+d]);rowsum+=coefficient;
                rounding+=coefficient*(U32_ERROR*world[d]+TINY+128.0*EPS*(1.0+mw+mc));
                double product=0.0;
                for(u32 k=0;k<3u;k++)product+=inverse[f+axis*3u+k]*(double)frames[f+d*3u+k];
                residual+=absolute(product-(axis==d?1.0:0.0))*radius;
            }
            double arithmetic=2048.0*EPS*(1.0+mw+mc+radius)*(1.0+rowsum*4.0);
            /* Covers both source-to-observation displacement and the strict
             * uncertainty evaluated at that observed point (R+rounding). */
            bound=maximum(bound,rounding+residual+arithmetic);
        }
        if(kind)page_margin[cloud]=8.0*bound;
        else primary_margin[cloud]=8.0*(5.196152422706632*bound+1024.0*EPS*3.0);
    }
}
/* The retained strict path is an executable numerical oracle for interval
 * and performance audits; both modes keep the identical coordinate state. */
API i32 set_decode_mode(u32 strict){if(strict>1u)return -1;strict_decode=(i32)strict;return 0;}
API i32 configure(u32 bytes,u32 ppc,u32 neural,u32 hz,u32 assets){
    fatal=0;pending_asset=0;configured=0;attempted_work=0;
    for(u32 i=0;i<4;i++)errors[i]=0;for(u32 i=0;i<8;i++)event_args[i]=0;
    if(bytes<4096u||bytes>MAX_RAM||(bytes&4095u)||ppc<8u||ppc>2048u||9u*ppc>8192u
       ||neural>18232u||neural+200u>(9u*ppc*36u)/16u||hz<1000u||hz>1000000000u||assets>32u*1024u*1024u)return fail(-1,0,0);
    ram_size=bytes;points_per_cloud=ppc;neural_words=neural;clock_hz=hz;asset_size=assets;
    for(u32 i=0;i<MAX_PAGES;i++){present[i]=0;dirty[i]=0;}
    for(u32 i=0;i<27;i++)if(!(absolute(centers[i])<=8.0))return fail(-1,i,0);
    for(u32 cloud=0;cloud<9;cloud++){
        u32 f=cloud*9u;for(u32 i=0;i<9;i++)if(!(absolute(frames[f+i])<=1.00001))return fail(-1,cloud,i);
        for(u32 a=0;a<3;a++)for(u32 b=a;b<3;b++){
            double dot=0.0;for(u32 d=0;d<3;d++)dot+=(double)frames[f+a*3u+d]*frames[f+b*3u+d];
            if(!(absolute(dot-(a==b?1.0:0.0))<0.00002))return fail(-1,cloud,a);
        }
        double a=frames[f],b=frames[f+3],c=frames[f+6],d=frames[f+1],e=frames[f+4],g=frames[f+7],h=frames[f+2],i=frames[f+5],j=frames[f+8];
        double co[9]={e*j-g*i,c*i-b*j,b*g-c*e,g*h-d*j,a*j-c*h,c*d-a*g,d*i-e*h,b*h-a*i,a*e-b*d};
        double det=a*co[0]+b*co[3]+c*co[6];if(!(absolute(det-1.0)<0.00003))return fail(-1,cloud,0);
        for(u32 k=0;k<9;k++)inverse[f+k]=co[k]/det;
        configure_margins(cloud);
    }
    configured=1;return 0;
}
API double retired_count(void){return (double)retired();}
API double attempted_count(void){return (double)attempted_work;}
API u32 pc_value(void){return p32(neural_words+64u);}
API u32 frames_count(void){return device32(68u);}
API double raster_pixels(void){return (double)device48(82u);}
API double raster_calls(void){return (double)device48(85u);}
/* Guest opt-in active time is architectural XYZ, not a host timer import.
 * Reading a disabled clock never writes or normalizes any coordinates. */
API i32 clock_enabled(void){
    if(fatal)return fatal;if(!configured)return fail(-1,0,0);
    u32 enabled=device(91u);if(fatal)return fatal;
    return enabled<=1u?(i32)enabled:fail(-7,91u,0);
}
API i32 advance_clock(u32 delta){
    i32 enabled=clock_enabled();if(enabled<=0)return enabled;
    if(!delta)return 0;
    u64 elapsed=device48(88u);if(fatal)return fatal;
    if(elapsed>MAX_COUNT-(u64)delta)return fail(-6,88u,0);
    set_device48(88u,elapsed+(u64)delta);return fatal;
}
API i32 key_slots(void){u32 count=device(3u);return count<=32u?(i32)(32u-count):fail(-7,count,0);}
API i32 read_bytes(u32 address,u32 length){
    if(fatal)return fatal;if(!configured)return fail(-1,0,0);if(length>IO_BYTES||!inside(address,length))return fail(-3,address,0);
    u32 previous=0xffffffffu,value=0;
    for(u32 i=0;i<length;i++){u32 word=(address+i)/4u;if(word!=previous){value=ram_word(word);previous=word;if(fatal)return fatal;}
        io[i]=(u8)(value>>(((address+i)&3u)*8u));}
    return 0;
}
API i32 write_bytes(u32 address,u32 length){
    if(fatal)return fatal;if(!configured)return fail(-1,0,0);if(length>IO_BYTES||!inside(address,length))return fail(-3,address,0);
    for(u32 i=0;i<length;){
        u32 at=address+i,width=((at&3u)==0&&length-i>=4u)?4u:1u,value=io[i];
        if(width==4u)value|=(u32)io[i+1u]<<8|(u32)io[i+2u]<<16|(u32)io[i+3u]<<24;
        ram_store(at,width,value);if(fatal)return fatal;i+=width;
    }
    return 0;
}
API i32 enqueue_key(u32 key,u32 pressed){
    if(fatal)return fatal;u32 head=device(2u),count=device(3u);
    if(key>65535u||pressed>1u||head>=32u||count>=32u)return fail(-7,key,0);
    u32 at=(head+count)%32u;set_device32(4u+at*2u,0x80000000u|(pressed?65536u:0u)|key);set_device(3u,count+1u);
    return fatal;
}
API i32 finish_asset(u32 count){
    if(fatal)return fatal;if(!pending_asset)return fail(-8,0,0);
    u32 available=event_args[1]<asset_size?asset_size-event_args[1]:0u;
    if(count>event_args[3]||count>available)return fail(-7,count,0);
    set_reg(10u,count);pending_asset=0;return fatal;
}

static i32 sign_extend(u32 value,u32 bits){return (i32)(value<<(32u-bits))>>(32u-bits);}
static u32 multiply_divide(u32 a,u32 b,u32 funct){
    if(funct==0u)return a*b;
    if(funct==1u)return (u32)(((i64)(i32)a*(i64)(i32)b)>>32);
    if(funct==2u)return (u32)(((i64)(i32)a*(i64)(u64)b)>>32);
    if(funct==3u)return (u32)(((u64)a*(u64)b)>>32);
    if(funct==4u)return !b?0xffffffffu:a==0x80000000u&&b==0xffffffffu?a:(u32)((i32)a/(i32)b);
    if(funct==5u)return !b?0xffffffffu:a/b;
    if(funct==6u)return !b?a:a==0x80000000u&&b==0xffffffffu?0u:(u32)((i32)a%(i32)b);
    return !b?a:a%b;
}
static i32 one_instruction(RunControl *control){
    u32 pc=control->pc;
    if(!control->trap_checked){
        if(p16(neural_words+66u))return 1;
        if(fatal)return fatal;
        control->trap_checked=1;
    }
    attempted_work++;
    u32 trap=0,trap_value=0,ins=0,next=pc+4u,result=0,store_address=0,store_width=0,store_value=0; i32 destination=-1,ecall=0;
    if(pc&3u){trap=3u;trap_value=pc;}
    else if(!inside(pc,4u)){trap=4u;trap_value=pc;}
    else{
        ins=run_instruction(control,pc/4u);if(fatal)return fatal;
        u32 opcode=ins&127u,rd=(ins>>7)&31u,f3=(ins>>12)&7u,rs1=(ins>>15)&31u,rs2=(ins>>20)&31u,f7=ins>>25;
        /* Immediate/upper/jump/system encodings contain bit fields which are
         * not register operands. Observe only operands the ISA actually uses. */
        u32 a=(opcode==0x67u||opcode==0x63u||opcode==0x13u||opcode==0x33u||opcode==0x03u||opcode==0x23u)?run_reg(control,rs1):0u;
        u32 b=(opcode==0x63u||opcode==0x33u||opcode==0x23u)?run_reg(control,rs2):0u;
        i32 imm=(i32)ins>>20;if(fatal)return fatal;
        if(opcode==0x37u){destination=(i32)rd;result=ins&0xfffff000u;}
        else if(opcode==0x17u){destination=(i32)rd;result=pc+(ins&0xfffff000u);}
        else if(opcode==0x6fu){
            u32 bits=((ins>>31)<<20)|(((ins>>12)&255u)<<12)|(((ins>>20)&1u)<<11)|(((ins>>21)&1023u)<<1);
            next=pc+(u32)sign_extend(bits,21);destination=(i32)rd;result=pc+4u;
            if(next&3u){trap=3u;trap_value=next;}
        }else if(opcode==0x67u){
            if(f3)trap=2u;else{next=(a+(u32)imm)&0xfffffffeu;destination=(i32)rd;result=pc+4u;if(next&3u){trap=3u;trap_value=next;}}
        }else if(opcode==0x63u){
            u32 bits=((ins>>31)<<12)|(((ins>>7)&1u)<<11)|(((ins>>25)&63u)<<5)|(((ins>>8)&15u)<<1),taken=0;
            if(f3==0u)taken=a==b;else if(f3==1u)taken=a!=b;else if(f3==4u)taken=(i32)a<(i32)b;
            else if(f3==5u)taken=(i32)a>=(i32)b;else if(f3==6u)taken=a<b;else if(f3==7u)taken=a>=b;else trap=2u;
            if(taken&&!trap){next=pc+(u32)sign_extend(bits,13);if(next&3u){trap=3u;trap_value=next;}}
        }else if(opcode==0x13u){
            destination=(i32)rd;
            if(f3==0u)result=a+(u32)imm;else if(f3==2u)result=(i32)a<imm;else if(f3==3u)result=a<(u32)imm;
            else if(f3==4u)result=a^(u32)imm;else if(f3==6u)result=a|(u32)imm;else if(f3==7u)result=a&(u32)imm;
            else if(f3==1u){if(!f7)result=a<<rs2;else trap=2u;}
            else if(f3==5u){if(!f7)result=a>>rs2;else if(f7==32u)result=(u32)((i32)a>>rs2);else trap=2u;}else trap=2u;
        }else if(opcode==0x33u){
            destination=(i32)rd;
            if(f7==1u)result=multiply_divide(a,b,f3);
            else if(f3==0u){if(!f7)result=a+b;else if(f7==32u)result=a-b;else trap=2u;}
            else if(f3==5u){if(!f7)result=a>>(b&31u);else if(f7==32u)result=(u32)((i32)a>>(b&31u));else trap=2u;}
            else if(f7)trap=2u;else if(f3==1u)result=a<<(b&31u);else if(f3==2u)result=(i32)a<(i32)b;
            else if(f3==3u)result=a<b;else if(f3==4u)result=a^b;else if(f3==6u)result=a|b;else if(f3==7u)result=a&b;else trap=2u;
        }else if(opcode==0x03u){
            u32 width=(f3==0u||f3==4u)?1u:(f3==1u||f3==5u)?2u:f3==2u?4u:0u,address=a+(u32)imm;
            if(!width)trap=2u;else if(!inside(address,width)){trap=6u;trap_value=address;}
            else{destination=(i32)rd;result=run_data_value(control,address,width);if(f3==0u)result=(u32)sign_extend(result,8);else if(f3==1u)result=(u32)sign_extend(result,16);}
        }else if(opcode==0x23u){
            u32 bits=((ins>>25)<<5)|((ins>>7)&31u),width=f3==0u?1u:f3==1u?2u:f3==2u?4u:0u,address=a+(u32)sign_extend(bits,12);
            if(!width)trap=2u;else if(!inside(address,width)){trap=8u;trap_value=address;}
            else{store_address=address;store_width=width;store_value=b;}
        }else if(opcode==0x0fu){if(f3)trap=2u;}
        else if(opcode==0x73u){if(ins==0x73u){trap=9u;ecall=1;}else if(ins==0x100073u)trap=1u;else trap=2u;}
        else trap=2u;
    }
    if(fatal)return fatal;
    u32 service=ecall?run_reg(control,17u):0xffffffffu;
    if(trap&&!(ecall&&service<=12u)){
        if(trap==1u||trap==2u||trap==9u)trap_value=ins;
        put16(neural_words+66u,trap);put32(neural_words+67u,trap_value);return fatal?fatal:1;
    }
    if(!control->count_loaded){
        control->count=retired();if(fatal)return fatal;
        control->initial_count=control->count;control->count_loaded=1;
    }
    u64 count=control->count;
    if(count>=MAX_COUNT){
        /* Preserve the preceding valid prefix before this predictable fatal
         * bound, just as literal single-instruction calls do. Never clear a
         * fatal latch or try to commit through a failed geometric read. */
        finish_control(control,0);return fatal?fatal:fail(-6,0,0);
    }
    i32 reason=0;
    if(ecall){
        u32 a=run_reg(control,10u),b=run_reg(control,11u),c=run_reg(control,12u),d=run_reg(control,13u),e=run_reg(control,14u),palette=run_reg(control,15u);if(fatal)return fatal;
        event_args[0]=service;event_args[1]=a;event_args[2]=b;event_args[3]=c;event_args[4]=d;event_args[5]=e;event_args[6]=0;event_args[7]=0;
        next=pc+4u;destination=10;result=0;
        if(service==0u)reason=2;
        else if(service==1u){set_device32(77u,a);put16(neural_words+66u,1u);reason=1;}
        else if(service==2u){
            if(b<1u||b>320u||c<1u||c>200u||e>1u||d<b*(e?1u:4u)||d>4096u||!inside(a,d*c)
               ||(e&&!inside(palette,768u)))return run_reject(control,-7,service,0);
            u32 sequence=device32(68u);if(sequence==0xffffffffu)return run_reject(control,-6,68u,0);
            set_device32(68u,sequence+1u);set_device32(70u,a);set_device(72u,b);set_device(73u,c);set_device32(74u,d);set_device(76u,e);
            set_device32(80u,e?palette:0u);event_args[6]=e?palette:d*c;reason=3;
            i32 enabled=run_clock_enabled(control);if(enabled<0)return fatal;
            if(enabled)event_args[7]=run_reg(control,16u);
        }else if(service==3u){result=(u32)((count/clock_hz)*1000ull+((count%clock_hz)*1000ull)/clock_hz+device32(0u));}
        else if(service==4u){
            u32 head=device(2u),length=device(3u);if(head>=32u||length>32u)return run_reject(control,-7,service,0);
            if(length){result=device32(4u+head*2u);set_device32(4u+head*2u,0);set_device(2u,(head+1u)%32u);set_device(3u,length-1u);}
        }else if(service==5u){if(b>4096u||!inside(a,b))return run_reject(control,-7,service,0);result=b;event_args[6]=b;reason=4;}
        else if(service==6u){if(c>IO_BYTES||!inside(b,c))return run_reject(control,-7,service,0);pending_asset=1;reason=5;}
        else if(service==7u)result=asset_size;
        else if(service==8u){if(a>60000u)return run_reject(control,-7,service,0);set_device32(0u,device32(0u)+a);reason=6;}
        else if(service==9u||service==10u){i32 drawn=raster(control,service,a);if(drawn<0)return fatal;result=(u32)drawn;}
        else if(service==11u){
            i32 enabled=run_clock_enabled(control);if(enabled<0)return fatal;
            result=(u32)device48(88u);if(fatal)return fatal;
            if(!enabled)set_device(91u,1u);
        }
        else if(service==12u)reason=8; /* committed virtual-file boundary */
    }
    if(fatal)return fatal;
    if(store_width)run_ram_store(control,store_address,store_width,store_value);
    if(destination>0)set_run_reg(control,(u32)destination,result);
    if(fatal)return fatal;
    control->pc_points|=changed_value_points(neural_words+64u,pc,next);control->pc=next;control->count=count+1ull;
    return fatal?fatal:reason;
}
/* 0limit,1trap/break/exit,2yield,3frame,4console,5asset,6sleep,7raster slice,8file commit;
 * negative means fatal verification/host-contract failure: discard instance. */
API i32 run(u32 limit,u32 pixel_budget){
    if(fatal)return fatal;if(!configured)return fail(-1,0,0);if(pending_asset)return fail(-8,0,0);
    for(u32 i=0;i<8;i++)event_args[i]=0;slice_pixels=0;
    if(!limit)return 0;
    RunControl control={0};control.pc=p32(neural_words+64u);if(fatal)return fatal;
    for(u32 slot=0;slot<256u;slot++){control.instruction_tags[slot]=0xffffffffu;control.data_tags[slot]=0xffffffffu;}
    for(u32 i=0;i<limit;i++){i32 result=one_instruction(&control);if(result)return finish_control(&control,result);
        if(pixel_budget&&slice_pixels>=pixel_budget)return finish_control(&control,7);}
    return finish_control(&control,0);
}
