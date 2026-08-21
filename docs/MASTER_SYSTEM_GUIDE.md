# Master System Guide

**Webcam Computer Vision → Visual Mapping → Windows Control**

**Document type:** Implementation blueprint + capability specification  
**Audience:** builders, operators, and future contributors  
**Hardware target:** Windows Enterprise · NVIDIA RTX 2050 4 GB · Ryzen 7 7000 · 16 GB RAM · one RGB webcam  
**Status:** Canonical. The application in this repository implements this architecture.  
**Related:** this file (architecture + keyboard/mouse/touch universe + **PART III mapping packages**) · `docs/examples/`

---

# How to read this document

It answers, in order:

1. What we are building  
2. How every layer works and what must stay separate  
3. How detections become signals  
4. How mappings are created, stored as **packages/presets/profiles**, imported, exported, and executed (PART III)  
5. How Windows receives actions  
6. Everything keyboard, mouse, and touch can do (the output universe)  
7. How to extend, test, optimize, and ship  

If a later change contradicts this file, update **this file first**, then the code.

---

# 1. Project overview

## 1.1 One sentence

A privately owned Windows workstation watches **one webcam**, detects **head / face / eyes / eyebrows / arms / hands / fingers** with **RTMW + RTMPose** (never MediaPipe), exposes those detections as **named signals**, lets the user **visually wire** signals through **logic** into **Windows keyboard / mouse / touch (and related OS) actions**, and stores every mapping as **portable JSON**.

## 1.2 Layered pipeline (mandatory separation)

```
Webcam (RGB)
    → Capture (OpenCV, camera space)
    → AI models (YOLOX person, RTMW whole-body, RTMPose Face, RTMPose Hand)
    → Detection engine (crops, GPU skip, tracking, 1€ filter)
    → Standardized detection signals (CV.*)
    → Derived signal engine (geometry, kinematics, topology 3D hand, events)
    → Capability database / block catalog
    → Visual mapping engine (graph evaluate)
    → Preset / profile / mapping package (portable JSON)
    → Windows capability adapter (SendInput, touch inject, UIA, shell, …)
    → Windows
```

**Side planes (never inside the models):**

- **Control Center (Qt / PySide6)** — detection toggles, outlines, status, mapping canvas  
- **DetectionAPI + MappingAPI** — same engines as the GUI  

## 1.3 What belongs where

| Layer | Owns | Must not own |
|---|---|---|
| Capture | Frames, camera index, resolution | Models, mappings, Windows |
| Models | ONNX files, inference | UI, mouse, “click” |
| Detection engine | Landmarks, confidence, tracking | Any `SendInput` / “hand = mouse” |
| Signals | Named values (`CV.HAND.R.PINCH`) | Block layout, JSON files |
| Mapping engine | Graph, logic, enable/test | Webcam, ONNX |
| Windows adapter | APIs, UIPI-aware injection | Landmark math |
| Control Center | UX | Hardcoded mappings |
| Mapping JSON | User intent | Python source |

**Critical rule:** the detection engine does not know that a pinch will become a click. A mapping file decides that.

## 1.4 UX contract

The user feels they are **connecting capabilities**, not programming:

**Detect something → decide what it means → connect it to an action → test → save → preset → export.**  
**Import → preview → confirm → restore → use.**

Human names: **Right Hand Movement**, **Move Mouse**.  
Technical IDs stay underneath: `CV.HAND.R.MOVEMENT`, `WIN.MOUSE.MOVE.ABS`.

---

# 2. Hardware and platform

| Item | Spec | Implication |
|---|---|---|
| OS | Windows 10/11 Enterprise | DirectML GPU path; SendInput; InjectTouchInput (Win8+) |
| GPU | RTX 2050, 4 GB | Sequential ONNX, RTMW-l 256×192 default, no RTMW-x |
| CPU | Ryzen 7 7000 | Capture + Qt + mapping eval on CPU; inference on GPU |
| RAM | 16 GB | Models + Qt + Python comfortably |
| Camera | One RGB webcam, 1280×720 @ 30 | ~33 ms frame time; do not stall capture |

**Windows GPU reality:** `onnxruntime-gpu` 1.29 demands CUDA 13 (`cublasLt64_13.dll`). Consumer laptops often lack that toolkit. **DirectML** (`DmlExecutionProvider`) uses the NVIDIA Game Ready driver. CUDA is used only if toolkit DLLs actually load.

**VRAM policy:** person YOLOX every N frames; dedicated Face model only if Face/Eyes/Eyebrows enabled; dedicated Hand model only if Fingers enabled; Hands-only uses whole-body 21 kpts.

---

# 3. Computer-vision engine

## 3.1 Models (official OpenMMLab, no MediaPipe)

| Role | Model | Input | Output |
|---|---|---|---|
| Person box | YOLOX-s HumanArt | 640×640 | xyxy |
| Head, arms, coarse face/hands | **RTMW-l 256×192** Cocktail14 | 192×256 | 133 kpts |
| Eyes, eyebrows, face mesh | **RTMPose Face-m Face6** | 256×256 | 106 kpts |
| Fingers (detailed) | **RTMPose Hand-m Hand5** | 256×256 | 21 kpts / hand |

Accuracy preset may swap whole-body to RTMW-l **384×288** if FPS ≥ ~24.

## 3.2 Frame loop

1. Grab BGR frame (unmirrored).  
2. Snapshot ControlSettings (which detections are ON).  
3. If anything ON → YOLOX every `det_interval` (default 4); IoU-smooth bbox.  
4. If Head/Face/Eyes/Eyebrows/Arms/Hands/Fingers ON → RTMW on person crop.  
5. If Face or Eyes or Eyebrows ON → Face-m on face crop.  
6. If Fingers ON → Hand-m on each hand crop (spider-web 3D lift after).  
7. If Hands ON and Fingers OFF → whole-body 21 kpts only (no Hand-m GPU).  
8. 1€ filter + jump reject + hold-last.  
9. Pack `DetectionFrame` (camera space, anatomical L/R).  
10. Derive `SignalBus`.  
11. `MappingEngine.tick(bus)` if mapping enabled.  
12. Draw outlines **only if** outlines ON. Status HUD **only if** status display ON.  
13. **Mirror pixels for preview only.** Never swap left/right in data.

## 3.3 Tracking and recovery

- Person: IoU lock + EMA bbox; coast `max_lost` frames.  
- Landmarks: One-Euro; reject one-frame teleports unless two raw samples agree; hold last pose ~8–12 frames then drop.  
- Hands leaving frame: `CV.HAND.*.ENTER` rising edge on reacquire; mapping should use **Just happened** + **Cooldown**.

## 3.4 Topology-aware 3D hand (“spider web”)

21 joints are a **kinematic tree** (wrist hub, five spokes). Depth is estimated from bone foreshortening vs rest lengths. Finger **curl**, **pinch**, **point**, **fist** are computed in **palm-local 3D**, so they stay usable when the camera is off-axis. Overlay draws radial bones + concentric rings.

This is **not** a second neural net. It is math on RTMPose 21 points (cheap on 4 GB).

---

# 4. Automatic model management

**Cache:** `webcam_detection/weights/` (writable project) else `%USERPROFILE%\.cache\webcam_detect\models`. Override: `WEBCAM_DETECT_CACHE`.

**Lifecycle**

1. First launch: download official OpenMMLab ONNX SDK zips (HF mirror `Tau-J/RTMPose` on failure).  
2. Unzip; copy stable names (`rtmw_l_256x192.onnx`, …).  
3. Write `manifest.json` (url, bytes).  
4. Later launches: if file exists and size ≥ minimum, **no network**.  
5. Corrupt zip → delete archive, next run re-downloads.  
6. `run.bat` also installs DirectML / CUDA wheel and PySide6.

**Do not** require a separate download script for normal users.

---

# 5–6. Detection capability system and signal types

Every signal on the bus:

| Field | Meaning |
|---|---|
| `id` | Stable ID, e.g. `CV.HAND.R.PINCH` |
| `title` | Human name, e.g. Right pinch |
| `kind` | `bool` \| `float` \| `vec2` \| `vec3` \| `event` |
| `value` | Payload |
| `confidence` | 0–1 |
| `visible` | Tracking currently valid |

**Boolean:** presence, pinch, fist, blink, enter/exit.  
**Float:** yaw, speed, curl, pinch amount (usually normalized).  
**Vec2:** positions in **0–1 image space** (not mirrored).  
**Event:** rising/falling produced by **Just happened** logic, or derived enter flags.  
**Composite:** AND/OR/threshold/remap in the mapping graph — not inside ONNX.

Head/Face/Eyes/Eyebrows/Arms/Hands/Fingers each have presence + geometry + motion. Full current IDs live in `webcam_detect/signals/derive.py` and input blocks in `mapping/catalog.py`.

**Coordinate law:** signals are camera-space / anatomical. Preview flip is display-only.

---

# 7. Derived signal engine

| Derived | Method | Needs extra AI? |
|---|---|---|
| Velocity, speed, direction | Δpos / Δt | No |
| Elbow bend | 2D/3D joint angle | No |
| Pinch, fist, open, point | Topology 3D + distances | No |
| Finger curl | Palm-local PIP angle | No |
| Blink | Eye-open falling edge | No |
| Head yaw/pitch/roll | Geometric from eyes/ears | No |
| Hold / sequence / swipe FSM | Mapping logic | No |
| Classifier gestures (thumbs-up) | Optional future model | Yes |

---

# 8. Capability database architecture

Every **block** (input, logic, output) is a `BlockDef`:

- `id`, `title`, `category`, `group`, `description`  
- `inputs[]` / `outputs[]` ports (`id`, `title`, `kind`)  
- `params[]` (threshold, key, gain, …)  
- `signal` (inputs) or `action` (outputs, e.g. `WIN.MOUSE.MOVE.ABS`)  
- tags for search  

