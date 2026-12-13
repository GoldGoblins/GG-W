/* One stateless RV32I/RV32IM architectural transition. The caller supplies
 * freshly observed registers and byte reads, then commits returned intents
 * through its own checked memory transaction. No register/RAM mirror, device
 * state, instruction cache or host write callback lives in this decoder. */
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const uint32=n=>Number.isInteger(n)&&n>=0&&n<=0xffffffff;

// Every intermediate is an exact integer below 2^53. A direct Number product
// of two uint32 operands could lose the carry into the high word.
function highUnsigned(a,b){
    const al=a&65535,ah=a>>>16,bl=b&65535,bh=b>>>16,
        middle=Math.floor(al*bl/65536)+ah*bl+al*bh;
    return (ah*bh+Math.floor(middle/65536))>>>0;
}
function multiplyDivide(a,b,funct){
    if(funct===0)return Math.imul(a,b)>>>0;
    if(funct===1)return (highUnsigned(a,b)-(a>>>31?b:0)-(b>>>31?a:0))>>>0;
    if(funct===2)return (highUnsigned(a,b)-(a>>>31?b:0))>>>0;
    if(funct===3)return highUnsigned(a,b);
    if(funct===4)return b===0?0xffffffff:a===0x80000000&&b===0xffffffff?0x80000000:Math.trunc((a|0)/(b|0))>>>0;
    if(funct===5)return b===0?0xffffffff:Math.floor(a/b)>>>0;
    if(funct===6)return b===0?a:a===0x80000000&&b===0xffffffff?0:((a|0)%(b|0))>>>0;
    return b===0?a:(a%b)>>>0;
}

