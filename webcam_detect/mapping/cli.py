"""Power-user / developer mapping CLI. Same MappingAPI as the GUI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .api import MappingAPI
from .engine import MappingEngine


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(
        prog="webcam-detect map",
        description="Control mappings from the terminal. Same engine as the Control Center.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("caps", help="List capability library (ids + titles)")
    s = sub.add_parser("search", help="Search capabilities")
    s.add_argument("query")
    s.add_argument("--category", choices=["input", "logic", "output"])

    pr = sub.add_parser("presets", help="List presets")
    pr.add_argument("--section", choices=["builtin", "user", "imported", "recent"])

    act = sub.add_parser("activate", help="Activate a preset id")
    act.add_argument("id")

    sub.add_parser("new", help="Empty mapping")
    sub.add_parser("status", help="Current mapping status")
    sub.add_parser("dump", help="Print current mapping JSON")
    sub.add_parser("dataflow", help="Developer: nodes, live values, actions")
    sub.add_parser("profiles", help="List profiles")

    ld = sub.add_parser("load", help="Load a mapping JSON or package")
    ld.add_argument("path")

    ex = sub.add_parser("export", help="Export a mapping package")
    ex.add_argument("path")
    ex.add_argument("--kind", default="mapping", choices=["mapping", "preset", "profile", "workspace", "backup"])

    im = sub.add_parser("import", help="Import a mapping package")
    im.add_argument("path")
    im.add_argument("--policy", default="keep_both", choices=["keep_both", "replace", "skip", "rename", "merge"])

    sv = sub.add_parser("save", help="Save as profile/preset name")
    sv.add_argument("name", nargs="?", default=None)

    ad = sub.add_parser("add", help="Add a block by id")
    ad.add_argument("block")
    ad.add_argument("--x", type=float, default=80)
    ad.add_argument("--y", type=float, default=80)

    cn = sub.add_parser("connect", help="Wire two node ids")
    cn.add_argument("src")
    cn.add_argument("dst")
    cn.add_argument("--src-port", default="out")
    cn.add_argument("--dst-port", default="in")

    ap = sub.add_parser("apply", help="Apply a JSON command (same as MappingAPI.apply)")
    ap.add_argument("json")

    sub.add_parser("enable")
    sub.add_parser("disable")

    xp = sub.add_parser("experience", help="Get/set UI level: simple | advanced | developer")
    xp.add_argument("level", nargs="?", choices=["simple", "advanced", "developer"])

    miss = sub.add_parser("missing", help="Diagnose a capability id that is not in the library")
    miss.add_argument("id")
    reg = sub.add_parser("register", help="Register an extension capability if it is legitimately available")
    reg.add_argument("id")
    sub.add_parser("health", help="Engine + elevation + catalog size")
    sub.add_parser("elevate", help="Request administrator via Windows UAC (does not bypass UAC)")

    args = p.parse_args(argv)
    api = MappingAPI(MappingEngine())
    try:
        out = _run(api, args)
    except KeyError as ke:
        out = {"ok": False, "error": "unknown_block", "message": f"Unknown building block: {ke}"}
        print(json.dumps(out, indent=2), file=sys.stderr)
        # Return 0 with JSON error for API consistency, but also indicate failure via json
        print(json.dumps(out, indent=2, default=str))
        return 1
    except FileNotFoundError as fe:
        out = {"ok": False, "error": "file_not_found", "message": str(fe)}
        print(json.dumps(out, indent=2, default=str))
        return 1
    except json.JSONDecodeError as je:
        out = {"ok": False, "error": "invalid_json", "message": f"Invalid JSON: {je}"}
        print(json.dumps(out, indent=2, default=str))
        return 1
    except ValueError as ve:
        out = {"ok": False, "error": "invalid_value", "message": str(ve)}
        print(json.dumps(out, indent=2, default=str))
        return 1
    except Exception as ex:
        out = {"ok": False, "error": "exception", "message": f"{type(ex).__name__}: {ex}"}
        print(json.dumps(out, indent=2, default=str))
        # For debugging, optionally print traceback to stderr
        import traceback
        traceback.print_exc(file=sys.stderr)
        return 1

    if out is not None:
        if isinstance(out, (dict, list)):
            print(json.dumps(out, indent=2, default=str))
        else:
            print(out)
    return 0


def _run(api: MappingAPI, args: argparse.Namespace) -> Any:
    cmd = args.cmd
    if cmd == "caps":
        return [{"id": c["id"], "title": c["title"], "category": c["category"], "group": c["group"]} for c in api.capabilities()]
    if cmd == "search":
        return api.search(args.query, args.category)
    if cmd == "presets":
        return api.list_presets(args.section)
    if cmd == "activate":
        ok = api.activate_preset(args.id)
        return {"ok": ok, "name": api.doc.graph.name, "nodes": len(api.doc.graph.nodes)}
    if cmd == "new":
        api.new()
        return {"ok": True}
    if cmd == "status":
        return api.status()
    if cmd == "dump":
        return api.snapshot()
    if cmd == "dataflow":
        return api.dataflow()
    if cmd == "profiles":
        return api.list_profiles()
    if cmd == "load":
        try:
            path = Path(args.path)
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"ok": False, "error": "file_not_found", "path": args.path}
        except json.JSONDecodeError as je:
            return {"ok": False, "error": "invalid_json", "message": str(je), "path": args.path}
        if isinstance(raw, dict) and raw.get("format") == "webcam-detect-package":
            result = api.import_package(path)
            return {"ok": result.ok, "warnings": result.warnings, "missing": result.missing}
        try:
            api.load_dict(raw)
            return {"ok": True, "name": api.doc.graph.name, "nodes": len(api.doc.graph.nodes)}
        except Exception as ex:
            return {"ok": False, "error": "load_failed", "message": str(ex)}
    if cmd == "export":
        try:
            p = api.export_package(args.path, kind=args.kind)
            return {"path": str(p), "ok": True}
        except Exception as ex:
            return {"ok": False, "error": "export_failed", "message": str(ex)}
    if cmd == "import":
        try:
            result = api.import_package(args.path, policy=args.policy)
            return {"ok": result.ok, "warnings": result.warnings, "missing": result.missing, "errors": result.errors}
        except FileNotFoundError:
            return {"ok": False, "error": "file_not_found", "path": args.path}
        except Exception as ex:
            return {"ok": False, "error": "import_failed", "message": str(ex)}
    if cmd == "save":
        path = api.save_profile(args.name)
        rec = api.save_preset(args.name or api.doc.graph.name)
        return {"profile": str(path), "preset": rec.id}
    if cmd == "add":
        try:
            nid = api.add_block(args.block, args.x, args.y)
            return {"id": nid, "block": args.block, "ok": True}
        except KeyError:
            return {"ok": False, "error": "unknown_block", "message": f"Unknown building block id: {args.block}", "block": args.block}
    if cmd == "connect":
        ok, why = api.connect(args.src, args.src_port, args.dst, args.dst_port)
        return {"ok": ok, "message": why}
    if cmd == "apply":
        payload = json.loads(args.json) if not Path(args.json).is_file() else json.loads(Path(args.json).read_text(encoding="utf-8"))
        return api.apply(payload)
    if cmd == "enable":
        api.set_enabled(True)
        return api.status()
    if cmd == "disable":
        api.set_enabled(False)
        return api.status()
    if cmd == "experience":
        if args.level:
            api.set_experience(args.level)
        return {"experience": api.experience}
    if cmd == "missing":
        return api.resolve_missing(args.id)
    if cmd == "register":
        return api.register_extension(args.id)
    if cmd == "health":
        return api.health()
    if cmd == "elevate":
        from ..platform.elevation import request_elevation

        return request_elevation()
    return None
