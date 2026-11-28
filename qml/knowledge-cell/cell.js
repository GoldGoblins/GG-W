(() => {
    "use strict";

    // Coordinates use the original illustration's pixel space.
    const imageWidth = 1536;
    const imageHeight = 1024;
    const preset = new URLSearchParams(location.search).get("preset") === "mitochondrion"
        ? "mitochondrion" : "cell";
    const framing = preset === "mitochondrion"
        ? { x: 539, y: 684, width: 440, height: 335 }
        : { x: imageWidth / 2, y: imageHeight / 2, width: imageWidth, height: imageHeight };
    const cellParts = {
        nucleus: {
            name: "Cellkärna",
            preview: "Här finns det mesta av cellens DNA.",
            caption: "Dubbelt kärnhölje · illustrativ visning",
            animation: "nuclear-envelope",
            color: 0xd3b5ff,
            center: [715, 387],
            lift: [-45, 26, 0.055],
            contour: [[519,343], [540,295], [568,247], [610,216], [654,198], [704,187], [758,193],
                [820,215], [868,251], [898,300], [911,355], [914,409], [902,465], [877,514],
                [836,549], [788,573], [740,581], [691,575], [641,560], [602,543], [562,512],
                [535,469], [519,422], [513,383]]
        },
        mitochondrion: {
            name: "Mitokondrie",
            preview: "Här bildas mycket av cellens ATP.",
            caption: "Inre membranets veck · illustrativ visning",
            animation: "cristae",
            color: 0xffbc9b,
            center: [1104, 290],
            lift: [32, 26, -0.09],
            contour: [[1016,220], [1038,201], [1064,193], [1096,198], [1129,215], [1163,244],
                [1189,281], [1203,318], [1205,347], [1191,372], [1169,388], [1143,392], [1121,386],
                [1097,373], [1078,350], [1054,329], [1030,310], [1014,286], [1008,255]],
            folds: [
                [1030,253], [1040,232], [1063,216], [1073,222], [1065,239], [1048,257],
                [1053,269], [1068,268], [1087,244], [1101,236], [1109,244], [1099,259],
                [1082,279], [1086,288], [1103,285], [1124,262], [1138,262], [1139,275],
                [1123,289], [1108,302], [1112,315], [1128,315], [1146,297], [1163,289],
                [1171,300], [1160,316], [1145,332], [1148,345], [1160,345], [1180,329], [1189,334]
            ]
        },
        golgi: {
            name: "Golgiapparat",
            preview: "Bearbetar och sorterar bland annat proteiner.",
            caption: "Staplade cisterner · illustrativ visning",
            animation: "cisternae",
            color: 0xffd581,
            center: [1104, 624],
            lift: [49, -23, 0.07],
            contour: [[942,635], [953,621], [941,600], [953,578], [975,564], [1006,565], [1031,551],
                [1051,532], [1066,527], [1068,507], [1074,487], [1088,489], [1089,514], [1102,500],
                [1108,470], [1127,452], [1147,459], [1154,480], [1172,473], [1187,470], [1194,487],
                [1186,506], [1198,513], [1204,541], [1221,535], [1238,542], [1243,573], [1252,603],
                [1251,639], [1257,675], [1254,694], [1243,716], [1247,738], [1235,758], [1214,749],
                [1188,758], [1163,769], [1132,765], [1097,759], [1077,780], [1058,782], [1044,762],
                [1040,740], [1009,730], [977,706], [951,673]]
        }
    };
    // The close-up traces the second mitochondrion in the illustration.
    const parts = preset === "mitochondrion" ? {
        mitochondrion: {
            ...cellParts.mitochondrion,
            center: [532, 691],
            lift: [34, 22, 0.08],
            contour: [[412,608], [429,590], [452,583], [481,585], [509,593], [541,607],
                [575,627], [610,651], [637,676], [658,705], [670,734], [665,759], [648,784],
                [624,798], [596,805], [566,800], [532,788], [499,772], [466,751], [440,731],
                [420,707], [405,681], [395,657], [398,632]],
            folds: [
                [425,637], [442,625], [462,603], [477,602], [484,610], [476,622], [456,644],
                [454,659], [466,662], [479,651], [501,626], [517,620], [531,624], [534,632],
                [525,645], [504,667], [502,679], [514,686], [530,674], [550,651], [565,648],
                [579,655], [576,666], [562,680], [545,698], [543,709], [554,717], [568,708],
                [592,684], [606,680], [619,692], [617,706], [599,728], [599,741], [609,750],
                [624,746], [636,721], [646,717], [653,728], [649,748]
            ]
        }
    } : cellParts;
    const stage = document.querySelector("#cell-stage");
    const canvas = document.querySelector("#cell-canvas");
    const tooltip = document.querySelector("#cell-tooltip");
    const caption = document.querySelector("#cell-caption");
    const buttons = [...document.querySelectorAll("[data-part]")].filter(button => {
        if (Object.hasOwn(parts, button.dataset.part)) return true;
        button.remove();
        return false;
    });
    if (preset === "mitochondrion") {
        document.title = "Mitokondrie i närbild";
        document.querySelector("main").setAttribute("aria-label", "Interaktiv närbild av en mitokondrie");
        document.querySelector("nav").setAttribute("aria-label", "Utforska mitokondrien");
        canvas.setAttribute("aria-label", "Illustrativ närbild av en valbar mitokondrie");
    }
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const state = { ready: false, error: "", selected: "", hovered: "", progress: 0 };
    let bridge, renderer, camera, scene, raycaster, pointer;
    let raster = { left: 0, top: 0, width: 0, height: 0 };
    let viewport = { left: 0, top: 0, width: 0, height: 0 };
    let frameRequest = 0;
    let animatedPart = "";
    let animationStart = 0;
    let initialProgress = 0;

    function setReady(ok) {
        state.ready = ok;
        bridge?.setReady(ok, preset);
    }

    function connectNative() {
        if (!window.qt?.webChannelTransport) return;
        const script = document.createElement("script");
        script.src = "qrc:///qtwebchannel/qwebchannel.js";
        script.onload = () => {
            new window.QWebChannel(window.qt.webChannelTransport, channel => {
                bridge = channel.objects.cellBridge;
                if (state.ready || state.error) bridge?.setReady(state.ready, preset);
            });
        };
        document.head.append(script);
    }

    function status() {
        return {
            ...state,
            preset,
            animation: animatedPart ? parts[animatedPart].animation : "",
            meshCount: Object.values(parts).filter(part => part.hit).length,
            raster: { ...raster }
        };
    }

    function select(id, notifyNative = false) {
        if (!state.ready || (id && !Object.hasOwn(parts, id))) return false;
        if (id === state.selected) return true;
        if (id && id !== animatedPart) {
            animatedPart = id;
            state.progress = 0;
        }
        initialProgress = state.progress;
        animationStart = performance.now();
        state.selected = id;
        if (!id) queueHover("");
        caption.textContent = parts[id]?.caption || "Välj en del för att se dess struktur.";
        for (const button of buttons) {
            button.setAttribute("aria-pressed", String(button.dataset.part === id));
        }
        requestDraw();
        if (notifyNative) bridge?.selectPart(id, preset);
        return true;
    }

    function activate(id) {
        select(state.selected === id ? "" : id, true);
    }

    window.ggCell = Object.freeze({
        select: id => typeof id === "string" && select(id),
        reset: () => select(""),
        status
    });

    function queueHover(id, event) {
        const part = parts[id];
        const changed = state.hovered !== id;
        state.hovered = id;
        tooltip.hidden = !part || !event;
        if (part && event) {
            tooltip.firstElementChild.textContent = part.name;
            tooltip.lastElementChild.textContent = part.preview;
            const bounds = stage.getBoundingClientRect();
            const maxX = Math.max(8, bounds.width - tooltip.offsetWidth - 8);
            const maxY = Math.max(8, bounds.height - tooltip.offsetHeight - 8);
            tooltip.style.left = Math.min(maxX, Math.max(8, event.clientX - bounds.left + 13)) + "px";
            tooltip.style.top = Math.min(maxY, Math.max(8, event.clientY - bounds.top + 14)) + "px";
        }
        canvas.style.cursor = part ? "pointer" : "";
        if (changed) requestDraw();
    }

    function hitPart(event) {
        if (!state.ready || !viewport.width || !viewport.height) return "";
        const x = (event.clientX - viewport.left) / viewport.width;
        const y = (event.clientY - viewport.top) / viewport.height;
        if (x < 0 || x > 1 || y < 0 || y > 1) return "";
        pointer.set(x * 2 - 1, 1 - y * 2);
        raycaster.setFromCamera(pointer, camera);
        const targets = Object.values(parts).map(part => part.hit);
        const lifted = parts[animatedPart];
        if (lifted?.assembly.visible) targets.push(lifted.slice);
        const hit = raycaster.intersectObjects(targets, false);
        return hit[0]?.object.userData.partId || "";
    }

    canvas.addEventListener("pointermove", event => queueHover(hitPart(event), event));
    canvas.addEventListener("pointerleave", () => queueHover(""));
    canvas.addEventListener("click", event => {
        const id = hitPart(event);
        if (id) activate(id);
    });
    for (const button of buttons) {
        const id = button.dataset.part;
        button.addEventListener("click", () => activate(id));
        button.addEventListener("focus", () => queueHover(id));
        button.addEventListener("blur", () => queueHover(""));
    }

    function requestDraw() {
        if (state.ready && !frameRequest) frameRequest = requestAnimationFrame(draw);
    }

    function trace(stroke, fraction) {
        const geometry = stroke.geometry;
        const count = Math.floor(geometry.index.count * fraction / 3) * 3;
        geometry.setDrawRange(0, count);
    }

    function rescaleAround(stroke, point, scale) {
        const x = point[0] - imageWidth / 2;
        const y = imageHeight / 2 - point[1];
        stroke.position.set(x * (1 - scale), y * (1 - scale), 0);
        stroke.scale.set(scale, scale, 1);
    }

    function draw(now) {
        frameRequest = 0;
        if (!state.ready) return;
        const target = state.selected ? 1 : 0;
        const duration = !state.selected ? 540 : state.selected === "golgi" ? 920 : 740;
        const distance = Math.abs(target - initialProgress);
        const elapsed = Math.max(0, now - animationStart);
        const fraction = reducedMotion.matches || !distance ? 1 : Math.min(1, elapsed / (duration * distance));
        state.progress = initialProgress + (target - initialProgress) * fraction;
        if (!state.selected && state.progress === 0) animatedPart = "";
        const eased = 1 - (1 - state.progress) ** 3;

        for (const [id, part] of Object.entries(parts)) {
            const active = animatedPart === id;
            const hovered = state.hovered === id;
            part.hit.material.color.setHex(active ? 0x0b1017 : part.color);
            part.hit.material.opacity = active ? 0.67 * eased : hovered ? 0.11 : 0;
            part.outline.material.opacity = active ? 0.35 * eased : hovered ? 1 : 0;
            part.assembly.visible = active;
            if (active) {
                const [dx, dy, angle] = part.lift;
                part.assembly.position.copy(part.pivot);
                part.assembly.position.x += dx * eased;
                part.assembly.position.y += dy * eased;
                part.assembly.rotation.z = angle * eased;
                part.rim.material.opacity = hovered ? 1 : 0.75;
            }
        }

        if (animatedPart === "nucleus") {
            const part = parts.nucleus;
            const [inside, outside] = part.detail.children;
            rescaleAround(inside, part.center, 0.91 - 0.08 * eased);
            rescaleAround(outside, part.center, 0.91 + 0.032 * eased);
            trace(inside, eased);
            trace(outside, Math.min(1, eased * 1.14));
        } else if (animatedPart === "mitochondrion") {
            trace(parts.mitochondrion.detail.children[0], eased);
        } else if (animatedPart === "golgi") {
            const layers = parts.golgi.detail.children;
            layers.forEach((layer, i) => {
                const reveal = Math.max(0, Math.min(1, (state.progress - i * 0.12) / 0.5));
                trace(layer, reveal);
                layer.position.y = (layers.length - i - 2) * 6 * eased;
            });
        }

        renderer.render(scene, camera);
        if (fraction < 1) requestDraw();
    }

    function resize() {
        const bounds = stage.getBoundingClientRect();
        if (!bounds.width || !bounds.height) return;
        const scale = Math.min(bounds.width / framing.width, bounds.height / framing.height);
        const width = framing.width * scale;
        const height = framing.height * scale;
        const left = (bounds.width - width) / 2;
        const top = (bounds.height - height) / 2;
        viewport = { left: bounds.left + left, top: bounds.top + top, width, height };
        // Keep the full artwork's coordinate system when the camera zooms and crops.
        raster = { left: viewport.left + width / 2 - framing.x * scale,
            top: viewport.top + height / 2 - framing.y * scale,
            width: imageWidth * scale, height: imageHeight * scale };
        const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
        if (renderer.getPixelRatio() !== pixelRatio) renderer.setPixelRatio(pixelRatio);
        renderer.setSize(bounds.width, bounds.height, false);
        renderer.setViewport(left, top, width, height);
        requestDraw();
    }

    function showFailure() {
        state.error = "Levande bild kunde inte visas.";
        setReady(false);
        caption.textContent = state.error;
    }

    async function start() {
        const THREE = await import("./vendor/three.module.js");
        renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
        renderer.setClearColor(0x0b1017);
        scene = new THREE.Scene();
        camera = new THREE.OrthographicCamera(-framing.width / 2, framing.width / 2,
            framing.height / 2, -framing.height / 2, 0.1, 100);
        camera.position.set(framing.x - imageWidth / 2, imageHeight / 2 - framing.y, 40);
        raycaster = new THREE.Raycaster();
        pointer = new THREE.Vector2();
        const texture = await new THREE.TextureLoader().loadAsync("../assets/knowledge-cell.png");
        texture.colorSpace = THREE.SRGBColorSpace;
        const illustration = new THREE.Mesh(new THREE.PlaneGeometry(imageWidth, imageHeight),
            new THREE.MeshBasicMaterial({ map: texture }));
        scene.add(illustration);

        const point3 = ([x, y], z = 0) => new THREE.Vector3(x - imageWidth / 2, imageHeight / 2 - y, z);
        const curve = (points, closed, z) => new THREE.CatmullRomCurve3(points.map(p => point3(p, z)), closed);
        function stroke(points, color, radius, closed = false, z = 9) {
            const geometry = new THREE.TubeGeometry(curve(points, closed, z), 112, radius, 5, closed);
            return new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color, transparent: true,
                depthWrite: false, depthTest: false }));
        }
        for (const [id, part] of Object.entries(parts)) {
            const border = curve(part.contour, true, 4).getPoints(112);
            border.pop();
            const shape = new THREE.Shape(border.map(p => new THREE.Vector2(p.x, p.y)));
            part.hit = new THREE.Mesh(new THREE.ShapeGeometry(shape), new THREE.MeshBasicMaterial({
                color: part.color, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide
            }));
            part.hit.position.z = 4;
            part.hit.userData.partId = id;
            part.outline = stroke(part.contour, part.color, 3.1, true, 6);
            part.outline.material.opacity = 0;
            part.pivot = point3(part.center, 10);
            const surface = part.hit.geometry.clone();
            const position = surface.attributes.position;
            const uv = surface.attributes.uv;
            for (let index = 0; index < position.count; index++) {
                uv.setXY(index, position.getX(index) / imageWidth + 0.5,
                    position.getY(index) / imageHeight + 0.5);
            }
            surface.translate(-part.pivot.x, -part.pivot.y, 0);
            part.slice = new THREE.Mesh(surface, new THREE.MeshBasicMaterial({ map: texture }));
            part.slice.userData.partId = id;
            part.rim = stroke(part.contour, part.color, 3.1, true, 6);
            part.rim.position.set(-part.pivot.x, -part.pivot.y, 0);
            part.assembly = new THREE.Group();
            part.assembly.visible = false;
            part.assembly.position.copy(part.pivot);
            part.detail = new THREE.Group();
            part.detail.position.set(-part.pivot.x, -part.pivot.y, 0);
            part.assembly.add(part.slice, part.rim, part.detail);
            scene.add(part.hit, part.outline, part.assembly);
        }

        const mitochondrion = parts.mitochondrion;
        mitochondrion.detail.add(stroke(mitochondrion.folds, 0xffebbd, preset === "mitochondrion" ? 3 : 5));
        if (preset === "cell") {
            const nucleus = parts.nucleus;
            nucleus.detail.add(stroke(nucleus.contour, 0xede0ff, 3.8, true),
                stroke(nucleus.contour, 0xa881ff, 3.3, true));
            const cisternae = [
                [[982,566], [1023,558], [1070,540], [1107,507], [1130,470]],
                [[978,605], [1020,602], [1070,589], [1124,559], [1156,525], [1177,485]],
                [[992,647], [1041,647], [1095,630], [1145,602], [1178,568], [1190,529]],
                [[1028,692], [1068,692], [1120,674], [1168,650], [1202,616], [1224,557]],
                [[1060,749], [1105,738], [1159,717], [1198,694], [1234,644], [1240,602]]
            ];
            for (const layer of cisternae) parts.golgi.detail.add(stroke(layer, 0xffefb0, 5.2));
        }

        canvas.addEventListener("webglcontextlost", showFailure);
        reducedMotion.addEventListener("change", requestDraw);
        new ResizeObserver(resize).observe(stage);
        resize();
        renderer.render(scene, camera);
        setReady(true);
    }

    connectNative();
    start().catch(showFailure);
})();
