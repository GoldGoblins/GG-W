"""Installed preview/scene resource regression with a bounded invisible Qt render.

Run with the application's installed Windows Python. The real preview QML is
loaded by URL without rewriting or copying it. The scene uses the installed
host geometry seam under the preview's camera, lights, scale and material.
No native window is created, shown or activated by this test. GPU readback
stays in RAM; owned state/cache scratch is removed even when a check fails.
"""
from __future__ import annotations

import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "backend/chat_surface_host.py").is_file())
sys.path.insert(0, str(ROOT))
SOURCE_FILES = (
    "qml/components/GameCharacterPreview.qml",
    "qml/components/GameEngineSurface.qml",
    "backend/chat_surface_host.py",
    "backend/game_engine_geometry.py",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pixel_metrics(image):
    """Reject gradient/border-only and solid captures in both interiors."""
    assert not image.isNull() and (image.width(), image.height()) == (400, 200)
    rows = []
    for left, label in ((0, "actual_preview"), (200, "controlled_scene")):
        foreground, colors = [], Counter()
        for y in range(10, 190):
            background = image.pixelColor(left + 8, y)
            for x in range(10, 190):
                pixel = image.pixelColor(left + x, y)
                colors[pixel.rgba()] += 1
                if max(abs(pixel.red() - background.red()),
                       abs(pixel.green() - background.green()),
                       abs(pixel.blue() - background.blue())) > 16:
                    foreground.append((x, y))
        bounds = ([min(x for x, y in foreground), min(y for x, y in foreground),
                   max(x for x, y in foreground), max(y for x, y in foreground)]
                  if foreground else None)
        rows.append(dict(half=label, foreground_pixels=len(foreground),
                         unique_interior_colors=len(colors), foreground_bounds=bounds))
        assert 150 <= len(foreground) < 24300, rows
        assert len(colors) >= 8 and bounds[2] - bounds[0] >= 4 and bounds[3] - bounds[1] >= 20, rows
    assert all(abs(a - b) <= 5 for a, b in
               zip(rows[0]["foreground_bounds"], rows[1]["foreground_bounds"])), rows
    return rows


def negative_gate_checks():
    """Both backgrounds from the original false-positive capture must fail."""
    from PySide6.QtGui import QColor, QImage

    checks = []
    for kind in ("solid_white", "gradient_preview_and_solid_scene"):
        image = QImage(400, 200, QImage.Format.Format_RGBA8888)
        image.fill(QColor("white"))
        if kind != "solid_white":
            for y in range(200):
                color = QColor(round(52 - 36 * y / 199), round(72 - 46 * y / 199),
                               round(74 - 44 * y / 199))
                for x in range(200):
                    image.setPixelColor(x, y, color)
        try:
            pixel_metrics(image)
        except AssertionError:
            checks.append(dict(case=kind, result="REJECTED_AS_REQUIRED"))
        else:
            raise AssertionError("BACKGROUND_ONLY_FALSE_POSITIVE: " + kind)
    return checks


def invisible_window_type():
    """The public Qt QRhi route; QQuickWindow never gets a platform surface."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import (QGuiApplication, QImage, QRhi, QRhiColorAttachment,
                             QRhiReadbackDescription, QRhiReadbackResult, QRhiRenderBuffer,
                             QRhiTexture, QRhiTextureRenderTargetDescription)
    from PySide6.QtQuick import (QQuickRenderControl, QQuickRenderTarget, QQuickWindow,
                               QSGRendererInterface)
    from shiboken6 import delete

    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Direct3D11)

    class InvisibleWindow(QQuickWindow):
        def __init__(self):
            control = QQuickRenderControl()
            super().__init__(control)
            control.setParent(self)
            self.control = control
            self.gpu_resources = []
            self.rendered_frames = 0
            self.disposed = self.initialized = False
            self.visibility_events = []
            self.visibilityChanged.connect(lambda value: self.visibility_events.append(value.name))

        def assert_invisible(self):
            assert QGuiApplication.platformName() == "windows"
            assert not self.isVisible() and not self.isExposed(), "NATIVE_WINDOW_EXPOSURE_FORBIDDEN"
            assert not self.visibility_events, "VISIBILITY_TRANSITION_FORBIDDEN"

        def create(self):
            raise AssertionError("NATIVE_WINDOW_CREATE_FORBIDDEN")

        def show(self):
            raise AssertionError("NATIVE_SHOW_FORBIDDEN")

        def requestActivate(self):
            raise AssertionError("NATIVE_ACTIVATE_FORBIDDEN")

        def initialize_offscreen(self):
            self.assert_invisible()
            assert self.control.initialize(), "RENDERCONTROL_INITIALIZE_FAILED"
            self.initialized = True
            rhi = self.control.rhi()
            assert rhi is not None
            assert self.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.Direct3D11
            size = QSize(400, 200)
            self.texture = rhi.newTexture(QRhiTexture.Format.RGBA8, size, 1,
                                         QRhiTexture.Flag.RenderTarget | QRhiTexture.Flag.UsedAsTransferSource)
            assert self.texture.create(), "COLOR_TEXTURE_CREATE_FAILED"
            self.gpu_resources.append(self.texture)
            depth = rhi.newRenderBuffer(QRhiRenderBuffer.Type.DepthStencil, size)
            assert depth.create(), "DEPTH_CREATE_FAILED"
            self.gpu_resources.append(depth)
            description = QRhiTextureRenderTargetDescription(QRhiColorAttachment(self.texture), depth)
            target = rhi.newTextureRenderTarget(description)
            renderpass = target.newCompatibleRenderPassDescriptor()
            self.gpu_resources.append(renderpass)
            target.setRenderPassDescriptor(renderpass)
            assert target.create(), "TEXTURE_TARGET_CREATE_FAILED"
            self.gpu_resources.append(target)
            self.setRenderTarget(QQuickRenderTarget.fromRhiRenderTarget(target))
            self.render_frame()

        def render_frame(self, readback=None):
            self.assert_invisible()
            self.control.polishItems()
            self.control.beginFrame()
            try:
                self.control.sync()
                self.control.render()
                if readback is not None:
                    batch = self.control.rhi().nextResourceUpdateBatch()
                    batch.readBackTexture(QRhiReadbackDescription(self.texture), readback)
                    self.control.commandBuffer().resourceUpdate(batch)
            finally:
                self.control.endFrame()
            self.rendered_frames += 1
            self.assert_invisible()

        def readback(self):
            result = QRhiReadbackResult()
            self.render_frame(result)
            assert self.control.rhi().finish() == QRhi.FrameOpResult.FrameOpSuccess
            assert result.pixelSize == QSize(400, 200) and len(result.data) == 400 * 200 * 4, "READBACK_SIZE_FAILED"
            image = QImage(bytes(result.data), 400, 200, 1600, QImage.Format.Format_RGBA8888).copy()
            self.frame_metrics = pixel_metrics(image)
            return image

        def dispose(self):
            if self.disposed:
                return
            self.assert_invisible()
            if self.initialized:
                self.control.rhi().finish()
                self.setRenderTarget(QQuickRenderTarget())
                for resource in reversed(self.gpu_resources):
                    resource.destroy()
                    delete(resource)
                self.gpu_resources.clear()
                self.control.invalidate()
            self.disposed = True

    return InvisibleWindow


def worker():
    from PySide6.QtCore import (QBuffer, QByteArray, QCoreApplication, QEvent,
                              QIODevice, QObject, QUrl, Slot, qVersion)
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
    from PySide6.QtTest import QTest
    from shiboken6 import isValid
    from backend import game_engine_assets as assets, game_engine_native_world as native
    from backend.game_engine_scene_driver import SceneDriver

    assert os.environ.get("QT_QPA_PLATFORM") == "windows"
    assert os.environ.get("GG_GAME_WORLD_NATIVE") == "0"
    Window = invisible_window_type()
    app = QGuiApplication([])
    app.setQuitOnLastWindowClosed(False)

    # Execute only the exact installed host seams, avoiding unrelated app startup.
    tree = ast.parse((ROOT / "backend/chat_surface_host.py").read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ChatSurfaceHost")
    wanted = {"_keep_game_engine_geometry", "gameEnginePreviewItemGeometry",
              "gameEngineItemGeometry", "gameEngineEmblemTexture"}
    methods = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in wanted]
    assert {node.name for node in methods} == wanted
    scope = {"QObject": QObject, "Slot": Slot}
    exec(compile(ast.Module(body=methods, type_ignores=[]), "exact_installed_host_seams", "exec"), scope)

    def init(self):
        QObject.__init__(self)
        self._game_engine_asset_geometry_cache = None

    Host = type("SharedResourceHost", (QObject,), {"__init__": init, **{name: scope[name] for name in wanted}})
    host = Host()
    engine, window, root = None, None, None

    def drain():
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()

    def geometry(value):
        return dict(vertex=sha(bytes(value.vertexData())), index=sha(bytes(value.indexData())),
                    bounds_min=list(value.boundsMin().toTuple()), bounds_max=list(value.boundsMax().toTuple()),
                    stride=value.stride())

    def unique_property_object(owner, name):
        matches = [obj for obj in owner.findChildren(QObject) if obj.metaObject().indexOfProperty(name) >= 0]
        assert len(matches) == 1, (name, [obj.metaObject().className() for obj in matches])
        return matches[0]

    def is_null(obj, name):
        expression = QQmlExpression(qmlContext(obj), obj, name + " === null")
        value = expression.evaluate()
        assert not expression.hasError(), expression.error().toString()
        return value[0] if isinstance(value, tuple) else value

    try:
        resource = assets.procedural_item_asset("item.own036-lantern", "ITEM")
        scene = host.gameEngineItemGeometry(resource["geometry_key"], resource["asset_class"])
        assert all(host.gameEngineItemGeometry(resource["geometry_key"], resource["asset_class"]) is scene for _ in range(6))
        scene_data = geometry(scene)
        assert scene_data["stride"] == 40
        qml = '''import QtQuick
import QtQuick3D
Item {
 id:lab;width:400;height:200
 property var equipment:[{instance_id:"own-resource036",definition_id:"item.own036-lantern",name:"Egen036-lykta",kind:"ITEM",visual:{asset_id:"item.own036-lantern",scale:[1,1,1],base_color:"#d6d6d6",roughness:.42,metalness:.34},attachment:{rest:[0,0,0]}}]
 property var gameValue:({surfaceHost:probeHost,selectedAsset:({}),assets:{static_items:({})}})
 onEquipmentChanged:if(left && left.item)left.item.equipment=equipment
 Loader {id:left;objectName:"ownPreviewLoader";width:200;height:200
  source:"GameCharacterPreview.qml"
  onLoaded:{item.objectName="ownPreview";item.game=lab.gameValue;item.equipment=lab.equipment}}
 View3D {x:200;width:200;height:200
  environment:SceneEnvironment {backgroundMode:SceneEnvironment.Color;clearColor:"#223435";antialiasingMode:SceneEnvironment.MSAA;antialiasingQuality:SceneEnvironment.High}
  camera:PerspectiveCamera {position:Qt.vector3d(0,.13,2.65);clipNear:.02;clipFar:100;fieldOfView:42}
  DirectionalLight {eulerRotation:Qt.vector3d(-37,-32,0);color:"#ffe2b3";brightness:2.4}
  DirectionalLight {eulerRotation:Qt.vector3d(-18,145,0);color:"#a8cddd";brightness:1.3}
  Model {objectName:"ownSceneModel";property bool nativeVisible:true;property string entityId:"own-resource036";geometry:probeHost.gameEngineItemGeometry("item.own036-lantern","ITEM")
   materials:PrincipledMaterial {objectName:"ownSceneMaterial";baseColor:"#d6d6d6";roughness:.42;metalness:.34}}
 }
}'''
        warnings = []
        engine = QQmlEngine()
        engine.rootContext().setContextProperty("probeHost", host)
        engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
        component = QQmlComponent(engine)
        component.setData(qml.encode(), QUrl.fromLocalFile(str(ROOT / "qml/components/SharedResourceFixture.qml")))
        assert component.isReady(), [error.toString() for error in component.errors()]
        root = component.create()
        assert root is not None
        window = Window()
        window.resize(400, 200)
        root.setParentItem(window.contentItem())
        for _ in range(3):
            app.processEvents()
        preview = root.findChild(QObject, "ownPreview")
        assert preview is not None
        material = unique_property_object(preview, "baseColorMap")
        texture = unique_property_object(preview, "textureData")
        caches = host._preview_item_geometry_caches
        assert len(caches) == 1
        preview_geometry = next(iter(next(iter(caches.values()))._items.values()))
        assert preview_geometry is not scene and geometry(preview_geometry) == scene_data
        assert len(host._game_engine_asset_geometry_cache._items) == 1
        scene_node = root.findChild(QObject, "ownSceneModel")
        scene_material = root.findChild(QObject, "ownSceneMaterial")
        assert scene_node.property("geometry") is scene
        material_values = {name: material.property(name) for name in ("roughness", "metalness")}
        assert material_values == {name: scene_material.property(name) for name in material_values}
        assert material.property("baseColor") == scene_material.property("baseColor")
        camera = unique_property_object(preview, "fieldOfView")
        assert all(abs(a - b) < 1e-6 for a, b in zip(camera.property("position").toTuple(), (0, .13, 2.65)))
        assert camera.property("fieldOfView") == 42
        lights = [obj for obj in preview.findChildren(QObject)
                  if obj.metaObject().indexOfProperty("brightness") >= 0
                  and obj.metaObject().indexOfProperty("eulerRotation") >= 0]
        actual_lights = sorted(tuple(obj.property("eulerRotation").toTuple())
                               + (obj.property("color").name(), obj.property("brightness")) for obj in lights)
        expected_lights = sorted([(-37, -32, 0, "#ffe2b3", 2.4), (-18, 145, 0, "#a8cddd", 1.3)])
        assert len(actual_lights) == len(expected_lights)
        assert all(actual[:4] == expected[:4] and abs(actual[4] - expected[4]) < 1e-6
                   for actual, expected in zip(actual_lights, expected_lights))
        models = [obj for obj in preview.findChildren(QObject)
                  if obj.metaObject().indexOfProperty("geometry") >= 0
                  and obj.property("geometry") is preview_geometry]
        assert len(models) == 1 and models[0].property("scale").toTuple() == (1, 1, 1)
        driver = SceneDriver()
        assert native._lib is None
        assert driver.register(scene_node, "own-resource036")
        for tick in range(3):
            driver.update({"state": "PAUSED", "player": {"time_s": tick}, "render": {"entities": [
                {"id": "own-resource036", "kind": "PROP", "x": 0, "y": 0, "z": 0, "yaw": 0}]}})
        assert driver.nodes["own-resource036"] is scene_node
        assert scene_node.property("entityId") == "own-resource036" and scene_node.property("geometry") is scene
        assert is_null(material, "baseColorMap") and preview.property("optionalMaterialNotice") == ""
        equipment = root.property("equipment").toVariant()
        equipment[0]["visual"]["base_color_map"] = "owned-unavailable-optional-material"
        root.setProperty("equipment", equipment)
        drain()
        preview = root.findChild(QObject, "ownPreview")
        material = unique_property_object(preview, "baseColorMap")
        texture = unique_property_object(preview, "textureData")
        absent = dict(texture_data_missing=is_null(texture, "textureData"),
                      base_map_is_null=is_null(material, "baseColorMap"), notice=preview.property("optionalMaterialNotice"))
        assert absent["texture_data_missing"] and absent["base_map_is_null"]
        assert "Valfritt material saknas" in absent["notice"] and "Basmaterial används" in absent["notice"]
        assert geometry(scene) == scene_data
        root.setProperty("equipment", [dict(equipment[0], visual={key: value for key, value in equipment[0]["visual"].items()
                                                                 if key != "base_color_map"})])
        drain()
        preview = root.findChild(QObject, "ownPreview")
        material = unique_property_object(preview, "baseColorMap")
        assert preview.property("optionalMaterialNotice") == "" and is_null(material, "baseColorMap")
        window.initialize_offscreen()
        QTest.qWait(180)
        window.render_frame()
        QTest.qWait(40)
        capture = window.readback()
        raw = QByteArray()
        buffer = QBuffer(raw)
        buffer.open(QIODevice.WriteOnly)
        assert capture.save(buffer, "PNG")
        buffer.close()
        loader = root.findChild(QObject, "ownPreviewLoader")
        loader.setProperty("active", False)
        drain()
        assert not isValid(preview_geometry) and isValid(scene) and geometry(scene) == scene_data and len(caches) == 0
        assert driver.nodes["own-resource036"] is scene_node and scene_node.property("entityId") == "own-resource036"
        loader.setProperty("active", True)
        drain()
        assert len(caches) == 1
        reopened = next(iter(next(iter(caches.values()))._items.values()))
        assert geometry(reopened) == scene_data
        result = dict(status="PASS_INSTALLED_SHARED_RESOURCE", resource=resource["id"],
                      scene_requests=7, scene_unique_geometries=1, preview_caches_before_destroy=1,
                      preview_caches_after_destroy=0, reopened_preview_caches=1,
                      same_vertex_index_bytes_and_bounds=scene_data, missing_optional_material=absent,
                      restored_ordinary_preview=True, retained_scene_id="own-resource036",
                      preview_destroy_preserves_scene=True,
                      light_material_conditions=dict(camera=[0, .13, 2.65, 42],
                          lights=[[-37, -32, 0, "#ffe2b3", 2.4], [-18, 145, 0, "#a8cddd", 1.3]],
                          roughness=material_values["roughness"], metalness=material_values["metalness"],
                          base_color="#d6d6d6", scale=[1, 1, 1]),
                      render=dict(size=[400, 200], warmup_ms=220,
                          source="Unchanged installed GameCharacterPreview.qml loaded by URL plus controlled actual scene host seam",
                          pixel_equivalence_claim=False, image_sha256=sha(bytes(raw)),
                          renderer="QQuickRenderControl / D3D11 QRhi texture target / GPU texture readback",
                          platform="windows", native_window_visible=False, native_window_exposed=False,
                          visibility_events=window.visibility_events, frames=window.rendered_frames,
                          pixel_metrics=window.frame_metrics, qt_version=qVersion()))
        window.dispose()
        root.deleteLater()
        drain()
        root = None
        engine.deleteLater()
        drain()
        engine = None
        assert isValid(scene), "preview/engine destruction removed retained scene geometry"
        assert not warnings, warnings
        result.update(warnings=warnings, normal_cleanup=True)
        return result
    finally:
        if window is not None and isValid(window):
            window.dispose()
        for obj in (root, engine, window, host):
            if obj is not None and isValid(obj):
                obj.deleteLater()
                drain()


def main():
    if sys.argv[1:] == ["--worker"]:
        print(json.dumps(worker(), ensure_ascii=False))
        return
    from backend.test_artifact_budget import ArtifactBudget

    assert sys.argv[1:] in ([], ["--self-check"]), "Use --self-check or no arguments"
    sources = {path: sha((ROOT / path).read_bytes()) for path in SOURCE_FILES}
    started = time.monotonic()
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
        negative = negative_gate_checks()
        budget.check_budget()
        if sys.argv[1:] == ["--self-check"]:
            result = dict(status="PASS_NEGATIVE_GATES_ONLY", negative_gate_checks=negative,
                          scene_rendered=False)
        else:
            assert sys.platform == "win32", "This D3D11 regression requires installed Windows Qt"
            env = dict(os.environ, QT_QPA_PLATFORM="windows", QSG_RHI_BACKEND="d3d11",
                       QSG_RHI_PREFER_SOFTWARE_RENDERER="1", QML_DISABLE_DISK_CACHE="1",
                       PYTHONDONTWRITEBYTECODE="1", GG_GAME_WORLD_NATIVE="0",
                       GG_DESKTOP_STATE_ROOT=str(budget.path / "state"),
                       GG_DESKTOP_DATA_ROOT=str(budget.path / "data"), XDG_CACHE_HOME=str(budget.path / "cache"),
                       TEMP=str(budget.path), TMP=str(budget.path))
            env.pop("QT_QUICK_BACKEND", None)
            run = subprocess.run([sys.executable, "-X", "utf8", "-B", str(Path(__file__).resolve()), "--worker"],
                                 cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                                 timeout=18, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            assert run.returncode == 0, {"exit": run.returncode, "stderr": run.stderr[-2400:], "stdout": run.stdout[-1200:]}
            result = json.loads(run.stdout)
            assert result["status"] == "PASS_INSTALLED_SHARED_RESOURCE", result
            assert not run.stderr, run.stderr[-2400:]
            result["negative_gate_checks"] = negative
        result["budget_final"] = budget.check_budget()
    result.update(seconds=round(time.monotonic() - started, 3), scratch_removed=not budget.path.exists(),
                  source_pins=sources, sources_unchanged=all(sha((ROOT / path).read_bytes()) == pin
                                                          for path, pin in sources.items()))
    assert result["scratch_removed"] and result["sources_unchanged"], result
    encoded = json.dumps(result, ensure_ascii=False)
    assert len(encoded.encode("utf-8")) < 1024**2
    print(encoded)


if __name__ == "__main__":
    main()
