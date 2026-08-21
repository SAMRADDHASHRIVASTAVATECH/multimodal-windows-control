"""Complete capability library — friendly names, technical IDs underneath."""

from __future__ import annotations

from .types import BlockDef, Param, Port

P_BOOL = Port("out", "Value", "bool")
P_FLOAT = Port("out", "Value", "float")
P_VEC2 = Port("out", "Value", "vec2")
P_STR = Port("out", "Value", "str")
P_IN = Port("in", "In", "any")
P_A = Port("a", "A", "any")
P_B = Port("b", "B", "any")
P_C = Port("c", "C", "any", optional=True)
P_D = Port("d", "D", "any", optional=True)
P_F = Port("in", "Value", "float")
P_TRIG = Port("in", "When", "bool")
P_RESET = Port("reset", "Reset", "bool", optional=True)


def _in(sid: str, title: str, group: str, kind: str, desc: str, *tags: str) -> BlockDef:
    out = {"bool": P_BOOL, "float": P_FLOAT, "vec2": P_VEC2, "str": P_STR}[kind]
    return BlockDef(
        id=f"in.{sid.lower().replace('_', '.')}",
        title=title,
        category="input",
        group=group,
        description=desc,
        outputs=(out,),
        tags=tags,
        signal=sid,
    )


