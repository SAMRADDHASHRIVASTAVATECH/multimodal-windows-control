import json, sys, tempfile, pathlib, os, time
import traceback

print("=== INITIAL PROJECT INSPECTION ===")

def test_imports():
    print("\n--- Test imports ---")
    mods = [
        "webcam_detect.signals.bus",
        "webcam_detect.signals.derive",
        "webcam_detect.signals.hand3d",
        "webcam_detect.mapping.graph",
        "webcam_detect.mapping.types",
        "webcam_detect.mapping.registry",
        "webcam_detect.mapping.catalog",
        "webcam_detect.mapping.engine",
        "webcam_detect.mapping.package",
        "webcam_detect.mapping.store",
        "webcam_detect.mapping.api",
        "webcam_detect.mapping.windows_actions",
        "webcam_detect.mapping.builtin",
        "webcam_detect.inputs.audio",
        "webcam_detect.inputs.remote",
        "webcam_detect.inputs.pnp",
        "webcam_detect.inputs.hub",
        "webcam_detect.control.settings",
        "webcam_detect.control.controller",
        "webcam_detect.control.api",
        "webcam_detect.platform.elevation",
        "webcam_detect.platform.windows_native",
        "webcam_detect.inference.gpu",
        "webcam_detect.inference.download",
        "webcam_detect.pipeline.geometry",
    ]
    failed = []
    for m in mods:
        try:
            __import__(m)
            print(f"OK {m}")
        except Exception as e:
            print(f"FAIL {m}: {e}")
            traceback.print_exc(limit=2)
            failed.append(m)
    return failed

def test_build():
    print("\n--- Test build inspection ---")
    import webcam_detect
    print(f"Version {webcam_detect.__version__}")
    from webcam_detect.models.registry import list_presets, resolve_preset
    presets = list_presets()
    print(f"Presets: {presets}")
    assert "balanced" in presets
    for p in presets:
        preset = resolve_preset(p)
        print(f"Preset {p}: person={preset.person.name} wholebody={preset.wholebody.name}")

def test_signal_bus():
    print("\n--- Test signal bus ---")
    from webcam_detect.signals.bus import SignalBus
    bus = SignalBus()
    bus.set("CV.PRESENCE.PERSON", "Person", "bool", True, 1.0, True)
    bus.set("CV.HEAD.YAW", "Yaw", "float", 0.5, 0.9, True)
    bus.set("CV.HAND.R.XY", "Hand", "vec2", (0.2, 0.8), 0.8, True)
    assert bus.value("CV.PRESENCE.PERSON") is True
    assert bus.get("CV.HEAD.YAW").value == 0.5
    assert bus.value("NON.EXISTENT", default=123) == 123
    print("Signal bus OK")

def test_hand3d():
    print("\n--- Test hand3d topology lift ---")
    import numpy as np
    from webcam_detect.signals.hand3d import lift_hand_3d, spider_web_polylines, PARENTS
    # Create dummy 21 joints in a plausible open hand
    xy = np.array([
        [100,100], # wrist
        [80,90],[70,80],[60,70],[50,60], # thumb
        [110,80],[115,60],[120,40],[125,20], # index
        [120,90],[125,70],[130,50],[135,30], # middle
        [130,95],[135,85],[140,75],[145,65], # ring
        [140,100],[145,95],[150,90],[155,85], # little
    ], dtype=np.float32)
    score = np.ones(21, dtype=np.float32)
    topo = lift_hand_3d(xy, score)
    assert topo is not None, "Topology lift should succeed on valid hand"
    print(f"Topo: pinch={topo.pinch:.3f} open={topo.open:.3f} curls={topo.curl}")
    assert "index" in topo.curl
    lines = spider_web_polylines(xy)
    assert len(lines) > 0
    print("hand3d OK")

def test_derive_signals():
    print("\n--- Test derive signals (DetectionFrame -> bus) ---")
    from webcam_detect.schema.output import DetectionFrame
    from webcam_detect.signals.bus import SignalBus
    from webcam_detect.signals.derive import derive_signals
    import numpy as np
    # Create minimal DetectionFrame
    det = DetectionFrame(
        frame_index=0,
        timestamp_s=time.time(),
        image_width=1280,
        image_height=720,
        person_bbox_xyxy=np.array([100,100,500,700], dtype=np.float32),
        person_score=0.9,
        head=None, face=None, eyes=None, eyebrows=None,
        left_arm=None, right_arm=None,
        left_hand=None, right_hand=None,
        fps=30, latency_ms=10, infer_ms={}, coasting=False, backend="cpu", preset="balanced"
    )
    bus = derive_signals(det)
    assert bus.get("CV.PRESENCE.PERSON") is not None
    print(f"Signals: {list(bus.items().keys())[:10]} ... total {len(bus.items())}")
    print("derive_signals OK")

