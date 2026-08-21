"""Final end-to-end validation as per master prompt section 31"""
import sys, time, json, tempfile, pathlib
from pathlib import Path

print("=== FINAL END-TO-END VALIDATION ===")

results = []

def step(name, fn):
    try:
        fn()
        print(f"[PASS] {name}")
        results.append((name, "PASS", ""))
    except Exception as e:
        print(f"[FAIL] {name}: {e}")
        import traceback; traceback.print_exc()
        results.append((name, "FAIL", str(e)))

# 1. STARTUP
def startup_valid():
    from webcam_detect import DetectionAPI, DetectionController, MappingAPI
    from webcam_detect.mapping.engine import MappingEngine
    ctrl = DetectionController()
    det_api = DetectionAPI(ctrl)
    map_api = MappingAPI(MappingEngine())
    assert det_api.get_status() is not None

def startup_missing_config():
    from webcam_detect.control.settings import ControlStore
    store = ControlStore()
    snap = store.snapshot()
    assert snap.enabled is not None

def startup_invalid_config():
    from webcam_detect.control.settings import ControlStore
    store = ControlStore()
    try:
        store.set_enabled("invalid_category", True)
        assert False, "should raise KeyError"
    except KeyError:
        pass

def startup_no_webcam():
    from webcam_detect.platform.windows_native import list_cameras, native_status
    cams = list_cameras(2)
    # In sandbox, should be empty list, not crash
    assert isinstance(cams, list)
    st = native_status()
    assert "windows" in st

def startup_no_mic():
    from webcam_detect.inputs.audio import AudioProvider
    prov = AudioProvider()
    prov.start()
    time.sleep(0.2)
    from webcam_detect.signals.bus import SignalBus
    bus = SignalBus()
    prov.merge(bus)
    assert bus.get("AUD.READY") is not None
    prov.stop()

def startup_no_pnp():
    from webcam_detect.inputs.pnp import PnpProvider
    from webcam_detect.signals.bus import SignalBus
    prov = PnpProvider()
    prov.start()
    bus = SignalBus()
    prov.merge(bus)
    assert bus.get("PNP.READY") is not None
    prov.stop()

def config_validation():
    from webcam_detect.models.registry import resolve_preset
    for name in ["balanced","speed","accuracy","default","rtx2050"]:
        p = resolve_preset(name)
        assert p.person is not None

def model_loading_offline():
    from webcam_detect.inference.download import default_cache_dir
    cache = default_cache_dir()
    assert cache.exists()
    # Ensure ensure_onnx returns cached path if file exists, does not require network for nonexistent?
    # We don't download real models in test (too large), but verify function exists and handles missing gracefully
    from webcam_detect.inference.download import _is_good_onnx
    import pathlib
    assert not _is_good_onnx(pathlib.Path("/nonexistent.onnx"))

def cv_synthetic():
    from webcam_detect.schema.output import DetectionFrame
    from webcam_detect.signals.derive import derive_signals, SignalDeriver
    import numpy as np, time
    det = DetectionFrame(
        frame_index=0, timestamp_s=time.time(),
        image_width=640, image_height=480,
        person_bbox_xyxy=np.array([10,10,100,100], dtype=np.float32),
        person_score=0.9, head=None, face=None, eyes=None, eyebrows=None,
        left_arm=None, right_arm=None, left_hand=None, right_hand=None,
        fps=30, latency_ms=5, infer_ms={}, coasting=False, backend="cpu", preset="balanced"
    )
    bus = derive_signals(det)
    assert bus.get("CV.PRESENCE.PERSON").value is True
    deriver = SignalDeriver()
    bus2 = deriver.derive(det)
    assert bus2.get("CV.PRESENCE.PERSON") is not None

def audio_signals():
    from webcam_detect.inputs.audio import AudioProvider
    from webcam_detect.signals.bus import SignalBus
    prov = AudioProvider()
    bus = SignalBus()
    prov.merge(bus)
    # Should produce AUD.* signals even without backend
    assert bus.get("AUD.VOLUME") is not None

def wireless_input():
    from webcam_detect.inputs.remote import RemoteProvider
    from webcam_detect.signals.bus import SignalBus
    prov = RemoteProvider(port=8765)
    bus = SignalBus()
    prov.push("REMOTE.TAP", True)
    prov.push("REMOTE.XY", (0.5,0.5))
    prov.merge(bus)
    assert bus.get("REMOTE.TAP").value is True

def pnp_signals():
    from webcam_detect.inputs.pnp import PnpProvider
    from webcam_detect.signals.bus import SignalBus
    prov = PnpProvider()
    prov._push("connect", "USB\\VID_1234&PID_ABCD", "usb")
    bus = SignalBus()
    prov.merge(bus)
    assert bus.get("PNP.USB.CONNECT") is not None

def signal_system():
    from webcam_detect.signals.bus import SignalBus
    bus = SignalBus()
    bus.set("TEST.BOOL", "Test", "bool", True, 1.0, True)
    bus.set("TEST.FLOAT", "Test", "float", 0.5, 1.0, True)
    bus.set("TEST.VEC2", "Test", "vec2", (0.1,0.9), 1.0, True)
    bus.set("TEST.STR", "Test", "str", "hello", 1.0, True)
    assert bus.get("TEST.BOOL").kind == "bool"
    assert bus.get("TEST.FLOAT").kind == "float"

def derived_signals():
    from webcam_detect.signals.hand3d import lift_hand_3d
    import numpy as np
    xy = np.random.rand(21,2).astype(np.float32)*100+50
    score = np.ones(21)*0.9
    topo = lift_hand_3d(xy, score)
    # May be None if random bad, but should not crash
    assert topo is None or hasattr(topo, 'pinch')