INPUTS: tuple[BlockDef, ...] = (
    _in("CV.PRESENCE.PERSON", "Person in view", "Presence", "bool", "True while a person is in the webcam."),
    _in("CV.PRESENCE.HEAD", "Head visible", "Head", "bool", "Head is being tracked."),
    _in("CV.HEAD.XY", "Head position", "Head", "vec2", "Where the head is in the frame."),
    _in("CV.HEAD.YAW", "Head turn", "Head", "float", "Looking left/right. 0 = center."),
    _in("CV.HEAD.PITCH", "Head nod", "Head", "float", "Looking up/down."),
    _in("CV.HEAD.ROLL", "Head tilt", "Head", "float", "Ear toward shoulder."),
    _in("CV.HEAD.SPEED", "Head speed", "Head", "float", "How fast the head is moving."),
    _in("CV.HEAD.DIR", "Head movement direction", "Head", "float", "Which way the head is moving."),
    _in("CV.PRESENCE.FACE", "Face visible", "Face", "bool", "A face is in view."),
    _in("CV.FACE.XY", "Face position", "Face", "vec2", "Center of the face."),
    _in("CV.PRESENCE.EYES", "Eyes visible", "Eyes", "bool", "Eyes are being tracked."),
    _in("CV.EYE.L.OPEN", "Left eye open", "Eyes", "float", "How open the left eye is."),
    _in("CV.EYE.R.OPEN", "Right eye open", "Eyes", "float", "How open the right eye is."),
    _in("CV.BLINK", "Blink", "Eyes", "bool", "A blink just happened."),
    _in("CV.BLINK.L", "Left blink", "Eyes", "bool", "Left eye blinked."),
    _in("CV.BLINK.R", "Right blink", "Eyes", "bool", "Right eye blinked."),
    _in("CV.EYE.L.XY", "Left eye position", "Eyes", "vec2", "Where the left eye is."),
    _in("CV.EYE.R.XY", "Right eye position", "Eyes", "vec2", "Where the right eye is."),
    _in("CV.PRESENCE.EYEBROWS", "Eyebrows visible", "Eyebrows", "bool", "Eyebrows are tracked."),
    _in("CV.PRESENCE.ARM.L", "Left arm visible", "Arms", "bool", "Left arm is in view."),
    _in("CV.PRESENCE.ARM.R", "Right arm visible", "Arms", "bool", "Right arm is in view."),
    _in("CV.ARM.L.WRIST.XY", "Left wrist position", "Arms", "vec2", "Left wrist in the frame."),
    _in("CV.ARM.R.WRIST.XY", "Right wrist position", "Arms", "vec2", "Right wrist in the frame."),
    _in("CV.ARM.L.SPEED", "Left arm speed", "Arms", "float", "How fast the left arm moves."),
    _in("CV.ARM.R.SPEED", "Right arm speed", "Arms", "float", "How fast the right arm moves."),
    _in("CV.ARM.L.BEND", "Left elbow bend", "Arms", "float", "0 = straight, 1 = fully bent."),
    _in("CV.ARM.R.BEND", "Right elbow bend", "Arms", "float", "0 = straight, 1 = fully bent."),
    _in("CV.PRESENCE.HAND.L", "Left hand visible", "Hands", "bool", "Left hand is in the frame."),
    _in("CV.PRESENCE.HAND.R", "Right hand visible", "Hands", "bool", "Right hand is in the frame."),
    _in("CV.HAND.L.XY", "Left hand position", "Hands", "vec2", "Left hand location."),
    _in("CV.HAND.R.XY", "Right hand position", "Hands", "vec2", "Right hand location."),
    _in("CV.HAND.L.INDEX.XY", "Left index fingertip", "Fingers", "vec2", "Left index tip — good for pointing."),
    _in("CV.HAND.R.INDEX.XY", "Right index fingertip", "Fingers", "vec2", "Right index tip — good for pointing."),
    _in("CV.HAND.L.MOVEMENT", "Left hand movement", "Hands", "vec2", "Left hand velocity."),
    _in("CV.HAND.R.MOVEMENT", "Right hand movement", "Hands", "vec2", "Right hand velocity."),
    _in("CV.HAND.L.SPEED", "Left hand speed", "Hands", "float", "How fast the left hand moves."),
    _in("CV.HAND.R.SPEED", "Right hand speed", "Hands", "float", "How fast the right hand moves."),
    _in("CV.HAND.L.DIR", "Left hand direction", "Hands", "float", "Which way the left hand is moving."),
    _in("CV.HAND.R.DIR", "Right hand direction", "Hands", "float", "Which way the right hand is moving."),
    _in("CV.HAND.L.PINCH", "Left pinch", "Hands", "bool", "Left thumb and index are touching."),
    _in("CV.HAND.R.PINCH", "Right pinch", "Hands", "bool", "Right thumb and index are touching."),
    _in("CV.HAND.L.PINCH.AMOUNT", "Left pinch amount", "Hands", "float", "How closed the left pinch is."),
    _in("CV.HAND.R.PINCH.AMOUNT", "Right pinch amount", "Hands", "float", "How closed the right pinch is."),
    _in("CV.HAND.L.OPEN", "Left open palm", "Hands", "bool", "Left hand is open."),
    _in("CV.HAND.R.OPEN", "Right open palm", "Hands", "bool", "Right hand is open."),
    _in("CV.HAND.L.FIST", "Left fist", "Hands", "bool", "Left hand is a fist."),
    _in("CV.HAND.R.FIST", "Right fist", "Hands", "bool", "Right hand is a fist."),
    _in("CV.HAND.L.POINT", "Left pointing", "Hands", "bool", "Left index extended, others curled."),
    _in("CV.HAND.R.POINT", "Right pointing", "Hands", "bool", "Right index extended, others curled."),
    _in("CV.HAND.L.ENTER", "Left hand entered", "Hands", "bool", "Left hand just came into view."),
    _in("CV.HAND.R.ENTER", "Right hand entered", "Hands", "bool", "Right hand just came into view."),
    _in("CV.HAND.L.ROLL", "Left palm rotation", "Hands", "float", "Palm twist, camera-independent."),
    _in("CV.HAND.R.ROLL", "Right palm rotation", "Hands", "float", "Palm twist, camera-independent."),
    _in("CV.FINGER.R.INDEX.CURL", "Right index curl", "Fingers", "float", "0 = straight, 1 = curled. Spider-web 3D."),
    _in("CV.FINGER.L.INDEX.CURL", "Left index curl", "Fingers", "float", "0 = straight, 1 = curled. Spider-web 3D."),
    _in("CV.FINGER.R.INDEX.EXT", "Right index extended", "Fingers", "bool", "Right index finger is straight."),
    _in("CV.FINGER.L.INDEX.EXT", "Left index extended", "Fingers", "bool", "Left index finger is straight."),
    _in("CV.FINGER.L.THUMB.CURL", "Left thumb curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.R.THUMB.CURL", "Right thumb curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.L.MIDDLE.CURL", "Left middle curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.R.MIDDLE.CURL", "Right middle curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.L.RING.CURL", "Left ring curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.R.RING.CURL", "Right ring curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.L.LITTLE.CURL", "Left little curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.R.LITTLE.CURL", "Right little curl", "Fingers", "float", "0 = straight, 1 = curled."),
    _in("CV.FINGER.L.THUMB.EXT", "Left thumb extended", "Fingers", "bool", "Left thumb is straight."),
    _in("CV.FINGER.R.THUMB.EXT", "Right thumb extended", "Fingers", "bool", "Right thumb is straight."),
    _in("CV.FINGER.L.MIDDLE.EXT", "Left middle extended", "Fingers", "bool", "Left middle finger is straight."),
    _in("CV.FINGER.R.MIDDLE.EXT", "Right middle extended", "Fingers", "bool", "Right middle finger is straight."),
    _in("CV.FINGER.L.RING.EXT", "Left ring extended", "Fingers", "bool", "Left ring finger is straight."),
    _in("CV.FINGER.R.RING.EXT", "Right ring extended", "Fingers", "bool", "Right ring finger is straight."),
    _in("CV.FINGER.L.LITTLE.EXT", "Left little extended", "Fingers", "bool", "Left little finger is straight."),
    _in("CV.FINGER.R.LITTLE.EXT", "Right little extended", "Fingers", "bool", "Right little finger is straight."),
    _in("CV.ARM.L.DIR", "Left arm direction", "Arms", "float", "Which way the left arm is moving."),
    _in("CV.ARM.R.DIR", "Right arm direction", "Arms", "float", "Which way the right arm is moving."),
    _in("CV.GAZE.X", "Gaze left/right", "Eyes", "float", "Looking left/right from head pose."),
    _in("CV.GAZE.Y", "Gaze up/down", "Eyes", "float", "Looking up/down from head pose."),
    _in("CV.HAND.DISTANCE", "Distance between hands", "Hands", "float", "How far apart the two hands are."),
    _in("CV.CONF", "Detection confidence", "Tracking", "float", "How sure the tracker is."),
    _in("CV.TRACK.COAST", "Temporarily lost", "Tracking", "bool", "Holding last pose after a brief miss."),
    _in("AUD.SOUND", "Sound detected", "Audio", "bool", "Microphone hears sound."),
    _in("AUD.SILENCE", "Silence", "Audio", "bool", "Microphone is quiet."),
    _in("AUD.VOLUME", "Volume", "Audio", "float", "How loud the mic is."),
    _in("AUD.LOUDNESS", "Loudness", "Audio", "float", "Perceived loudness."),
    _in("AUD.PEAK", "Peak", "Audio", "float", "Peak sample level."),
    _in("AUD.ONSET", "Audio onset", "Audio", "bool", "A sudden sound just started."),
    _in("AUD.VOICE", "Voice activity", "Audio", "bool", "Energy looks like a voice — not speech recognition."),
    _in("AUD.FREQ.LOW", "Low frequencies", "Audio", "float", "Low-band energy."),
    _in("AUD.FREQ.MID", "Mid frequencies", "Audio", "float", "Mid-band energy."),
    _in("AUD.FREQ.HIGH", "High frequencies", "Audio", "float", "High-band energy."),
    _in("AUD.READY", "Microphone ready", "Audio", "bool", "A microphone backend is running."),
    _in("REMOTE.XY", "Phone touch position", "Phone", "vec2", "Finger on the phone pad."),
    _in("REMOTE.TAP", "Phone tap", "Phone", "bool", "Tap on the phone pad."),
    _in("REMOTE.HOLD", "Phone hold", "Phone", "bool", "Finger is down on the phone pad."),
    _in("REMOTE.RELEASE", "Phone release", "Phone", "bool", "Finger just lifted."),
    _in("REMOTE.SLIDER", "Phone slider", "Phone", "float", "Phone slider 0–1."),
    _in("REMOTE.BTN.A", "Phone button A", "Phone", "bool", "Phone pad button A."),
    _in("REMOTE.BTN.B", "Phone button B", "Phone", "bool", "Phone pad button B."),
    _in("REMOTE.BTN.X", "Phone button X", "Phone", "bool", "Phone pad button X."),
    _in("REMOTE.BTN.Y", "Phone button Y", "Phone", "bool", "Phone pad button Y."),
    _in("REMOTE.READY", "Phone connected", "Phone", "bool", "The phone pad has sent a signal."),
    _in("PNP.READY", "PnP listener ready", "PnP", "bool", "Windows device notifications are being received."),
    _in("PNP.CONNECT", "Device connected", "PnP", "bool", "A device interface just arrived."),
    _in("PNP.REMOVE", "Device disconnected", "PnP", "bool", "A device interface was removed."),
    _in("PNP.NODES", "Device tree changed", "PnP", "bool", "Windows device nodes changed."),
    _in("PNP.USB.CONNECT", "USB device connected", "PnP", "bool", "USB interface arrival."),
    _in("PNP.USB.REMOVE", "USB device disconnected", "PnP", "bool", "USB interface removal."),
    _in("PNP.BT.CONNECT", "Bluetooth device connected", "PnP", "bool", "Bluetooth interface arrival."),
    _in("PNP.BT.REMOVE", "Bluetooth device disconnected", "PnP", "bool", "Bluetooth interface removal."),
    _in("PNP.PATH", "Device path", "PnP", "str", "Raw interface path from Windows (not invented)."),
    _in("PNP.CLASS", "Device class", "PnP", "str", "usb, bluetooth, or other."),
    _in("PNP.VID", "USB vendor ID", "PnP", "str", "VID from the path if Windows included it."),
    _in("PNP.PID", "USB product ID", "PnP", "str", "PID from the path if Windows included it."),
)