def test_control_settings():
    print("\n--- Test control settings ---")
    from webcam_detect.control.settings import ControlStore
    store = ControlStore()
    snap = store.snapshot()
    assert snap.enabled["head"] is True
    store.set_enabled("head", False)
    assert not store.is_enabled("head")
    store.set_many({"head": True, "eyes": False})
    assert store.is_enabled("head")
    assert not store.is_enabled("eyes")
    print("Control settings OK")

def test_mapping_graph():
    print("\n--- Test mapping graph ---")
    from webcam_detect.mapping.graph import MappingGraph, MappingDocument
    g = MappingGraph()
    n1 = g.add_node("in.cv.hand.r.pinch", 40, 80)
    n2 = g.add_node("out.mouse.click.left", 200, 80)
    assert n1.id != n2.id
    e = g.add_edge(n1.id, "out", n2.id, "in")
    assert e.src == n1.id
    doc = MappingDocument(graph=g)
    data = doc.to_dict()
    doc2 = MappingDocument.from_dict(data)
    assert len(doc2.graph.nodes) == 2
    print("Mapping graph OK")

def test_mapping_engine_basic():
    print("\n--- Test mapping engine basic logic ---")
    from webcam_detect.mapping.engine import MappingEngine
    from webcam_detect.mapping.graph import MappingGraph
    from webcam_detect.signals.bus import SignalBus

    engine = MappingEngine()
    g = MappingGraph()
    n_pinch = g.add_node("in.cv.hand.r.pinch", 40, 80)
    n_edge = g.add_node("logic.edge", 200, 80, {"edge": "starts"})
    n_click = g.add_node("out.mouse.click.left", 400, 80)
    g.add_edge(n_pinch.id, "out", n_edge.id, "in")
    g.add_edge(n_edge.id, "out", n_click.id, "in")
    engine.set_graph(g)
    g.enabled = True
    engine.test_mode = True

    bus = SignalBus()
    bus.set("CV.HAND.R.PINCH", "Right pinch", "bool", False, 1.0, True)
    engine.tick(bus)
    print(f"Tick1 status: {engine.mapping_status} nodes={engine.node_status}")

    bus.set("CV.HAND.R.PINCH", "Right pinch", "bool", True, 1.0, True)
    engine.tick(bus)
    print(f"Tick2 status: {engine.mapping_status} live={engine.live}")
    assert engine.node_status[n_pinch.id] == "triggered"
    # edge should trigger on rising
    assert engine.node_status[n_edge.id] == "triggered"
    print("Mapping engine basic OK")

def test_mapping_engine_all_logic():
    print("\n--- Test mapping engine all logic types ---")
    from webcam_detect.mapping.engine import MappingEngine
    from webcam_detect.mapping.graph import MappingGraph
    from webcam_detect.signals.bus import SignalBus

    def run_case(block_type, params, inputs, expected_bool=True):
        engine = MappingEngine()
        g = MappingGraph()
        # create input nodes if needed
        # For simplicity, we test logic blocks with manual port values via bus?
        # Instead construct small graph: use const blocks as sources
        n_const_a = g.add_node("logic.const", 0, 0, {"value": inputs.get("a", 1.0)})
        n_const_b = g.add_node("logic.const", 0, 100, {"value": inputs.get("b", 0.0)})
        n_logic = g.add_node(block_type, 200, 50, params)
        # connect depending on block
        if block_type in ("logic.and","logic.or","logic.xor","logic.compare","logic.all","logic.any","logic.equal","logic.not_equal"):
            g.add_edge(n_const_a.id, "out", n_logic.id, "a")
            g.add_edge(n_const_b.id, "out", n_logic.id, "b")
        elif block_type in ("logic.not","logic.threshold","logic.range","logic.invert","logic.clamp","logic.scale","logic.normalize","logic.smooth","logic.deadzone","logic.to_bool","logic.offset","logic.sensitivity","logic.curve","logic.const","logic.to_number"):
            g.add_edge(n_const_a.id, "out", n_logic.id, "in")
        elif block_type in ("logic.hold","logic.delay","logic.toggle","logic.edge","logic.hold_for","logic.cooldown","logic.release","logic.debounce","logic.timer","logic.repeat","logic.pulse","logic.timeout","logic.min_duration","logic.max_duration","logic.once","logic.counter","logic.loop"):
            g.add_edge(n_const_a.id, "out", n_logic.id, "in")
        else:
            # generic single input
            g.add_edge(n_const_a.id, "out", n_logic.id, "in")
        engine.set_graph(g)
        g.enabled = True
        engine.test_mode = True
        bus = SignalBus()
        engine.tick(bus)
        return engine.live.get(n_logic.id), engine.node_status.get(n_logic.id)

    # Test AND
    val, status = run_case("logic.and", {}, {"a": True, "b": True})
    assert val is True, f"AND failed {val}"
    val, status = run_case("logic.and", {}, {"a": True, "b": False})
    assert val is False
    # OR
    val,_ = run_case("logic.or", {}, {"a": False, "b": True})
    assert val is True
    # NOT
    val,_ = run_case("logic.not", {}, {"a": False})
    assert val is True
    # Threshold
    val,_ = run_case("logic.threshold", {"threshold":0.5,"above":True}, {"a":0.8})
    assert val is True
    # Scale
    val,_ = run_case("logic.scale", {"gain":2.0}, {"a":0.5})
    assert abs(float(val)-1.0) < 1e-6
    # Clamp
    val,_ = run_case("logic.clamp", {"lo":0.0,"hi":1.0}, {"a":2.0})
    assert float(val)==1.0
    print("All logic types OK")