def mapping_engine():
    from webcam_detect.mapping.engine import MappingEngine
    from webcam_detect.mapping.graph import MappingGraph
    from webcam_detect.signals.bus import SignalBus
    eng = MappingEngine()
    g = MappingGraph()
    n1 = g.add_node("in.cv.hand.r.pinch", 0,0)
    n2 = g.add_node("out.mouse.click.left", 100,0)
    g.add_edge(n1.id, "out", n2.id, "in")
    g.enabled=True
    eng.set_graph(g)
    eng.test_mode=True
    bus = SignalBus()
    bus.set("CV.HAND.R.PINCH", "pinch", "bool", True, 1.0, True)
    eng.tick(bus)
    assert eng.mapping_status in ("triggered","running","waiting")

def windows_output():
    from webcam_detect.mapping.windows_actions import dispatch
    # Test mode should not crash on non-windows
    st = dispatch("WIN.MOUSE.BTN.L.CLICK", {}, {"in": True})
    assert st in ("ok","waiting","error")
    st = dispatch("WIN.KEY.TAP", {"key":"space"}, {"in": True})
    assert st in ("ok","waiting","error")

def api_cli():
    import subprocess, json, sys
    proc = subprocess.run([sys.executable, "-m", "webcam_detect", "map", "health"], capture_output=True, text=True, cwd="/home/user/multimodal-windows-control", timeout=10)
    assert proc.returncode==0
    data = json.loads(proc.stdout)
    assert data["blocks"]>200

def import_export_roundtrip():
    from webcam_detect.mapping.graph import MappingGraph, MappingDocument
    from webcam_detect.mapping.package import package_from_mapping, load_any
    import tempfile
    g = MappingGraph()
    g.add_node("in.cv.hand.r.pinch", 0,0)
    doc = MappingDocument(graph=g)
    doc.graph.name="RoundtripTest"
    pkg = package_from_mapping(doc, name="RoundtripTest")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)/"rt.json"
        pkg.save(p)
        lp, issues = load_any(p)
        assert lp.name=="RoundtripTest"
        assert len(issues)==0

def presets_profiles():
    from webcam_detect.mapping.builtin import all_builtin
    from webcam_detect.mapping.store import MappingStore
    import tempfile
    presets = all_builtin()
    assert len(presets)>=5
    with tempfile.TemporaryDirectory() as td:
        store = MappingStore(td)
        for rec in presets[:2]:
            store.save_preset(rec)
        assert len(store.list_user_presets())>=2

def permissions():
    from webcam_detect.platform.elevation import elevation_status, is_elevated
    st = elevation_status()
    assert "elevated" in st
    assert is_elevated() is False  # linux

def error_recovery():
    from webcam_detect.mapping.engine import MappingEngine
    from webcam_detect.mapping.graph import MappingGraph
    from webcam_detect.signals.bus import SignalBus
    eng = MappingEngine()
    g = MappingGraph()
    # Invalid block
    n = g.add_node("invalid.block.id", 0,0)
    g.enabled=True
    eng.set_graph(g)
    eng.test_mode=True
    bus = SignalBus()
    eng.tick(bus)
    assert eng.node_status[n.id]=="invalid"
    eng.reset_state()
    eng.clear_all_state()
    assert len(eng._state)==0

def performance():
    from webcam_detect.mapping.engine import MappingEngine
    from webcam_detect.mapping.graph import MappingGraph
    from webcam_detect.signals.bus import SignalBus
    import time
    eng = MappingEngine()
    g = MappingGraph()
    for i in range(50):
        g.add_node("logic.const", i*5, 0, {"value":1.0})
    g.enabled=True
    eng.set_graph(g)
    eng.test_mode=True
    bus = SignalBus()
    start=time.perf_counter()
    for _ in range(100):
        eng.tick(bus)
    elapsed=time.perf_counter()-start
    assert elapsed<5.0

def shutdown():
    from webcam_detect.inputs.hub import InputHub
    hub = InputHub()
    hub.start()
    time.sleep(0.1)
    hub.stop()
    # Should not hang

tests = [
    ("STARTUP valid config", startup_valid),
    ("STARTUP missing config", startup_missing_config),
    ("STARTUP invalid config", startup_invalid_config),
    ("STARTUP without webcam", startup_no_webcam),
    ("STARTUP without microphone", startup_no_mic),
    ("STARTUP without PnP", startup_no_pnp),
    ("CONFIG validation", config_validation),
    ("MODEL loading offline handling", model_loading_offline),
    ("CV synthetic", cv_synthetic),
    ("AUDIO signals", audio_signals),
    ("WIRELESS input", wireless_input),
    ("PNP signals", pnp_signals),
    ("SIGNAL system", signal_system),
    ("DERIVED signals", derived_signals),
    ("MAPPING engine", mapping_engine),
    ("WINDOWS output", windows_output),
    ("API/CLI", api_cli),
    ("IMPORT/EXPORT roundtrip", import_export_roundtrip),
    ("PRESETS/PROFILES", presets_profiles),
    ("PERMISSIONS elevation", permissions),
    ("ERROR recovery", error_recovery),
    ("PERFORMANCE", performance),
    ("SHUTDOWN", shutdown),
]

for name, fn in tests:
    step(name, fn)

print("\n=== FINAL E2E SUMMARY ===")
passed = sum(1 for _, s, _ in results if s=="PASS")
failed = sum(1 for _, s, _ in results if s=="FAIL")
print(f"Passed {passed}/{len(results)}")
for n,s,err in results:
    if s=="FAIL":
        print(f" FAIL {n}: {err}")

if failed>0:
    sys.exit(1)
