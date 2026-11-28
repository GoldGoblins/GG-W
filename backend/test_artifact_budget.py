"""Explicit test scratch budgets; no watcher, process control, or old-artifact cleanup.

Entry, final exit, and explicit intermediate checks are checkpoints, not peak quotas.
Bytes are logical file sizes,
not exact allocated disk blocks. Callers supply curated report metadata only.
Standard-library tree deletion does not follow directory symlinks/junctions;
this helper does not defend against hostile concurrent filesystem replacement.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

DEFAULT_CAP = 512 * 1024**2
DEFAULT_MIN_FREE = 10 * 1024**3
MAX_REPORT = 1024**2


class ArtifactBudgetError(RuntimeError):
    pass


def _directory(path):
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise ArtifactBudgetError("ABSOLUTE_ROOT_REQUIRED")
    for item in (path, *path.parents):
        metadata = os.stat(item, follow_symlinks=False)
        if (not stat.S_ISDIR(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode)
                or getattr(metadata, "st_file_attributes", 0) & 0x400):
            raise ArtifactBudgetError("REPARSE_OR_NON_DIRECTORY")
    return path


def _identity(path):
    value = os.stat(path, follow_symlinks=False)
    if not value.st_ino:
        raise ArtifactBudgetError("FILE_IDENTITY_UNAVAILABLE")
    return value.st_dev, value.st_ino


def _text(value):
    if not isinstance(value, str) or not value or len(value) > 2000:
        raise ValueError("CURATED_SHORT_TEXT_REQUIRED")
    if (any(ord(c) < 32 for c in value) or value.lstrip().startswith(("{", "["))
            or re.search(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", value)):
        raise ValueError("RAW_PAYLOAD_OR_MULTILINE_REJECTED")
    value = re.sub(r"""(?i)(--(?:password|passwd|secret|token|api[_-]?key)\s+)(?:"[^"]*"|'[^']*'|\S+)""",
                   r"\1[REDACTED]", value)
    value = re.sub(r"(?i)((?:proxy-)?authorization\s*[:=]\s*)(?:bearer|basic)\s+[^\s,;]+",
                   r"\1[REDACTED]", value)
    value = re.sub(r"""(?i)((?<![\w-])["']?(?:password|passwd|secret|client_secret|secret_key|token|access_token|refresh_token|api[_-]?key|cookie|authorization|private[_-]?key)["']?\s*[:=]\s*)(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;]+)""",
                   r"\1[REDACTED]", value)
    value = re.sub(r"(?i)\b(?:bearer|basic)\s+\S+", "[REDACTED]", value)
    value = re.sub(r"(https?://)[^\s/@:]+:[^\s/@]+@", r"\1[REDACTED]@", value)
    return re.sub(r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b",
                  "[REDACTED]", value)


