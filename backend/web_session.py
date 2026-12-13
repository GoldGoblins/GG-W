"""Bounded ordinary WEB tabs, separate from browser profiles and login state."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import stat
from urllib.parse import parse_qsl, unquote, urlsplit

from backend.application_paths import STATE_ROOT
from backend.platform_files import (
    NOFOLLOW, NONBLOCK, atomic_replace, is_link, owned_by_current_user,
    secure_open, sync_directory,
)
from backend.platform_support import file_locks
from backend.research_source_identity import _SENSITIVE as _CREDENTIAL_KEY

SCHEMA = "gg.web-session.v1"
MAX_TABS = 32
MAX_URL_CHARS = 8192
MAX_TITLE_CHARS = 512
MAX_BYTES = 512 * 1024
DEFAULT_PATH = STATE_ROOT / "web-session-v1.json"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")
_AUTH_PATH = re.compile(
    r"/(?:log[-_]?in|sign[-_]?in|servicelogin|auth|oauth2?|authorize|authorization|sso|challenge|callback)(?:[/.-]|$)",
    re.IGNORECASE,
)
_AUTH_HOSTS = frozenset({
    "accounts.google.com", "login.microsoftonline.com", "login.live.com",
    "appleid.apple.com", "idmsa.apple.com", "auth.openai.com", "auth0.openai.com",
})
_AUTH_FIELDS = frozenset({
    "code", "token", "access_token", "refresh_token", "id_token", "oauth_token",
    "password", "passwd", "secret", "client_secret", "assertion", "samlresponse",
    "samlrequest", "ticket", "session_token", "authorization", "auth", "state",
})


class WebSessionError(ValueError):
    """A stable reason code, never page addresses or private browser values."""


def empty_session():
    return {"schema": SCHEMA, "tabs": [], "active_id": ""}


def url_allowed(value):
    if (not isinstance(value, str) or not value or len(value) > MAX_URL_CHARS
            or any(character.isspace() or ord(character) < 32 or 127 <= ord(character) < 160
                   for character in value)
            or "\\" in value):
        return False
    if value == "about:blank":
        return True
    try:
        parsed = urlsplit(value)
        if (parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None):
            return False
        if unquote(parsed.hostname).casefold().rstrip(".") in _AUTH_HOSTS:
            return False
        # Accessing port also validates malformed/out-of-range port values.
        parsed.port
        if _AUTH_PATH.search(unquote(parsed.path)) or _AUTH_PATH.search(unquote(parsed.fragment)):
            return False
        for component in (parsed.query, parsed.fragment, parsed.fragment.partition("?")[2]):
            if any(_CREDENTIAL_KEY.search(key) or key.casefold() in _AUTH_FIELDS
                   for key, _value in parse_qsl(component, keep_blank_values=True)):
                return False
    except (ValueError, UnicodeError):
        return False
    return True


def validate(raw):
    if not isinstance(raw, dict) or set(raw) != {"schema", "tabs", "active_id"}:
        raise WebSessionError("INVALID_SESSION")
    if raw["schema"] != SCHEMA:
        raise WebSessionError("UNSUPPORTED_VERSION")
    tabs, active_id = raw["tabs"], raw["active_id"]
    if not isinstance(tabs, list) or len(tabs) > MAX_TABS:
        raise WebSessionError("TAB_LIMIT")
    identifiers = set()
    clean = []
    for tab in tabs:
        if not isinstance(tab, dict) or set(tab) != {"id", "url", "title"}:
            raise WebSessionError("ORDINARY_TAB_REQUIRED")
        identity, url, title = tab["id"], tab["url"], tab["title"]
        if not isinstance(identity, str) or not _ID.fullmatch(identity) or identity in identifiers:
            raise WebSessionError("INVALID_TAB_ID")
        if not url_allowed(url):
            raise WebSessionError("NONRESTORABLE_URL")
        if not isinstance(title, str) or len(title) > MAX_TITLE_CHARS or "\x00" in title:
            raise WebSessionError("INVALID_TAB_TITLE")
        identifiers.add(identity)
        clean.append({"id": identity, "url": url, "title": title})
    if not isinstance(active_id, str) or (active_id not in identifiers if tabs else active_id != ""):
        raise WebSessionError("INVALID_ACTIVE_TAB")
    result = {"schema": SCHEMA, "tabs": clean, "active_id": active_id}
    _encode(result)
    return result


def _encode(session):
    body = (json.dumps(session, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8")
    if len(body) > MAX_BYTES:
        raise WebSessionError("PAYLOAD_LIMIT")
    return body


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise WebSessionError("DUPLICATE_FIELD")
        result[key] = value
    return result


def decode(payload):
    if not isinstance(payload, (str, bytes)) or len(payload) > MAX_BYTES:
        raise WebSessionError("PAYLOAD_LIMIT")
    try:
        if isinstance(payload, str) and len(payload.encode("utf-8")) > MAX_BYTES:
            raise WebSessionError("PAYLOAD_LIMIT")
        return validate(json.loads(payload, object_pairs_hook=_unique_object))
    except WebSessionError:
        raise
    except (ValueError, RecursionError) as error:
        raise WebSessionError("INVALID_JSON") from error


class WebSessionStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DEFAULT_PATH
        self.backup = self.path.with_name(self.path.stem + ".previous.json")
        self.lock = self.path.with_name(self.path.name + ".lock")

    @contextmanager
    def _locked(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if is_link(self.path.parent):
            raise OSError("Linked session directory")
        descriptor = secure_open(self.lock, os.O_RDWR | os.O_CREAT | NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "r+b") as stream:
            file_locks.flock(stream, file_locks.LOCK_EX)
            try:
                yield
            finally:
                file_locks.flock(stream, file_locks.LOCK_UN)

    def _read(self, path):
        try:
            descriptor = secure_open(path, os.O_RDONLY | NOFOLLOW | NONBLOCK)
            with os.fdopen(descriptor, "rb") as stream:
                metadata = os.fstat(stream.fileno())
                if (not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
                        or not owned_by_current_user(stream.fileno())):
                    raise WebSessionError("UNSAFE_FILE")
                payload = stream.read(MAX_BYTES + 1)
            return decode(payload), ""
        except FileNotFoundError:
            return None, "MISSING"
        except WebSessionError as error:
            return None, str(error)
        except OSError:
            return None, "READ_FAILED"

    def read(self):
        try:
            if not self.path.parent.exists():
                return {"status": "EMPTY", "session": empty_session()}
            with self._locked():
                current, reason = self._read(self.path)
                if current is not None:
                    return {"status": "READY", "session": current}
                previous, backup_reason = self._read(self.backup)
                if previous is not None:
                    return {"status": "RECOVERED", "session": previous, "reason": "PRIMARY_" + reason}
                if reason == backup_reason == "MISSING":
                    return {"status": "EMPTY", "session": empty_session()}
                return {"status": "ERROR", "session": empty_session(), "reason": "PRIMARY_" + reason}
        except OSError:
            return {"status": "ERROR", "session": empty_session(), "reason": "READ_FAILED"}

    def _write(self, path, session):
        body = memoryview(_encode(session))
        temporary = path.with_name("." + path.name + ".tmp-" + secrets.token_hex(8))
        descriptor = secure_open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o600)
        try:
            while body:
                written = os.write(descriptor, body)
                if written <= 0:
                    raise OSError("Incomplete session write")
                body = body[written:]
            os.fsync(descriptor)
            os.close(descriptor)
            descriptor = None
            atomic_replace(temporary, path)
            sync_directory(path.parent)
        finally:
            try:
                if descriptor is not None:
                    os.close(descriptor)
            finally:
                temporary.unlink(missing_ok=True)

    def save(self, payload):
        try:
            session = decode(payload) if isinstance(payload, (str, bytes)) else validate(payload)
        except (WebSessionError, UnicodeError, RecursionError) as error:
            return {"status": "ERROR", "reason": str(error) if isinstance(error, WebSessionError) else "INVALID_SESSION"}
        try:
            with self._locked():
                current, _reason = self._read(self.path)
                previous, _backup_reason = self._read(self.backup)
                try:
                    if current == session:
                        if previous is None:
                            self._write(self.backup, session)
                    else:
                        # Never copy a corrupt primary over the last valid
                        # recovery snapshot. The first save seeds both copies.
                        if current is not None:
                            self._write(self.backup, current)
                        elif previous is None:
                            self._write(self.backup, session)
                        self._write(self.path, session)
                except OSError:
                    published, _reason = self._read(self.path)
                    if published == session:
                        return {"status": "SAVED", "reason": "PUBLISHED_WITH_SYNC_WARNING"}
                    return {"status": "ERROR", "reason": "SAVE_FAILED"}
                return {"status": "SAVED"}
        except OSError:
            return {"status": "ERROR", "reason": "SAVE_FAILED"}
