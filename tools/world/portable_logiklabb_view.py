"""Apply the model-hub and camera layout to the standalone Logiklabb 209 sources."""

import json

def _once(source, old, updated):
    if source.count(old) != 1:
        raise ValueError(f'Unexpected Logiklabb template for {old[:32]}')
    return source.replace(old, updated)


def launcher_view(source):
    # The panel belongs to the hub. Bind directly to the real popup so a timer
    # cannot leave a hidden hit target above the game for another frame.
    start = source.index('    property var previewStage:')
    end = source.index('        Row {\n            id:row', start)
    source = source[:start] + '''    property bool filmLight:false
    Rectangle {
        id:dag
        objectName:"dagHUD"
        visible:!lab.gameOpen
        z:5
        width:shell.width-16
        x:8
        y:shell.height-height-8
        height:shell.detailsOpen?shell.height-51:shell.folded?31:Math.max(118,Math.min(154,shell.height*.16))
        color:"#131415";border.color:"#37383a";clip:true
        radius:1
''' + source[end:]
    source = _once(source, 'shell.superimposed?(shell.filmLight?"Original":"Filmljus"):""',
                   'shell.filmLight?"Original":"Filmljus"')
    source = _once(source, 'if(index===2){shell.detailsOpen=false;', 'if(index===3){shell.detailsOpen=false;')
    source = _once(source, 'parent.height-32-(shell.superimposed?23:0)', 'parent.height-32')
    source = _once(source, 'bottomMargin:shell.superimposed?8:dag.height+13',
                   'bottomMargin:lab.gameOpen?8:dag.height+13')
    start = source.index('syncPanel=engine.evaluate(')
    end = source.index("            js(gradeCode+", start)
    source = source[:start] + """def syncStage():
    panel=item('cloudImagePanel')
    if panel and panel.property('opened'):
        """ + source[end:].lstrip()
    if 'superimposed' in source or 'shell.pulse' in source:
        raise ValueError('Old overlay still bound')
    compile(source, 'Logiklabb', 'exec')
    return source


# The CPU view already has the coast mesh in memory. The atlas gets its own
# orbit and uses the same depth buffer as the game, including buildings.
MAP = """
let beachMap=null;
function toggleBeachMap(){
 if(mode!==10)return;
 endTour();keys.clear();drag=null;
 if(beachMap){
  ({yaw,tilt,zoom,seaX,seaZ,walk,eyeHeight}=beachMap);
  beachMap=null;
 }else{
  beachMap={yaw,tilt,zoom,seaX,seaZ,walk,eyeHeight};
  walk=false;tilt=.99;zoom=.56;
 }
 document.querySelector('h1').textContent=beachMap?'Karta · Lagun':titles[10];
 $('caption').textContent=beachMap?'Dra för att vrida · WASD för att flytta · M för att återgå':captions[10];
 controls();dirty=true
}
"""


