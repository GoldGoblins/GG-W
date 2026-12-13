#!/usr/bin/env python3
"""stdio MCP for the live Blender sidecar hosted in GG AI Desktop EXT.

Tools talk to 127.0.0.1 only.  Screenshots are written to a PNG path so the
chat can read the image; they are not inlined (MCP output is size-capped).
"""

from __future__ import annotations

import json
import math
import argparse
import sys
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend.blender_contract import (  # noqa: E402
    SCREENSHOT_PATH,
    _SLOW_CMDS,
    blender_bin,
    sidecar_call,
    status_payload,
)


PROTOCOL = "2025-06-18"
SERVER_NAME = "gg-blender"
SERVER_VERSION = "1.1.0"
READ_ONLY_CONTRACT = "gg.blender.read-only-limit.v1"
_legacy_framing = False


def _text(payload: Any) -> dict[str, Any]:
    if isinstance(payload, str):
        body = payload
    else:
        body = json.dumps(payload, indent=2, ensure_ascii=True)
    result = {"content": [{"type": "text", "text": body[:18000]}]}
    if isinstance(payload, dict) and payload.get("ok") is False:
        result["isError"] = True
    return result


def _error(code: str, message: str) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": f"{code}: {message}"}],
        "isError": True,
    }


TOOLS = [
    {
        "name": "input",
        "_meta": {"gg.effect_class": "INPUT_EFFECT"},
        "description": "Forward GG AI Desktop's own agent mouse and keyboard events into its visible Blender window.",
        "inputSchema": {
            "type": "object", "properties": {
                "events": {"type": "array", "minItems": 1, "maxItems": 32,
                           "items": {"type": "object", "properties": {
                               "action": {"type": "string", "enum": ["MOVE","CLICK","PRESS","RELEASE","KEY","TYPE","HIDE"]},
                               "x": {"type":"number"}, "y": {"type":"number"},
                               "button": {"type":"string", "enum":["left","right","middle"]},
                               "key": {"type":"string"}, "text": {"type":"string"},
                               "shape": {"type":"string"}, "ctrl": {"type":"boolean"},
                               "shift": {"type":"boolean"}, "alt": {"type":"boolean"}},
                               "required":["action"]}},
                "target_pid": {"type":"integer"},
            }, "required": ["events"],
        },
    },
    {
        "name": "status",
        "_meta": {"gg.effect_class": "READ_ONLY"},
        "description": (
            "Blender binary, EXT sidecar reachability and screenshot path. "
            "Open EXT and start Blender in GG AI Desktop if sidecar_up is false."
        ),
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "scene",
        "_meta": {"gg.effect_class": "READ_ONLY"},
        "description": "List objects and mode in the live visible Blender scene.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "screenshot",
        "_meta": {"gg.effect_class": "ARTIFACT_WRITE"},
        "description": (
            "Capture the live Blender window to a PNG and return the path. "
            "Read that file to see the viewport."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Optional PNG path. Defaults to /tmp/gg-blender-view.png",
                }
            },
        },
    },
    {
        "name": "exec",
        "_meta": {"gg.effect_class": "ARBITRARY_CODE"},
        "description": (
            "Run Python inside the live Blender GUI (bpy is already imported). "
            "Print values you want returned. Original geometry only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python source to exec in Blender."}
            },
            "required": ["code"],
        },
    },
    {
        "name": "inspect",
        "_meta": {"gg.effect_class": "READ_ONLY_OBJECT_MODE"},
        "description": (
            "Measure meshes and armatures in the live Blender scene. "
            "Returns boundary edges, hole loops, non-manifold junctions, "
            "tri/quad/ngon counts, and which anatomy joints are missing. "
            "A picture is not a measurement; call this before and after edits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional mesh name. Empty measures every mesh."}
            },
        },
    },
    {
        "name": "turnaround",
        "_meta": {"gg.effect_class": "SCENE_AND_ARTIFACT_WRITE"},
        "description": (
            "Render front, side, back, three-quarter and a front wireframe "
            "with the Workbench engine. Read every PNG before judging the mesh. "
            "One User Perspective screenshot hides holes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional mesh name. Empty frames every mesh."},
                "directory": {"type": "string", "description": "PNG directory. Default /tmp/gg-blender-turn"},
                "size": {"type": "integer", "description": "Square resolution from 256 to 1024. Default 640."},
                "collection": {"type": "string", "description": "Only render meshes in this collection; hide unrelated objects temporarily."},
                "framing": {"type": "object", "description": "Reuse returned center, distance and ortho_scale for comparable iterations."},
                "style": {"type": "string", "enum": ["clay", "silhouette", "material", "appearance"]},
                "orthographic": {"type": "boolean", "description": "True removes tilt from front/side/back reference views."},
            },
        },
    },
    {
        "name": "deform_rig",
        "_meta": {"gg.effect_class": "SCENE_WRITE"},
        "description": (
            "Create GG_Deform, a 90-joint deformation skeleton fitted to the "
            "mesh bounds: spine, neck, jaw, eyes, ears, clavicles, fingers, "
            "toes and tail. Does not skin the mesh and does not copy a "
            "reference armature. Refuses to replace an existing GG_Deform "
            "unless replace is true. Engine cap is 128 joints."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional mesh to fit. Empty uses every mesh."},
                "replace": {"type": "boolean", "description": "Replace an existing GG_Deform armature."},
            },
        },
    },
    {
        "name": "clean",
        "_meta": {"gg.effect_class": "CONDITIONAL_SCENE_WRITE"},
        "description": (
            "Dry-run unless apply is true. mode fill merges by distance, "
            "fills boundary holes and points normals outward. mode voxel "
            "rebuilds a closed volume and destroys existing edge flow. "
            "Name the mesh when the scene has more than one."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "mode": {"type": "string", "description": "fill or voxel. Default fill."},
                "apply": {"type": "boolean", "description": "Must be true to edit the mesh."},
                "merge": {"type": "number", "description": "Merge distance for fill. Default 0.0001."},
                "sides": {"type": "integer", "description": "Max hole sides. 0 fills every hole."},
                "voxel_factor": {"type": "integer", "description": "Diagonal divided by this is the voxel size."},
            },
        },
    },
    {
        "name": "export_glb",
        "_meta": {"gg.effect_class": "ARTIFACT_WRITE"},
        "description": "Export the current Blender scene as a GLB to a local path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Destination .glb path."}
            },
            "required": ["path"],
        },
    },
]