**New CV signal:** emit in `derive.py` → add `_in(...)` in `catalog.py` → appears in the Input library.  
**New Windows action:** implement in `windows_actions.py` → add `BlockDef` in OUTPUTS → appears in Do something.

Metadata (permissions, Win version) is documented in Part II of this file.

---

# 9. Building-block system

**INPUT** — CV and derived signals. One output port.  
**LOGIC** — AND/OR/NOT/XOR, compare, threshold, range, invert, clamp, scale, remap, smooth, deadzone, hold, delay, toggle, edge, hold-for, cooldown, gate.  
**OUTPUT** — Windows actions (Part II). Triggered by `When` bool and/or continuous ports.

Ports: `bool`, `float`, `vec2`, `vec3`, `event`, `any`.

Compatibility: same kind; `event`↔`bool`; `float`→`bool` (implicit ≥ 0.5); `vec2`→`float` (magnitude). Invalid wires are refused with a sentence, not a type error.

---

# 10–14. Visual mapping canvas, connections, UX, patterns

**Control Center → Mapping tab**

| User action | Behavior |
|---|---|
| Search / categories | Filters the library (Detect / Logic / Do something) |
| Drag onto canvas | Drop creates a named block |
| Move | Snap-to-grid 20 px |
| Wire | Drag output dot → input dot; cubic cable |
| Configure | Right inspector (keys, thresholds, ms) |
| Disconnect / delete | Context menu, Del |
| Duplicate | Context menu / toolbar |
| Zoom / pan | Wheel; Alt-drag or middle mouse |
| Multi-select | Rubber band |
| Undo / redo | Ctrl+Z / Ctrl+Y (document snapshots) |
| Test only | Lights the path; **does not** call Windows |
| Mapping on | Executes outputs |
| Save | `~/.webcam_detect/mappings/<profile>.json` plus a profile record |
| Presets | Built-in / My / Imported / Recent; activate, fork, export |
| Export / Import | Mapping **package** (preview → confirm); missing blocks listed, never silent; duplicate policy |

**Patterns the engine already executes**

| Pattern | How |
|---|---|
| Simple | Input → Output |
| Conditional | Input → Threshold/Compare → Output |
| Continuous | Position vec2 → Move mouse |
| Multi-input | A,B → AND → Output |
| Hold | Hold / Hold for (ms) |
| Toggle | Toggle block |
| Edge | Just happened (starts/stops/changes) |
| Cooldown | Ignore repeats |
| Gate | Pass value only while condition true |
| Multi-action | One signal wired to several outputs |

Sequences (A then B) are composed from edge + delay + AND. A dedicated Sequence block can be added without redesigning the canvas.

---

# 15–16. Windows adapter and security

The mapping engine emits **action IDs**. `windows_actions.dispatch` chooses the API.

| Family | Primary API | Notes |
|---|---|---|
| Mouse | `SendInput` / `mouse_event` MOUSEINPUT | ABSOLUTE\|VIRTUALDESK = 0–65535 |
| Keyboard | `SendInput` KEYBDINPUT | UNICODE for text; scan codes optional |
| Touch | `InitializeTouchInjection` + `InjectTouchInput` | Win8+; no physical screen required for inject |
| Pen | `InjectSyntheticPointerInput` PT_PEN | Win10+; pressure synthetic |
| UIA | `IUIAutomation` COM | Invoke/Range/Window; not games |
| Volume | `IAudioEndpointVolume` | No admin |
| Media | VK_MEDIA_* | App must handle |
| Lock | `LockWorkStation` | No admin |
| Windows | `ShowWindow`, `PostMessage WM_CLOSE` | Foreground lock exists |
| Shell | `ShellExecute` / `os.startfile` | User-chosen paths |
| Clipboard | `SetClipboardData CF_UNICODETEXT` | UIPI vs higher IL |

**Elevation does not grant:** Secure Desktop (UAC, Ctrl+Alt+Del), PPL, Session 0, silent UIPI bypass (needs UIAccess + signature + Program Files), official virtual-desktop *switch*, true XInput without a driver.

UIPI: injected input only reaches **equal or lower** integrity. Games using Raw Input may ignore injection.

---

# 17–19. Mapping file format, import/export, profiles

**Inner mapping format:** `webcam-detect-mapping` schema **1** (a single graph).  
**Portable envelope:** `webcam-detect-package` schema **1** (mappings + presets + profiles + collections + backup).  
**Not executable code.** JSON only. Full specification: **PART III**.

Legacy single-graph files are still valid; import wraps them in a package.

**Export** writes a package (this mapping / preset / profile / workspace / backup) after a preview. **Import** previews name, author, version, counts, required/missing capabilities, then reconstructs layout, wires, params, and library entries. Unknown `block` IDs → warning list, nodes kept, never silent. Duplicates: keep both / replace / skip / rename / merge.

**Presets** (built-in, user, imported, recent) and **profiles** are first-class. Built-ins are protected; editing forks a user copy.

Storage: `~/.webcam_detect/{mappings,presets,profiles,collections,packages,backups,imports}` — see PART III.14. All lifecycle operations go through `MappingAPI`.

---

# 20. Live debugging

- Preview HUD: FPS, latency, backend, per-category Enabled/Detected.  
- Mapping canvas: node border color = idle / active / triggered / waiting / error.  
- Live value printed on the block.  
- **Test only** = same highlight, no `dispatch`.  
- Mapping status: disabled / running / triggered / waiting / error / invalid.

---

# 21. Performance

- Capture `CAP_PROP_BUFFERSIZE=1`.  
- Sequential ORT sessions; DirectML/CUDA arena conservative.  
- Disabled detections skip models.  
- Mapping eval is CPU microseconds vs 10–30 ms inference.  
- Qt shows a **copy** of the RGB frame; worker does not block on paint.  
- Do not run Face-m and Hand-m if those categories are off.

End-to-end pointing budget: camera 33 ms + inference 15–40 ms + SendInput <1 ms ≈ **50–80 ms**. Fine for clicks; use smoothing + deadzone for cursor.

---

# 22. Control Center

**Tab Detection:** mirrored preview, GPU line, seven ON/OFF switches (GPU skip), All on/off, Outlines, Status display, live labels.  
**Tab Mapping:** library, canvas, inspector, toolbar (New/Save/Presets/Export/Import/Duplicate/Undo/Redo/Guide), Mapping on, Test only. Presets dialog includes backup/restore. Export/Import use package preview dialogs.  
**Not Tkinter.** PySide6, dark Windows-style chrome.

---

# 23. External mapping API

`MappingAPI` is the GUI’s engine.

Discover: `capabilities()`, `search()`  
Mutate: `add_block`, `remove_block`, `connect`, `set_params`, `set_enabled`, `set_test_mode`  
Lifecycle: `new`, `duplicate`, `save_profile`, `list_profiles`, `activate_profile`, `export_file`, `import_file`  
Packages: `preview_export`, `export_package`, `preview_import`, `import_package`  
Presets: `list_presets`, `save_preset`, `activate_preset`, `edit_preset`, `reset_preset`, `export_preset`  
Backup: `backup_library`, `restore_library`  
Status: `status()`, `apply({"op": ...})`  
Undo: `undo()`, `redo()`

`DetectionAPI` remains orthogonal (enable Head, outlines, snapshot).

No second mapping system.

---

# 24. Extensibility

1. New CV → `derive.py` + catalog `_in`.  
2. New logic → `LOGIC` tuple + `engine._eval_block` branch.  
3. New Windows action → `dispatch` + `OUTPUTS` BlockDef.  
Canvas and JSON need no redesign.

---

# 25. Implementation order (from zero)

1. Foundation (Python, run.bat, venv)  
2. Webcam capture  
3. Model download/cache  
4. YOLOX + RTMW + Face + Hand ONNX  
5. DetectionFrame + tracking  
6. ControlSettings GPU skip  
7. SignalBus + derive + hand3d  
8. Catalog  
9. Graph JSON + engine  
10. Windows adapter (mouse/key first)  
11. Qt Detection tab  
12. Qt Mapping canvas  
13. Import/export/profiles/presets/mapping packages  
14. Live debug colors  
15. MappingAPI  
16. Touch/UIA/volume extras  
17. Perf pass  
18. Tests (signals, graph, import)  
19. Packaging (folder + run.bat; later signed exe + optional UIAccess helper)  
20. Deploy on the RTX 2050 machine  

Each phase is independently testable. This repo is at phases 1–16 for the core path.

---

# 26. Testing guide

| Area | How |
|---|---|
| Detection | Visual: face/hands in/out of frame; occlusion; side camera (spider-web curl) |
| GPU skip | Hands OFF → `hand_ms` ~ 0 in HUD/logs |
| Signals | Unit: pinch true when tips close |
| Logic | AND/edge/toggle with synthetic bus |
| Mapping JSON | Export package → import equality; missing block warning; preset activate |
| Mouse/key | Test only first; then Mapping on vs Notepad |
| UIPI | Try vs elevated Notepad from unelevated app — expect fail |
| Secure Desktop | Confirm UAC prompt **cannot** be clicked |
| Long run | 1 h webcam; no VRAM growth; models not re-downloaded |
| DirectML | HUD shows `directml \| NVIDIA GeForce RTX 2050` |

---

# 27. Master architecture diagram

```
                    ┌──────────── Control Center (Qt) ────────────┐
                    │  Detection tab     │     Mapping tab         │
                    └─────────┬──────────┴──────────┬──────────────┘
                              │ DetectionAPI        │ MappingAPI
                              ▼                     ▼
 Webcam → Capture → Models → Detection Engine → SignalBus → MappingEngine
                                      │                         │
                                      │                    Windows Adapter
                                      │                         │
                                      └──── DetectionFrame      └── SendInput /
                                            (no Windows)            Touch / UIA / Shell

MappingAPI also owns MappingStore (presets / profiles / packages):

  Capability Library → Visual Builder → Mapping → Preset/Profile
       → Package → Export
       → Import → Validate → Compatibility → Reconstruct → Engine
```

---

# 28. Packaging and deploy