def portable_view(html):
    html = _once(html, 'PORTABEL &nbsp; / &nbsp; 202', 'PORTABEL &nbsp; / &nbsp; 210')
    html = _once(html, 'function lagoon(){', MAP + 'function lagoon(){')
    html = _once(html, 'function choose(n,destination=null){',
                 'function choose(n,destination=null){\n if(beachMap)toggleBeachMap();')
    html = _once(html, "else if(k==='m')remember();else if(k==='j')recall();",
                 """else if(k==='m'&&mode===10&&!e.shiftKey)toggleBeachMap();
 else if(k==='escape'&&beachMap)toggleBeachMap();
 else if(k==='m')remember();else if(k==='j')recall();""")
    html = _once(html, 'M och J gör samma sak.',
                 'Skift + M och J gör samma sak. M öppnar och stänger strandens 3D-karta.')
    html = _once(html, "  add(walk?'Flyg':'Gå',hiking);", """  add(beachMap?'Till spelet':'M · 3D',toggleBeachMap);
  if(beachMap){
   add('Till mig',()=>{seaX=beachMap.seaX;seaZ=beachMap.seaZ;tilt=.99;zoom=.56});
   add('−',()=>scale(-1));add('+',()=>scale(1));
   $('hint').textContent='Karta · Dra för att vrida · Rulla för att zooma';
   return
  }
  add(walk?'Flyg':'Gå',hiking);""")
    html = _once(html, '  zoom*=dir>0?1.2:1/1.2;', """  if(beachMap){zoom=clamp(zoom*1.2**dir,.22,6);dirty=true;return}
  zoom*=dir>0?1.2:1/1.2;""")
    html = _once(html, 'function reset(){\n endTour();',
                 'function reset(){\n endTour();\n if(beachMap){seaX=beachMap.seaX;seaZ=beachMap.seaZ;zoom=.56;tilt=.99;dirty=true;return}')
    html = _once(html, 'm*=walk?3:8;', 'm*=beachMap?12/zoom:walk?3:8;')
    # Beyond the near shore, blend the mesh into open ocean. Keep the same
    # sea colour as the distant water in the perspective sky background.
    html = _once(html, 'const xz=[];for(let i=-62;i<=62;)',
                 'const xz=[-480,-190,-96,-70];for(let i=-62;i<=62;)')
    html = _once(html, 'let row=xz.map(x=>[x,ht(x,z),z]);',
                 'let row=xz.map(x=>[x,Math.max(Math.abs(x),Math.abs(z))>62?-4:ht(x,z),z]);')
    html = _once(html, ' let prev;\n for(const z of xz){',
                 ' xz.push(70,96,190,480);\n let prev;\n for(const z of xz){')
    html = _once(html, 'quad(wet(a),wet(b),wet(e),wet(d),shade(color,v),shade(color,v*(.96+.08*rand())));',
                 """const offshore=clamp((Math.hypot(a[0],a[2])-40)/21,0,1);
   quad(wet(a),wet(b),wet(e),wet(d),mix(shade(color,v),0x255e74,offshore),
        mix(shade(color,v*(.96+.08*rand())),0x255e74,offshore));""")
    # Walking places the eye at the camera origin. Zoom changes focal length
    # instead of orbit distance, with the same lens for sky and geometry.
    html = _once(html, 'f=min(W*.96,H*1.23),dist=walk?0:26/zoom;',
                 'f=lagoonLens(),dist=walk?0:26/zoom;')
    html = _once(html, 'function lagoon(){',
                 'function lagoonLens(){return min(W*.96,H*1.23)*(walk?zoom:1)}\nfunction lagoon(){')
    html = _once(html, 'const col=i<H*.45?mix(0x6bb2d0,0xffefd0,i/(H*.45)):mix(0x216588,0x0d4c6b,i/H);',
                 """const horizon=Y-lagoonLens()*Math.tan(tilt);
  const col=i<horizon?mix(0x6bb2d0,0xffefd0,1-(horizon-i)/H):0x255e74;""")
    return html