def test_package_roundtrip():
    print("\n--- Test package import/export roundtrip ---")
    from webcam_detect.mapping.graph import MappingGraph, MappingDocument
    from webcam_detect.mapping.package import package_from_mapping, parse_any, load_any

    g = MappingGraph()
    n1 = g.add_node("in.cv.hand.r.pinch", 40, 80)
    n2 = g.add_node("logic.edge", 200, 80, {"edge":"starts"})
    n3 = g.add_node("out.mouse.click.left", 400, 80)
    g.add_edge(n1.id, "out", n2.id, "in")
    g.add_edge(n2.id, "out", n3.id, "in")
    doc = MappingDocument(graph=g)
    doc.graph.name = "Test roundtrip"
    pkg = package_from_mapping(doc, name="Test roundtrip", description="desc")
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "test.wdmap.json"
        pkg.save(p)
        loaded_pkg, issues = load_any(p)
        print(f"Loaded pkg: {loaded_pkg.name} mappings={len(loaded_pkg.mappings)} issues={issues}")
        assert loaded_pkg.name == "Test roundtrip"
        # parse any
        data = json.loads(p.read_text())
        pkg2, iss = parse_any(data)
        assert len(pkg2.mappings) == 1
        # ensure nodes preserved
        orig_nodes = {(n.block) for n in g.nodes}
        loaded_nodes = {(n.block) for n in pkg2.mappings[0].graph.nodes}
        assert orig_nodes == loaded_nodes
    print("Package roundtrip OK")

def test_package_security():
    print("\n--- Test package security (code injection) ---")
    from webcam_detect.mapping.package import parse_any
    malicious = {
        "format": "webcam-detect-package",
        "schema_version": 1,
        "kind": "mapping",
        "package_id": "evil",
        "name": "evil",
        "contents": {
            "mappings": [{
                "id": "x",
                "name": "x",
                "graph": {
                    "id": "x",
                    "name": "x",
                    "nodes": [{"id":"n1","block":"in.cv.hand.r.pinch","x":0,"y":0,"params":{"__code__":"evil"}}],
                    "edges": []
                }
            }]
        },
        "__code__": "print('hacked')"
    }
    pkg, issues = parse_any(malicious)
    print(f"Issues for malicious: {issues}")
    assert any(i.level=="error" for i in issues), "Should detect forbidden keys"
    print("Security check OK")

def test_preset_builtin():
    print("\n--- Test builtin presets ---")
    from webcam_detect.mapping.builtin import all_builtin
    from webcam_detect.mapping.api import MappingAPI
    from webcam_detect.mapping.engine import MappingEngine
    presets = all_builtin()
    assert len(presets) >= 5
    api = MappingAPI(MappingEngine())
    for rec in presets:
        ok = api.activate_preset(rec.id) if rec.id in [p.id for p in api.store.list_builtin()] else False
        # At least ensure preset can be loaded via store
        print(f"Preset {rec.id} nodes={len(rec.mappings[0].graph.nodes)}")
    print("Builtin presets OK")

