// Installed, pinned, offline WASM and compressed constants. Keep the
// small chart dependency independent of the much larger context worker.
export async function unpack(name){
    const {default:base64}=await import('../../../.runtime/aquarius-v5/'+name+'.js');
    const bytes=typeof Uint8Array.fromBase64==='function'?Uint8Array.fromBase64(base64):
        Uint8Array.from(atob(base64),c=>c.charCodeAt(0));
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
    return new Uint8Array(await new Response(stream).arrayBuffer());
}
export async function kernel(name){
    const mod=await WebAssembly.compile(await unpack(name));
    if(WebAssembly.Module.imports(mod).length)throw Error('AQUARIUS_INVALID');
    return mod;
}
export async function wasm(name){
    return (await WebAssembly.instantiate(await kernel(name))).exports;
}