# Metadata describes the original operation; it never creates task authority.
for _tool in TOOLS:
    _effect = _tool["_meta"]["gg.effect_class"]
    _tool["annotations"] = {
        "readOnlyHint": _effect == "READ_ONLY",
        "destructiveHint": _effect not in {"READ_ONLY", "READ_ONLY_OBJECT_MODE"},
    }
    _tool["_meta"]["gg.command_reference"] = {
        "path": "tools/blender/gg_blender_mcp.py", "symbol": "TOOLS", "command": _tool["name"],
    }


def _permission(tool: dict[str, Any] | None, args: dict[str, Any], read_only: bool) -> dict[str, Any]:
    effect = tool["_meta"]["gg.effect_class"] if tool else "UNKNOWN"
    if tool and tool["name"] == "clean":
        if type(args.get("apply", False)) is not bool:
            raise ValueError("BLENDER_BOOLEAN_INVALID")
        effect = "SCENE_WRITE" if args.get("apply", False) else "READ_ONLY_OBJECT_MODE"
    readable = effect in {"READ_ONLY", "READ_ONLY_OBJECT_MODE"}
    return {
        "restriction": "READ_ONLY" if read_only else "EXISTING_UNRESTRICTED_PATH",
        "effect_class": effect,
        "decision": ("READ_ALLOWED" if readable else "CHANGE_BLOCKED") if read_only else "NOT_EVALUATED",
        "task_authorization": "NOT_EVALUATED",
        "action_authority": "NONE",
    }