Ship the `webcam_detection` folder. User double-clicks `run.bat`. First run: venv, PySide6, DirectML, model zips. Later runs: cache only.

Optional later: PyInstaller exe under Program Files, Authenticode, `uiAccess=true` for driving elevated UI. Until then, document UIPI honestly.

---

# PART II — Windows keyboard + mouse + touch capability database

**Scope of this part:** only what a **keyboard**, **mouse**, and **touchscreen** (and combinations) can do in Windows, and which APIs synthesize them. No CV.

**Primary APIs:** `SendInput` (`winuser.h`), `InjectTouchInput` / `InitializeTouchInjection` (Win8+), `InjectSyntheticPointerInput` (Win10+ pen/touch), UI Automation for *resulting* control patterns (not a physical input device).

**Synthetic vs hardware:** SendInput and touch injection do **not** require a physical mouse/keyboard/screen. Apps that require HID digitizer usages or Raw Input exclusive mode may ignore injection. UIPI still applies.

---

## II.1 Keyboard — complete practical surface

### II.1.1 Key groups (Win32 virtual-key universe)

| Group | Examples (VK) | Notes |
|---|---|---|
| Character | A–Z, 0–9, OEM_1–8, OEM_PLUS/COMMA/MINUS/PERIOD | Layout via `VkKeyScanEx` / `ToUnicodeEx` |
| Modifiers | SHIFT, CONTROL, MENU (Alt), LWIN/RWIN, L/R variants | Order: modifiers down, key, modifiers up |
| Function | F1–F24 | F13–F24 exist; rare keyboards |
| Navigation | LEFT/RIGHT/UP/DOWN, HOME, END, PRIOR/NEXT (PgUp/Dn) | EXTENDEDKEY for arrows on enhanced keyboard |
| Editing | INSERT, DELETE, BACK, TAB, RETURN, ESCAPE, SPACE | |
| Locks | CAPITAL (Caps), NUMLOCK, SCROLL | State via `GetKeyState` |
| Numpad | NUMPAD0–9, MULTIPLY, ADD, SEPARATOR, SUBTRACT, DECIMAL, DIVIDE | Depends on NumLock |
| System | APPS (menu), SLEEP, SNAPSHOT (PrintScreen), PAUSE | PrintScreen / Ctrl+Esc etc. |
| Browser | BROWSER_BACK/FORWARD/REFRESH/STOP/SEARCH/FAVORITES/HOME | AppCommand or VK |
| Media | VOLUME_MUTE/DOWN/UP, MEDIA_NEXT/PREV/STOP/PLAY_PAUSE, LAUNCH_MAIL/MEDIA_SELECT/APP1/APP2 | |
| IME | KANA, JUNJA, FINAL, HANJA, KANJI, CONVERT, NONCONVERT, ACCEPT, MODECHANGE, PROCESSKEY | Layout/IME specific |
| Gamepad-as-key | None in SendInput | Not keyboard |

**States:** key down (`dwFlags=0`), key up (`KEYEVENTF_KEYUP`), hold (down without up; OS typematic may **not** auto-repeat for injected holds — send repeat downs), Unicode (`KEYEVENTF_UNICODE` + `wScan` UTF-16; surrogates = two events), scan code (`KEYEVENTF_SCANCODE`, better for some games), extended (`KEYEVENTF_EXTENDEDKEY`).

**Repeat:** physical keyboard uses typematic (`FilterKeys` can change). Injected: send N downs or use `keybd_event`/SendInput in a loop.

### II.1.2 Global Windows shortcuts (injectable unless noted)

| Shortcut | Result | Inject? |
|---|---|---|
| Ctrl+C/X/V/A/Z/Y | Copy/cut/paste/select all/undo/redo | Yes |
| Ctrl+S/O/N/P/F | Save/open/new/print/find | Yes (app) |
| Alt+Tab / Alt+Shift+Tab | Switch windows | Yes |
| Alt+F4 | Close window | Yes |
| Alt+Space | Window sys menu | Yes |
| Alt+Enter | Properties / fullscreen (app) | Yes |
| Win | Start | Yes |
| Win+D | Show desktop | Yes |
| Win+E | Explorer | Yes |
| Win+R | Run | Yes |
| Win+L | Lock | Yes (typically) |
| Win+I | Settings | Yes |
| Win+A/N/W | Action/notif/widgets (ver.) | Yes |
| Win+Tab | Task View | Yes |
| Win+Ctrl+D / Left / Right | Virtual desktops | Yes (input); official COM switch undocumented |
| Win+↑↓←→ | Snap / maximize | Yes |
| Win+Shift+S | Snipping | Yes |
| Win+V | Clipboard history | Yes |
| Win+. or Win+; | Emoji | Yes |
| Win+P | Project | Yes |
| Win+X | Quick link | Yes |
| Ctrl+Shift+Esc | Task Manager | Yes |
| Ctrl+Alt+Del | Security screen | **No — Secure Desktop** |
| Ctrl+Esc | Start | Yes |
| Alt+Esc | Cycle windows | Yes |
| F2 / F5 / F11 | Rename / refresh / fullscreen | Yes (context) |
| Shift+F10 / Apps | Context menu | Yes |
| Alt+PrintScreen | Active window screenshot | Yes |

### II.1.3 Accessibility keyboard

Sticky Keys, Filter Keys, Toggle Keys, Mouse Keys (`Shift+Alt+NumLock`), On-Screen Keyboard (`osk.exe`), Narrator (`Win+Ctrl+Enter`), Magnifier (`Win++`), High contrast (`Left Alt+Left Shift+PrintScreen`). These are **OS features**; mapping can launch them or send their hotkeys, not reimplement them.

### II.1.4 APIs

`SendInput`, `VkKeyScanEx`, `MapVirtualKeyEx`, `ToUnicodeEx`, `GetAsyncKeyState`, `RegisterHotKey` / `UnregisterHotKey`, `keybd_event` (deprecated).  
**Admin:** no for same-IL. **UIAccess:** for higher-IL UI. **HW:** none for inject.

---

## II.2 Mouse — complete practical surface

### II.2.1 Cursor

| Capability | API | Synthetic |
|---|---|---|
| Absolute move (virtual desktop) | SendInput MOVE\|ABSOLUTE\|VIRTUALDESK, 0–65535 | Yes |
| Absolute per-monitor | Map to virtual coords | Yes |
| Relative move | SendInput MOVE, dx/dy | Yes |
| Get/set position | GetCursorPos / SetCursorPos | Yes |
| Clip | ClipCursor (own process typical) | Own HWND |
| Hide/show | ShowCursor | Own |
| Capture | SetCapture / ReleaseCapture | **Own HWND only** |
| History | GetMouseMovePointsEx | Read |

No OS-level “hover event” distinct from move; apps use `TrackMouseEvent` internally.

### II.2.2 Buttons

Left, Right, Middle, X1, X2: DOWN/UP, click (down+up), double-click (two clicks within `GetDoubleClickTime()`), hold (down without up), drag (down + moves + up).

### II.2.3 Wheel

Vertical `MOUSEEVENTF_WHEEL` (`WHEEL_DELTA` = 120), horizontal `MOUSEEVENTF_HWHEEL`. Continuous = repeated events. Precision wheel (Win10+) some apps use `WM_MOUSEHWHEEL` / `SPI_GETWHEELSCROLLLINES`.

### II.2.4 APIs

`SendInput` MOUSEINPUT, `SetCursorPos`, `ClipCursor`, `DragDetect`. Deprecated: `mouse_event`.  
Games in exclusive Raw Input may ignore injected mouse.

---

## II.3 Touchscreen — complete practical surface

**Injection does not require a physical touchscreen.** Target must handle WM_POINTER / gestures (or receive compatibility mouse for **single** contact).

### II.3.1 Contacts

`InitializeTouchInjection(maxCount ≤ 256, TOUCH_FEEDBACK_*)` then `InjectTouchInput`.  
Each `POINTER_TOUCH_INFO`: pointerId, frameId, pointerFlags (`INRANGE`, `INCONTACT`, `DOWN`, `UP`, `UPDATE`, `CANCELED`), `ptPixelLocation`, `rcContact`, orientation, pressure 0–1024, touchMask.

| Property | Synthetic | Needs digitizer |
|---|---|---|
| Position, ID, down/move/up | Yes | No |
| Contact size / orientation | Yes (fake) | Real size = hardware |
| Pressure | Yes (fake 0–1024) | Real pressure = hardware |
| Palm rejection | OS | Hardware helps |

### II.3.2 Gestures (what Windows Manipulation / apps interpret)

| Gesture | Contacts | Motion |
|---|---|---|
| Tap / double tap | 1 | Down+up / twice |
| Press and hold | 1 | Down + dwell + up |
| Drag / pan | 1 | Down + path + up |
| Flick / swipe | 1 | High velocity path |
| Pinch / spread (zoom) | 2 | Distance change |
| Rotate | 2 | Angle change |
| Two-finger pan | 2 | Common translation |
| Translate+scale+rotate | 2 | Combined manipulation |
| Three-finger swipe | 3 | Shell: switch apps / desktops (Win10+) |
| Three-finger tap | 3 | Search / Windows Ink (settings) |
| Four-finger swipe | 4 | Virtual desktop / notification (settings) |

Shell multi-finger gestures are **OS settings**; injection can mimic contacts if the shell is listening.

**WinRT** `InputInjector` requires restricted capability `inputInjectionBrokered` (packaged). Prefer Win32 `InjectTouchInput` for a desktop Python app.

---

## II.4 Keyboard + mouse

| Combo | Typical result |
|---|---|
| Ctrl+click | Multi-select / open new tab |
| Shift+click | Range select |
| Alt+click | Download / special (app) |
| Win+click | (app / taskbar) |
| Ctrl+Shift+click | (Explorer: open extra) |
| Shift+drag | Move vs copy (Explorer: constrain) |
| Ctrl+drag | Copy |
| Alt+drag | (some apps: duplicate) |
| Ctrl+wheel | Zoom |
| Shift+wheel | Horizontal scroll (many apps) |
| Alt+wheel | (app) |
| Right-drag | Context drop menu (Explorer) |
| Middle-click | Autoscroll / close tab |
| Shift+right-click | Extended context menu (Explorer “Show more”) |