_THR = Param("threshold", "Threshold", "float", 0.5, 0.0, 1.0)
_GAIN = Param("gain", "Amount", "float", 1.0, 0.0, 10.0)
_MS = Param("ms", "Milliseconds", "int", 200, 0, 5000, unit="ms")


LOGIC: tuple[BlockDef, ...] = (
    BlockDef("logic.and", "AND", "logic", "Combine", "True only if every input is true.", (P_A, P_B), (P_BOOL,), tags=("combine",)),
    BlockDef("logic.or", "OR", "logic", "Combine", "True if any input is true.", (P_A, P_B), (P_BOOL,)),
    BlockDef("logic.not", "NOT", "logic", "Combine", "Flips true/false.", (P_IN,), (P_BOOL,)),
    BlockDef("logic.xor", "XOR", "logic", "Combine", "True if exactly one input is true.", (P_A, P_B), (P_BOOL,)),
    BlockDef("logic.compare", "Compare", "logic", "Compare", "Compare two numbers.", (Port("a", "A", "float"), Port("b", "B", "float")), (P_BOOL,), (Param("op", "When", "choice", "greater", choices=("greater", "less", "equal", "not equal")),)),
    BlockDef("logic.threshold", "Threshold", "logic", "Compare", "Turns a number into on/off.", (P_F,), (P_BOOL,), (_THR, Param("above", "Fire when above", "bool", True))),
    BlockDef("logic.range", "Between", "logic", "Compare", "True when the value is inside a range.", (P_F,), (P_BOOL,), (Param("lo", "From", "float", 0.2, 0, 1), Param("hi", "To", "float", 0.8, 0, 1))),
    BlockDef("logic.invert", "Invert number", "logic", "Math", "1 minus the value.", (P_F,), (P_FLOAT,)),
    BlockDef("logic.clamp", "Limit", "logic", "Math", "Keep a number inside min/max.", (P_F,), (P_FLOAT,), (Param("lo", "Min", "float", 0.0), Param("hi", "Max", "float", 1.0))),
    BlockDef("logic.scale", "Scale", "logic", "Math", "Multiply by an amount.", (P_F,), (P_FLOAT,), (_GAIN,)),
    BlockDef("logic.normalize", "Remap", "logic", "Math", "Stretch a range into another range.", (P_F,), (P_FLOAT,), (Param("in0", "From min", "float", 0.0), Param("in1", "From max", "float", 1.0), Param("out0", "To min", "float", 0.0), Param("out1", "To max", "float", 1.0))),
    BlockDef("logic.smooth", "Smooth", "logic", "Filter", "Reduce jitter on a number.", (P_F,), (P_FLOAT,), (Param("amount", "Smoothness", "float", 0.35, 0.0, 0.95),)),
    BlockDef("logic.deadzone", "Ignore small moves", "logic", "Filter", "Zero out tiny values.", (P_F,), (P_FLOAT,), (Param("zone", "Ignore below", "float", 0.04, 0.0, 0.5),)),
    BlockDef("logic.hold", "Hold", "logic", "Time", "Stay on for a moment after the input drops.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.delay", "Delay", "logic", "Time", "Wait before passing the signal.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.toggle", "Toggle", "logic", "State", "Flip on/off each time the input fires.", (P_TRIG,), (P_BOOL,)),
    BlockDef("logic.edge", "Just happened", "logic", "Trigger", "Fires once when something turns on.", (P_TRIG,), (P_BOOL,), (Param("edge", "When", "choice", "starts", choices=("starts", "stops", "changes")),)),
    BlockDef("logic.hold_for", "Hold for", "logic", "Time", "True only after the input stays on long enough.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.cooldown", "Cooldown", "logic", "Time", "Ignore repeats for a short time.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.gate", "Only when", "logic", "Condition", "Pass A only while B is true.", (Port("value", "Value", "any"), Port("gate", "Only when", "bool")), (Port("out", "Value", "any"),)),
    BlockDef("logic.all", "All (up to 4)", "logic", "Combine", "True if every connected input is true. Empty inputs are ignored.", (P_A, P_B, P_C, P_D), (P_BOOL,), tags=("combine", "multi")),
    BlockDef("logic.any", "Any (up to 4)", "logic", "Combine", "True if any connected input is true.", (P_A, P_B, P_C, P_D), (P_BOOL,), tags=("combine", "multi")),
    BlockDef("logic.equal", "Equal", "logic", "Compare", "True when two numbers are almost the same.", (Port("a", "A", "float"), Port("b", "B", "float")), (P_BOOL,)),
    BlockDef("logic.not_equal", "Not equal", "logic", "Compare", "True when two numbers differ.", (Port("a", "A", "float"), Port("b", "B", "float")), (P_BOOL,)),
    BlockDef("logic.release", "Released", "logic", "Trigger", "Fires once when the input turns off.", (P_TRIG,), (P_BOOL,)),
    BlockDef("logic.debounce", "Debounce", "logic", "Time", "Wait until the input stays still, then pass it.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.timer", "Timer", "logic", "Time", "Turns on once after the wait, when started.", (P_TRIG, P_RESET), (P_BOOL,), (_MS,)),
    BlockDef("logic.repeat", "Repeat", "logic", "Time", "Pulses on a timer while the input is held.", (P_TRIG,), (P_BOOL,), (Param("ms", "Interval ms", "int", 250, 20, 5000, unit="ms"),)),
    BlockDef("logic.pulse", "Pulse", "logic", "Time", "Short on-pulse when the input starts.", (P_TRIG,), (P_BOOL,), (Param("ms", "Pulse ms", "int", 80, 10, 2000, unit="ms"),)),
    BlockDef("logic.timeout", "Timeout", "logic", "Time", "True if the input stays off longer than the wait.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.min_duration", "Minimum time on", "logic", "Time", "True only after the input has been on long enough, and while it stays on.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.max_duration", "Maximum time on", "logic", "Time", "True only for the first part of a hold, then drops.", (P_TRIG,), (P_BOOL,), (_MS,)),
    BlockDef("logic.sequence", "Sequence (A then B then C)", "logic", "Time", "True when A, then B, then C happen in order.", (Port("a", "A", "bool"), Port("b", "B", "bool"), Port("c", "C", "bool", True)), (P_BOOL,), (Param("ms", "Max wait between steps", "int", 800, 50, 8000, unit="ms"),), tags=("sequence",)),
    BlockDef(
        "logic.chain",
        "Timed chain",
        "logic",
        "Time",
        "When started, fire step 1, wait, step 2, wait, step 3. Wire steps to Windows actions.",
        (P_TRIG, P_RESET),
        (Port("a", "Step 1", "bool"), Port("b", "Step 2", "bool"), Port("c", "Step 3", "bool"), Port("done", "Done", "bool")),
        (
            Param("wait1", "Wait before step 1 ms", "int", 0, 0, 5000, unit="ms"),
            Param("wait2", "Wait before step 2 ms", "int", 200, 0, 5000, unit="ms"),
            Param("wait3", "Wait before step 3 ms", "int", 200, 0, 5000, unit="ms"),
            Param("pulse", "Step pulse ms", "int", 80, 20, 1000, unit="ms"),
        ),
        tags=("sequence",),
    ),
    BlockDef("logic.latch", "Latch (set / reset)", "logic", "State", "Stays on after Set until Reset.", (Port("set", "Set", "bool"), Port("reset", "Reset", "bool", True)), (P_BOOL,), tags=("state",)),
    BlockDef("logic.once", "Once", "logic", "State", "Passes the first time only, until Reset.", (P_TRIG, P_RESET), (P_BOOL,)),
    BlockDef("logic.offset", "Offset", "logic", "Math", "Add a number.", (P_F,), (P_FLOAT,), (Param("amount", "Add", "float", 0.0, -10.0, 10.0),)),
    BlockDef("logic.sensitivity", "Sensitivity", "logic", "Math", "Multiply, then optionally ease.", (P_F,), (P_FLOAT,), (_GAIN, Param("curve", "Curve", "choice", "linear", choices=("linear", "ease in", "ease out", "ease in-out")))),
    BlockDef("logic.curve", "Curve", "logic", "Math", "Remap 0–1 with an easing curve.", (P_F,), (P_FLOAT,), (Param("curve", "Curve", "choice", "ease in-out", choices=("linear", "ease in", "ease out", "ease in-out")),)),
    BlockDef("logic.split", "Split X / Y", "logic", "Convert", "Split a position into two numbers.", (Port("in", "Position", "vec2"),), (Port("x", "X", "float"), Port("y", "Y", "float"))),
    BlockDef("logic.join", "Join X / Y", "logic", "Convert", "Build a position from two numbers.", (Port("x", "X", "float"), Port("y", "Y", "float")), (P_VEC2,)),
    BlockDef("logic.to_bool", "To on/off", "logic", "Convert", "Number becomes on at the threshold.", (P_F,), (P_BOOL,), (_THR,)),
    BlockDef("logic.to_number", "To number", "logic", "Convert", "On/off becomes 1 or 0.", (P_IN,), (P_FLOAT,)),
    BlockDef("logic.const", "Number", "logic", "Convert", "A constant number you set.", (), (P_FLOAT,), (Param("value", "Value", "float", 0.5, -10.0, 10.0),)),
    BlockDef("logic.switch", "If / else", "logic", "Condition", "Pass Then when the condition is on, otherwise Else.", (Port("cond", "If", "bool"), Port("a", "Then", "any"), Port("b", "Else", "any", True)), (Port("out", "Value", "any"),)),
    BlockDef("logic.counter", "Counter", "logic", "State", "Counts up when Inc fires. Reset clears.", (Port("inc", "Inc", "bool"), Port("reset", "Reset", "bool", True)), (P_FLOAT,), (Param("step", "Step", "int", 1, 1, 100),), tags=("variable",)),
    BlockDef("logic.store", "Variable", "logic", "State", "Remembers a value when Set is on.", (Port("value", "Value", "any"), Port("set", "Set", "bool", True)), (Port("out", "Value", "any"),), tags=("variable",)),
    BlockDef("logic.loop", "Repeat N times", "logic", "Time", "When started, pulse N times.", (P_TRIG,), (P_BOOL,), (Param("times", "Times", "int", 3, 1, 50), Param("ms", "Interval ms", "int", 120, 20, 2000, unit="ms")), tags=("loop",)),
    BlockDef("logic.run_command", "Run a saved command", "logic", "Command", "Runs another saved preset on this frame. Same engine.", (P_TRIG,), (P_BOOL,), (Param("preset", "Preset id", "str", "preset.builtin.mouse"),), tags=("command",)),
    BlockDef("logic.text_contains", "Text contains", "logic", "Compare", "True if the text contains this phrase (device path, class, VID…).", (Port("in", "Text", "str"),), (P_BOOL,), (Param("needle", "Contains", "str", ""),), tags=("pnp", "string")),
    BlockDef("logic.text_equals", "Text equals", "logic", "Compare", "True if the text equals this value.", (Port("in", "Text", "str"),), (P_BOOL,), (Param("value", "Equals", "str", ""),)),
)

