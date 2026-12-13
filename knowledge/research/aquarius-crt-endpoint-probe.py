"""Owned CRT-endpoint port, not an Aquarius release. No native target execution.

Reproduce: .\\.venv-windows\\Scripts\\python.exe -B knowledge/research/aquarius-crt-endpoint-probe.py
Only installed rustc/Ghidra/Node are used. Target DLL, Wasm, Java scripts and
projects live in owned temporary scratch and are removed even on failure.
"""
from __future__ import annotations
import base64,json,os,random,shutil,struct,subprocess,sys,tempfile,time
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(PROJECT))
from backend.test_artifact_budget import ArtifactBudget
from backend.platform_process import apply_windows_worker_limits
from backend.windows_research_sandbox import run as sandbox
from backend.windows_research_ghidra import SCRIPT
from backend.research_lab import TOOLS_ROOT
from backend import qip_lab
from tests.test_qip_pipeline import leb,section

RUST='''#![no_std]
// Owned source-bound port of x'=(x+((k%m)*(d%m))%m)%m, m is u32.
#[no_mangle]
pub extern "C" fn crt_shift(x:u32,m:u32,d:u32,k:u64)->u32 {
 if m==0 {return 0;} let n=m as u64;
 let shift=((k%n)*((d as u64)%n))%n;
 (((x as u64)%n+shift)%n) as u32
}
#[panic_handler] fn panic(_: &core::panic::PanicInfo)->!{loop{}}
'''
JAVA='''import ghidra.app.script.GhidraScript;
import ghidra.program.model.symbol.SymbolIterator;
public class GGCRTEntry extends GhidraScript {
 protected void run() throws Exception {
  SymbolIterator symbols=currentProgram.getSymbolTable().getSymbols("crt_shift");
  if(!symbols.hasNext())throw new IllegalStateException("CRT_EXPORT_MISSING");
  var address=symbols.next().getAddress();disassemble(address);
  if(getFunctionAt(address)==null)createFunction(address,"crt_shift");
 }
}
'''
def build_wasm():
    # Input: 32-byte little-endian records x,m,d,k (u64). m,d,x <=u32.
    # Output: 8-byte y per record at4096. Product <2^64 under that contract.
    const=lambda n:b'\x41'+leb(n,signed=True)
    get=lambda n:b'\x20'+leb(n)
    set_=lambda n:b'\x21'+leb(n)
    load=lambda off:get(1)+b'\x29\x03'+leb(off)
    code=const(0)+set_(1)+const(4096)+set_(2)
    code+=b'\x02\x40\x03\x40'+get(1)+get(0)+b'\x4f\x0d\x01'
    code+=load(8)+set_(3)+get(2)+get(3)+b'\x50\x04\x7e\x42\x00\x05'
    code+=load(24)+get(3)+b'\x82'+load(16)+get(3)+b'\x82\x7e'+get(3)+b'\x82'+set_(4)
    code+=load(0)+get(3)+b'\x82'+get(4)+b'\x7c'+get(3)+b'\x82\x0b\x37\x03\x00'
    code+=get(1)+const(32)+b'\x6a'+set_(1)+get(2)+const(8)+b'\x6a'+set_(2)+b'\x0c\x00\x0b\x0b'
    code+=b'\x42'+leb(4096<<32,signed=True)+get(2)+const(4096)+b'\x6b\xad\x7c\x0b'
    body=b'\x02\x02\x7f\x02\x7e'+code
    return (b'\0asm\x01\0\0\0'+section(1,b'\x01\x60\x01\x7f\x01\x7e')
      +section(3,b'\x01\x00')+section(5,b'\x01\x01\x01\x01')
      +section(7,b'\x02\x06memory\x02\x00\x06render\x00\x00')
      +section(10,b'\x01'+leb(len(body))+body))