Implementation: modifier key **down**, mouse event, modifier **up**. Same SendInput stream.

---

## II.5 Keyboard + touch

| Combo | Native Windows? |
|---|---|
| Shift + tap | Range select in many list UIs | Often yes |
| Ctrl + tap | Multi-select | Often yes |
| Keyboard + pinch | Rare as OS; app-specific | App |
| On-screen keyboard + touch | Yes (tablet mode) | Yes |
| Win + touch | Taskbar / Start | Yes |

Modifiers apply to the pointer message if they are down when the touch is injected (`GetKeyState` at target). Inject modifier keys then touch.

---

## II.6 Mouse + touch

Windows is a **unified pointer** stack (Win8+). Simultaneous mouse + touch is allowed; primary device may steal hover. Mixed drag (touch then mouse) is application-defined. Injection can interleave mouse SendInput and InjectTouchInput; test per app. Many desktop apps treat the first touch as a mouse compatibility event (`WM_LBUTTONDOWN`).

---

## II.7 All three

Practical sequences: **touch to focus**, **keyboard to type**, **mouse to fine-place**; **Ctrl held (keyboard) + touch tap** to multi-select; **pinch zoom (touch) then mouse wheel**. No extra OS API beyond combining the three streams. **Do not** assume every app handles concurrent devices.

---

## II.8 UI control interactions

| Control | Keyboard | Mouse | Touch |
|---|---|---|---|
| Button | Space/Enter | Click | Tap |
| Checkbox | Space | Click | Tap |
| Radio | Arrows | Click | Tap |
| Slider | Arrows/Page | Drag thumb / click track | Drag |
| Edit | Type, Ctrl+A/C/V | Click, drag select | Tap, hold, IBeam, OSK |
| Menu | Alt, arrows, Enter | Click, hover | Tap, swipe |
| List/Tree | Arrows, type-ahead | Click, Ctrl/Shift | Tap, pan, pinch (if) |
| Tab | Ctrl+Tab (app), arrows | Click | Tap |
| Scrollbar | Page, arrows | Drag, wheel | Pan, flick |
| Window | Alt+F4, Win+arrows | Drag title, size grips | Drag, snap, Win gestures |
| Dialog | Enter/Esc/Tab | Click | Tap |

UIA patterns (Invoke, Toggle, RangeValue, Scroll, Window, Transform, SelectionItem, ExpandCollapse, Value, Text) are **how automation drives the same controls without faking pixels**. Prefer UIA when a provider exists; else mouse/touch inject.

---

## II.9 Desktop / shell interactions

| Target | Keyboard | Mouse | Touch |
|---|---|---|---|
| Desktop | Win+D, arrows+Enter | Click, right-click, drag | Tap, press-hold, pinch (Win11) |
| Taskbar | Win, Win+number | Click, drag pin, jump lists | Tap, swipe up (Win11) |
| Start | Win, type to search | Click | Tap |
| Search | Win+S, type | Click | Tap |
| Task View | Win+Tab | Click Task View | 3-finger up |
| Virtual desktops | Win+Ctrl+←/→/D | Task View UI | 4-finger swipe |
| Explorer | Win+E, Ctrl+N, Alt+↑ | All mouse | Tap, press-hold, pinch zoom |
| Tray | Win+B, arrows | Click | Tap |
| Notifications | Win+N / A | Click | Swipe |
| Snap | Win+arrows | Drag to edge | Drag to edge / snap layouts |
| Alt+Tab | Keyboard | — | 3-finger left/right (settings) |

---

## II.10 Application vs OS-wide

**OS-wide (safe to expose as mapping outputs):** all SendInput mouse/key, lock, volume, media VKs, Win shortcuts, show desktop, Explorer, Settings URIs, UIA on standard controls.

**App-specific (plugins, not core):** Office COM, browser CDP, games Raw Input, Electron partial UIA.

---

## II.11 API cheat sheet

| Capability | API | Min OS | Admin | UIAccess | HW | Synthetic |
|---|---|---|---|---|---|---|
| Key down/up/unicode | SendInput KEYBDINPUT | Win2k | No* | For High IL UI | No | Yes |
| Mouse move/click/wheel | SendInput MOUSEINPUT | Win2k | No* | same | No | Yes |
| Touch contacts/gestures | InjectTouchInput | Win8 | No* | same | No for inject | Yes |
| Pen | InjectSyntheticPointerInput | Win10 | No* | same | No for fake pressure | Yes |
| UIA Invoke/Range/Window | UIAutomationCore COM | Win7 | No* | For High IL | No | N/A (not HID) |
| Volume | IAudioEndpointVolume | Vista+ | No | No | No | Yes |
| Lock | LockWorkStation | XP+ | No | No | No | Yes |
| Foreground window | SetForegroundWindow | — | Limited | Helps | No | Fragile |
| Touchscreen gestures (real) | WM_POINTER | Win8 | — | — | Digitizer | — |

\*UIPI: same-or-lower integrity.

---

## II.12 Capability matrix (representative complete set)

| Category | Input | Interaction | Windows result | API | HW | Admin | Limits |
|---|---|---|---|---|---|---|---|
| Keyboard | Any VK | Down/up/hold/repeat | Character or command | SendInput | No | No* | Layout, UIPI |
| Keyboard | Unicode | Type text | Insert glyphs | KEYEVENTF_UNICODE | No | No* | Surrogates |
| Keyboard | Combo | Ctrl+C etc. | Shortcut | SendInput sequence | No | No* | CAD impossible |
| Keyboard | Media | Play/next/vol | Media session | VK_MEDIA_* | No | No | App must handle |
| Keyboard | Win+L | Lock | Secure lock | SendInput / LockWorkStation | No | No | |
| Keyboard | RegisterHotKey | Global hotkey | WM_HOTKEY | user32 | No | No | Conflicts |
| Mouse | Move abs | Point | Cursor | SendInput ABS | No | No* | Exclusive games |
| Mouse | Move rel | Nudge | Cursor | SendInput MOVE | No | No* | Acceleration SPI |
| Mouse | L/R/M/X1/X2 | Click/hold/dbl | Button msgs | SendInput | No | No* | |
| Mouse | Drag | Select/move | Capture in target | Down+move+up | No | No* | |
| Mouse | Wheel V/H | Scroll | WM_MOUSEWHEEL | SendInput | No | No* | Line vs page SPI |
| Mouse | Hover | Tooltips | Move + dwell | Combinator | No | No* | No dedicated OS event |
| Touch | 1 contact | Tap/hold/drag/flick | Pointer + maybe mouse compat | InjectTouchInput | No | No* | App support |
| Touch | 2 contact | Pinch/rotate/pan | Manipulation | InjectTouchInput | No | No* | App / DirectManipulation |
| Touch | 3–4 contact | Shell gestures | Switch desktop/apps | InjectTouchInput | No | No* | Settings on/off |
| Touch | Pressure/size | Ink | POINTER_TOUCH_INFO | Inject | Fake vs HW | No* | Apps may ignore fake |
| K+M | Ctrl+click | Multi-select | Selection | Keys+mouse | No | No* | App |
| K+M | Ctrl+wheel | Zoom | Zoom | Keys+wheel | No | No* | App |
| K+M | Shift+drag | Constrained move | Explorer/apps | Keys+mouse | No | No* | |
| K+T | Shift+tap | Range select | Lists | Keys+touch | No | No* | App |
| M+T | Mixed | Varies | Pointer unification | Both APIs | No | No* | App-defined |
| All 3 | Sequential | Focus+type+point | Full GUI use | All APIs | No | No* | Timing |
| UI | Any | Button invoke | Click | UIA Invoke **or** mouse | No | No* | Provider |
| UI | Any | Slider | Value | UIA RangeValue **or** drag | No | No* | |
| Shell | Win+E | Explorer | New window | SendInput | No | No | |
| Shell | Gesture | Snap | Arrange | Input or SetWindowPos | No | No | |
| Security | CAD | Security UI | **Blocked** | — | — | Admin no | Secure Desktop |
| Security | UAC | Yes/No | **Blocked** | — | — | Admin no | Secure Desktop |

---

## II.13 What remains impossible (even as admin)

1. Clicking UAC / Winlogon / Ctrl+Alt+Del (Secure Desktop).  
2. Injecting into higher integrity without UIAccess + signed Program Files binary.  
3. Forcing another process’s mouse capture.  
4. True XInput gamepad via SendInput.  
5. Guaranteed Raw Input / anti-cheat games honoring injection.  
6. Physical pressure/size of a finger without a digitizer (can only fake fields).  

---

---

# PART III — Mapping Package + Preset + Import/Export system

**Status:** Canonical first-class subsystem. Implemented in `webcam_detect/mapping/package.py`, `store.py`, `builtin.py`, `api.py`, and the Mapping tab (Presets / Export / Import).

**Rule:** Mapping Package = **instructions**. Application = **capability engine**. Packages never contain AI models, Python, or Windows injection code.

**User loop**

```
Build → Save → Preset → Export → Share/Backup → Import → Preview → Confirm → Restore → Use
```

**Architecture**

```
Capability Library
        ↓
Visual Mapping Builder
        ↓
Mapping (graph: blocks, wires, params, conditions, timing)
        ↓
Preset / Profile / Collection
        ↓
Mapping Package (declarative JSON)
        ↓
Export
        or
Import → Validation → Capability compatibility check
        ↓
Mapping reconstruction (layout + wires + params + actions)
        ↓
Preset / Profile
        ↓
Visual Mapping Builder
        ↓
Mapping Engine → Windows adapter (only registered actions)
```