_KEY = Param("key", "Key", "key", "space")
_TEXT = Param("text", "Text", "str", "hello")
_APP = Param("path", "App or file", "str", "")
_HWND = Param("title", "Window title contains", "str", "")


OUTPUTS: tuple[BlockDef, ...] = (
    BlockDef("out.mouse.move.abs", "Move mouse", "output", "Mouse", "Move the cursor to a position on screen.", (Port("pos", "Position", "vec2"), Port("when", "While", "bool", True)), (), (Param("smoothing", "Smoothing", "float", 0.35, 0, 0.95),), tags=("mouse",), action="WIN.MOUSE.MOVE.ABS"),
    BlockDef("out.mouse.move.rel", "Nudge mouse", "output", "Mouse", "Move the cursor by a small amount.", (Port("delta", "Movement", "vec2"), Port("when", "While", "bool", True)), (), (_GAIN,), action="WIN.MOUSE.MOVE.REL"),
    BlockDef("out.mouse.click.left", "Left click", "output", "Mouse", "Click the left mouse button.", (P_TRIG,), (), action="WIN.MOUSE.BTN.L.CLICK"),
    BlockDef("out.mouse.click.right", "Right click", "output", "Mouse", "Click the right mouse button.", (P_TRIG,), (), action="WIN.MOUSE.BTN.R.CLICK"),
    BlockDef("out.mouse.click.middle", "Middle click", "output", "Mouse", "Click the middle mouse button.", (P_TRIG,), (), action="WIN.MOUSE.BTN.M.CLICK"),
    BlockDef("out.mouse.down.left", "Hold left button", "output", "Mouse", "Press or release the left button.", (P_TRIG,), (), action="WIN.MOUSE.BTN.L.HOLD"),
    BlockDef("out.mouse.wheel", "Scroll", "output", "Mouse", "Scroll the mouse wheel.", (Port("amount", "Amount", "float"), Port("when", "While", "bool", True)), (), (_GAIN,), action="WIN.MOUSE.WHEEL.V"),
    BlockDef("out.key.tap", "Press a key", "output", "Keyboard", "Tap a keyboard key once.", (P_TRIG,), (), (_KEY,), action="WIN.KEY.TAP"),
    BlockDef("out.key.combo", "Keyboard shortcut", "output", "Keyboard", "Press a shortcut such as Ctrl+C.", (P_TRIG,), (), (Param("combo", "Shortcut", "str", "ctrl+c"),), action="WIN.KEY.COMBO"),
    BlockDef("out.key.type", "Type text", "output", "Keyboard", "Type a piece of text.", (P_TRIG,), (), (_TEXT,), action="WIN.KEY.UNICODE"),
    BlockDef("out.media.play", "Play / pause", "output", "Media", "Toggle media playback.", (P_TRIG,), (), action="SYS.MEDIA.PLAY"),
    BlockDef("out.media.next", "Next track", "output", "Media", "Skip to the next track.", (P_TRIG,), (), action="SYS.MEDIA.NEXT"),
    BlockDef("out.media.prev", "Previous track", "output", "Media", "Go to the previous track.", (P_TRIG,), (), action="SYS.MEDIA.PREV"),
    BlockDef("out.vol.set", "Set volume", "output", "System", "Set speaker volume from a number 0–1.", (Port("level", "Level", "float"), Port("when", "While", "bool", True)), (), action="SYS.VOL.SET"),
    BlockDef("out.vol.mute", "Mute", "output", "System", "Toggle mute.", (P_TRIG,), (), action="SYS.VOL.MUTE"),
    BlockDef("out.sys.lock", "Lock PC", "output", "System", "Lock this Windows session.", (P_TRIG,), (), action="SYS.LOCK"),
    BlockDef("out.wnd.min", "Minimize window", "output", "Windows", "Minimize the front window.", (P_TRIG,), (), action="WIN.WND.MIN"),
    BlockDef("out.wnd.max", "Maximize window", "output", "Windows", "Maximize the front window.", (P_TRIG,), (), action="WIN.WND.MAX"),
    BlockDef("out.wnd.close", "Close window", "output", "Windows", "Close the front window.", (P_TRIG,), (), action="WIN.WND.CLOSE"),
    BlockDef("out.wnd.desktop", "Show desktop", "output", "Windows", "Show the desktop.", (P_TRIG,), (), action="WIN.DESK.SHOW"),
    BlockDef("out.shell.open", "Open app or file", "output", "Shell", "Open a program, file, or Settings page.", (P_TRIG,), (), (_APP,), action="WIN.SHELL.EXEC"),
    BlockDef("out.clip.copy", "Copy text", "output", "Clipboard", "Put text on the clipboard.", (P_TRIG,), (), (_TEXT,), action="SYS.CLIP.WRITE"),
    BlockDef("out.clip.paste", "Paste", "output", "Clipboard", "Press Ctrl+V.", (P_TRIG,), (), action="WIN.KEY.COMBO"),
    BlockDef("out.notify", "Notify", "output", "Notifications", "Play the default Windows sound.", (P_TRIG,), (), action="SYS.NOTIFY.BEEP"),
    BlockDef("out.touch.tap", "Touch tap", "output", "Touch", "Tap at a position (touch inject, Win8+; mouse fallback).", (Port("pos", "Position", "vec2"), P_TRIG), (), action="WIN.TOUCH.TAP"),
    BlockDef("out.mouse.dbl", "Double click", "output", "Mouse", "Double-click the left button.", (P_TRIG,), (), action="WIN.MOUSE.DBLCLICK"),
    BlockDef("out.mouse.x1", "Back mouse button", "output", "Mouse", "Click extra mouse button X1 (back).", (P_TRIG,), (), action="WIN.MOUSE.BTN.X1.CLICK"),
    BlockDef("out.mouse.x2", "Forward mouse button", "output", "Mouse", "Click extra mouse button X2 (forward).", (P_TRIG,), (), action="WIN.MOUSE.BTN.X2.CLICK"),
    BlockDef("out.mouse.rhold", "Hold right button", "output", "Mouse", "Press or release the right button.", (P_TRIG,), (), action="WIN.MOUSE.BTN.R.HOLD"),
    BlockDef("out.mouse.wheelh", "Scroll sideways", "output", "Mouse", "Horizontal mouse wheel.", (Port("amount", "Amount", "float"), Port("when", "While", "bool", True)), (), (_GAIN,), action="WIN.MOUSE.WHEEL.H"),
    BlockDef("out.mouse.ctrlclick", "Ctrl + click", "output", "Mouse", "Keyboard+mouse: Ctrl click (multi-select).", (P_TRIG,), (), action="WIN.MOUSE.CTRLCLICK"),
    BlockDef("out.mouse.shiftclick", "Shift + click", "output", "Mouse", "Keyboard+mouse: Shift click (range select).", (P_TRIG,), (), action="WIN.MOUSE.SHIFTCLICK"),
    BlockDef("out.mouse.altclick", "Alt + click", "output", "Mouse", "Keyboard+mouse: Alt click.", (P_TRIG,), (), action="WIN.MOUSE.ALTCLICK"),
    BlockDef("out.key.hold", "Hold a key", "output", "Keyboard", "Hold a modifier or key while the input is on.", (P_TRIG,), (), (_KEY,), action="WIN.KEY.DOWN"),
    BlockDef("out.key.copy", "Copy", "output", "Keyboard", "Ctrl+C.", (P_TRIG,), (), action="WIN.COPY"),
    BlockDef("out.key.cut", "Cut", "output", "Keyboard", "Ctrl+X.", (P_TRIG,), (), action="WIN.CUT"),
    BlockDef("out.key.paste2", "Paste (Ctrl+V)", "output", "Keyboard", "Ctrl+V.", (P_TRIG,), (), action="WIN.PASTE"),
    BlockDef("out.key.undo", "Undo", "output", "Keyboard", "Ctrl+Z.", (P_TRIG,), (), action="WIN.UNDO"),
    BlockDef("out.key.selectall", "Select all", "output", "Keyboard", "Ctrl+A.", (P_TRIG,), (), action="WIN.SELECTALL"),
    BlockDef("out.key.browser.back", "Browser back", "output", "Keyboard", "Browser back key.", (P_TRIG,), (), action="WIN.KEY.BROWSER.BACK"),
    BlockDef("out.key.browser.fwd", "Browser forward", "output", "Keyboard", "Browser forward key.", (P_TRIG,), (), action="WIN.KEY.BROWSER.FORWARD"),
    BlockDef("out.vol.up", "Volume up", "output", "System", "Bump speaker volume up.", (P_TRIG,), (), action="SYS.VOL.UP"),
    BlockDef("out.vol.down", "Volume down", "output", "System", "Bump speaker volume down.", (P_TRIG,), (), action="SYS.VOL.DOWN"),
    BlockDef("out.wnd.restore", "Restore window", "output", "Windows", "Restore the front window.", (P_TRIG,), (), action="WIN.WND.RESTORE"),
    BlockDef("out.wnd.snapl", "Snap window left", "output", "Windows", "Win+Left.", (P_TRIG,), (), action="WIN.SNAP.LEFT"),
    BlockDef("out.wnd.snapr", "Snap window right", "output", "Windows", "Win+Right.", (P_TRIG,), (), action="WIN.SNAP.RIGHT"),
    BlockDef("out.wnd.snapu", "Maximize / snap up", "output", "Windows", "Win+Up.", (P_TRIG,), (), action="WIN.SNAP.UP"),
    BlockDef("out.wnd.alttab", "Switch window", "output", "Windows", "Alt+Tab.", (P_TRIG,), (), action="WIN.ALTTAB"),
    BlockDef("out.wnd.taskview", "Task View", "output", "Windows", "Win+Tab.", (P_TRIG,), (), action="WIN.TASKVIEW"),
    BlockDef("out.shell.explorer", "Open File Explorer", "output", "Shell", "Win+E.", (P_TRIG,), (), action="WIN.EXPLORER"),
    BlockDef("out.shell.run", "Open Run", "output", "Shell", "Win+R.", (P_TRIG,), (), action="WIN.RUN"),
    BlockDef("out.shell.settings", "Open Settings", "output", "Shell", "Win+I.", (P_TRIG,), (), action="WIN.SETTINGS"),
    BlockDef("out.shell.search", "Open Search", "output", "Shell", "Win+S.", (P_TRIG,), (), action="WIN.SEARCH"),
    BlockDef("out.shell.snip", "Screenshot (snip)", "output", "Shell", "Win+Shift+S.", (P_TRIG,), (), action="WIN.SNIP"),
    BlockDef("out.shell.emoji", "Emoji panel", "output", "Shell", "Win+.", (P_TRIG,), (), action="WIN.EMOJI"),
    BlockDef("out.clip.history", "Clipboard history", "output", "Clipboard", "Win+V.", (P_TRIG,), (), action="WIN.CLIP.HISTORY"),
    BlockDef("out.wnd.snapd", "Snap window down", "output", "Windows", "Win+Down.", (P_TRIG,), (), action="WIN.SNAP.DOWN"),
    BlockDef("out.wnd.minall", "Minimize all", "output", "Windows", "Win+M.", (P_TRIG,), (), action="WIN.MINALL"),
    BlockDef("out.wnd.newdesk", "New virtual desktop", "output", "Windows", "Win+Ctrl+D.", (P_TRIG,), (), action="WIN.NEWDESK"),
    BlockDef("out.acc.narrator", "Narrator", "output", "Accessibility", "Win+Ctrl+Enter.", (P_TRIG,), (), action="WIN.NARRATOR"),
    BlockDef("out.acc.magnifier", "Magnifier", "output", "Accessibility", "Win++.", (P_TRIG,), (), action="WIN.MAGNIFIER"),
    BlockDef("out.acc.osk", "On-screen keyboard", "output", "Accessibility", "Open osk.exe.", (P_TRIG,), (), action="WIN.OSK"),
    BlockDef("out.pen.tap", "Pen tap", "output", "Pen", "Tap as a pen/pointer (falls back to mouse).", (Port("pos", "Position", "vec2"), P_TRIG), (), action="WIN.PEN.TAP"),
    BlockDef("out.touch.hold", "Touch hold", "output", "Touch", "Hold at a position (mouse fallback).", (Port("pos", "Position", "vec2"), P_TRIG), (), action="WIN.TOUCH.HOLD"),
    BlockDef("out.media.stop", "Stop media", "output", "Media", "Media stop key.", (P_TRIG,), (), action="SYS.MEDIA.STOP"),
    BlockDef("out.key.redo", "Redo", "output", "Keyboard", "Ctrl+Y.", (P_TRIG,), (), action="WIN.REDO"),
    BlockDef("out.key.save", "Save", "output", "Keyboard", "Ctrl+S.", (P_TRIG,), (), action="WIN.SAVE"),
    BlockDef("out.key.find", "Find", "output", "Keyboard", "Ctrl+F.", (P_TRIG,), (), action="WIN.FIND"),
    BlockDef("out.key.closetab", "Close tab", "output", "Keyboard", "Ctrl+W.", (P_TRIG,), (), action="WIN.CLOSETAB"),
    BlockDef("out.wnd.altf4", "Alt+F4", "output", "Windows", "Close with Alt+F4.", (P_TRIG,), (), action="WIN.ALTF4"),
    BlockDef("out.wnd.deskl", "Desktop left", "output", "Windows", "Win+Ctrl+Left (virtual desktop).", (P_TRIG,), (), action="WIN.VD.LEFT"),
    BlockDef("out.wnd.deskr", "Desktop right", "output", "Windows", "Win+Ctrl+Right (virtual desktop).", (P_TRIG,), (), action="WIN.VD.RIGHT"),
    BlockDef("out.shell.taskbar", "Focus taskbar", "output", "Shell", "Win+T.", (P_TRIG,), (), action="WIN.TASKBAR"),
    BlockDef("out.shell.notif", "Notifications", "output", "Shell", "Win+N.", (P_TRIG,), (), action="WIN.NOTIF"),
    BlockDef("out.shell.action", "Action Center", "output", "Shell", "Win+A.", (P_TRIG,), (), action="WIN.ACTION"),
    BlockDef("out.shell.project", "Project display", "output", "Display", "Win+P.", (P_TRIG,), (), action="WIN.PROJECT"),
    BlockDef("out.shell.voice", "Voice typing", "output", "Accessibility", "Win+H.", (P_TRIG,), (), action="WIN.VOICE"),
    BlockDef("out.shell.printscreen", "Print screen", "output", "Keyboard", "Print Screen key.", (P_TRIG,), (), action="WIN.PRINTSCREEN"),
    BlockDef("out.shell.context", "Context menu", "output", "Keyboard", "Apps/menu key.", (P_TRIG,), (), action="WIN.APPS"),
)

CATALOG: tuple[BlockDef, ...] = INPUTS + LOGIC + OUTPUTS

from .registry import registry as _registry

_registry.load_core(CATALOG)


def block_by_id(bid: str) -> BlockDef | None:
    return _registry.get(bid)


def search_blocks(query: str = "", category: str | None = None, group: str | None = None) -> list[BlockDef]:
    return _registry.search(query, category, group)


def groups_for(category: str) -> list[str]:
    seen: list[str] = []
    for b in _registry.all():
        if b.category == category and b.group not in seen:
            seen.append(b.group)
    return seen