def omni_bundle(source):
    """Keep the self-contained model identical to the desktop source."""
    modules = {'Colony', 'Stream', 'TutorData', 'TritMemory', 'GateData', 'WeightPages', 'WeightView',
               'BrainData', 'PhiData', 'OmniSamples', 'Thermodynamics', 'OmniBrain', 'OmniPrecision',
               'Brain', 'Motors', 'Coachwork', 'PaintSamples', 'VehicleFinish', 'Qwen4', 'Qwen4Data', 'Qwen4Full'}
    data = source('ProgramData.js')
    table, links = [json.loads(data.split('export const '+key+'=')[1].split(';')[0])
                    for key in ('programRows', 'programLinks')]
    ids = [i for i, row in enumerate(table) if row[0].removesuffix('.js') in modules]
    names = [[word for word in table[i] if word != 'tutorQuiz'] for i in ids]
    local = {old: new for new, old in enumerate(ids)}
    graph = [[[local[t], *(names[local[t]].index(table[t][s]) for s in symbols
                           if table[t][s] in names[local[t]])]
              for t, *symbols in links[i] if t in local] for i in ids]
    result = '\nconst {waterAt,phaseDiagram}=(()=>{\n'+source('Thermodynamics.js')+'\nreturn {waterAt,phaseDiagram};})();\n'
    for key, rows in (('programRows', names), ('programLinks', graph)):
        result += '\nconst '+key+'='+json.dumps(rows, separators=(',', ':'))+';'
    result += '\n'+source('OmniPrecision.js')
    result += '\n'+source('Qwen4Data.js')
    result += '\n'+source('Qwen4.js').split("from './RelationCloudTritMemory.js';")[1]
    result += '\n'+source('Qwen4Full.js').split("from './RelationCloudTritMemory.js';")[1]
    result += '\n'+source('OmniBrain.js').split("from './RelationCloudTritMemory.js';")[1]
    flow = source('OmniLight.js')
    result += '\n' + flow[flow.index('export function createPulseFlow'):flow.index('export function cloudMaterial')]
    return result + '\n'+source('Brain.js').split("from './RelationCloudBrainData.js';")[1]


