#!/usr/bin/env python3
"""Strict typed contract for GG Workbench Safe Tools v1."""

from __future__ import annotations

import json
import re
from typing import Any

REQUEST_SCHEMA = "gg.workbench.safe-tool-request.v1"
RESPONSE_SCHEMA = "gg.workbench.safe-tool-response.v1"
AUTHORITY = "GREEN_LOCAL_TYPED_SAFE_TOOLS_V1"

PERMISSION_EVIDENCE_SCHEMA = "gg.workbench.safe-tool-permission-evidence.v1"
RESPONSE_BACKENDS = (
    "IN_PROCESS_TRACKED_READ", "IN_PROCESS_TRACKED_LITERAL_SEARCH",
    "HOST_GIT_FIXED_ARGV", "PODMAN_LOCKED_READONLY_SANDBOX",
)

PROFILE_READ = "READ"
PROFILE_SEARCH = "SEARCH"
PROFILE_GIT = "GIT"
PROFILE_TEST = "TEST"
PROFILE_RUN = "RUN"

PROFILES = frozenset(
    (
        PROFILE_READ,
        PROFILE_SEARCH,
        PROFILE_GIT,
        PROFILE_TEST,
        PROFILE_RUN,
    )
)

GIT_OPERATIONS = frozenset(("status", "diff", "log", "show-head"))
REQUEST_ID_RE = re.compile(r"^tool-[0-9a-f]{32}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _exact_dict(
    value: Any,
    fields: frozenset[str],
    message: str,
) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError(message)
    return value


def validate_request(value: Any) -> dict[str, Any]:
    request = _exact_dict(
        value,
        frozenset(("schema", "request_id", "profile", "arguments")),
        "safe tool request fields invalid",
    )

    if request["schema"] != REQUEST_SCHEMA:
        raise ValueError("safe tool request schema invalid")

    request_id = request["request_id"]
    if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
        raise ValueError("safe tool request id invalid")

    profile = request["profile"]
    if profile not in PROFILES:
        raise ValueError("safe tool profile unsupported")

    args = request["arguments"]

    if profile == PROFILE_READ:
        args = _exact_dict(
            args,
            frozenset(("path",)),
            "READ arguments invalid",
        )
        path = args["path"]
        if not isinstance(path, str) or not (1 <= len(path) <= 240):
            raise ValueError("READ path invalid")
        if "\x00" in path or "\n" in path or "\r" in path:
            raise ValueError("READ path contains forbidden characters")

    elif profile == PROFILE_SEARCH:
        args = _exact_dict(
            args,
            frozenset(("literal",)),
            "SEARCH arguments invalid",
        )
        literal = args["literal"]
        if not isinstance(literal, str) or not (1 <= len(literal) <= 128):
            raise ValueError("SEARCH literal invalid")
        if "\x00" in literal or "\n" in literal or "\r" in literal:
            raise ValueError("SEARCH literal contains forbidden characters")

    elif profile == PROFILE_GIT:
        args = _exact_dict(
            args,
            frozenset(("operation",)),
            "GIT arguments invalid",
        )
        if args["operation"] not in GIT_OPERATIONS:
            raise ValueError("GIT operation unsupported")

    else:
        _exact_dict(
            args,
            frozenset(),
            profile + " arguments must be empty",
        )

    return json.loads(json.dumps(request))


def validate_response(
    value: Any,
    request_id: str,
    profile: str,
) -> dict[str, Any]:
    response = _exact_dict(
        value,
        frozenset(
            (
                "schema",
                "request_id",
                "status",
                "profile",
                "output",
                "evidence",
            )
        ),
        "safe tool response fields invalid",
    )

    if response["schema"] != RESPONSE_SCHEMA:
        raise ValueError("safe tool response schema invalid")
    if response["request_id"] != request_id:
        raise ValueError("safe tool response request id mismatch")
    if response["profile"] != profile:
        raise ValueError("safe tool response profile mismatch")
    if response["status"] not in ("PASS", "BLOCK", "ERROR"):
        raise ValueError("safe tool response status invalid")

    output = response["output"]
    if not isinstance(output, str) or len(output.encode("utf-8")) > 32768:
        raise ValueError("safe tool response output invalid")

    evidence = _exact_dict(
        response["evidence"],
        frozenset(
            (
                "authority",
                "effect_class",
                "network_authority",
                "persistent_write_authority",
                "backend",
                "output_sha256",
            )
        ),
        "safe tool response evidence invalid",
    )

    if evidence["authority"] != AUTHORITY:
        raise ValueError("safe tool authority mismatch")
    if evidence["effect_class"] != "READ_ONLY":
        raise ValueError("safe tool effect class mismatch")
    if evidence["network_authority"] != "NONE":
        raise ValueError("safe tool network authority mismatch")
    if evidence["persistent_write_authority"] != "NONE":
        raise ValueError("safe tool write authority mismatch")

    if evidence["backend"] not in RESPONSE_BACKENDS:
        raise ValueError("safe tool backend invalid")

    digest = evidence["output_sha256"]
    if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
        raise ValueError("safe tool output sha invalid")

    return json.loads(json.dumps(response))



