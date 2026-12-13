"""Local synthetic-input lifetime, ending on queued delivery rather than time."""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QObject

_DELIVERED = QEvent.Type(QEvent.registerEventType())


class _InputFence(QObject):
    def __init__(self, owner):
        super().__init__(owner)
        self.pending = 0

    def event(self, event):
        if event.type() == _DELIVERED:
            self.pending = max(0, self.pending - 1)
            return True
        return super().event(event)


def input_pending(owner):
    fence = getattr(owner, "_desk_agent_input_fence", None)
    return fence is not None and fence.pending > 0


def dispatch_input_event(owner, receiver, event, *, posted):
    fence = getattr(owner, "_desk_agent_input_fence", None)
    if fence is None:
        fence = owner._desk_agent_input_fence = _InputFence(owner)
    fence.pending += 1
    if not posted:
        try:
            return QCoreApplication.sendEvent(receiver, event)
        finally:
            fence.pending -= 1
    try:
        QCoreApplication.postEvent(receiver, event)
    except Exception:
        fence.pending -= 1
        raise
    # Equal-priority posted events preserve FIFO. This completion follows the
    # actual input, including a QML handler that runs after its job was cleared.
    # If completion publication fails, keep the conservative pending marker.
    QCoreApplication.postEvent(fence, QEvent(_DELIVERED))