def terminal_view(html, engine):
    """Reuse the desktop terminal in the self-contained WebView2 document."""
    def source(name):
        return (engine / ('RelationCloud' + name)).read_text(encoding="utf-8")

    def block(start, end, text):
        nonlocal html
        i = html.index(start)
        html = html[:i] + text + html[html.index(end, i):]

    markup = source('.html').split('<!-- LAB-STREAM -->')[1].split('<!-- /LAB-STREAM -->')[0]
    markup = _once(markup, '<section ', '<div ').replace('</section>', '</div>')
    markup = markup.replace('Fråga GG eller skriv @strand', 'Prova 48*19, @strand eller @pi 8193')
    markup = markup.replace('Skriv till GG · @scen · /lär', 'Fråga modellen · @scen · /hjälp')
    script = _once(source('Stream.js'), 'export function ', 'function ')
    block('<input id="cmd"', '<button id="mark"', '<button id="terminal" aria-expanded="true">Chatt</button>')
    block('<div id="panel" hidden>', '<div id="tools">', markup + '''
    <div hidden><input id="query" type="hidden"><p id="answer"></p></div>''')
    html = _once(html, 'PORTABEL &nbsp; / &nbsp; 210', 'PORTABEL &nbsp; / &nbsp; 219')
    html = _once(html, '</style>\n</head>', source('Stream.css') + '''
#scene-composer{
 --text:#e9e9eb;--bright:#fff;--line:#777165;--accent:#aed7f9;--purple:#ccafff;
 --muted:#ccc;--dim:#b5aba0;--positive:#b1db99;
 position:absolute;bottom:var(--tools-top,84px);left:2.5%;width:min(360px,43%);
 max-height:calc(86% - var(--tools-top,84px));padding:10px 12px;
 background:linear-gradient(90deg,#0d1014e8 0%,#111418c9 80%,#11141899);
 color:#eee;text-shadow:0 1px 3px #000;user-select:text;font-size:13px;
}
#scene-composer[hidden]{display:none}
#scene-composer small{letter-spacing:.03em}
#scene-composer textarea{user-select:text}
#scene-composer textarea::placeholder{color:#d1d1d1}
#course,#help{z-index:5}
@media(max-width:680px){#scene-composer{width:78%;left:2%;font-size:12px;padding:5px}}
@media(max-height:500px){#scene-composer{max-height:calc(100% - var(--tools-top,84px));gap:1px}}
</style>
</head>''')
    block('function panel(){\n const hyp=mode===11;', 'let latitude=57', '''
function panel(){
 $('geom-context-live').textContent='LOKALT';
 $('geom-context-status').textContent='@'+aliases[mode]+' · Esc till vyn';
}
''')
    block("$('cmd').onkeydown=", "$('go').onclick=", '')
    block("$('go').onclick=", '\n', '')
    html = _once(html, "$('cmd').placeholder='@'+aliases[mode];panel();", 'panel();')
    html = _once(html, "$('cmd').focus();$('cmd').value='@'", "openStream();terminalUI.focus('@')")
    html = _once(html, "if(mode===11){\n  add('Söder'", """if(mode===11){
  add('48*19',()=>preset('48*19'));add('Gaia',()=>preset('gaia 4'));add('Träna',episode.open);
  add('Söder'""")
    html = _once(html, "add('‹ Ångra eld'", """add('Landskap',()=>preset('@landskap'));add('Komponenter',()=>preset('@komponenter'));
  add('‹ Ångra eld'""")
    html = _once(html, "input.type='text';input.inputMode='numeric';", "input.type='number';input.min=1;input.max=limit;input.inputMode='numeric';")
    # Keep numerical selectors on the map. Edit long manual XYZ addresses in chat.
    html = _once(html, '<textarea id="ternary"', '<button id="editXYZ">Ange adress i chatten</button><textarea hidden id="ternary"')
    # The self-contained runtime has no access to the sealed quiz.
    trits = source('TutorData.js').split('export const tutorQuiz=')[0]
    memory = source('TritMemory.js').split("from './RelationCloudTutorData.js';")[1]
    memory += '\n'+source('GateData.js')+'\n'+source('WeightPages.js')+'\n'+source('WeightView.js').split("from './RelationCloudTritMemory.js';")[1]
    memory += '\n'+source('BrainData.js')+'\n'+source('PhiData.js')+'\n'+source('OmniSamples.js')
    memory += omni_bundle(source)
    # Whitespace in these modules is not data. Keep newlines for JS ASI.
    if chr(96) not in memory:
        memory = '\n'.join(line.lstrip() for line in memory.splitlines() if not line.lstrip().startswith('//'))
    script += ('\nconst portableTrits=(()=>{\n'+(trits+'\n'+memory).replace('export ', '')+
               '\nomni.bind(space.scene.geometry).positions=geometryGG.observeGeometry(space.scene.geometry,space.scene.time).positions;return {addressPage,pageAddress,relatePage,showTrits,tritAnswer,showWeights,runGate,showBrain,attachOmni};})();\n')
    # Embed the same six audited freestanding kernels as the desktop.
    import base64, gzip, hashlib
    runtime = engine.parents[2] / '.runtime' / 'aquarius-v5'
    config = json.loads((engine.parents[2] / 'config' / 'dependencies.json').read_text('utf-8'))
    assets, notices = {}, []
    for key, entry in config['colonytech']['files'].items():
        if entry['path'].endswith('.wasm'):
            wrapper = (runtime / (key+'.js')).read_text('utf-8')
            assets[key] = json.loads(wrapper.removeprefix('export default ').strip().removesuffix(';'))
            data = gzip.decompress(base64.b64decode(assets[key], validate=True))
        else:
            data = (runtime / ('COLONY-'+key)).read_bytes()
            notices.append('colonytech/'+entry['repo']+' · '+entry['path']+'\n'+data.decode('utf-8'))
        if hashlib.sha256(data).hexdigest() != entry['sha256']:
            raise ValueError('Run node packaging/build_colony.mjs --fetch for '+key)
    assets['notices'] = '\n\n'.join(notices)
    script += '\nconst colony=(()=>{\n'+source('Colony.js').replace('export function ', 'function ')
    script += '\nconst assets='+json.dumps(assets,separators=(',',':')).replace('</','<\\/')+""";
async function load(name){
    const src=assets[name];
    const raw=typeof Uint8Array.fromBase64==='function'?Uint8Array.fromBase64(src):Uint8Array.from(atob(src),c=>c.charCodeAt(0));
    const stream=new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'));
    const mod=await WebAssembly.compile(await new Response(stream).arrayBuffer());
    if(WebAssembly.Module.imports(mod).length)throw Error('COLONY_INVALID');
    return (await WebAssembly.instantiate(mod)).exports;
}
return createColonyTools(load,async()=>assets.notices,(key,start)=>{
    if(start>1000000n)return null;
    let text='';
    for(let i=Number(start);i<=1000000 && text.length<16;i++)text+=digit(key==='pi'?0:1,i);
    return text;
},portableTrits);
})();
"""
    html = _studio_view(html, engine)
    html = _once(html, 'create();makeWorld();makeIsland(1);resize();choose(10);', script + PORTABLE_CHAT +
                 '\nresize();choose(10);')
    # The initial lagoon has its own terrain. Defer the other generators
    # until their first draw, retaining the original seed and order.
    html = _once(html, '  stars();\n  switch(mode){',
                 '  if(!sky.length)create();\n  stars();\n  switch(mode){')
    html = _once(html, 'tex=new Uint32Array(1024*512);', 'tex=null;')
    html = _once(html, 'function makeWorld(){',
                 'function makeWorld(){\n tex??=new Uint32Array(1024*512);')
    html = _once(html, ' if(provingGround.active)provingGround.draw();else if(mode===10)lagoon();',
                 ' if((mode===3||mode===4)&&!tex)makeWorld();\n'
                 ' if(mode===8&&!pieces.length)makeIsland(island);\n'
                 ' if(provingGround.active)provingGround.draw();else if(mode===10)lagoon();')
    # Clip long spans to the triangle. Both renderers use the same opaque
    # ImageData on little-endian Windows. Reuse its backing buffer.
    start = html.index('function raster(ax,ay,az,bx,by,bz,cx,cy,cz,col){')
    end = html.index('let beachMap=null;', start)
    html = html[:start] + RASTER + html[end:]
    html = _once(html, 'F=c.createImageData(W,H);buf=F.data;',
                 'F=c.createImageData(W,H);buf=F.data;rgba=new Uint32Array(buf.buffer);')
    html = _once(html, 'P[r+2],tone);', 'P[r+2],tone,depth,rgba,W,H);')
    html = _once(html, 'zz[2],faces[i+9])', 'zz[2],faces[i+9],depth,rgba,W,H)')
    html = _once(html, ' let xx=new Float64Array(3),yy=new Float64Array(3),zz=new Float64Array(3);',
                 ' renderTriangles(faces,seaX,seaZ,X,Y,W,H,depth,rgba);\n'
                 ' function renderTriangles(faces,seaX,seaZ,X,Y,W,H,depth,rgba){\n'
                 ' let xx=new Float64Array(3),yy=new Float64Array(3),zz=new Float64Array(3);')
    html = _once(html, ' c.putImageData(F,0,0);\n const fade=', ' }\n c.putImageData(F,0,0);\n const fade=')
    html = _once(html, '  const horizon=Y-lagoonLens()*Math.tan(tilt);', '')
    html = _once(html, ' let background=new Uint32Array(buf.buffer);',
                 ' const background=new Uint32Array(buf.buffer),horizon=Y-lagoonLens()*Math.tan(tilt);')
    # The Windows host caps decompressed HTML at 12 MiB. Keep line breaks
    # and remove indentation only from the plain, single-line-literal XYZ script.
    start = html.index('<script id="xyz">')
    end = html.index('</script>', start)
    xyz = html[start:end]
    if chr(96) not in xyz and '\\\n' not in xyz:
        html = html[:start] + '\n'.join(line.lstrip(' \t') for line in xyz.split('\n')) + html[end:]
    # Store the worker losslessly so the 12 MiB host limit still holds.
    mark = '<script type="text/plain" id="aquarius-v5">'
    start = html.index(mark)+len(mark)
    end = html.index('</script>', start)
    data = html[start:end].encode('utf-8')
    packed = base64.b64encode(gzip.compress(data, compresslevel=6, mtime=0)).decode('ascii')
    html = html[:start]+packed+html[end:]
    html = _once(html,'function launch(move=0){','async function launch(move=0){')
    worker = next(line for line in html.splitlines() if "$('aquarius-v5').textContent" in line)
    html = _once(html, worker, """   aqBusy=true;const ticket=++astroId;
   const src=$('aquarius-v5').textContent.trim();
   const raw=typeof Uint8Array.fromBase64==='function'?Uint8Array.fromBase64(src):Uint8Array.from(atob(src),c=>c.charCodeAt(0));
   let buffer;
   try{
    buffer=await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
   }finally{if(ticket===astroId)aqBusy=false;}
   if(ticket!==astroId)return;
"""+worker.replace("$('aquarius-v5').textContent","buffer"))
    if len(html.encode('utf-8')) >= 12*1024*1024:
        raise ValueError('Logiklabb view exceeds the Windows host limit')
    return html