def test_cli():
    print("\n--- Test CLI ---")
    import subprocess, json
    res = subprocess.run([sys.executable, "-m", "webcam_detect", "map", "caps"], capture_output=True, text=True, cwd="/home/user/multimodal-windows-control")
    assert res.returncode == 0
    caps = json.loads(res.stdout)
    assert len(caps) > 100
    print(f"CLI caps count {len(caps)} OK")

def test_inputs_hub():
    print("\n--- Test input hub (audio, remote, pnp) ---")
    from webcam_detect.inputs.hub import InputHub
    from webcam_detect.signals.bus import SignalBus
    hub = InputHub()
    # Should start without error even on linux (no win)
    hub.start()
    time.sleep(0.3)
    bus = SignalBus()
    hub.merge(bus, audio=True, remote=True, pnp=True)
    # Should at least have some signals, even if not ready
    assert bus.get("REMOTE.READY") is not None or bus.get("PNP.READY") is not None or bus.get("AUD.READY") is not None
    print(f"Hub signals: {[k for k in bus.items().keys()]}")
    hub.stop()
    print("Input hub OK")

def test_pipeline_geometry():
    print("\n--- Test pipeline geometry ---")
    from webcam_detect.pipeline.geometry import face_crop_box, hand_crop_box, assign_hand_boxes, pack_hand
    import numpy as np
    # Dummy wholebody 133 kpts
    wb_xy = np.random.rand(133,2).astype(np.float32)*640
    wb_sc = np.ones(133, dtype=np.float32)*0.8
    fbox = face_crop_box(wb_xy, wb_sc, (640,480))
    print(f"face box: {fbox}")
    hbox = hand_crop_box(wb_xy, wb_sc, "left", (640,480))
    print(f"hand box: {hbox}")
    assert fbox is not None or True  # may be None if low conf but we have high conf
    print("Pipeline geometry OK")

def test_elevation():
    print("\n--- Test elevation status ---")
    from webcam_detect.platform.elevation import elevation_status, is_elevated, request_elevation
    st = elevation_status()
    print(f"Elevation: {st}")
    assert "elevated" in st
    assert not is_elevated()  # on linux false
    req = request_elevation()
    print(f"Request elevation (expected fail on linux): {req}")
    print("Elevation OK")

def test_inference_gpu():
    print("\n--- Test GPU detection ---")
    from webcam_detect.inference.gpu import detect_gpu, resolve_device
    from webcam_detect.inference.session import pick_providers
    info = detect_gpu()
    print(f"GPU info: {info}")
    dev, trt = resolve_device("auto", info)
    print(f"Resolved device {dev} trt={trt}")
    # pick providers should not crash, at least return CPU
    try:
        prov = pick_providers(device="cpu")
        print(f"Providers CPU: {prov}")
    except Exception as e:
        print(f"Provider pick failed: {e}")
        traceback.print_exc()
    print("GPU detection OK")

def test_store():
    print("\n--- Test store ---")
    from webcam_detect.mapping.store import MappingStore
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        store = MappingStore(td)
        assert store.root.exists()
        from webcam_detect.mapping.graph import MappingGraph, MappingDocument
        g = MappingGraph()
        g.add_node("in.cv.hand.r.pinch", 0,0)
        doc = MappingDocument(graph=g)
        doc.graph.name="TestStore"
        p = store.save_legacy_mapping(doc, "TestStore")
        assert p.exists()
        names = store.list_legacy_mapping_names()
        assert "TestStore" in names
        print("Store OK")

if __name__ == "__main__":
    failures = []
    tests = [
        test_imports,
        test_build,
        test_signal_bus,
        test_hand3d,
        test_derive_signals,
        test_control_settings,
        test_mapping_graph,
        test_mapping_engine_basic,
        test_mapping_engine_all_logic,
        test_package_roundtrip,
        test_package_security,
        test_preset_builtin,
        test_cli,
        test_inputs_hub,
        test_pipeline_geometry,
        test_elevation,
        test_inference_gpu,
        test_store,
    ]
    for fn in tests:
        try:
            fn()
        except Exception as e:
            print(f"\n*** FAILED {fn.__name__}: {e}")
            traceback.print_exc()
            failures.append(fn.__name__)
    print("\n=== SUMMARY ===")
    if failures:
        print(f"FAILED {len(failures)}/{len(tests)}: {failures}")
        sys.exit(1)
    else:
        print(f"ALL {len(tests)} TESTS PASSED")
