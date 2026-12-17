"""Light the playable Merlin mesh in an isolated Blender 4.2 Cycles scene.

Run with Python from the GG root. No live Blender session or add-on is used.
"""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]

# Keep geometry, UVs and the idle pose owned by the game. Map game up to Z.
EXPORT = """
import fs from 'node:fs';
import * as T from './qml/knowledge-cell/vendor/three.module.js';
import {astronomerSkin,contactKey} from './qml/components/engine/RelationCloudAstronomer.js';
import {poseFigure} from './qml/components/engine/RelationCloudSprite.js';
const g=astronomerSkin(), joints=Array.from({length:11},()=>new T.Matrix4());
poseFigure(joints,[0,0,0],4.7,'merlin');
const {position:p,binding:b,partInfo:d}=g.attributes, vertices=[];
for(let i=0;i<p.count;i++){
    const q=new T.Vector3().fromBufferAttribute(p,i);
    const alt=q.clone().applyMatrix4(joints[b.getX(i)]);
    q.applyMatrix4(joints[d.getZ(i)]).lerp(alt,b.getY(i));
    let u=d.getX(i),v=d.getY(i),m=d.getW(i);
    if(m===4||m===5){
        const freq=m===4?7:6;
        u=p.getY(i)*freq;v=(p.getZ(i)+p.getX(i))*freq;
    }
    vertices.push([-q.z,-q.x,q.y,u,1-v,m]);
}
fs.writeFileSync(process.argv[1],JSON.stringify([vertices,Array.from(g.index.array),contactKey(g)]));
"""


def surface(bpy, index):
    material = bpy.data.materials.new(f"Merlin {index}")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    connect = material.node_tree.links.new
    shader = nodes.get("Principled BSDF").inputs
    metal = index == 4
    textile = index in (0, 2, 8, 10)
    shader["Roughness"].default_value = .29 if metal else .74 if textile else .52
    if index == 7:
        shader["Base Color"].default_value = (.008, .29, .41, 1)
        shader["Roughness"].default_value = .16
        return material
    if metal:
        shader["Metallic"].default_value = 1
    if textile:
        shader["Sheen Weight"].default_value = .11
    if index == 1:
        shader["Subsurface Weight"].default_value = .13
        shader["Subsurface Scale"].default_value = .0013

    plate = ("Head" if index in (1, 6, 12) else "Side" if index in (2, 3, 11)
             else "Materials" if index in (4, 5, 8, 10) else "")
    path = ROOT / "qml/components/engine" / f"RelationCloudStargazer{plate}.png"
    image = nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(str(path), check_existing=True)
    if plate == "Materials":
        # Match the four swatches and their gutters in the WebGL material.
        uv = nodes.new("ShaderNodeTexCoord")
        repeat = nodes.new("ShaderNodeVectorMath")
        repeat.operation = "FRACTION"
        fit = nodes.new("ShaderNodeVectorMath")
        fit.operation = "MULTIPLY_ADD"
        fit.inputs[1].default_value = (.474, .474, 1)
        fit.inputs[2].default_value = (.513 if index in (4, 10) else .013,
                                       .513 if index in (8, 10) else .013, 0)
        connect(uv.outputs["UV"], repeat.inputs[0])
        connect(repeat.outputs[0], fit.inputs[0])
        connect(fit.outputs[0], image.inputs["Vector"])
    connect(image.outputs["Color"], shader["Base Color"])
    if textile or metal:
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = .21
        bump.inputs["Distance"].default_value = .00035
        connect(image.outputs["Color"], bump.inputs["Height"])
        connect(bump.outputs["Normal"], shader["Normal"])
    return material


def bake_contact(bpy, scene, model, folder, key):
    """Sample both sides of open ribbons. Store only soft, local occlusion."""
    import struct

    mesh = model.data
    layer = mesh.color_attributes.new(name="Contact", type="FLOAT_COLOR", domain="POINT")
    mesh.color_attributes.active_color = layer
    shader = bpy.data.materials.new("Contact")
    shader.use_nodes = True
    nodes = shader.node_tree.nodes
    connect = shader.node_tree.links.new
    lighter = nodes.new("ShaderNodeMath")
    lighter.operation = "MAXIMUM"
    for inside in (0, 1):
        hemisphere = nodes.new("ShaderNodeAmbientOcclusion")
        hemisphere.inside = bool(inside)
        hemisphere.samples = 32
        hemisphere.inputs["Distance"].default_value = .104
        connect(hemisphere.outputs["AO"], lighter.inputs[inside])
    emission = nodes.new("ShaderNodeEmission")
    connect(lighter.outputs[0], emission.inputs[0])
    connect(emission.outputs[0], nodes.get("Material Output").inputs["Surface"])
    for i in range(len(mesh.materials)):
        mesh.materials[i] = shader
    bpy.context.view_layer.objects.active = model
    model.select_set(True)
    scene.cycles.samples = 2
    bpy.ops.object.bake(type="EMIT", target="VERTEX_COLORS")
    values = bytes(round(min(1, max(0, v.color[0])) * 255) for v in layer.data)
    if max(values) - min(values) < 70 or len(values) != len(mesh.vertices):
        raise ValueError("Invalid vertex bake")
    header = struct.pack("<4sIII", b"AO02", len(values), len(mesh.loops), key)
    (folder / "contact.bin").write_bytes(header + values)