RASTER = r"""
let rgba;
function raster(ax,ay,az,bx,by,bz,cx,cy,cz,col,depth,pixels,W,H){
 const {max,min,ceil,floor}=Math;
 const x0=max(0,ceil(min(ax,bx,cx))),x1=min(W-1,floor(max(ax,bx,cx)));
 const y0=max(0,ceil(min(ay,by,cy))),y1=min(H-1,floor(max(ay,by,cy)));
 if(x0>x1||y0>y1)return;
 const dx=bx-ax,dy=by-ay,ex=cx-ax,ey=cy-ay,det=dx*ey-dy*ex;
 if(Math.abs(det)<.001)return;
 const u=ey/det,v=-ex/det,m=-dy/det,n=dx/det,l=bz-az,k=cz-az;
 const packed=0xff000000|((col&255)<<16)|(col&65280)|(col>>16);
 const wide=x1-x0>6,um=1/u,mm=1/m,sm=1/(u+m);
 for(let y=y0;y<=y1;y++){
   let r=(x0-ax)*u+(y-ay)*v,s=(x0-ax)*m+(y-ay)*n,o=y*W+x0;
   let lo=0,hi=x1-x0;
   if(wide){
    if(u>0)lo=max(lo,(-.00001-r)*um);else if(u<0)hi=min(hi,(-.00001-r)*um);
    if(m>0)lo=max(lo,(-.00001-s)*mm);else if(m<0)hi=min(hi,(-.00001-s)*mm);
    if(u+m>0)hi=min(hi,(1.00001-r-s)*sm);else if(u+m<0)lo=max(lo,(1.00001-r-s)*sm);
    lo=floor(lo);hi=ceil(hi);
    if(lo>hi)continue;
    r+=lo*u;s+=lo*m;o+=lo;
   }
   for(let x=lo;x<=hi;x++,r+=u,s+=m,o++){
    if(r<-.00001||s<-.00001||r+s>1.00001)continue;
    const z=az+r*l+s*k;
    if(z>depth[o]){depth[o]=z;pixels[o]=packed}
   }
 }
}
"""