def _call_tool(name: str, arguments: dict[str, Any], *, read_only: bool = False) -> dict[str, Any]:
    wanted = str(name or "").strip()
    args = dict(arguments) if isinstance(arguments, dict) else {}
    tool = next((tool for tool in TOOLS if tool["name"] == wanted), None)
    permission = _permission(None, {}, read_only)
    reference = dict(tool["_meta"]["gg.command_reference"]) if tool else None
    def finish(payload):
        # Independent snapshots stay attached even when transport or tool fails.
        value = dict(payload) if isinstance(payload, dict) else {"detail": str(payload)}
        if value.get("error") in {"BLENDER_READ_ONLY_OBJECT_MODE_REQUIRED", "BLENDER_READ_ONLY_SIDECAR_UNSUPPORTED", "BLENDER_READ_ONLY_SIDECAR_UNAVAILABLE"}:
            permission["decision"] = "READ_UNAVAILABLE"
        value["permission"] = dict(permission)
        if reference is not None:
            value["command_reference"] = dict(reference)
        result = _text(value)
        result["_meta"] = {"gg.permission": dict(permission)}
        if reference is not None:
            result["_meta"]["gg.command_reference"] = dict(reference)
        return result
    def fail(code, message=""):
        permission["decision"] = "INVALID_REQUEST"
        return finish({"ok": False, "error": code})
    if tool is None:
        return fail("BLENDER_TOOL_UNKNOWN")
    if not isinstance(arguments, dict):
        return fail("BLENDER_ARGUMENTS_INVALID")
    if set(args) - set(tool["inputSchema"].get("properties", {})):
        return fail("BLENDER_ARGUMENT_UNKNOWN")
    for key, spec in tool["inputSchema"].get("properties", {}).items():
        if key not in args:
            continue
        kind, value = spec.get("type"), args[key]
        if kind == "boolean" and type(value) is not bool:
            return fail("BLENDER_BOOLEAN_INVALID")
        if kind == "integer" and type(value) is not int:
            return fail("BLENDER_INTEGER_INVALID")
        if kind == "string" and not isinstance(value, str):
            return fail("BLENDER_STRING_INVALID")
        if kind == "number":
            valid = type(value) in (int, float)
            if valid:
                try:
                    valid = math.isfinite(value)
                except (OverflowError, ValueError):
                    valid = False
            if not valid:
                return fail("BLENDER_NUMBER_INVALID")
    permission = _permission(tool, args, read_only)
    if read_only and permission["decision"] == "CHANGE_BLOCKED":
        return finish({"ok": False, "error": "BLENDER_READ_ONLY_CHANGE_BLOCKED"})
    def call(command, **fields):
        conditional_read = read_only and command in {"inspect", "clean"}
        if read_only:
            if conditional_read:
                capability = sidecar_call("ping")
                if not isinstance(capability, dict) or capability.get("ok") is not True:
                    return {"ok": False, "error": "BLENDER_READ_ONLY_SIDECAR_UNAVAILABLE"}
                if capability.get("read_only_contract") != READ_ONLY_CONTRACT:
                    return {"ok": False, "error": "BLENDER_READ_ONLY_SIDECAR_UNSUPPORTED"}
                fields["timeout"] = _SLOW_CMDS[command]
                command += "_read_only"
            fields["read_only"] = True
        result = sidecar_call(command, **fields)
        if conditional_read and isinstance(result, dict) and result.get("error") == "BLENDER_CMD_UNKNOWN":
            return {"ok": False, "error": "BLENDER_READ_ONLY_SIDECAR_UNSUPPORTED"}
        return result
    if wanted == "status":
        payload = status_payload()
        payload["bin_ok"] = bool(blender_bin())
        return finish(payload)
    if wanted == "input":
        return finish(call("input", events=args.get("events"), target_pid=args.get("target_pid")))
    if wanted == "scene":
        return finish(call("scene"))
    if wanted == "screenshot":
        path = str(args.get("path") or SCREENSHOT_PATH)
        result = call("screenshot", path=path)
        return finish(result)
    if wanted == "exec":
        code = str(args.get("code") or "")
        if not code.strip():
            return fail("BLENDER_CODE_EMPTY", "code is required")
        return finish(call("exec", code=code))
    if wanted == "inspect":
        return finish(call("inspect", name=str(args.get("name") or "")))
    if wanted == "turnaround":
        return finish(call(
            "turnaround",
            name=str(args.get("name") or ""),
            directory=str(args.get("directory") or ""),
            size=int(args.get("size") or 640),
            collection=str(args.get("collection") or ""),
            framing=args.get("framing"),
            style=str(args.get("style") or "clay"),
            orthographic=args.get("orthographic", False),
        ))
    if wanted == "deform_rig":
        return finish(call(
            "deform_rig",
            name=str(args.get("name") or ""),
            replace=args.get("replace", False),
        ))
    if wanted == "clean":
        return finish(call(
            "clean",
            name=str(args.get("name") or ""),
            mode=str(args.get("mode") or "fill"),
            apply=args.get("apply", False),
            merge=float(args.get("merge") if args.get("merge") is not None else 0.0001),
            sides=int(args.get("sides") or 0),
            voxel_factor=int(args.get("voxel_factor") or 80),
        ))
    if wanted == "export_glb":
        path = str(args.get("path") or "")
        if not path.strip():
            return fail("BLENDER_EXPORT_PATH_EMPTY", "path is required")
        return finish(call("export_glb", path=path))
    return fail("BLENDER_TOOL_UNKNOWN", wanted)


