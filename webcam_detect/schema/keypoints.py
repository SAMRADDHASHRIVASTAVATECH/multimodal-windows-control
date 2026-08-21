"""Official keypoint layouts used by RTMW / RTMPose.

Left / right always mean the *person's* anatomical left / right
(COCO convention). Display mirroring must not swap these labels.

COCO-WholeBody (RTMW, 133 points)
---------------------------------
  0-16   body (COCO 17)
  17-22  feet (ignored by this engine's public output)
  23-90  face 68 (300W)
  91-111 left hand 21
  112-132 right hand 21

Face6 / LaPa (dedicated RTMPose Face, 106 points)
-------------------------------------------------
  0-32   contour (point 16 = chin)
  33-41  person's right eyebrow
  42-50  person's left eyebrow
  51-65  nose
  66-74  person's right eye (9 pts, includes centre)
  75-83  person's left eye
  84-105 mouth (kept inside the raw face array only)

Hand5 / COCO-WholeBody-Hand (dedicated RTMPose Hand, 21 points)
--------------------------------------------------------------
  0      wrist
  1-4    thumb   (CMC, MCP, IP, TIP)
  5-8    index   (MCP, PIP, DIP, TIP)
  9-12   middle
  13-16  ring
  17-20  little
"""

from __future__ import annotations

from types import MappingProxyType, SimpleNamespace


COCO_BODY = SimpleNamespace(
    NOSE=0,
    LEFT_EYE=1,
    RIGHT_EYE=2,
    LEFT_EAR=3,
    RIGHT_EAR=4,
    LEFT_SHOULDER=5,
    RIGHT_SHOULDER=6,
    LEFT_ELBOW=7,
    RIGHT_ELBOW=8,
    LEFT_WRIST=9,
    RIGHT_WRIST=10,
    LEFT_HIP=11,
    RIGHT_HIP=12,
    LEFT_KNEE=13,
    RIGHT_KNEE=14,
    LEFT_ANKLE=15,
    RIGHT_ANKLE=16,
)

# Whole-body slices (inclusive start, exclusive end).
WHOLEBODY = SimpleNamespace(
    BODY=slice(0, 17),
    FEET=slice(17, 23),
    FACE=slice(23, 91),
    LEFT_HAND=slice(91, 112),
    RIGHT_HAND=slice(112, 133),
    N_KPTS=133,
)

# 300W-68 inside the whole-body face block (local 0-67 → global 23-90).
_FACE_OFF = 23
FACE68 = SimpleNamespace(
    JAW=slice(_FACE_OFF + 0, _FACE_OFF + 17),
    RIGHT_EYEBROW=slice(_FACE_OFF + 17, _FACE_OFF + 22),
    LEFT_EYEBROW=slice(_FACE_OFF + 22, _FACE_OFF + 27),
    NOSE=slice(_FACE_OFF + 27, _FACE_OFF + 36),
    RIGHT_EYE=slice(_FACE_OFF + 36, _FACE_OFF + 42),
    LEFT_EYE=slice(_FACE_OFF + 42, _FACE_OFF + 48),
    MOUTH=slice(_FACE_OFF + 48, _FACE_OFF + 68),
    ALL=slice(23, 91),
    N_KPTS=68,
)

# Dedicated RTMPose Face6 / LaPa-106. Person's right is image-left when
# facing the camera, matching 300W / COCO-WholeBody.
FACE106 = SimpleNamespace(
    CONTOUR=slice(0, 33),
    RIGHT_EYEBROW=slice(33, 42),
    LEFT_EYEBROW=slice(42, 51),
    NOSE=slice(51, 66),
    RIGHT_EYE=slice(66, 75),
    LEFT_EYE=slice(75, 84),
    MOUTH=slice(84, 106),
    N_KPTS=106,
)

HAND21 = SimpleNamespace(
    WRIST=0,
    THUMB=slice(1, 5),
    INDEX=slice(5, 9),
    MIDDLE=slice(9, 13),
    RING=slice(13, 17),
    LITTLE=slice(17, 21),
    N_KPTS=21,
    FINGER_NAMES=("thumb", "index", "middle", "ring", "little"),
    FINGER_SLICES=MappingProxyType(
        {
            "thumb": slice(1, 5),
            "index": slice(5, 9),
            "middle": slice(9, 13),
            "ring": slice(13, 17),
            "little": slice(17, 21),
        }
    ),
    # Wrist → MCP → PIP → DIP → TIP chains used for overlay.
    CHAINS=(
        (0, 1, 2, 3, 4),
        (0, 5, 6, 7, 8),
        (0, 9, 10, 11, 12),
        (0, 13, 14, 15, 16),
        (0, 17, 18, 19, 20),
    ),
)

# Arm bones drawn by the preview (no legs / feet).
ARM_LINKS = (
    (COCO_BODY.LEFT_SHOULDER, COCO_BODY.LEFT_ELBOW),
    (COCO_BODY.LEFT_ELBOW, COCO_BODY.LEFT_WRIST),
    (COCO_BODY.RIGHT_SHOULDER, COCO_BODY.RIGHT_ELBOW),
    (COCO_BODY.RIGHT_ELBOW, COCO_BODY.RIGHT_WRIST),
    (COCO_BODY.LEFT_SHOULDER, COCO_BODY.RIGHT_SHOULDER),
)

HEAD_LINKS = (
    (COCO_BODY.LEFT_EAR, COCO_BODY.LEFT_EYE),
    (COCO_BODY.LEFT_EYE, COCO_BODY.NOSE),
    (COCO_BODY.NOSE, COCO_BODY.RIGHT_EYE),
    (COCO_BODY.RIGHT_EYE, COCO_BODY.RIGHT_EAR),
    (COCO_BODY.LEFT_EYE, COCO_BODY.RIGHT_EYE),
)

BODY_NAMES = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)


def body_index(name: str) -> int:
    return BODY_NAMES.index(name)