def main():
    started=time.monotonic();deadline=started+175
    report={'scope':'Owned small CRT endpoint port; not upstream executable, general CPU or LLM benchmark',
        'native_target_executed':False,'upstream_code_executed':False,'installations':0}
    report['worker_limits']=apply_windows_worker_limits(memory_bytes=512*1024**2,cpu_seconds=120)
    with tempfile.TemporaryDirectory(prefix='GGCRTProbe-') as outer:
      with ArtifactBudget(Path(outer)) as budget:
        root=budget.path;report['scratch_cap_bytes']=budget.byte_cap
        def stop():
          budget.check_budget();return time.monotonic()>=deadline
        source=root/'crt.rs';dll=root/'crt.dll';source.write_text(RUST,encoding='utf-8')
        compiler=[shutil.which('rustc'),'--crate-type=cdylib','--edition=2021','--emit=link,llvm-ir,asm','-C','opt-level=2','-C','panic=abort','-C','link-arg=/NOENTRY','-o',str(dll),str(source)]
        c=subprocess.run(compiler,cwd=root,capture_output=True,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
        report['compile']={'exit':c.returncode,'stderr':c.stderr.decode(errors='replace')[-1000:]}
        if c.returncode:raise RuntimeError('CRT_COMPILE_FAILED')
        report['native_bytes']=dll.stat().st_size
        wasm=root/'crt.wasm';wasm.write_bytes(build_wasm())
        cases=[(x,m,d,k) for k in (0,1,2,31,10**15,2**64-1) for x,m,d in [(17,1048573,3),(23,1048571,5),(55,1048559,7),(2**32-1,2**32-5,2**32-1)]]
        rng=random.Random(20261204)
        cases +=[(rng.randrange(2**32),rng.randrange(1,2**32),rng.randrange(2**32),rng.randrange(2**64)) for _ in range(32)]
        cases.append((17,0,3,10**15))
        payload=b''.join(struct.pack('<QQQQ',*row) for row in cases)
        result=qip_lab.run_bytes(str(wasm),payload,input_mime='application/octet-stream',output_mime='application/octet-stream',max_output_bytes=4096,timeout_seconds=4)
        if result.get('state')!='DONE':raise RuntimeError('QIP_'+str(result))
        actual=list(struct.unpack('<'+'Q'*len(cases),base64.b64decode(result['output_base64'])))
        expected=[0 if m==0 else (x+(k%m)*(d%m))%m for x,m,d,k in cases]
        assert actual==expected
        literal=0
        for i,(x,m,d,k) in enumerate(cases):
          if m and k<=31:
            value=x%m
            for _ in range(k):value=(value+d)%m
            assert value==actual[i];literal+=1
        three=[((x+(10**15%m)*(d%m))%m) for x,m,d in ((17,1048573,3),(23,1048571,5),(55,1048559,7))]
        report['qip']={'state':result['state'],'wasm_bytes':wasm.stat().st_size,'cases':len(cases),'oracle_errors':0,'literal_small_step_cases':literal,'three_channel_k_1e15':three,'deterministic':result['deterministic'],'milliseconds':result['duration_ms'],'imports':qip_lab.inspect_file(str(wasm)).get('imports',[])}
        stop();scripts=root/'home/fixture-scripts';scripts.mkdir(parents=True)
        (scripts/'GGCRTEntry.java').write_text(JAVA,encoding='utf-8')
        (scripts/'GGResearchReport.java').write_text(SCRIPT,encoding='utf-8')
        projects=root/'home/projects';projects.mkdir();(root/'tmp').mkdir(exist_ok=True)
        output=root/'tmp/ghidra-result.json'
        argv=[str(TOOLS_ROOT/'jdk/bin/java.exe'),'-Xmx192m','-XX:MaxMetaspaceSize=96m','-XX:ReservedCodeCacheSize=24m','-Xss512k','-XX:ActiveProcessorCount=2','-Djava.awt.headless=true','-Djava.system.class.loader=ghidra.GhidraClassLoader','-Dfile.encoding=UTF-8','-cp',str(TOOLS_ROOT/'ghidra/Ghidra/Framework/Utility/lib/Utility.jar'),'ghidra.Ghidra','ghidra.app.util.headless.AnalyzeHeadless',str(projects),'gg-crt','-import',str(dll),'-deleteProject','-noanalysis','-analysisTimeoutPerFile','40','-scriptPath',str(scripts),'-preScript','GGCRTEntry.java','-postScript','GGResearchReport.java','decompile','crt_shift',str(output)]
        begin=time.monotonic()
        code,out,err,trigger=sandbox(argv,scratch=root,tools=TOOLS_ROOT,timeout=min(60,deadline-time.monotonic()),max_output_bytes=32768,cancelled=stop)
        decompiled=json.loads(output.read_text()) if output.exists() else {}
        report['ghidra']={'exit':code,'trigger':trigger,'seconds':round(time.monotonic()-begin,3),'sandbox':'AppContainer, zero capabilities, no native target execution','result':decompiled.get('normalized_result'),'error':decompiled.get('error'), 'diagnostic':(out+err).decode(errors='replace')[-1500:] if code or trigger!='NONE' or decompiled.get('error') else ''}
        report['scratch_final_bytes']=budget.check_budget()['artifact_bytes']
      report['scratch_removed']=not root.exists()
    report['wall_seconds']=round(time.monotonic()-started,3)
    report_path=Path(__file__).with_suffix('.result.json');report_path.write_text(json.dumps(report,indent=2,ensure_ascii=True)+'\n')
    print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':main()