def _handle_legacy(message: dict[str, Any], *, read_only: bool = False) -> dict[str, Any] | None:
    method = str(message.get("method") or "")
    msg_id = message.get("id")
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        requested = (message.get("params") or {}).get("protocolVersion")
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": requested if requested in {
                    "2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"
                } else PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        result = _call_tool(str(params.get("name") or ""), params.get("arguments", {}), read_only=read_only)
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    if msg_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }



# Modern requests carry their own version/capabilities. Legacy initialization
# stays available; it never opts a later request into modern behavior.
MODERN_PROTOCOL = "2026-07-28"
LEGACY_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
_PROTOCOL_META = "io.modelcontextprotocol/protocolVersion"
_CAPABILITIES_META = "io.modelcontextprotocol/clientCapabilities"
_CLIENT_META = "io.modelcontextprotocol/clientInfo"
_SERVER_META = "io.modelcontextprotocol/serverInfo"
_CATALOG_PAGE_SIZE = 4
_CATALOG_TTL_MS = 300000
_CATALOG_TTL_MAX_MS = 3600000  # Local policy, not a protocol maximum.


def _rpc_error(message, code, detail, data=None):
    error = {"code": code, "message": detail}
    if data is not None:
        error["data"] = data
    message_id = message.get("id")
    return {"jsonrpc": "2.0", "id": message_id if type(message_id) in (str, int) else None, "error": error}


def _modern_result(message, result):
    # Existing native tool permission/reference fields remain intact.
    value = dict(result)
    value.setdefault("resultType", "complete")
    value["_meta"] = dict(value.get("_meta", {}))
    value["_meta"][_SERVER_META] = {"name": SERVER_NAME, "version": SERVER_VERSION}
    return {"jsonrpc": "2.0", "id": message["id"], "result": value}


def _catalog_cache_hints():
    if type(_CATALOG_TTL_MS) is not int or not 0 <= _CATALOG_TTL_MS <= _CATALOG_TTL_MAX_MS:
        raise ValueError("BLENDER_CATALOG_TTL_INVALID")
    return {"ttlMs": _CATALOG_TTL_MS, "cacheScope": "public"}