This part specifies package format, schema, versioning, export, import, validation, compatibility, presets, profiles, collections, backup, restore, duplicate handling, built-in/user/imported libraries, security, UX, error handling, file layout, and complete example packages.

---

## III.1 What a package must preserve

A package is sufficient to reconstruct the mapping with no source-code edits. It stores:

| Field | Where |
|---|---|
| Mapping ID | `contents.mappings[].id` / `graph.id` |
| Mapping name | `graph.name` |
| Description | mapping / preset / package `description` |
| Version | package `version` (semver) + `schema_version` (int) |
| Created / modified | ISO-8601 UTC |
| Application compatibility | `application.min_app_version`, `mapping_format`, `mapping_schema` |
| Required capability IDs | `required_capabilities` (block ids) |
| Input / logic / output blocks | `graph.nodes[].block` |
| Block positions | `nodes[].x`, `nodes[].y` |
| Block parameters & configuration | `nodes[].params` |
| Connections / wires | `graph.edges[]` (`src`, `src_port`, `dst`, `dst_port`) |
| Conditions, thresholds, sequences, timing, holds, releases, toggles, continuous mappings, multiple actions | encoded as logic/output blocks + params + wires — not as a second language |
| Mapping state | `graph.enabled` |
| Profile / preset / collection information | `contents.profiles`, `contents.presets`, `contents.collections` |
| Metadata | `metadata` plus unknown keys kept in extras |

Unknown keys are **kept**, never silently dropped.

---

## III.2 Package format and schema

**Format id:** `webcam-detect-package`  
**Schema version:** `1` (integer; migrate on import)  
**Encoding:** UTF-8 JSON only. Not Python, not pickle, not YAML with tags, not shell.

**Kinds** (`kind`):

| kind | Meaning |
|---|---|
| `mapping` | One mapping (the canvas) |
| `preset` | One preset (one or more mappings) |
| `collection` | Several presets / mappings |
| `profile` | Named group of mappings + presets |
| `workspace` | Current canvas + user library |
| `backup` | Complete mapping environment |

**Envelope**

```json
{
  "format": "webcam-detect-package",
  "schema_version": 1,
  "kind": "preset",
  "package_id": "uuid-hex",
  "name": "Human title",
  "description": "",
  "version": "1.0.0",
  "created": "2026-08-21T12:00:00Z",
  "modified": "2026-08-21T12:00:00Z",
  "author": "",
  "application": {
    "name": "webcam_detect",
    "min_app_version": "1.0.0",
    "mapping_format": "webcam-detect-mapping",
    "mapping_schema": 1
  },
  "required_capabilities": ["in.cv.hand.r.pinch", "out.mouse.click.left"],
  "metadata": {},
  "contents": {
    "mappings": [],
    "presets": [],
    "profiles": [],
    "collections": [],
    "active_mapping_id": null,
    "active_preset_id": null,
    "active_profile_id": null
  }
}
```

**Inner mapping** (`webcam-detect-mapping`, schema 1) — still valid as a standalone file; import wraps it into a package:

```json
{
  "version": 1,
  "format": "webcam-detect-mapping",
  "id": "map…",
  "name": "Right pinch click",
  "description": "",
  "mapping_version": "1.0.0",
  "author": "",
  "profile": "Default",
  "created": "2026-08-21T12:00:00Z",
  "modified": "2026-08-21T12:00:00Z",
  "enabled": true,
  "required_capabilities": ["in.cv.hand.r.pinch", "out.mouse.click.left"],
  "metadata": {},
  "graph": {
    "id": "map…",
    "name": "Right pinch click",
    "enabled": true,
    "nodes": [
      { "id": "n1", "block": "in.cv.hand.r.pinch", "x": 40, "y": 80, "params": {} }
    ],
    "edges": [
      { "src": "n1", "src_port": "out", "dst": "n2", "dst_port": "in" }
    ]
  }
}
```

Legacy files that only have `format: webcam-detect-mapping` + `graph` are accepted. Unix epoch numbers for `created`/`modified` are accepted.

**File extension:** `.wdmap.json` preferred; `.json` accepted.

---

## III.3 Versioning and migration

Every package, preset, collection, and profile has `version` (semver string) and the envelope has `schema_version` (int).

On import:

1. Detect format (`webcam-detect-package` vs legacy `webcam-detect-mapping`).
2. Read `schema_version` (missing → assume 1, warn).
3. If older than the app: apply migration; warn if incomplete.
4. If newer than the app: restore understood fields; warn; **never silently corrupt**.
5. Schema 1 → 1 is identity.

Current migrations:

| From | To | Action |
|---|---|---|
| `webcam-detect-mapping` v1 | package schema 1 | Wrap as `kind: mapping` |
| package missing `schema_version` | 1 | Assume 1 |
| package `schema_version` > 1 | 1 (best effort) | Keep extras; warn `future_schema` |

Add a named migrator when the schema actually changes. Do not rewrite files on disk until the user confirms import.

---

## III.4 Export

The user must confirm an **export preview** first:

- What is being exported (kind + name)
- Number of mappings / presets / profiles
- Required capabilities (human titles + ids)
- Package version
- Destination path

Then write the real graph, not a screenshot.

| Export | Kind | Contents |
|---|---|---|
| Single mapping | `mapping` | Current canvas |
| Mapping as preset | `preset` | Current canvas inside a preset record |
| Multiple mappings | `collection` | Selected mappings |
| Complete profile | `profile` | That profile’s mappings + presets |
| Preset collection | `collection` | Selected presets |
| Complete workspace | `workspace` | Current mapping + user/imported presets + profiles |
| Full backup | `backup` | Entire mapping library |

API: `MappingAPI.preview_export(kind)`, `export_package(path, kind=…)`, `export_preset`, `export_presets`.  
UI: Mapping tab → **Export**.

A copy is also stored under `~/.webcam_detect/packages/` for local history. That does not replace the user-chosen destination.

---

## III.5 Import

Steps (mandatory, in order):

1. Read the file as UTF-8 JSON.  
2. Validate structure (object, known format or wrappable legacy).  
3. Check version / migrate.  
4. Check required capabilities against the live catalog.  
5. Check application compatibility (`min_app_version`).  
6. Identify missing capabilities.  
7. Identify unsupported blocks.  
8. Identify incompatible parameters (unknown ids, invalid choices).  
9. **Warn clearly** — never silent discard.  
10. Preserve everything that can be restored (unknown blocks stay on the canvas, engine marks `invalid`).  
11. Reconstruct the mapping.  
12. Recreate visual block layout (`x`,`y`).  
13. Recreate connections.  
14. Restore parameters.  
15. Restore conditions / sequences / timing (as logic blocks).  
16. Restore actions (output block ids only — execution later, and only if registered).  
17. Restore profile / preset information into the library.  
18. Activate the primary mapping on the canvas (unless the user cancelled).

API: `preview_import(path)` → `ImportPreview`; `import_package(path, policy=…)` after confirm.

---

## III.6 Import safety (declarative only)

Imported files are **configuration**, not programs.

- Parse with `json.loads` only.  
- Reject pickle / bytecode / `py/object` / `eval` / `exec` / `__code__` keys and code-like strings.  
- Do not run Python, shell, or `os.startfile` because a file was imported.  
- `out.shell.open` path strings are stored; they fire only at **runtime** when Mapping is on and the registered adapter runs.  
- Only **registered** catalog block ids execute. Unknown `block` values are kept and shown as invalid.  
- Parameters are not interpolated as code.  
- Built-in presets cannot be overwritten by an import; a user/imported copy is created.

---

## III.7 Validation and compatibility

| Check | Result |
|---|---|
| Not a JSON object | error, abort |
| Forbidden code keys | error, abort |
| Empty contents | warning, allow |
| Unknown `kind` | warning, treat as `mapping` |
| Block id not in catalog | warning `unsupported_block`; **missing capability**; kept |
| Param id not on that block | warning `unknown_param`; kept, not executed as code |
| Choice not in list | warning `bad_choice`; kept |
| Dangling wire | warning; kept for repair |
| Required cap present | compatible |
| Some caps missing | **partial** — restorable parts load |
| Structural errors | **incompatible** — do not apply |

Preview `compatibility`: `compatible` | `partial` | `incompatible`.

Human report example:

```
Required: Right pinch, Just happened, Left click
Missing: (none)
Status: compatible
```

or:

```
Required: Right pinch, Fancy future block, Left click
Missing: Fancy future block (future.gesture.wink)
Status: partial — that block will sit on the canvas and will not run until the app gains it.
```

---

## III.8 Preview before import

The dialog shows:

- Package name, author/creator, version, kind  
- Number of mappings, presets, profiles  
- Required capabilities (title + id)  
- Missing capabilities  
- Compatibility status  
- Warnings and errors  
- Duplicate names/ids if any  

The user confirms. Cancel leaves the canvas unchanged.

---

## III.9 Duplicate handling

Never overwrite user mappings silently.

| Policy | Behaviour |
|---|---|
| **Keep both** (default) | New ids; name suffix ` (imported)` |
| **Replace** | Overwrite the existing user item (never a built-in) |
| **Skip** | Leave existing; do not import the colliding item |
| **Rename** | User supplies the new name; new ids |
| **Merge** | Add items whose ids do not collide; skip collisions (safe) |

Built-in ids (`preset.builtin.*`) are never replaced; import forks to `preset.imported.*` with `origin_id` set.

---

## III.10 Preset system

A **preset** is a saved mapping configuration that can be activated in one click.

```
id, name, description, version,
kind: builtin | user | imported,
protected (builtin),
origin_id (if forked),
created, modified, tags, author,
required_capabilities,
mappings[], metadata
```

### Built-in (protected)

Shipped with the app (`webcam_detect/mapping/builtin.py` + JSON snapshots in `mapping/builtin/`). Editing creates a **user copy**. Delete is refused. Reset restores the original.