def permission_evidence(response: Any = None) -> dict[str, str]:
    """Historical producer facts only; never a current execution grant."""
    fields = ("authority", "effect_class", "network_authority",
              "persistent_write_authority", "backend")
    if response is None:
        return {"schema": PERMISSION_EVIDENCE_SCHEMA, "status": "UNKNOWN",
                "provenance": "NO_VALIDATED_SAFE_TOOL_RESPONSE",
                "response_status": "UNKNOWN",
                "profile": "UNKNOWN",
                "current_authority": "NOT_REVALIDATED",
                **dict.fromkeys(fields, "UNKNOWN")}
    if not isinstance(response, dict):
        raise ValueError("safe tool permission response invalid")
    if (not isinstance(response.get("request_id"), str)
            or not REQUEST_ID_RE.fullmatch(response["request_id"])
            or not isinstance(response.get("profile"), str)
            or response["profile"] not in PROFILES):
        raise ValueError("safe tool permission response binding invalid")
    checked = validate_response(response, response.get("request_id"), response.get("profile"))
    return {"schema": PERMISSION_EVIDENCE_SCHEMA, "status": "RECORDED",
            "provenance": "VALIDATED_SAFE_TOOL_RESPONSE",
            "response_status": checked["status"],
            "profile": checked["profile"],
            "current_authority": "NOT_REVALIDATED",
            **{name: checked["evidence"][name] for name in fields}}


def receipt_permission_evidence(receipt: Any) -> dict[str, str]:
    """Project a restored native receipt; absent/invalid legacy stays unknown."""
    unknown = permission_evidence()
    value = receipt.get("permission_evidence") if isinstance(receipt, dict) else None
    if (not isinstance(receipt, dict)
            or receipt.get("schema") != "gg.action-execution-result.v1"
            or not isinstance(value, dict) or set(value) != set(unknown)
            or value.get("schema") != PERMISSION_EVIDENCE_SCHEMA
            or value.get("status") != "RECORDED"
            or value.get("provenance") != "VALIDATED_SAFE_TOOL_RESPONSE"
            or value.get("response_status") not in ("PASS", "BLOCK", "ERROR")
            or not isinstance(value.get("profile"), str)
            or value.get("profile") not in PROFILES
            or value.get("profile") != receipt.get("profile")
            or value.get("current_authority") != "NOT_REVALIDATED"
            or value.get("authority") != AUTHORITY
            or value.get("effect_class") != "READ_ONLY"
            or value.get("network_authority") != "NONE"
            or value.get("persistent_write_authority") != "NONE"
            or not isinstance(value.get("backend"), str)
            or value.get("backend") not in RESPONSE_BACKENDS):
        return unknown
    passed = value["response_status"] == "PASS"
    if (receipt.get("result") != ("ACTION_EXECUTED" if passed else "ACTION_EXECUTION_FAILED")
            or receipt.get("action_executed") is not passed
            or receipt.get("network") != "NONE" or receipt.get("sudo") != "NO"
            or receipt.get("model_inference") is not False
            or (passed and receipt.get("backend") != value["backend"])
            or (not passed and receipt.get("actual_effect_verified") is not False)
            or ("backend" in receipt and receipt["backend"] != value["backend"])):
        return unknown
    return dict(value)


def canonical_request_json(value: Any) -> str:
    request = validate_request(value)
    return json.dumps(
        request,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def canonical_response_json(
    value: Any,
    request_id: str,
    profile: str,
) -> str:
    response = validate_response(value, request_id, profile)
    return json.dumps(
        response,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


if __name__ == "__main__":
    probe = validate_request(
        {
            "schema": REQUEST_SCHEMA,
            "request_id": "tool-" + ("a" * 32),
            "profile": PROFILE_GIT,
            "arguments": {"operation": "status"},
        }
    )
    print(canonical_request_json(probe))
    print("SAFE_TOOL_CONTRACT_SELFTEST=PASS")