export function step(state,{isa='rv32i',unaligned=false}={}){
    need(state&&typeof state==='object'&&uint32(state.pc),'RISCV_PC_INVALID');
    need(state.registers instanceof Uint32Array&&state.registers.length===32
        &&state.registers.buffer instanceof ArrayBuffer,'RISCV_REGISTERS_INVALID');
    need(Number.isSafeInteger(state.ramBytes)&&state.ramBytes>=0&&state.ramBytes<=2**32,'RISCV_RAM_INVALID');
    need(typeof state.read8==='function','RISCV_READ8_INVALID');
    need(state.read32===undefined||typeof state.read32==='function','RISCV_READ32_INVALID');
    need(isa==='rv32i'||isa==='rv32im','RISCV_ISA_INVALID');
    need(typeof unaligned==='boolean','RISCV_ALIGNMENT_MODE_INVALID');
    const {pc,registers,ramBytes,read8}=state;
    let trapCode=0,trapValue=0,nextPC=(pc+4)>>>0,destination=-1,result=0,store=null,instruction=0,ecall=false;
    const fault=(code,value)=>{trapCode=code;trapValue=value>>>0;};
    const getValue=(address,width)=>{
        if(width===4&&address%4===0&&state.read32){const value=state.read32(address);need(uint32(value),'RISCV_READ32_INVALID');return value;}
        let value=0;
        for(let i=0;i<width;i++){
            const byte=read8(address+i);need(Number.isInteger(byte)&&byte>=0&&byte<=255,'RISCV_READ8_INVALID');
            value|=byte<<(i*8);
        }
        return value>>>0;
    };
    if(pc%4)fault(3,pc);
    else if(pc>ramBytes-4)fault(4,pc);
    else{
        instruction=getValue(pc,4);
        const opcode=instruction&127,rd=(instruction>>>7)&31,f3=(instruction>>>12)&7,
            rs1=(instruction>>>15)&31,rs2=(instruction>>>20)&31,f7=instruction>>>25,
            // x0 is architecturally zero even if a diagnostic caller supplied
            // a nonzero slot. This does not mutate the supplied register set.
            a=rs1===0?0:registers[rs1],b=rs2===0?0:registers[rs2],immediate=instruction>>20;
        const illegal=()=>fault(2,instruction),jump=target=>{if(target%4)fault(3,target);else nextPC=target;};
        if(opcode===0x37){destination=rd;result=instruction&0xfffff000;}
        else if(opcode===0x17){destination=rd;result=(pc+(instruction&0xfffff000))>>>0;}
        else if(opcode===0x6f){
            const bits=((instruction>>>31)<<20)|(((instruction>>>12)&255)<<12)|(((instruction>>>20)&1)<<11)|(((instruction>>>21)&1023)<<1),offset=(bits<<11)>>11;
            jump((pc+offset)>>>0);destination=rd;result=(pc+4)>>>0;
        }else if(opcode===0x67){
            if(f3!==0)illegal();else{jump(((a+immediate)&0xfffffffe)>>>0);destination=rd;result=(pc+4)>>>0;}
        }else if(opcode===0x63){
            const bits=((instruction>>>31)<<12)|(((instruction>>>7)&1)<<11)|(((instruction>>>25)&63)<<5)|(((instruction>>>8)&15)<<1),offset=(bits<<19)>>19;
            let taken=false;
            if(f3===0)taken=a===b;else if(f3===1)taken=a!==b;else if(f3===4)taken=(a|0)<(b|0);
            else if(f3===5)taken=(a|0)>=(b|0);else if(f3===6)taken=a<b;else if(f3===7)taken=a>=b;else illegal();
            if(!trapCode&&taken)jump((pc+offset)>>>0);
        }else if(opcode===0x13){
            destination=rd;
            if(f3===0)result=a+immediate;else if(f3===2)result=(a|0)<immediate?1:0;else if(f3===3)result=a<(immediate>>>0)?1:0;
            else if(f3===4)result=a^immediate;else if(f3===6)result=a|immediate;else if(f3===7)result=a&immediate;
            else if(f3===1){if(f7===0)result=a<<rs2;else illegal();}
            else if(f3===5){if(f7===0)result=a>>>rs2;else if(f7===32)result=(a|0)>>rs2;else illegal();}else illegal();
        }else if(opcode===0x33){
            destination=rd;
            if(f7===1){if(isa==='rv32im')result=multiplyDivide(a,b,f3);else illegal();}
            else if(f3===0){if(f7===0)result=a+b;else if(f7===32)result=a-b;else illegal();}
            else if(f3===5){if(f7===0)result=a>>>(b&31);else if(f7===32)result=(a|0)>>(b&31);else illegal();}
            else if(f7!==0)illegal();else if(f3===1)result=a<<(b&31);else if(f3===2)result=(a|0)<(b|0)?1:0;
            else if(f3===3)result=a<b?1:0;else if(f3===4)result=a^b;else if(f3===6)result=a|b;else if(f3===7)result=a&b;else illegal();
        }else if(opcode===0x03){
            const width=f3===0||f3===4?1:f3===1||f3===5?2:f3===2?4:0,address=(a+immediate)>>>0;
            if(!width)illegal();else if(address%width&&!unaligned)fault(5,address);else if(address>ramBytes-width)fault(6,address);
            else{destination=rd;result=getValue(address,width);if(f3===0)result=(result<<24)>>24;else if(f3===1)result=(result<<16)>>16;}
        }else if(opcode===0x23){
            const bits=((instruction>>>25)<<5)|((instruction>>>7)&31),offset=(bits<<20)>>20,
                width=f3===0?1:f3===1?2:f3===2?4:0,address=(a+offset)>>>0;
            if(!width)illegal();else if(address%width&&!unaligned)fault(7,address);else if(address>ramBytes-width)fault(8,address);
            else store={address,width,value:b};
        }else if(opcode===0x0f){if(f3!==0)illegal();}
        else if(opcode===0x73){
            if(instruction===0x00000073){ecall=true;fault(9,instruction);}
            else if(instruction===0x00100073)fault(1,instruction);else illegal();
        }else illegal();
    }
    if(trapCode)return {retired:false,trapCode,trapValue,nextPC:pc,destination:-1,result:0,store:null,instruction,ecall};
    return {retired:true,trapCode:0,trapValue:0,nextPC,destination,result:result>>>0,store,instruction,ecall:false};
}