| Id | Name | Style |
|---|---|---|
| `preset.builtin.default` | Default | Blank canvas |
| `preset.builtin.mouse` | Mouse Control | Hand position → move mouse; pinch/fist/point → buttons |
| `preset.builtin.keyboard` | Keyboard Control | Pinches/fists → Space, Copy, Paste, Undo |
| `preset.builtin.touch` | Touch-style Control | Index + pinch → tap; left pinch → hold-to-drag |
| `preset.builtin.navigation` | Navigation | Fist/point → Alt+Tab, Task View, Desktop, Explorer |
| `preset.builtin.accessibility` | Accessibility | Head → mouse; blink → click (cooldown) |
| `preset.builtin.gesture` | Gesture | Fist/pinch/open → media + volume |
| `preset.builtin.custom` | Custom | AND + edge + cooldown + hold-for + two outputs |

These are **examples in the capability library**, not hardcoded detector behaviour.

### User presets

Created with **Save current as…** in the Preset library.

### Imported presets

Come from packages; stored under `presets/imported/`.

### Operations

Create, Save, Rename, Duplicate, Edit (fork if built-in), Delete (not built-in), Activate, Deactivate, Export, Import, Restore (reload saved), Reset (back to built-in original).

### Library UX

Tabs: **Built-in** · **My Presets** · **Imported** · **Recent**. Search filters name/description/tags. Double-click or **Activate** loads the graph onto the canvas.

---

## III.11 Collections

A collection packages several presets and/or mappings plus optional profile + metadata + required capabilities + version. Export/import use `kind: collection`. UI: multi-select in the preset library → Export.

---

## III.12 Mapping profiles

A **profile** is a complete group:

```
id, name, description, version, active,
created, modified,
mappings[], presets[], metadata
```

Operations: Create, Rename, Duplicate, Delete, Activate, Export, Import.

**Save** on the Mapping tab writes the current canvas to `~/.webcam_detect/mappings/<name>.json` (legacy-compatible) and a profile record under `profiles/`. Activating a profile with several mappings merges them onto one canvas (ids prefixed on collision).

---

## III.13 Backup and restore

**Backup** writes a `kind: backup` package containing user mappings, user+imported presets, profiles, and collections. Built-in presets are not duplicated (they live in the app).

**Restore** uses the same preview + duplicate policy as import.

UI: Presets dialog → **Backup…** / **Restore…**  
API: `backup_library(path)`, `restore_library(path, policy)`.

---

## III.14 File organization

**Application (read-only built-ins)**

```
webcam_detect/mapping/builtin/
    default.json
    mouse.json
    keyboard.json
    touch.json
    navigation.json
    accessibility.json
    gesture.json
    custom.json
```

**User store** (`WEBCAM_DETECT_HOME` or `~/.webcam_detect/`)

```
mappings/                 current/legacy mapping documents
presets/user/             My Presets
presets/imported/         imported presets
presets/recent.json       recently activated ids
profiles/
collections/
packages/                 copies of exports
backups/
imports/staging/          last imported envelopes (audit, not executed)
```

Nothing in this tree is Python source. Built-ins are not written here.

---

## III.15 UX

No programming. No hand-editing JSON for normal use.

| Want | Click |
|---|---|
| Build | drag blocks, wire, inspector |
| Save | **Save** (profile + mapping file) |
| Preset | **Presets** → Save current as… / Activate |
| Export | **Export** → choose scope → confirm preview → file |
| Import | **Import** → preview → confirm policy → canvas restored |

Test only still does not call Windows. Mapping on executes registered actions only.

---

## III.16 Error handling

| Situation | User sees |
|---|---|
| File missing / unreadable | error, abort |
| Invalid JSON | error, abort |
| Code payload | error, abort |
| Partial capabilities | warning list; import allowed; missing blocks invalid |
| Duplicate | policy radios, default keep both |
| Built-in edit | information; personal copy created |
| Built-in delete | refused |
| Future schema | warning; best-effort restore |
| Empty package | warning; nothing to put on the canvas |

The mapping engine already paints `invalid` / `error` on nodes. Import never hides that.

---

## III.17 MappingAPI surface (packages)

```
preview_export(kind) / export_package(path, kind, name, description)
preview_import(path) / import_package(path, policy, rename_to)
list_presets(section, query)
save_preset / activate_preset / deactivate_preset
duplicate_preset / rename_preset / delete_preset
edit_preset          # forks built-in
reset_preset / restore_preset
export_preset / export_presets
save_profile / list_profiles / activate_profile / delete_profile
rename_profile / duplicate_profile
backup_library / restore_library
```

`export_file` / `import_file` remain as wrappers (single mapping / warnings list) for older callers.

`apply({"op": "preview_import"|"import"|"export"|"save_preset"|"activate_preset"|"backup"|"restore"|…})` is the same engine the GUI uses.

---

## III.18 Example export package

Canonical file: `docs/examples/export_package.json`.  
This is a **Mouse Control** preset package. It preserves metadata, version, preset, blocks, connections, parameters, conditions (Just happened), actions, and required capabilities.

```json
{
  "format": "webcam-detect-package",
  "schema_version": 1,
  "kind": "preset",
  "package_id": "pkg-export-mouse-20260821",
  "name": "Mouse Control",
  "description": "Example export: Mouse Control preset with complete mapping graph.",
  "version": "1.0.0",
  "created": "2026-08-21T12:00:00Z",
  "modified": "2026-08-21T12:00:00Z",
  "author": "Webcam Detect",
  "application": {
    "name": "webcam_detect",
    "min_app_version": "1.0.0",
    "mapping_format": "webcam-detect-mapping",
    "mapping_schema": 1
  },
  "required_capabilities": [
    "in.cv.hand.r.xy",
    "out.mouse.move.abs",
    "in.cv.hand.r.pinch",
    "logic.edge",
    "out.mouse.click.left",
    "in.cv.hand.r.fist",
    "out.mouse.click.right",
    "in.cv.hand.r.point",
    "out.mouse.dbl"
  ],
  "metadata": { "preset_id": "preset.builtin.mouse" },
  "contents": {
    "mappings": [
      {
        "version": 1,
        "format": "webcam-detect-mapping",
        "id": "map.builtin.mouse",
        "name": "Mouse Control",
        "description": "Right-hand position and gestures mapped to mouse.",
        "mapping_version": "1.0.0",
        "author": "Webcam Detect",
        "profile": "Mouse Control",
        "created": "2026-08-21T00:00:00Z",
        "modified": "2026-08-21T12:00:00Z",
        "enabled": true,
        "required_capabilities": [
          "in.cv.hand.r.xy", "out.mouse.move.abs", "in.cv.hand.r.pinch",
          "logic.edge", "out.mouse.click.left", "in.cv.hand.r.fist",
          "out.mouse.click.right", "in.cv.hand.r.point", "out.mouse.dbl"
        ],
        "metadata": { "builtin": true },
        "graph": {
          "id": "map.builtin.mouse",
          "name": "Mouse Control",
          "enabled": true,
          "nodes": [
            { "id": "n1", "block": "in.cv.hand.r.xy", "x": 40, "y": 80, "params": {} },
            { "id": "n2", "block": "out.mouse.move.abs", "x": 360, "y": 80, "params": { "smoothing": 0.35 } },
            { "id": "n3", "block": "in.cv.hand.r.pinch", "x": 40, "y": 220, "params": {} },
            { "id": "n4", "block": "logic.edge", "x": 240, "y": 220, "params": { "edge": "starts" } },
            { "id": "n5", "block": "out.mouse.click.left", "x": 440, "y": 220, "params": {} },
            { "id": "n6", "block": "in.cv.hand.r.fist", "x": 40, "y": 360, "params": {} },
            { "id": "n7", "block": "logic.edge", "x": 240, "y": 360, "params": { "edge": "starts" } },
            { "id": "n8", "block": "out.mouse.click.right", "x": 440, "y": 360, "params": {} },
            { "id": "n9", "block": "in.cv.hand.r.point", "x": 40, "y": 500, "params": {} },
            { "id": "n10", "block": "logic.edge", "x": 240, "y": 500, "params": { "edge": "starts" } },
            { "id": "n11", "block": "out.mouse.dbl", "x": 440, "y": 500, "params": {} }
          ],
          "edges": [
            { "src": "n1", "src_port": "out", "dst": "n2", "dst_port": "pos" },
            { "src": "n3", "src_port": "out", "dst": "n4", "dst_port": "in" },
            { "src": "n4", "src_port": "out", "dst": "n5", "dst_port": "in" },
            { "src": "n6", "src_port": "out", "dst": "n7", "dst_port": "in" },
            { "src": "n7", "src_port": "out", "dst": "n8", "dst_port": "in" },
            { "src": "n9", "src_port": "out", "dst": "n10", "dst_port": "in" },
            { "src": "n10", "src_port": "out", "dst": "n11", "dst_port": "in" }
          ]
        }
      }
    ],
    "presets": [
      {
        "id": "preset.builtin.mouse",
        "name": "Mouse Control",
        "description": "Right hand moves the cursor. Pinch = left click, fist = right click, point = double click.",
        "version": "1.0.0",
        "kind": "builtin",
        "protected": true,
        "origin_id": null,
        "created": "2026-08-21T00:00:00Z",
        "modified": "2026-08-21T00:00:00Z",
        "tags": ["mouse", "hand", "pointer"],
        "author": "Webcam Detect",
        "required_capabilities": [
          "in.cv.hand.r.xy", "out.mouse.move.abs", "in.cv.hand.r.pinch",
          "logic.edge", "out.mouse.click.left", "in.cv.hand.r.fist",
          "out.mouse.click.right", "in.cv.hand.r.point", "out.mouse.dbl"
        ],
        "mappings": ["«same mapping object as contents.mappings[0]»"],
        "metadata": { "builtin": true }
      }
    ],
    "profiles": [],
    "collections": [],
    "active_mapping_id": "map.builtin.mouse",
    "active_preset_id": "preset.builtin.mouse",
    "active_profile_id": null
  }
}
```

