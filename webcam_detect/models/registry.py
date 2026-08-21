"""Official OpenMMLab RTMW / RTMPose ONNX SDK checkpoints.

Metrics are MMPose's published COCO-WholeBody v1.0 numbers
(https://github.com/open-mmlab/mmpose/blob/main/configs/wholebody_2d_keypoint/rtmpose/cocktail14/rtmw_cocktail14.md).

RTX 2050 4 GB selection
-----------------------
RTMW-x 384×288 is not used: +0.1 Whole AP over RTMW-l 384×288 at 1.65× FLOPS.
RTMW-m 256×192 Hand AP 0.491 is too weak for fingers.

Default `balanced` = RTMW-l 256×192 + dedicated Face-m + Hand-m.
Dedicated face/hand recover the accuracy that a larger whole-body input
would buy, without keeping the 17.7 GFLOPS whole-body tensor resident.

`accuracy` = RTMW-l 384×288 (Face AP 0.884, Hand AP 0.663) + same dedicated
models. Use this when the 2050 sustains ≥24 FPS in the built-in benchmark.
"""

from __future__ import annotations

from dataclasses import dataclass, field


_DET = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk"
_RTMW = "https://download.openmmlab.com/mmpose/v1/projects/rtmw/onnx_sdk"
_POSE = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk"


@dataclass(frozen=True)
class ModelSpec:
    name: str
    url: str
    # Detector input is (H, W). Pose input is (W, H) matching RTMPose.
    input_size: tuple[int, int]
    kind: str
    notes: str = ""
    flops_g: float | None = None
    metric: str = ""


@dataclass(frozen=True)
class Preset:
    name: str
    description: str
    person: ModelSpec
    wholebody: ModelSpec
    face: ModelSpec
    hand: ModelSpec
    hand_det: ModelSpec | None = None
    det_interval: int = 4
    run_hand_det: bool = False
    published: dict = field(default_factory=dict)


YOLOX_TINY = ModelSpec(
    "yolox_tiny_humanart",
    f"{_DET}/yolox_tiny_8xb8-300e_humanart-6f3252f9.zip",
    (416, 416),
    "person",
    "HumanArt+COCO, AP 47.7",
    metric="person AP 47.7",
)
YOLOX_S = ModelSpec(
    "yolox_s_humanart",
    f"{_DET}/yolox_s_8xb8-300e_humanart-3ef259a7.zip",
    (640, 640),
    "person",
    "HumanArt+COCO, AP 54.6 — default person detector",
    metric="person AP 54.6",
)
YOLOX_M = ModelSpec(
    "yolox_m_humanart",
    f"{_DET}/yolox_m_8xb8-300e_humanart-c2c7a14a.zip",
    (640, 640),
    "person",
    "HumanArt+COCO, AP 59.1 — heavier, accuracy preset",
    metric="person AP 59.1",
)

RTMW_M_256 = ModelSpec(
    "rtmw_m_256x192",
    f"{_RTMW}/rtmw-dw-m-s_simcc-cocktail14_270e-256x192_20231122.zip",
    (192, 256),
    "wholebody",
    "Cocktail14, Whole AP 58.2, Hand AP 49.1",
    flops_g=4.3,
    metric="Whole AP 58.2 / Face 78.3 / Hand 49.1",
)
RTMW_L_256 = ModelSpec(
    "rtmw_l_256x192",
    f"{_RTMW}/rtmw-dw-x-l_simcc-cocktail14_270e-256x192_20231122.zip",
    (192, 256),
    "wholebody",
    "Cocktail14, Whole AP 66.0, Face AP 83.4, Hand AP 59.8",
    flops_g=7.9,
    metric="Whole AP 66.0 / Face 83.4 / Hand 59.8",
)
RTMW_L_384 = ModelSpec(
    "rtmw_l_384x288",
    f"{_RTMW}/rtmw-dw-x-l_simcc-cocktail14_270e-384x288_20231122.zip",
    (288, 384),
    "wholebody",
    "Cocktail14, Whole AP 70.1, Face AP 88.4, Hand AP 66.3",
    flops_g=17.7,
    metric="Whole AP 70.1 / Face 88.4 / Hand 66.3",
)

