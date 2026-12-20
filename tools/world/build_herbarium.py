"""Bake the offline plant library from the pinned WeedsJS geometry API.

From the application root, python -m tools.world.build_herbarium
Node 24 runs only the named geometry module graph, with the application's
Three core, read permission on a private scratch tree and no npm scripts.
"""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
from posixpath import normpath, join, dirname
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile

from backend.test_artifact_budget import ArtifactBudget


ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / 'qml/components/engine'
PIN = '61e8996336a2bcd4471cc1c79b4be88d381d1bb6'
TREE = '31e97e27e0db37040ca61c944bcae01af6fbb47ec9be9db3ae116eb2c0516caf'
SOURCE = 'https://codeload.github.com/maxliebscher/WeedsJS/tar.gz/' + PIN


def geometry():
    p = subprocess.run([
        'curl.exe' if os.name == 'nt' else 'curl', '--disable', '--proto', '=https',
        '--proto-redir', '=https', '--location', '--fail', '--silent',
        '--max-time', '160', '--max-filesize', '96000000', SOURCE,
    ], check=True, capture_output=True, timeout=165)
    modules, files = {}, {}
    with tarfile.open(fileobj=io.BytesIO(p.stdout), mode='r:gz') as f:
        for record in f:
            path = record.name.partition('/')[2]
            if record.isfile() and re.fullmatch(r'(?:src/[-_a-zA-Z0-9/]+\.js|LICENSE|package\.json)', path):
                if record.size > 4000000 or path in files:
                    raise ValueError('Invalid plant source')
                files[path] = f.extractfile(record).read().decode('utf-8')

    def visit(path):
        if path in modules:
            return
        modules[path] = src = files[path]
        for dep in re.findall(r"(?m)^(?:export|import)\s*\{[^}]*\}\s*from\s*[\x22']([^\x22']+)", src):
            if dep != 'three':
                name = normpath(join(dirname(path), dep))
                if not dep.startswith('.') or not name.startswith('src/'):
                    raise ValueError('External geometry dependency')
                visit(name)

    visit('src/geometry.js')
    if hashlib.sha256(json.dumps(modules, sort_keys=True).encode()).hexdigest() != TREE:
        raise ValueError('Check WeedsJS geometry version')
    if json.loads(files['package.json'])['version'] != '0.24.1':
        raise ValueError('Release mismatch')
    return modules, files['LICENSE']


# Metres, organ attachment and local normal. Keep two bytes per position
# component at a common scale per plant. Geometry has no node material,
# texture or baked exposure. Pigment uses a square root transfer for dark
# foliage, preserving the small supra-unit reflectances in flower models.
BAKE = r"""
import {plantCatalog, getPlantData} from './src/geometry.js'
const clamp = (x,lo,hi) => Math.min(hi,Math.max(lo,Math.round(x)))
const unit = x => clamp(x*255,0,255)
const record = (b) => {
    const n=Buffer.alloc(4)
    n.writeUInt32LE(b.length)
    process.stdout.write(n)
    process.stdout.write(b)
}
for (const [id,plant] of Object.entries(plantCatalog)) {
    const {label,group,scientificName,nameScope,height,distances,profile}=plant
    const variants=Math.min(3,plant.variants)
    record(Buffer.from(JSON.stringify({id,label,group,scientificName,nameScope,height,
        distances:distances.slice(0,2),variants,flex:profile.flex??.33})))
    for (let variant=0;variant<variants;variant++) for (const lod of ['far','mid','near']) {
        const {index,attributes:a}=getPlantData(id,{seed:18926,variant,lod})
        const n=a.position.length/3,m=index.length
        if (!n||n>65535||!m||m%3||index.some(x=>x>=n)) throw Error('Topology '+id)
        for(const v of Object.values(a))if(!v.every(Number.isFinite))throw Error('Vertex '+id)
        let limit=1
        for(const v of [a.position,a.joint])for(const x of v)limit=Math.max(limit,Math.abs(x))
        const size=Math.ceil(limit*10)/10/32767
        const b=Buffer.alloc(12+22*n+2*m)
        b.writeUInt32LE(n)
        b.writeUInt32LE(m,4)
        b.writeFloatLE(size,8)
        for(let i=0;i<n;i++){
            const start=12+22*i
            for(let j=0;j<3;j++){
                const k=3*i+j
                b.writeInt16LE(Math.round(a.position[k]/size),start+2*j)
                b.writeInt16LE(Math.round(a.joint[k]/size),start+6+2*j)
                b.writeInt8(clamp(127*a.normal[k],-127,127),start+12+j)
                b[start+15+j]=clamp(204*Math.sqrt(Math.max(0,a.color[k])),0,255)
            }
            b[start+18]=unit(a.transmission[i])
            b[start+19]=clamp(a.organ[i],0,255)
            b[start+20]=unit(a.uv[2*i])
            b[start+21]=unit(a.uv[2*i+1])
        }
        for(let i=0;i<m;i++)b.writeUInt16LE(index[i],12+22*n+2*i)
        record(b)
    }
}
"""