In the on-disk example the preset **embeds the full mapping object** (not a pointer). The placeholder above is only to avoid repeating 11 nodes twice in this paragraph; `docs/examples/export_package.json` is fully expanded.

Reconstruction from that file:

| Piece | Restored as |
|---|---|
| Preset | Mouse Control |
| Mapping | `map.builtin.mouse` |
| Blocks | Right hand position, Move mouse, Right pinch, Just happened, Left click, Right fist, Right click, Right pointing, Double click |
| Connections | position → Move mouse; pinch/fist/point → Just happened → buttons |
| Parameters | Move mouse smoothing 0.35; edge = starts |
| Actions | `WIN.MOUSE.MOVE.ABS`, `WIN.MOUSE.BTN.L.CLICK`, `WIN.MOUSE.BTN.R.CLICK`, `WIN.MOUSE.DBLCLICK` |

---

## III.19 Example import package

Canonical file: `docs/examples/import_package.json`.

Importing it reconstructs **Preset → Mapping → Blocks → Connections → Parameters → Windows Action**.

```json
{
  "format": "webcam-detect-package",
  "schema_version": 1,
  "kind": "preset",
  "package_id": "pkg-import-pinch-20260821",
  "name": "Right pinch click",
  "description": "Example import package. Restores a preset whose mapping wires Right pinch through Just happened into Left click.",
  "version": "1.0.0",
  "created": "2026-08-21T12:30:00Z",
  "modified": "2026-08-21T12:30:00Z",
  "author": "Ada",
  "application": {
    "name": "webcam_detect",
    "min_app_version": "1.0.0",
    "mapping_format": "webcam-detect-mapping",
    "mapping_schema": 1
  },
  "required_capabilities": [
    "in.cv.hand.r.pinch",
    "logic.edge",
    "out.mouse.click.left"
  ],
  "metadata": {},
  "contents": {
    "mappings": [
      {
        "version": 1,
        "format": "webcam-detect-mapping",
        "id": "map.example.pinch-click",
        "name": "Right pinch click",
        "description": "Pinch the right hand to left-click.",
        "mapping_version": "1.0.0",
        "author": "Ada",
        "profile": "Right pinch click",
        "created": "2026-08-21T12:30:00Z",
        "modified": "2026-08-21T12:30:00Z",
        "enabled": true,
        "required_capabilities": [
          "in.cv.hand.r.pinch",
          "logic.edge",
          "out.mouse.click.left"
        ],
        "metadata": {},
        "graph": {
          "id": "map.example.pinch-click",
          "name": "Right pinch click",
          "enabled": true,
          "nodes": [
            { "id": "n1", "block": "in.cv.hand.r.pinch", "x": 40, "y": 80, "params": {} },
            { "id": "n2", "block": "logic.edge", "x": 240, "y": 80, "params": { "edge": "starts" } },
            { "id": "n3", "block": "out.mouse.click.left", "x": 440, "y": 80, "params": {} }
          ],
          "edges": [
            { "src": "n1", "src_port": "out", "dst": "n2", "dst_port": "in" },
            { "src": "n2", "src_port": "out", "dst": "n3", "dst_port": "in" }
          ]
        }
      }
    ],
    "presets": [
      {
        "id": "preset.example.pinch-click",
        "name": "Right pinch click",
        "description": "Import demo: Preset → Mapping → Blocks → Connections → Parameters → Windows Action.",
        "version": "1.0.0",
        "kind": "user",
        "protected": false,
        "origin_id": null,
        "created": "2026-08-21T12:30:00Z",
        "modified": "2026-08-21T12:30:00Z",
        "tags": ["example", "mouse"],
        "author": "Ada",
        "required_capabilities": [
          "in.cv.hand.r.pinch",
          "logic.edge",
          "out.mouse.click.left"
        ],
        "mappings": [
          {
            "version": 1,
            "format": "webcam-detect-mapping",
            "id": "map.example.pinch-click",
            "name": "Right pinch click",
            "description": "Pinch the right hand to left-click.",
            "mapping_version": "1.0.0",
            "author": "Ada",
            "profile": "Right pinch click",
            "created": "2026-08-21T12:30:00Z",
            "modified": "2026-08-21T12:30:00Z",
            "enabled": true,
            "required_capabilities": [
              "in.cv.hand.r.pinch",
              "logic.edge",
              "out.mouse.click.left"
            ],
            "metadata": {},
            "graph": {
              "id": "map.example.pinch-click",
              "name": "Right pinch click",
              "enabled": true,
              "nodes": [
                { "id": "n1", "block": "in.cv.hand.r.pinch", "x": 40, "y": 80, "params": {} },
                { "id": "n2", "block": "logic.edge", "x": 240, "y": 80, "params": { "edge": "starts" } },
                { "id": "n3", "block": "out.mouse.click.left", "x": 440, "y": 80, "params": {} }
              ],
              "edges": [
                { "src": "n1", "src_port": "out", "dst": "n2", "dst_port": "in" },
                { "src": "n2", "src_port": "out", "dst": "n3", "dst_port": "in" }
              ]
            }
          }
        ],
        "metadata": {}
      }
    ],
    "profiles": [],
    "collections": [],
    "active_mapping_id": "map.example.pinch-click",
    "active_preset_id": "preset.example.pinch-click",
    "active_profile_id": null
  }
}
```

**Restore process (what the app does):**

1. Read JSON → `kind=preset`, schema 1.  
2. Required: `in.cv.hand.r.pinch` (Right pinch), `logic.edge` (Just happened), `out.mouse.click.left` (Left click) — all registered → **compatible**.  
3. User confirms.  
4. Preset stored under My/Imported presets.  
5. Canvas nodes `n1` at (40,80), `n2` at (240,80) with `edge=starts`, `n3` at (440,80).  
6. Wires `n1→n2→n3`.  
7. Mapping on: pinch rising edge → `WIN.MOUSE.BTN.L.CLICK`.

---

## III.20 Example presets (mapping styles)

| Preset | CV in | Logic | Windows out |
|---|---|---|---|
| **Mouse** | Right hand position, pinch, fist, point | Just happened on gestures | Move mouse, left/right/double click |
| **Keyboard** | L/R pinch, L/R fist | Just happened | Space, Copy, Paste, Ctrl+Z |
| **Touch-style** | Right index XY, R/L pinch | Just happened | Touch tap, hold left button |
| **Gesture** | R/L fist, pinch, open palm | Just happened | Play/pause, next, mute, volume up |
| **Custom** | Person present, right pinch, position, fist | AND, Just happened, Cooldown 350 ms, Hold for 400 ms | Left click + move mouse + play/pause |
| **Navigation** | R/L fist, R/L point | Just happened | Alt+Tab, Task View, Show desktop, Explorer |
| **Accessibility** | Head XY, blink, right blink | Just happened, Cooldown | Move mouse, left click, double click |

Graphs live in `webcam_detect/mapping/builtin/*.json`. They are portable packages waiting to be exported; they are not compiled into the detector.

---

## III.21 Independence

| Package contains | Application contains |
|---|---|
| Mapping definition, layout, params, wires | RTMW / RTMPose / YOLOX models |
| Capability **ids** (`in.cv.hand.r.pinch`) | Signal derivation |
| Preset / profile / metadata | Catalog registry |
| Required-capability list | `windows_actions.dispatch` |

If a package names a capability the app does not have, import still restores the graph and tells the user exactly what is missing.

---

## III.22 Implementation map

| Concern | Module |
|---|---|
| Envelope, validate, migrate, preview | `webcam_detect/mapping/package.py` |
| Disk library, backup, duplicates | `webcam_detect/mapping/store.py` |
| Built-in preset graphs | `webcam_detect/mapping/builtin.py` |
| GUI + headless API | `webcam_detect/mapping/api.py` |
| Dialogs | `webcam_detect/ui/package_dialogs.py` |
| Examples | `docs/examples/*.json` |

This subsystem is not an afterthought. Mappings are portable from day one.

---

---

# PART IV — Fully custom command & mapping builder

**Status:** Canonical. The Mapping tab **is** the command builder. The system ships **building blocks**; the user designs behaviour. Nothing such as Hand → Mouse is compiled into the detector.

**Loop:** Drag → Drop → Connect → Configure → Test → Save → Preset → Export

Start from **New** (empty canvas). Combine:

**Any detection → derived signal → condition → logic → timing → transform → one or more Windows outputs**

---

## IV.1 Custom mapping from scratch

A command is a named mapping graph. Every node is independently configurable (inspector). Multiple inputs, nested logic, sequences, and several outputs are all legal. The engine never assumes a default pairing.

---

## IV.2 Inputs (detection library)

The Input library auto-exposes every registered `CV.*` signal. Today that includes presence, position, movement, direction, speed, distance (hands), angle/rotation (head/palm), gestures (pinch, fist, point, open), pose (elbow bend, finger curl), eye state, gaze (from head pose), blink, hand/finger/head/face state, confidence, visibility, enter events, and derived values.

New detections: emit in `derive.py` → `_in(...)` in `catalog.py` → they appear in Detect. No engine rewrite.

---

## IV.3 Logic, timing, values

| Need | Blocks |
|---|---|
| Combine | AND, OR, NOT, XOR, All (up to 4), Any (up to 4), If/else, Only when |
| Compare | Compare, Equal, Not equal, Threshold, Between |
| Time | Delay, Hold, Hold for, Min/max time on, Debounce, Cooldown, Timer, Repeat, Pulse, Timeout |
| Sequence | Sequence (A then B then C), Timed chain (step 1/2/3 outputs) |
| State | Toggle, Latch set/reset, Once |
| Math | Scale, Offset, Sensitivity, Invert, Limit, Remap, Curve, Smooth, Ignore small moves, Number |
| Convert | Split X/Y, Join X/Y, To on/off, To number |

Nest freely. Unconnected optional ports are ignored (All/Any C and D, Reset, Else, mouse While).

---

## IV.4 Multiple inputs and outputs