FACE_T = ModelSpec(
    "rtmpose_face_t",
    f"{_POSE}/rtmpose-t_simcc-face6_pt-in1k_120e-256x256-df79d9a5_20230529.zip",
    (256, 256),
    "face",
    "Face6 / 106 kpts, NME LaPa 1.67",
    flops_g=0.65,
)
FACE_S = ModelSpec(
    "rtmpose_face_s",
    f"{_POSE}/rtmpose-s_simcc-face6_pt-in1k_120e-256x256-d779fdef_20230529.zip",
    (256, 256),
    "face",
    "Face6 / 106 kpts, NME LaPa 1.59",
    flops_g=1.12,
)
FACE_M = ModelSpec(
    "rtmpose_face_m",
    f"{_POSE}/rtmpose-m_simcc-face6_pt-in1k_120e-256x256-72a37400_20230529.zip",
    (256, 256),
    "face",
    "Face6 / 106 kpts, NME LaPa 1.44 — dedicated eyes/eyebrows",
    flops_g=2.85,
)

HAND_M = ModelSpec(
    "rtmpose_hand_m",
    f"{_POSE}/rtmpose-m_simcc-hand5_pt-aic-coco_210e-256x256-74fb594_20230320.zip",
    (256, 256),
    "hand",
    "Hand5 / 21 kpts, PCK@0.2 81.5, AUC 83.9",
    flops_g=2.58,
    metric="PCK@0.2 81.5 / AUC 83.9",
)

HAND_DET_NANO = ModelSpec(
    "rtmdet_nano_hand",
    f"{_POSE}/rtmdet_nano_8xb32-300e_hand-267f9c8f.zip",
    (320, 320),
    "hand_det",
    "Hand detector AP 76.0, 320×320 — optional reacquire",
    flops_g=0.31,
    metric="hand AP 76.0",
)


PRESETS: dict[str, Preset] = {
    "speed": Preset(
        name="speed",
        description=(
            "Lowest VRAM / latency. RTMW-m 256×192 + Face-s + Hand-m. "
            "Use only if balanced cannot hold real-time."
        ),
        person=YOLOX_TINY,
        wholebody=RTMW_M_256,
        face=FACE_S,
        hand=HAND_M,
        det_interval=6,
        published={"whole_ap": 0.582, "face_ap": 0.783, "hand_ap": 0.491},
    ),
    "balanced": Preset(
        name="balanced",
        description=(
            "Default for RTX 2050 4 GB. RTMW-l 256×192 (7.9 GFLOPS, Whole AP 66.0) "
            "+ dedicated RTMPose Face-m and Hand-m on crops. Best practical "
            "accuracy that stays real-time on 4 GB with sequential CUDA."
        ),
        person=YOLOX_S,
        wholebody=RTMW_L_256,
        face=FACE_M,
        hand=HAND_M,
        det_interval=4,
        published={"whole_ap": 0.660, "face_ap": 0.834, "hand_ap": 0.598},
    ),
    "accuracy": Preset(
        name="accuracy",
        description=(
            "Accuracy-first. RTMW-l 384×288 (17.7 GFLOPS, Whole AP 70.1, "
            "Face AP 88.4, Hand AP 66.3) + Face-m + Hand-m. Fall back to "
            "balanced if FPS < 24 or CUDA OOM."
        ),
        person=YOLOX_S,
        wholebody=RTMW_L_384,
        face=FACE_M,
        hand=HAND_M,
        det_interval=5,
        published={"whole_ap": 0.701, "face_ap": 0.884, "hand_ap": 0.663},
    ),
    "accuracy_plus": Preset(
        name="accuracy_plus",
        description=(
            "Same as accuracy plus YOLOX-m person detector and RTMDet-nano "
            "hand reacquire. Highest accuracy, highest VRAM."
        ),
        person=YOLOX_M,
        wholebody=RTMW_L_384,
        face=FACE_M,
        hand=HAND_M,
        hand_det=HAND_DET_NANO,
        det_interval=5,
        run_hand_det=True,
        published={"whole_ap": 0.701, "face_ap": 0.884, "hand_ap": 0.663},
    ),
}


def list_presets() -> list[str]:
    return list(PRESETS.keys())


def resolve_preset(name: str) -> Preset:
    key = name.strip().lower()
    aliases = {
        "default": "balanced",
        "rtx2050": "balanced",
        "rtx-2050": "balanced",
        "fast": "speed",
        "precise": "accuracy",
        "max": "accuracy_plus",
    }
    key = aliases.get(key, key)
    if key not in PRESETS:
        raise KeyError(f"Unknown preset {name!r}. Choose from {list_presets()}")
    return PRESETS[key]