def bake():
    modules, notice = geometry()
    with tempfile.TemporaryDirectory() as root, ArtifactBudget(Path(root).resolve()) as temp:
        dest = temp.path
        (dest / 'package.json').write_text('{"type":"module"}')
        for path, code in modules.items():
            src = dest / path
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_text(code.replace("from 'three'", "from '../three.core.js'"), encoding='utf8')
        shutil.copyfile(ROOT / 'qml/knowledge-cell/vendor/three.core.js', dest / 'three.core.js')
        temp.check_budget()
        result = subprocess.run([
            shutil.which("node"), '--permission', '--allow-fs-read=' + str(dest),
            '--max-old-space-size=1024', '--input-type=module', '-',
        ], cwd=dest, input=BAKE.encode('utf8'), stdout=subprocess.PIPE,
            env={k: os.environ[k] for k in ('SystemRoot','windir') if k in os.environ},
            check=True, timeout=180)
        wire = io.BytesIO(result.stdout)

        def item():
            size, = struct.unpack('<I', wire.read(4))
            value = wire.read(size)
            if len(value) != size:
                raise ValueError('Truncated plant buffer')
            return value

        atlas, records = dest / 'plants.bin', {}
        previous = [0, 0, 0]
        with atlas.open('wb') as out:
            out.write(b'GGHERB01')
            while wire.tell() < len(result.stdout):
                spec = json.loads(item())
                blocks = spec['blocks'] = []
                records[spec['id']] = spec
                for i in range(3*spec['variants']):
                    data = item()
                    n, m, scale = struct.unpack_from('<IIf', data)
                    if len(data) != 12 + n*22 + m*2 or not (0 < scale < .001):
                        raise ValueError('Geometry format')
                    blob = gzip.compress(data, compresslevel=5, mtime=0)
                    if gzip.decompress(blob) != data:
                        raise ValueError('Plant codec')
                    previous[i % 3] += m//3
                    blocks.append([out.tell(), len(blob), m//3])
                    out.write(blob)
                if len(records) % 32 == 0:
                    out.flush()
                    temp.check_budget()
        if len(records) != 174:
            raise ValueError('Incomplete herbarium')
        print('WeedsJS', len(records), 'forms, triangles by LOD', previous, 'bytes', atlas.stat().st_size,
              'scratch', temp.check_budget()['artifact_bytes'], flush=True)
        index = '// Generated with WeedsJS 0.24.1 (MIT) by tools/world/build_herbarium.py\n'
        index += 'export const herbarium=' + json.dumps(records, ensure_ascii=False, separators=(',', ':')) + ';\n'
        (ENGINE / 'RelationCloudPlants.js').write_text(index, encoding='utf8', newline='\n')
        (ENGINE / 'LICENSE-WeedsJS.txt').write_text(notice, encoding='utf8', newline='\n')
        atlas.replace(ENGINE / 'RelationCloudHerbarium.bin')


if __name__ == '__main__':
    bake()