- **All / Any** take up to four wires; nest for more.  
- One signal may fan out to many outputs (mouse + key + window at once). Each output has its own parameters.  
- **Timed chain**: one trigger → Step 1 / Step 2 / Step 3 pulses with configured waits — wire each step to a different Windows action.

---

## IV.5 States

Live node colours: idle, active, triggered, waiting, error, invalid. Latch / Toggle / Once keep command state. **Reset** (runtime button or Reset port) clears it. Mapping status: disabled / running / triggered / waiting / error / invalid.

---

## IV.6 Windows outputs

The Do something library is the keyboard / mouse / touch / pen / window / shell / media / clipboard / accessibility surface (Part II). Each block shows its parameters. UIA and true multi-contact inject remain documented adapters; tap/hold currently fall back to mouse when inject is unavailable.

---

## IV.7 Command identity

**Command** dialog (also stored in the package):

name, description, icon, category, tags, version, shortcut/id, enable/disable.

Reusable as a mapping, a preset, or a profile component. Export/import restores blocks, wires, params, timing, sequences, outputs, and this metadata.

---

## IV.8 Visual rules

- Compatible ports connect; incompatible ones explain in a sentence.  
- Missing required wires: yellow **!** on the block and a status line.  
- Hover a port for name + type.  
- Human titles on the block; **Advanced** shows ids, signal/action, port kinds.

---

## IV.9 Live testing

| Control | Meaning |
|---|---|
| **Test** | Mapping on + test only — path lights, Windows does not act |
| **Pause** | Freeze evaluation, keep last values |
| **Stop** | Mapping off |
| **Reset** | Clear timers, latches, sequences |
| **Test only** | Same as Test, as a checkbox |
| **Mapping on** | Live Windows actions |

---

## IV.10 Hardcoding

Forbidden in detection source: Hand → Mouse, Blink → Key, or any other pairing. Those exist only as user (or built-in example) graphs.

---

## IV.11 Implementation

`catalog.py` (blocks) · `engine.py` (eval, pause, reset, multi-output) · Mapping tab (canvas + Command + Test/Pause/Stop/Reset + Advanced). Packages: PART III.

---


---

# PART V — Experience levels (one engine)

Progressive control. **No second mapping system.**

| Level | Surface | Sees |
|---|---|---|
| Simple | Mapping tab → Simple | Human names, drag-drop, presets |
| Advanced | Mapping tab → Advanced | All params, timing, Test/Pause/Stop/Reset, issues |
| Power user | `webcam-detect map …` | Catalog, presets, import/export, `apply` JSON |
| Developer | Developer mode + CLI `dump` / `dataflow` | Block ids, signal/action ids, live values, graph JSON |

`MappingAPI` is the only control plane. `set_experience(simple|advanced|developer)` only changes how much is shown, not what the engine can do.



---

# PART VI — Platform growth, elevation, missing capabilities

Architecture: **Webcam → CV → registered capability → mapping graph → Windows adapter**.

The catalog is a **registry**. Core blocks load first; extensions/plugins register without rewriting `MappingEngine`.

**Missing capability workflow:** diagnose → if `available`/`partial`/`needs_elevation` register → appears in the library → continue mapping. If `impossible` (Secure Desktop), tell the user the truth.

**Elevation:** Detection tab **Request administrator (UAC)** uses `ShellExecute runas`. Needed only to inject into already-elevated windows (UIPI). Never bypasses UAC. CAD/UAC prompts remain impossible.

**Logging:** `~/.webcam_detect/logs/webcam-detect.log`


---

# PART VII — Unified automation platform

One mapping engine. Webcam, microphone, and phone pad all emit **the same kind of signal**. The engine does not know or care which device produced it.

## 1. Input sources

| Source | Provider | Signals |
|---|---|---|
| Webcam | Detection + `derive_signals` | `CV.*` (head, face, eyes, arms, hands, fingers, motion, gestures, derived) |
| Microphone | `inputs/audio.py` | `AUD.SOUND`, `SILENCE`, `VOLUME`, `PEAK`, `ONSET`, `VOICE` (energy, **not** ASR), frequency bands |
| Phone / tablet | `inputs/remote.py` HTTP pad | `REMOTE.XY`, `TAP`, `HOLD`, `RELEASE`, `SLIDER`, `BTN.A–Y` |
| Other | `InputHub` + registry | Register a provider that `bus.set(...)` |

Disabled sources do no extra work (audio thread still idle if off; remote HTTP can stay up but merge is skipped).

**Speech / keywords** are not invented. They are an extension until a model is registered.

## 2. Signal normalization

Every value is a `SignalBus` entry: `id`, `title`, `kind` (`bool|float|vec2|event`), `value`, `confidence`, `visible`.

Architecture: **Input source → Signal → Logic → Transform → Command → Output**

## 3. Capability registry

`mapping/registry.py` holds all blocks. Core catalog + extensions + plugins. Engine looks up by id only.

## 4–6. Logic, command, mapping engines

Same `MappingEngine.tick(bus)`. Logic includes AND/OR/NOT, timing, sequences, counters, variables, loops, `Run a saved command` (nested preset, depth-limited). A named mapping is a reusable command (save / preset / export).

## 7. Windows adapters

`windows_actions.dispatch` + `win_caps.py` metadata. UIPI / Secure Desktop documented.

## 8. Wireless-device adapter

Local HTTP `http://<lan-ip>:8765/` — open on the phone (same Wi-Fi). POST `/v1/signal`. LAN only; not authenticated. Treat as a trusted home network.

## 9. Audio adapter

Optional `sounddevice`. If missing, `AUD.READY` is false and values stay at 0. No keyword spotting without a model.

## 10. Computer-vision adapter

YOLOX + RTMW + RTMPose as before. GPU skip when categories off.

## 11–14. Storage

Commands = mapping documents. Presets, profiles, packages, import/export (PART III). Nested command = preset id.

## 15–16. API / CLI

`MappingAPI` and `webcam-detect map …` — same engine as the GUI.

## 17. Debugging

Developer mode dataflow, node colors, Test / Pause / Stop / Reset, logs in `~/.webcam_detect/logs/`.

## 18–19. Security / permissions

Phone pad is local HTTP. Elevation is UAC only. No Secure Desktop. Audio stays on-device.

## 20. Errors

Missing mic → `AUD.READY` false. Unknown blocks → invalid + diagnose. Import validates capabilities.

## 21. Extensibility

New provider: implement `merge(bus)`, start from `InputHub`. New block: `registry.register(BlockDef)`. New Windows action: `dispatch` + BlockDef.

```
Webcam | Microphone | Phone pad | other
        → Unified SignalBus
        → Logic + automation (MappingEngine)
        → Visual command builder
        → Capability registry
        → Windows / (future) remote outputs
        → Action
```

---


---

# PART VIII — Windows Plug and Play (device events)

First-class input provider. Same `SignalBus` as CV, audio, and phone.

## Mechanism (documented)

| Item | Value |
|---|---|
| API | `WM_DEVICECHANGE` + `RegisterDeviceNotificationW` |
| Types | `DBT_DEVICEARRIVAL`, `DBT_DEVICEREMOVECOMPLETE`, `DBT_DEVNODES_CHANGED` |
| Interfaces | `GUID_DEVINTERFACE_USB_DEVICE`, `GUID_BTHPORT_DEVICE_INTERFACE` |
| Data Windows gives | Interface path (`dbcc_name`); VID/PID only if present in that path |
| Admin | Not required for user-session interface notifications |
| Session | Interactive user session (not Session 0) |
| OS | Windows 2000+ (USB GUID Win2k+; BT interface WinXP+) |
| Security | Notification only. No injection. UIPI/Secure Desktop unrelated. |

We do **not** invent friendly names or serials Windows did not send.

## Signals

`PNP.CONNECT` / `REMOVE` / `NODES` / `USB.*` / `BT.*` / `PATH` / `CLASS` / `VID` / `PID` / `READY`

Filter: **Device path** → **Text contains** (`VID_XXXX`) → AND with **USB device connected** → action or **Run a saved command**.

Off toggle = no merge (listener may still run).

Non-Windows: `PNP.READY` false.


# 29. Final answers (checklist)

| Question | Answer |
|---|---|
| What are we building? | CV detection + visual mapping + Windows input adapter |
| Models? | RTMW-l, RTMPose Face-m, RTMPose Hand-m, YOLOX-s; no MediaPipe |
| Webcam? | Continuous OpenCV; mirrored preview only |
| Detections? | Named `CV.*` signals + confidence |
| Derived? | Math + topology 3D hand; logic in mapping |
| Blocks? | Input / Logic / Output catalog |
| Connect? | Typed ports, friendly errors |
| Mapping engine? | Topo-eval graph each frame |
| Map to Windows? | Action IDs → `windows_actions.dispatch` |
| APIs? | SendInput, InjectTouchInput, UIA, volume, shell, lock |
| Elevation? | Helps same-desktop High IL; not Secure Desktop |
| Stored? | JSON `webcam-detect-mapping` v1 inside `webcam-detect-package` schema 1 |
| Export/import? | First-class packages; preview; missing caps warned; never silent |
| Presets? | Built-in / user / imported / recent; protected built-ins |
| Profiles? | Named groups in `~/.webcam_detect/profiles/` |
| Control Center? | Qt Detection + Mapping tabs |
| API? | `DetectionAPI` + `MappingAPI` same engines |
| New caps? | Register signal + catalog + optional adapter |
| Debug? | Node colors, live values, Test only |
| Test? | §26 |
| Optimize? | GPU skip, DirectML, sequential ORT |
| Custom commands? | Empty canvas; user wires any detect + logic + timing + Windows; PART IV |
| Mapping packages? | First-class; PART III; Build → Save → Preset → Export → Import → Restore → Use |
| Package (install)? | `run.bat` + local `weights/` |

This file is the **complete blueprint**. Implement against it; extend the catalog, not the detection engine, when adding mappings. Mappings travel as packages, not as source-code edits.
as source-code edits.