def render(folder):
    import bpy
    from mathutils import Vector

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 20
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.max_bounces = 5
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.world = bpy.data.worlds.new("Slate")
    scene.world.color = (.053, .071, .105)

    vertices, indices, key = json.loads((folder / "figure.json").read_text())
    mesh = bpy.data.meshes.new("Merlin")
    mesh.from_pydata([v[:3] for v in vertices], [], list(zip(*[iter(indices)] * 3)))
    if mesh.validate():
        raise ValueError("Invalid game geometry")
    uv = mesh.uv_layers.new(name="Stargazer")
    uv.data.foreach_set("uv", [n for loop in mesh.loops for n in vertices[loop.vertex_index][3:5]])
    materials = sorted({v[5] for v in vertices})
    for index in materials:
        mesh.materials.append(surface(bpy, index))
    for poly in mesh.polygons:
        poly.material_index = materials.index(vertices[poly.vertices[0]][5])
        poly.use_smooth = True
    mesh.update()
    model = bpy.data.objects.new("Merlin", mesh)
    scene.collection.objects.link(model)

    def aim(data, location, height):
        obj = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector((0, 0, height)) - obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    camera = bpy.data.cameras.new("Portrait")
    camera.lens = 65
    scene.camera = aim(camera, (.63, -1.57, 1.53), 1.468)
    for name, pos, power, size, colour in (
        ("Window", (-1.4, -1.6, 2.45), 175, 1.25, (1, .84, .68)),
        ("Sky", (1.6, -1.4, 1.68), 95, 1.6, (.65, .80, 1)),
        ("Rim", (.15, 1.4, 2.05), 220, 1, (1, .70, .44)),
    ):
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.energy, lamp.shape, lamp.size, lamp.color = power, "DISK", size, colour
        aim(lamp, pos, 1.55)
    scene.render.resolution_x, scene.render.resolution_y = 840, 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 94
    scene.render.filepath = str(folder / "portrait.jpg")
    bpy.ops.render.render(write_still=True)
    if "--bake" in sys.argv:
        bake_contact(bpy, scene, model, folder, key)


def main():
    sys.path.insert(0, str(ROOT))
    from backend.test_artifact_budget import ArtifactBudget

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New .jpg path")
    parser.add_argument("--bake", type=Path, help="New .bin path for vertex contact")
    parser.add_argument("--blender", default=shutil.which("blender") or
                        "C:/Program Files/Blender Foundation/Blender 4.2/blender.exe")
    args = parser.parse_args()
    if args.output.exists() or args.output.suffix.lower() != ".jpg":
        parser.error("Choose an unused .jpg path")
    if args.bake and (args.bake.exists() or args.bake.suffix.lower() != ".bin"):
        parser.error("Choose an unused .bin path")
    with tempfile.TemporaryDirectory() as td, ArtifactBudget(Path(td)) as budget:
        folder = budget.path
        subprocess.run(["node", "--input-type=module", "--eval", EXPORT, str(folder / "figure.json")],
                       check=True, cwd=ROOT, timeout=20)
        budget.check_budget()
        run = subprocess.run([args.blender, "--background", "--factory-startup", "--disable-autoexec",
                              "--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
                              "--", *(["--bake"] if args.bake else []), str(folder)],
                             cwd=ROOT, timeout=165, capture_output=True,
                             env=dict(os.environ, TEMP=td, TMP=td, TMPDIR=td))
        if run.returncode:
            raise RuntimeError((run.stdout + run.stderr)[-1450:].decode(errors="replace"))
        budget.check_budget()
        jpg = (folder / "portrait.jpg").read_bytes()
        if not (jpg.startswith(b"\xff\xd8") and jpg.endswith(b"\xff\xd9")):
            raise ValueError("Missing or incomplete Cycles image")
        with args.output.open("xb") as out:
            out.write(jpg)
        if args.bake:
            with args.bake.open("xb") as out:
                out.write((folder / "contact.bin").read_bytes())
        print(f"Cycles portrait {len(jpg)} bytes. Scratch {budget.check_budget()}")


if __name__ == "__main__":
    if "bpy" in sys.modules and "--" in sys.argv:
        render(Path(sys.argv[-1]))
    else:
        main()