def _catalog_page(params):
    # One independent snapshot from the original declarations, in legacy order.
    # A revision binds each cursor to this exact public table, not a connection.
    import hashlib
    import re
    raw = json.dumps(TOOLS, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    revision = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    tools = json.loads(raw)
    offset = 0
    if "cursor" in params:
        cursor = params["cursor"]
        if not isinstance(cursor, str) or len(cursor) > 96:
            raise ValueError("BLENDER_CATALOG_CURSOR_INVALID")
        match = re.fullmatch(r"v1[.]([a-f0-9]{64})[.]([1-9][0-9]{0,5})", cursor)
        # Empty string is a supplied opaque cursor, never absence/end. This
        # server does not issue it, so it is explicitly invalid here.
        if match is None:
            raise ValueError("BLENDER_CATALOG_CURSOR_INVALID")
        offset = int(match[2])
        if match[1] != revision:
            raise ValueError("BLENDER_CATALOG_CURSOR_STALE")
        if offset >= len(tools) or offset % _CATALOG_PAGE_SIZE:
            raise ValueError("BLENDER_CATALOG_CURSOR_INVALID")
    result = {"tools": tools[offset:offset + _CATALOG_PAGE_SIZE], **_catalog_cache_hints()}
    after = offset + len(result["tools"])
    if after < len(tools):
        result["nextCursor"] = "v1." + revision + "." + str(after)
    return result


def _modern_input_error(name, arguments, code):
    tool = next((row for row in TOOLS if row["name"] == name), None)
    permission = _permission(tool, arguments, False)
    permission["decision"] = "INVALID_REQUEST"
    payload = {"ok": False, "error": code, "permission": dict(permission)}
    metadata = {"gg.permission": dict(permission)}
    if tool is not None:
        reference = dict(tool["_meta"]["gg.command_reference"])
        payload["command_reference"] = dict(reference)
        metadata["gg.command_reference"] = reference
    result = _text(payload)
    result["_meta"] = metadata
    return result


def _modern_call(message, params, capabilities, *, read_only):
    name = params.get("name")
    args = params.get("arguments", {})
    if (not isinstance(name, str) or not name.strip() or not isinstance(args, dict)
            or set(params) - {"_meta", "name", "arguments", "inputResponses", "requestState"}):
        return _rpc_error(message, -32602, "Invalid tool call parameters")
    # A read-only invocation cannot acquire a write capability by elicitation.
    # The actual native restriction is rechecked on every continuation request.
    if name == "export_glb" and read_only:
        return _modern_result(message, _call_tool(name, args, read_only=True))
    continuation = "inputResponses" in params or "requestState" in params
    missing_path = ("path" not in args or (isinstance(args["path"], str) and not args["path"].strip()))
    if name != "export_glb" or not missing_path:
        if continuation:
            return _rpc_error(message, -32602, "Unexpected tool input responses")
        return _modern_result(message, _call_tool(name, args, read_only=read_only))
    if set(args) - {"path"}:
        return _modern_result(message, _modern_input_error(name, args, "BLENDER_ARGUMENT_UNKNOWN"))
    elicitation = capabilities.get("elicitation")
    supports_form = isinstance(elicitation, dict) and (not elicitation or isinstance(elicitation.get("form"), dict))
    if not supports_form:
        return _rpc_error(message, -32021, "Form elicitation is required for the missing export path",
                          {"requiredCapabilities": {"elicitation": {"form": {}}}})
    if not continuation:
        # No opaque request state or stored request/authority. The client repeats
        # the original name/arguments and submits just the requested form input.
        return _modern_result(message, {"resultType": "input_required", "inputRequests": {
            "export_path": {"method": "elicitation/create", "params": {
                "mode": "form", "message": "Choose the destination path for the Blender GLB export.",
                "requestedSchema": {"type": "object", "properties": {
                    "path": {"type": "string", "minLength": 1}}, "required": ["path"]}}}}})
    responses = params.get("inputResponses")
    if ("requestState" in params or not isinstance(responses, dict)
            or set(responses) != {"export_path"} or not isinstance(responses["export_path"], dict)):
        return _modern_result(message, _modern_input_error(name, args, "BLENDER_EXPORT_INPUT_INVALID"))
    response = responses["export_path"]
    if isinstance(response.get("action"), str) and response["action"] in {"decline", "cancel"}:
        return _modern_result(message, _modern_input_error(name, args, "BLENDER_EXPORT_INPUT_" + response["action"].upper()))
    content = response.get("content")
    if (set(response) != {"action", "content"} or response.get("action") != "accept"
            or not isinstance(content, dict) or set(content) != {"path"}
            or not isinstance(content["path"], str) or not content["path"].strip()):
        return _modern_result(message, _modern_input_error(name, args, "BLENDER_EXPORT_INPUT_INVALID"))
    completed = {**args, "path": content["path"]}
    # Exactly one ordinary native call. Input collection is not authorization.
    return _modern_result(message, _call_tool(name, completed, read_only=read_only))


def _handle_modern(message, *, read_only):
    if "id" not in message:
        return None  # JSON-RPC notifications never receive replies or effects.
    if (message.get("jsonrpc") != "2.0" or type(message["id"]) not in (str, int)
            or not isinstance(message.get("method"), str)):
        return _rpc_error(message, -32600, "Invalid request")
    params = message.get("params")
    meta = params.get("_meta") if isinstance(params, dict) else None
    if (not isinstance(meta, dict) or not isinstance(meta.get(_PROTOCOL_META), str)
            or not isinstance(meta.get(_CAPABILITIES_META), dict)):
        return _rpc_error(message, -32602, "Required per-request protocol metadata is missing or invalid")
    if _CLIENT_META in meta and (not isinstance(meta[_CLIENT_META], dict)
            or not isinstance(meta[_CLIENT_META].get("name"), str)
            or not isinstance(meta[_CLIENT_META].get("version"), str)):
        return _rpc_error(message, -32602, "Invalid client information")
    version = meta[_PROTOCOL_META]
    if version != MODERN_PROTOCOL:
        if version in LEGACY_PROTOCOLS:
            return _handle_legacy(message, read_only=read_only)
        return _rpc_error(message, -32022, "Unsupported protocol version",
                          {"supported": [MODERN_PROTOCOL, *LEGACY_PROTOCOLS], "requested": version})
    method = message["method"]
    if method.startswith("notifications/"):
        return _rpc_error(message, -32600, "Notifications cannot carry an id")
    if method == "server/discover":
        if set(params) != {"_meta"}:
            return _rpc_error(message, -32602, "Invalid discovery parameters")
        try:
            result = {"supportedVersions": [MODERN_PROTOCOL, *LEGACY_PROTOCOLS],
                      "capabilities": {"tools": {"listChanged": False}}, **_catalog_cache_hints()}
        except ValueError:
            return _rpc_error(message, -32603, "Blender catalog metadata unavailable")
        return _modern_result(message, result)
    if method == "tools/list":
        if set(params) - {"_meta", "cursor"}:
            return _rpc_error(message, -32602, "Invalid tool list parameters")
        try:
            result = _catalog_page(params)
        except ValueError as exc:
            code = str(exc)
            if code in {"BLENDER_CATALOG_CURSOR_INVALID", "BLENDER_CATALOG_CURSOR_STALE"}:
                return _rpc_error(message, -32602, code)
            return _rpc_error(message, -32603, "Blender catalog metadata unavailable")
        return _modern_result(message, result)
    if method == "tools/call":
        return _modern_call(message, params, meta[_CAPABILITIES_META], read_only=read_only)
    if method == "ping":
        return _modern_result(message, {})
    return _rpc_error(message, -32601, "Method not found")


def _handle(message: dict[str, Any], *, read_only: bool = False) -> dict[str, Any] | None:
    params = message.get("params")
    meta = params.get("_meta") if isinstance(params, dict) else None
    modern_fields = {_PROTOCOL_META, _CAPABILITIES_META, _CLIENT_META}
    if (message.get("method") == "server/discover"
            or (isinstance(meta, dict) and modern_fields.intersection(meta))
            or (isinstance(params, dict) and "_meta" in params and not isinstance(meta, dict))):
        return _handle_modern(message, read_only=read_only)
    return _handle_legacy(message, read_only=read_only)


def _read_message() -> dict[str, Any] | None:
    global _legacy_framing
    first = sys.stdin.buffer.readline(1024 * 1024 + 1)
    if not first:
        return None
    if len(first) > 1024 * 1024:
        raise ValueError("MCP message limit")
    # Standard MCP stdio is newline-delimited JSON-RPC. Retain the old
    # Content-Length framing only for existing GG bridge clients.
    if first.lstrip().startswith((b"{", b"[")):
        _legacy_framing = False
        payload = json.loads(first)
        if not isinstance(payload, dict):
            raise ValueError("MCP object required")
        return payload
    _legacy_framing = True
    headers: dict[str, str] = {}
    line = first
    while True:
        if not line:
            return None
        text = line.decode("utf-8")
        if text in ("\r\n", "\n"):
            break
        if ":" in text:
            key, value = text.split(":", 1)
            headers[key.strip().lower()] = value.strip()
        line = sys.stdin.buffer.readline(4096)
    try:
        length = int(headers.get("content-length", "0"))
    except ValueError:
        return None
    if not 0 < length <= 1024 * 1024:
        raise ValueError("MCP message limit")
    body = sys.stdin.buffer.read(length)
    try:
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _write_message(payload: dict[str, Any]) -> None:
    encoded = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    if _legacy_framing:
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        sys.stdout.buffer.write(header + encoded)
    else:
        sys.stdout.buffer.write(encoded + b"\n")
    sys.stdout.buffer.flush()


def serve(*, read_only: bool = False) -> int:
    while True:
        try:
            message = _read_message()
        except (ValueError, UnicodeError):
            _write_message({"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32700, "message": "Invalid MCP message"}})
            return 1
        if message is None:
            return 0
        reply = _handle(message, read_only=read_only)
        if reply is not None:
            _write_message(reply)


def main(argv=None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description="Control the same Blender GUI hosted in EXT")
    parser.add_argument("command", nargs="?", default="mcp", choices=["mcp", *[tool["name"] for tool in TOOLS]])
    parser.add_argument("--read-only", action="store_true", help="Restrict this invocation to observation; grants no task authorization")
    parser.add_argument("--args", default="{}", help="Tool arguments as a JSON object")
    parser.add_argument("--code")
    parser.add_argument("--code-file", type=Path)
    parser.add_argument("--path")
    parser.epilog = "\n".join(tool["name"] + ": " + tool["_meta"]["gg.effect_class"] + " - " + tool["_meta"]["gg.command_reference"]["path"] for tool in TOOLS)
    options = parser.parse_args(arguments)
    if options.command == "mcp":
        return serve(read_only=options.read_only)
    try:
        fields = json.loads(options.args)
        if not isinstance(fields, dict):
            raise ValueError("Arguments must be a JSON object")
        if options.code is not None:
            fields["code"] = options.code
        if options.code_file is not None:
            fields["code"] = "" if options.read_only else options.code_file.read_text(encoding="utf-8")
        if options.path is not None:
            fields["path"] = options.path
        result = _call_tool(options.command, fields, read_only=options.read_only)
        text = result["content"][0]["text"]
        try:
            payload = json.loads(text)
        except ValueError:
            payload = {"ok": not result.get("isError", False), "detail": text}
        payload["permission"] = result["_meta"]["gg.permission"]
        if "gg.command_reference" in result["_meta"]:
            payload["command_reference"] = result["_meta"]["gg.command_reference"]
        print(json.dumps(payload, ensure_ascii=True))
        return 1 if result.get("isError") else 0
    except (OSError, ValueError, TypeError) as exc:
        result = _call_tool(options.command, None, read_only=options.read_only)
        payload = json.loads(result["content"][0]["text"])
        payload["error"] = "BLENDER_ARGUMENT_INPUT_FAILED"
        print(json.dumps(payload, ensure_ascii=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