PORTABLE_CHAT = r"""
const terminalBox=$('scene-composer'), terminalInput=$('geom-context-prompt');
function openStream(open=true){
 terminalBox.hidden=!open;dirty=true;$('terminal').setAttribute('aria-expanded',String(open));
}
function preset(v){openStream();terminalUI.focus(v)}
$('terminal').onclick=()=>openStream(terminalBox.hidden);
terminalInput.onfocus=()=>{endTour();keys.clear()};
new ResizeObserver(()=>{
 terminalBox.style.setProperty('--tools-top',Math.max(14,$('stage').getBoundingClientRect().bottom-$('tools').getBoundingClientRect().top+9)+'px');
}).observe($('tools'));
let aquariusTurn=null;
const viewTitle=()=>document.querySelector('h1').textContent;
function askLocal(v,t){
 if(!v)throw Error('Ange en fråga.');
 if(/^omni(?: |$)/i.test(v))return omniUI.commands.omni[1](v.slice(5),t);
 const hit=portableTrits.tritAnswer(v);
 if(hit){t.reply(hit.answer,hit.source);return}
 const line=v.trim().toLowerCase().replace(/^(\d+)\s*([+\-*/])\s*(\d+)$/,'$1$2$3');
 if(/^(hej|hallå|hello)[!. ]*$/.test(line))t.reply('Hej! Jag kan visa en plats eller svara med den inbyggda modellen. Skriv /hjälp.','LOGIKLABB');
 else t.reply(predict(line),'HYPERSPACE');
}
function navigate(v,t){
 if(v.toLowerCase()==='@fordon'){t.reply('Provrigg · @focus · @yaris · @natt · @rally 8 · @motorcykel 1 · @cross 1');return}
 if(provingGround.open(v)){t.reply(viewTitle()+' · W gas · S broms · A/D styr · Dra för att rotera','PROVRIGG');return}
 if(/^@hyperspace\s/i.test(v)){choose(11);askLocal(v.slice(12),t);return}
 const aq=/^@(eld|landskap|komponenter)$/i.test(v);
 if(aq&&aqBusy)throw Error('Aquarius arbetar.');
 if(aquariusTurn){aquariusTurn.reply('Föregående scen stängdes.');aquariusTurn=null}
 travel(v);
 if($('err').textContent){t.reply('Okänt resmål. Prova /hjälp.','SCEN');return}
 colony.visit(v);
 if(aq){aquariusTurn=t;t.reply($('answer').textContent,'AQUARIUS');return}
 if(/^@tr[äa]na$/i.test(v)){t.reply('Välj filer i träningspanelen.');return}
 const value=numMode()?' · decimal '+pos+' = '+digit(mode===7?1:0,pos):'';
 t.reply(viewTitle()+value+'\n'+$('caption').textContent,'SCEN');
}
new MutationObserver(()=>{
 if(aquariusTurn&&!aqBusy){
  aquariusTurn.reply($('answer').textContent,'AQUARIUS');aquariusTurn=null
 }
}).observe($('answer'),{childList:true});
const omniUI=portableTrits.attachOmni(()=>run,null,null,colony);
const terminalUI=createLabStream({
 ask:omniUI.ask(askLocal),scene:navigate,stop:()=>{},reset:()=>{colony.reset();aquariusTurn=null},
 intro:'/colony · /qbit · /softspace\nLokal modell · 48*19 · vatten 293 101 0 · gaia 4 · desi 0.6 · norad 15.34\n@strand · @fordon · @landskap · @eld · @nätet · @kurvan · @pi · @e · @träna',
 commands:{
  ...omniUI.commands,...colony.commands,
  matris:['Kör matris · qwen · deepseek · fil',portableTrits.runGate],
  vikter:['Qwen3-235B och DeepSeek R1 · viktprov i XYZ',portableTrits.showWeights],
  trit:['Rotera XYZ-sida 0–105 · /trit 37+25',portableTrits.showTrits],
  start:['Starta vyn',(_,t)=>{if(!run)toggle();t.reply('Igång · '+viewTitle())}],
  paus:['Pausa vyn',(_,t)=>{if(run)toggle();t.reply('Pausad · '+viewTitle())}],
  status:['Visa läge',(_,t)=>t.reply(viewTitle()+' · '+(run?'igång':'pausad')+' · '+$('meter').textContent)],
  fråga:['Fråga den inbyggda modellen',omniUI.ask(askLocal)],
  prov:['96 separata prov, eller prova numerisk indata',(v,t)=>v?askLocal(v,t):omniUI.commands.prov[1](v,t)],
  scen:['Öppna en vy',(v,t)=>navigate(v.startsWith('@')?v:'@'+v,t)],
  adress:['Visa en XYZ-adress',(v,t)=>{
   if(!/^(?:\d{1,978}|max|min)$/.test(v))throw Error('Ange ett heltal, min eller max.');
   episode.open();$('ternary').value=v;$('visitXYZ').click();t.reply($('mapped').textContent,'REGISTER')
  }],
  träna:['Öppna filträning',(_,t)=>navigate('@träna',t)]
 }
});
$('editXYZ').onclick=()=>{$('course').hidden=true;preset('/adress ')};
"""


