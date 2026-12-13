"""Browse and edit original local files from GG's Datavalv."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
from urllib.parse import unquote, urlsplit

from PySide6.QtCore import QIODevice, QSaveFile

from backend.application_paths import GPT_KNOWLEDGE_ROOT, PROJECT_ROOT, SKILLS_ROOT, STATE_ROOT
from backend.platform_files import CLOEXEC, NOFOLLOW, NONBLOCK, secure_open
from backend.platform_support import local_file_path


MAX_TEXT_BYTES = 512 * 1024
MAX_DIRECTORY_ROWS = 2000
MAX_NOTE_FOLDERS = 256
_PRIVATE_NAMES = frozenset({
    "appdata", "credentials", "secrets", "private-keys", "sessions", "shared-memory",
    "auth.json", "credentials.json", "credentials.toml", "secrets.json", "secrets.toml",
    "id_rsa", "id_ed25519", "wallet-secret.json", "wp-config.php",
})
_IGNORED_NAMES = frozenset({"__pycache__", "node_modules", "target"})
_PRIVATE_EXTENSIONS = frozenset({".key", ".pem", ".pfx", ".p12", ".kdbx", ".sqlite", ".sqlite3"})
_TEXT_EXTENSIONS = frozenset({
    ".md", ".txt", ".py", ".qml", ".js", ".ts", ".json", ".yaml", ".yml", ".toml", ".ini", ".xml",
    ".html", ".css", ".scss", ".php", ".sql", ".go", ".rs", ".c", ".cpp", ".h", ".hpp", ".sh",
    ".cmd", ".bat", ".ps1", ".csv", ".rst", ".svg", ".mermaid", ".mmd", ".wgsl", ".cmake", ".base", ".canvas",
})
from backend.tool_adapter_scope import ROOT_ENTRYPOINTS
_TEXT_NAMES = frozenset({"license", "makefile", "cmakelists.txt", "qmldir"}) | frozenset(name for name in ROOT_ENTRYPOINTS if "." not in name)
_LINK_PATTERN = re.compile(r"\[\[([^\]\n]+)\]\]|(?<!!)\[([^\]\n]+)\]\(([^)\n]+)\)")


def local_folder(value: str) -> Path:
    path = local_file_path(value)
    if not path.is_absolute() or path.drive.startswith(('\\\\', '//')) or '\0' in str(path):
        raise ValueError("Välj en mapp på en lokal disk.")
    return path


def _visible(name: str) -> bool:
    lower = name.lower()
    return (not name.startswith('.') and not name.endswith(('.', ' '))
            and all(ord(char) >= 32 and ord(char) != 127 for char in name)
            and lower not in _PRIVATE_NAMES and lower not in _IGNORED_NAMES
            and Path(lower).suffix not in _PRIVATE_EXTENSIONS)


def _entry(path: Path, wanted=None) -> os.stat_result:
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
            or (wanted is not None and not wanted(info.st_mode))):
        raise ValueError("Filen eller mappen kan inte öppnas här.")
    return info


def select_folder(value: str) -> str:
    path = local_folder(value)
    for item in (path, *path.parents):
        _entry(item, stat.S_ISDIR)
        if item != path and item.name.lower() == 'appdata':
            continue
        if item.name and not _visible(item.name):
            raise ValueError("Välj en mapp utanför skyddade områden.")
    if path.is_relative_to(STATE_ROOT):
        raise ValueError("Välj en mapp utanför GG:s privata driftdata.")
    return str(path.resolve(strict=True))


def roots(folders) -> dict:
    from backend.gpt_memory_commands import GROK_WORKSPACE_MEMORY, SHARED_MEMORY_REFERENCE_NAMES
    from backend.web_surface import SITE_ROOT

    entries = {
        "gg": ("GG AI Desktop", PROJECT_ROOT, None),
        "agents": ("Agenter", GPT_KNOWLEDGE_ROOT, None),
        "skills": ("Färdigheter", SKILLS_ROOT, None),
        "knowledge": ("Kunskap", PROJECT_ROOT / 'knowledge', None),
        "research": ("Research", PROJECT_ROOT / 'knowledge/research', None),
        "memory": ("Delat minne", GROK_WORKSPACE_MEMORY, SHARED_MEMORY_REFERENCE_NAMES),
        "archive": ("Arkiv", PROJECT_ROOT / 'docs', None),
        "site": ("SITE", SITE_ROOT, None),
    }
    for folder in folders:
        path = local_folder(folder)
        # Identity remains stable when another folder is removed or the order changes.
        key = "folder-" + hashlib.sha256(os.fsencode(path)).hexdigest()[:20]
        entries[key] = (path.name or str(path), path, None)
    return entries


def _protected_path(entries: dict, key: str, path: Path) -> bool:
    if key in {'site', 'memory'}:
        return False
    return path.is_relative_to(STATE_ROOT) or any(
        branch in entries and path.is_relative_to(entries[branch][1]) for branch in ('site', 'memory')
    )


def _resolve(entries: dict, key: str, relative: str, wanted=None) -> Path:
    _, base, allowed = entries[key]
    parts = PurePosixPath(relative).parts
    if ('\\' in relative or ':' in relative or '\0' in relative or relative.startswith('/')
            or any(not _visible(part) for part in parts)):
        raise ValueError("Sökvägen ligger utanför Datavalvet.")
    if allowed is not None and parts and (len(parts) != 1 or parts[0] not in allowed):
        raise ValueError("Filen är inte en delad minnesanteckning.")
    if _protected_path(entries, key, base.joinpath(*parts)):
        raise ValueError("Sökvägen ligger i GG:s privata driftdata.")
    if key.startswith('folder-'):
        select_folder(str(base))
    path = base
    _entry(path, stat.S_ISDIR)
    for part in parts[:-1]:
        path = path / part
        _entry(path, stat.S_ISDIR)
    if parts:
        path = path / parts[-1]
    _entry(path, wanted)
    return path


def list_folder(entries: dict, key: str, relative: str) -> dict:
    if not key:
        return {"rows": [
            {"label": title, "key": name, "path": "", "folder": True,
             "mount": str(path) if name.startswith('folder-') else ""}
            for name, (title, path, _) in entries.items()
        ]}
    path = _resolve(entries, key, relative, stat.S_ISDIR)
    _, base, allowed = entries[key]
    rows = []
    with os.scandir(path) as directory:
        for item in directory:
            if not _visible(item.name) or (allowed is not None and item.name not in allowed):
                continue
            child = Path(item.path)
            if _protected_path(entries, key, child):
                continue
            try:
                info = _entry(child)
            except (OSError, ValueError):
                continue
            folder = stat.S_ISDIR(info.st_mode)
            if folder or stat.S_ISREG(info.st_mode):
                rows.append({"label": item.name, "key": key, "folder": folder,
                             "path": child.relative_to(base).as_posix()})
            if len(rows) > MAX_DIRECTORY_ROWS:
                break
    rows.sort(key=lambda row: (not row["folder"], row["label"].casefold()))
    return {"rows": rows[:MAX_DIRECTORY_ROWS], "truncated": len(rows) > MAX_DIRECTORY_ROWS,
            "directory": path.as_uri()}


def _read_text_bytes(path: Path) -> bytes:
    fd = secure_open(path, os.O_RDONLY | NOFOLLOW | CLOEXEC | NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        data = stream.read(MAX_TEXT_BYTES + 1)
    if len(data) > MAX_TEXT_BYTES:
        raise ValueError("Filen är för stor för textredigeraren. Öppna mappen för att se originalet.")
    if b'\0' in data:
        raise ValueError("Filen är inte UTF-8-text. Öppna mappen för att se originalet.")
    return data


def _text(data: bytes) -> str:
    try:
        return data.decode('utf-8-sig').replace('\r\n', '\n')
    except UnicodeError as exc:
        raise ValueError("Filen är inte UTF-8-text. Öppna mappen för att se originalet.") from exc


def _links(body: str) -> list[dict]:
    links = {}
    for match in _LINK_PATTERN.finditer(body):
        wiki, label, target = match.groups()
        if wiki:
            target, _, label = wiki.partition('|')
        target = target.strip()
        if target.startswith('<') and target.endswith('>'):
            target = target[1:-1]
        if not wiki:
            try:
                url = urlsplit(target)
            except ValueError:
                continue
            if url.scheme or url.netloc:
                continue
            target = unquote(url.path)
        target = target.split('#', 1)[0]
        if not target or target.startswith('/') or ':' in target:
            continue
        links.setdefault(target, {"label": label or target, "path": target, "wiki": bool(wiki)})
        if len(links) >= 40:
            break
    return list(links.values())


def read_file(entries: dict, key: str, relative: str) -> dict:
    path = _resolve(entries, key, relative, stat.S_ISREG)
    out = {"source": str(path), "directory": path.parent.as_uri(), "label": path.name, "editable": False}
    if key == 'site' or (path.suffix.lower() not in _TEXT_EXTENSIONS and path.name.lower() not in _TEXT_NAMES):
        return out
    try:
        data = _read_text_bytes(path)
        body = _text(data)
    except ValueError as exc:
        return {**out, "message": str(exc)}
    return {**out, "text": body, "revision": hashlib.sha256(data).hexdigest(),
            "editable": key != 'memory', "links": _links(body) if path.suffix.lower() == '.md' else []}


def follow_link(entries: dict, key: str, current: str, target: str, wiki: bool) -> str:
    from posixpath import normpath

    if not target or ':' in target or '\\' in target or target.startswith('/'):
        raise ValueError("Länken går utanför Datavalvet.")
    names = [target]
    if wiki and not target.lower().endswith('.md'):
        names.append(target + '.md')
    for name in names:
        relative = normpath(str(PurePosixPath(current).parent / name))
        from_root = normpath(name)
        candidates = (from_root, relative) if '/' in name and not name.startswith(('./', '../')) else (relative, from_root)
        for candidate in candidates:
            try:
                _resolve(entries, key, candidate, stat.S_ISREG)
                return candidate
            except (FileNotFoundError, ValueError):
                pass
    if wiki and '/' not in target and entries[key][2] is None:
        base = _resolve(entries, key, '', stat.S_ISDIR)
        matches = []
        for index, (folder, children, files) in enumerate(os.walk(base)):
            if index == MAX_NOTE_FOLDERS:
                raise ValueError("Använd anteckningens mappsökväg i länken.")
            children[:] = [name for name in children if _visible(name)
                           and not _protected_path(entries, key, Path(folder) / name)
                           and not _is_reparse(Path(folder) / name)]
            for name in files:
                if any(name.casefold() == lookup.casefold() for lookup in names):
                    candidate = (Path(folder) / name).relative_to(base).as_posix()
                    _resolve(entries, key, candidate, stat.S_ISREG)
                    matches.append(candidate)
                    if len(matches) > 1:
                        raise ValueError("Flera anteckningar har samma namn. Ange mappen i länken.")
        if matches:
            return matches[0]
    raise ValueError("Anteckningen som länken pekar på finns inte i mappen.")


def _is_reparse(path: Path) -> bool:
    try:
        _entry(path, stat.S_ISDIR)
        return False
    except (OSError, ValueError):
        return True


def save_file(entries: dict, key: str, relative: str, revision: str, text: str) -> dict:
    path = _resolve(entries, key, relative, stat.S_ISREG)
    if (key in {'memory', 'site'}
            or (path.suffix.lower() not in _TEXT_EXTENSIONS and path.name.lower() not in _TEXT_NAMES)):
        raise ValueError("Filen går inte att redigera i Datavalvet.")
    previous = _read_text_bytes(path)
    previous_identity = [str(path.stat().st_dev), str(path.stat().st_ino)]
    if hashlib.sha256(previous).hexdigest() != revision:
        raise ValueError("Originalet har ändrats. Öppna filen igen innan du sparar.")
    if text == _text(previous):
        return read_file(entries, key, relative)
    if b'\r\n' in previous and b'\n' not in previous.replace(b'\r\n', b''):
        text = text.replace('\n', '\r\n')
    data = text.encode('utf-8-sig' if previous.startswith(b'\xef\xbb\xbf') else 'utf-8')
    if len(data) > MAX_TEXT_BYTES or b'\0' in data:
        raise ValueError("Endast UTF-8-text upp till 512 KiB kan sparas här.")
    writer = QSaveFile(str(path))
    if not writer.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("DATAVAULT_WRITE_FAILED")
    try:
        if writer.write(data) != len(data):
            raise OSError("DATAVAULT_WRITE_FAILED")
        current = _resolve(entries, key, relative, stat.S_ISREG)
        if (_read_text_bytes(current) != previous
                or [str(current.stat().st_dev), str(current.stat().st_ino)] != previous_identity):
            raise ValueError("Originalet har ändrats. Öppna filen igen innan du sparar.")
        if not writer.commit():
            raise OSError("DATAVAULT_WRITE_FAILED")
    finally:
        if writer.isOpen():
            writer.cancelWriting()
    document = read_file(entries, key, relative)
    try:
        from backend import data_vault_context
        document['file_identity'] = data_vault_context.ident(path)
        data_vault_context.controlled_save(entries, path, previous_identity, revision, document)
    except Exception:
        document['context_notice'] = 'Originalet är sparat; ankarets identitetsövergång behöver granskas.'
    return document