class ArtifactBudget:
    def __init__(self, scratch_root, *, byte_cap=DEFAULT_CAP, min_free_bytes=DEFAULT_MIN_FREE):
        if any(type(n) is not int or n < 0 for n in (byte_cap, min_free_bytes)):
            raise ValueError("NONNEGATIVE_INTEGER_LIMIT_REQUIRED")
        self.root = Path(scratch_root)
        self.byte_cap, self.min_free_bytes = byte_cap, min_free_bytes
        self._temporary = None
        self._owned = None
        self._failures = []
        self._closed = False
        self.last_check = None

    @property
    def path(self):
        if self._owned is None:
            raise ArtifactBudgetError("NOT_ENTERED")
        return self._owned

    def _fail(self, code):
        if code not in self._failures:
            self._failures.append(code)
        raise ArtifactBudgetError(code)

    def __enter__(self):
        if self._temporary is not None:
            raise ArtifactBudgetError("SINGLE_USE_CONTEXT")
        self.root = _directory(self.root)
        self._root_identity = _identity(self.root)
        self._temporary = tempfile.TemporaryDirectory(prefix="gg-test-", dir=self.root, delete=False)
        self._owned = Path(self._temporary.name)
        self._owned_identity = _identity(self._owned)
        try:
            self.check_budget()
        except BaseException:
            self._cleanup()
            raise
        return self

    def _validate_owner(self):
        _directory(self.root)
        _directory(self.path)
        if (self.path.parent != self.root or _identity(self.root) != self._root_identity
                or _identity(self.path) != self._owned_identity):
            self._fail("SCRATCH_IDENTITY_CHANGED")

    def check_budget(self):
        try:
            return self._check_budget()
        except (OSError, ArtifactBudgetError):
            self._failures.append("BUDGET_CHECK_FAILED")
            raise

    def _check_budget(self):
        if self._closed:
            self._fail("CONTEXT_CLOSED")
        self._validate_owner()
        free = shutil.disk_usage(self.root).free
        if free < self.min_free_bytes:
            self._fail("MIN_FREE_SPACE")
        total = count = 0
        stack = [self.path]
        def directory_type(folder):
            metadata = os.stat(folder, follow_symlinks=False)
            if (stat.S_ISLNK(metadata.st_mode)
                    or getattr(metadata, "st_file_attributes", 0) & 0x400):
                self._fail("ARTIFACT_REPARSE_REJECTED")
            if not stat.S_ISDIR(metadata.st_mode):
                self._fail("NONREGULAR_ARTIFACT")
        while stack:
            folder = stack.pop()
            try:
                directory_type(folder)
                with os.scandir(folder) as entries:
                    for entry in entries:
                        try:
                            metadata = os.stat(entry.path, follow_symlinks=False)
                        except FileNotFoundError:
                            # Compilers retire enumerated temporary files while
                            # a checkpoint runs. An absent entry occupies no
                            # live bytes; other IO/type/alias failures still fail.
                            continue
                        if (stat.S_ISLNK(metadata.st_mode)
                                or getattr(metadata, "st_file_attributes", 0) & 0x400):
                            self._fail("ARTIFACT_REPARSE_REJECTED")
                        if stat.S_ISDIR(metadata.st_mode):
                            stack.append(Path(entry.path))
                        elif stat.S_ISREG(metadata.st_mode):
                            if metadata.st_nlink > 1:
                                self._fail("ARTIFACT_HARDLINK_REJECTED")
                            total += metadata.st_size
                            count += 1
                            if total > self.byte_cap:
                                self._fail("ARTIFACT_BYTE_CAP")
                        else:
                            self._fail("NONREGULAR_ARTIFACT")
                directory_type(folder)
            except FileNotFoundError:
                # A child directory can disappear after it was put on stack.
                # The owned root is validated again below, so disappearance
                # or replacement of that namespace is never accepted as empty.
                try:
                    directory_type(folder)
                except FileNotFoundError:
                    continue
                # A live link/type replacement is rejected above. An IO error
                # for a directory that is still present is not disappearance.
                raise
        self._validate_owner()
        self.last_check = dict(artifact_bytes=total, file_count=count, free_bytes=free,
                               byte_cap=self.byte_cap, min_free_bytes=self.min_free_bytes)
        return dict(self.last_check)

    def _cleanup(self):
        try:
            self._validate_owner()
            self._temporary.cleanup()
        except Exception:
            if "CLEANUP_FAILED_OR_UNSAFE" not in self._failures:
                self._failures.append("CLEANUP_FAILED_OR_UNSAFE")
            raise
        finally:
            self._closed = True

    def __exit__(self, exc_type, exc, traceback):
        if exc is not None:
            self._failures.append("BODY_EXCEPTION")
        final_error = None
        try:
            self.check_budget()
        except Exception as error:
            final_error = error
            self._failures.append("FINAL_BUDGET_CHECK_FAILED")
        try:
            self._cleanup()
        except Exception:
            primary = exc if exc is not None else final_error
            if primary is None:
                raise
            primary.add_note("Scratch cleanup failed or was refused; inspect owned scratch separately.")
        if final_error is not None:
            if exc is None:
                raise final_error
            exc.add_note("The final scratch budget check also failed; the original body exception is preserved.")
        return False

    def write_report(self, destination, *, purpose, run_command, source_version, checks,
                     failures=(), limitations=(), recreate):
        if not self._closed:
            raise ArtifactBudgetError("REPORT_REQUIRES_FINISHED_CONTEXT")
        destination = Path(destination)
        if (not destination.is_absolute() or ".." in destination.parts
                or destination.is_relative_to(self.path) or ":" in destination.name):
            raise ArtifactBudgetError("REPORT_MUST_BE_OUTSIDE_SCRATCH")
        _directory(destination.parent)
        if not isinstance(checks, (list, tuple)) or len(checks) > 256:
            raise ValueError("CHECK_LIMIT")
        clean_checks = []
        for row in checks:
            if (not isinstance(row, dict) or set(row) != {"name", "status", "detail"}
                    or row["status"] not in {"PASS", "FAIL", "SKIP"}):
                raise ValueError("CHECK_SCHEMA")
            clean_checks.append(dict(name=_text(row["name"]), status=row["status"], detail=_text(row["detail"])))
        for values in (failures, limitations):
            if not isinstance(values, (list, tuple)) or len(values) > 256:
                raise ValueError("REPORT_LIST_LIMIT")
        failed = self._failures + [_text(value) for value in failures]
        report = dict(schema="gg.test-artifact-budget.v1", purpose=_text(purpose),
                      run_command=_text(run_command), source_version=_text(source_version),
                      checks=clean_checks, failures=failed,
                      limitations=[_text(value) for value in limitations], recreate=_text(recreate),
                      last_budget_check=self.last_check,
                      status="FAIL" if failed or any(c["status"] == "FAIL" for c in clean_checks) else "PASS" if any(c["status"] == "PASS" for c in clean_checks) else "INCOMPLETE")
        encoded = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")
        if len(encoded) > MAX_REPORT:
            raise ValueError("REPORT_BYTE_LIMIT")
        with destination.open("xb") as stream:
            stream.write(encoded)
        return report