def _studio_view(html, engine):
    """Bundle Three core geometry only. Rendering uses the portable depth buffer."""
    from pathlib import Path
    vendor = engine.parents[1] / 'knowledge-cell' / 'vendor'
    def source(name):
        return (engine / ('RelationCloud' + name + '.js')).read_text(encoding='utf-8')
    core = (vendor / 'three.core.js').read_text(encoding='utf-8')
    license_text = (vendor / 'LICENSE-three.txt').read_text(encoding='utf-8')
    assert core.count('export {') == 1 and '*/' not in license_text
    types = 'BufferGeometry,Float32BufferAttribute,TorusGeometry,Vector3,Quaternion,BoxGeometry,CylinderGeometry,SphereGeometry,Object3D'
    # Keep the license, omit API documentation from the CPU bundle.
    import re
    core = re.sub(r'/\*\*.*?\*/', '', core, flags=re.S)
    core = '\n'.join(line.strip() for line in core.splitlines()
                      if line.strip() and not line.lstrip().startswith('//'))
    geometry = '/*\n' + license_text + '\n*/\n' + core.split('export {')[0] + '\nreturn {' + types + '};'
    motor = source('Motors') + '\n' + source('Coachwork').split("from './RelationCloudMotors.js';")[1]
    coating = source('PaintSamples') + '\n' + source('VehicleFinish').split("from './RelationCloudPaintSamples.js';")[1].split('export function vehicleFilm')[0]
    studio = Path(__file__).with_name('vehicle_studio.js').read_text(encoding='utf-8')
    # Leave literals, module boundaries and automatic semicolon insertion
    # intact. These generated functions use no multiline strings.
    vehicle = (motor + '\n' + coating).replace('export ', '') + '\n' + studio
    if chr(96) not in vehicle and '\\\n' not in vehicle:
        vehicle = '\n'.join(line.lstrip() for line in vehicle.split('\n'))
    package = ('const provingGround=(()=>{\nconst T=(()=>{\n' + geometry + '\n})();\n'
               + vehicle
               + '\nreturn studio(T,coachwork,vehicle,garage,gearbox,{references,fitPanel,panels,project});})();\n')
    assert '</script' not in package.lower()
    html = _once(html, 'function toggleBeachMap(){', package + 'function toggleBeachMap(){\n if(provingGround.active)return;')
    html = _once(html, 'function choose(n,destination=null){', 'function choose(n,destination=null){\n provingGround.close();')
    html = _once(html, 'function reset(){\n endTour();', 'function reset(){\n endTour();if(provingGround.active){provingGround.resetView();return}')
    html = _once(html, 'if(mode===10)lagoon();', 'if(provingGround.active)provingGround.draw();else if(mode===10)lagoon();')
    html = _once(html, 'const add=(name,fn)=>button(p,name,fn);',
                 'const add=(name,fn)=>button(p,name,fn);if(provingGround.active){provingGround.tools(add);return}')
    html = _once(html, 'function scale(dir){\n endTour();',
                 'function scale(dir){\n endTour();if(provingGround.active){zoom=clamp(zoom*1.12**dir,.56,1.93);dirty=true;return}')
    html = _once(html, "if(!drag&&$('help').hidden&&keys.size)moveView(dt)",
                 "if(provingGround.active){if($('help').hidden&&$('course').hidden)provingGround.tick(dt)}else if(!drag&&$('help').hidden&&keys.size)moveView(dt)")
    return html
