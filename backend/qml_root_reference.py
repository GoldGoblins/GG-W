"""One original QML window lifetime, independent of Python wrapper lifetime.

Engine/root addresses are private equality evidence only. A destroyed signal
permanently revokes the captured lifetime, even if an allocator reuses its address.
No effect, command retry, new window selection, or object ownership transfer occurs.
"""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QObject, QThread, Qt, Slot
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from shiboken6 import getCppPointer, isValid


def _same_cpp(value, identity):
    try:
        return isValid(value) and getCppPointer(value)[0] == identity
    except (TypeError, RuntimeError):
        return False


class _MainRootAnchor(QObject):
    def __init__(self, app, engine, root):
        super().__init__(app)
        self._engine = engine
        self._root = self._original_wrapper = root
        self._engine_identity = getCppPointer(engine)[0]
        self._root_identity = getCppPointer(root)[0]
        self._root_revoked = self._engine_revoked = False
        self._status = "ORIGINAL_VALID"
        root.destroyed.connect(self._root_destroyed, Qt.ConnectionType.DirectConnection)
        engine.destroyed.connect(self._engine_destroyed, Qt.ConnectionType.DirectConnection)

    @Slot()
    def _root_destroyed(self):
        self._root_revoked = True
        self._status = "ORIGINAL_DESTROYED"

    @Slot()
    def _engine_destroyed(self):
        self._engine_revoked = True
        self._status = "ENGINE_DESTROYED"

    def accepts(self, root):
        if root is self._root or root is self._original_wrapper:
            return True
        return (not self._root_revoked and not self._engine_revoked
                and isinstance(root, QQuickWindow)
                and _same_cpp(root, self._root_identity))

    def current(self):
        # Callers keep the invalid original on failed proof. Existing binding
        # guards then reject it; no unrelated engine root can become a target.
        if self._root_revoked:
            self._status = "ORIGINAL_DESTROYED"
            return self._root
        if self._engine_revoked or not _same_cpp(self._engine, self._engine_identity):
            self._status = "ENGINE_DESTROYED"
            return self._root
        if QThread.currentThread() != self.thread():
            self._status = "WRONG_THREAD"
            return self._root
        app = QCoreApplication.instance()
        if app is not self.parent() or getattr(app, "_gg_qml_engine", None) is not self._engine:
            self._status = "ENGINE_CHANGED"
            return self._root
        if isValid(self._root):
            self._status = "ORIGINAL_VALID"
            return self._root
        try:
            roots = self._engine.rootObjects()
        except (RuntimeError, TypeError):
            self._status = "OBSERVATION_UNAVAILABLE"
            return self._root
        # Recheck the lifetime fence after querying the engine. An address
        # match alone never proves that a destroyed object came back to life.
        if self._root_revoked:
            self._status = "ORIGINAL_DESTROYED"
            return self._root
        if self._engine_revoked or getattr(app, "_gg_qml_engine", None) is not self._engine:
            self._status = "ENGINE_CHANGED"
            return self._root
        for candidate in roots:
            if isinstance(candidate, QQuickWindow) and _same_cpp(candidate, self._root_identity):
                self._root = candidate
                self._status = "WRAPPER_REFRESHED"
                return candidate
        self._status = "ORIGINAL_MISSING"
        return self._root


def install_main_root_reference(app, engine, root):
    """Capture exactly once, immediately after startup loads its main window."""
    existing = getattr(app, "_gg_main_root_anchor", None)
    if existing is not None:
        if existing._engine is engine and existing.accepts(root):
            return existing
        raise RuntimeError("MAIN_ROOT_BINDING_ALREADY_CAPTURED")
    if (not isinstance(engine, QQmlApplicationEngine) or not isValid(engine)
            or not isinstance(root, QQuickWindow) or not isValid(root)
            or getattr(app, "_gg_qml_engine", None) is not engine
            or QThread.currentThread() != app.thread()
            or not any(candidate is root for candidate in engine.rootObjects())):
        raise RuntimeError("MAIN_ROOT_BINDING_UNPROVEN")
    anchor = _MainRootAnchor(app, engine, root)
    app._gg_main_root_anchor = anchor
    return anchor


def _anchor_for(root):
    app = QCoreApplication.instance()
    anchor = getattr(app, "_gg_main_root_anchor", None) if app is not None else None
    return anchor if anchor is not None and anchor.accepts(root) else None


def main_root_failure_status(root):
    """Only fixed categories cross the desktop diagnostic boundary."""
    anchor = _anchor_for(root)
    if anchor is None:
        return ""
    anchor.current()
    return anchor._status if anchor._status in {
        "ORIGINAL_DESTROYED", "ENGINE_DESTROYED", "ENGINE_CHANGED",
        "WRONG_THREAD", "OBSERVATION_UNAVAILABLE", "ORIGINAL_MISSING",
    } else ""


class MainRootReference:
    """Share the captured main root; keep ordinary foreign/item references plain."""
    def __set_name__(self, owner, name):
        self._storage = "_" + name.lstrip("_") + "_main_reference"

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        root, anchor = getattr(instance, self._storage, (None, None))
        return anchor.current() if anchor is not None else root

    def __set__(self, instance, root):
        setattr(instance, self._storage, (root, _anchor_for(root)))
