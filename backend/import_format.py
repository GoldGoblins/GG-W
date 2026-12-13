"""Bounded byte recognition before the existing KNOWLEDGE parser is chosen.

A signature is a candidate, not a successful parse. Keep the filename claim,
recognized bytes and actual reader outcome separate in the same receipt.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

SCHEMA = "gg.import-format.v1"
DECLARED = {".pdf": "PDF", ".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG",
            ".webp": "WEBP", ".zip": "ZIP", ".json": "JSON",
            ".txt": "UTF8_TEXT", ".md": "UTF8_TEXT", ".rst": "UTF8_TEXT"}


class FormatError(ValueError):
    def __init__(self, reason, inspection):
        super().__init__(reason)
        self.inspection = inspection


def inspect_bytes(data: bytes, filename: str) -> dict:
    """Recognize only bounded caller-owned bytes; never run/import file content."""
    suffix = Path(filename).suffix.lower()
    declared = DECLARED.get(suffix, "UNSUPPORTED")
    actual, basis = "UNKNOWN_BINARY", "NO_SUPPORTED_SIGNATURE_OR_UTF8_TEXT"
    if data.startswith(b"%PDF-"):
        actual, basis = "PDF", "SIGNATURE_CANDIDATE"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        actual, basis = "PNG", "SIGNATURE_CANDIDATE"
    elif data.startswith(b"\xff\xd8\xff"):
        actual, basis = "JPEG", "SIGNATURE_CANDIDATE"
    elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        actual, basis = "WEBP", "SIGNATURE_CANDIDATE"
    elif data.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        actual, basis = "ZIP", "SIGNATURE_CANDIDATE"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        actual, basis = "GIF", "UNSUPPORTED_SIGNATURE_CANDIDATE"
    elif data.startswith((b"II*\x00", b"MM\x00*")):
        actual, basis = "TIFF", "UNSUPPORTED_SIGNATURE_CANDIDATE"
    elif data.startswith(b"\x7fELF"):
        actual, basis = "ELF", "UNSUPPORTED_SIGNATURE_CANDIDATE"
    elif (len(data) >= 64 and data.startswith(b"MZ")
          and 64 <= int.from_bytes(data[60:64], "little") <= len(data) - 4
          and data[int.from_bytes(data[60:64], "little"):int.from_bytes(data[60:64], "little") + 4] == b"PE\0\0"):
        actual, basis = "PE_CANDIDATE", "UNSUPPORTED_SIGNATURE_CANDIDATE"
    else:
        try:
            text = data.decode("utf-8-sig")
            if "\0" not in text:
                actual, basis = "UTF8_TEXT", "UTF8_DECODED_NO_NUL"
        except UnicodeError:
            pass
    result = {"schema": SCHEMA, "declared_extension": suffix, "declared_format": declared,
              "identified_format": actual, "identification_basis": basis,
              "compatibility": "MATCH" if actual == declared else "MISMATCH",
              "payload_bytes": len(data), "payload_sha256": hashlib.sha256(data).hexdigest(),
              "reader": "NONE", "parse_status": "NOT_RUN", "reason": ""}
    if declared == "UNSUPPORTED":
        result["reason"] = "UNSUPPORTED_FILE_TYPE"
    elif actual != declared and not (declared == "JSON" and actual == "UTF8_TEXT"):
        result["reason"] = "FILE_FORMAT_MISMATCH"
    elif declared == "JSON":
        # Use the same retained text. A .json label cannot turn arbitrary text
        # or nonstandard NaN/Infinity into a successfully recognized JSON file.
        try:
            json.loads(data.decode("utf-8-sig"), parse_constant=_reject_constant)
        except (ValueError, UnicodeError, RecursionError):
            result.update(reason="INVALID_JSON_FORMAT", parse_status="REJECTED_BEFORE_IMPORT")
        else:
            result.update(identified_format="JSON", identification_basis="STRICT_JSON_PARSED",
                          compatibility="MATCH")
    return result


def _reject_constant(_):
    raise ValueError("NONSTANDARD_JSON_CONSTANT")


def require_format(inspection: dict, *, reader: str) -> dict:
    if inspection["reason"]:
        raise FormatError(inspection["reason"], inspection)
    return dict(inspection, reader=reader)


def unknown_format(suffix: str) -> dict:
    """Old imports never acquire a retroactive parser-success claim."""
    return {"schema": SCHEMA, "declared_extension": suffix,
            "declared_format": DECLARED.get(suffix, "UNSUPPORTED"),
            "identified_format": "UNKNOWN", "identification_basis": "NOT_RECORDED",
            "compatibility": "UNKNOWN", "reader": "UNKNOWN", "parse_status": "NOT_RECORDED"}
