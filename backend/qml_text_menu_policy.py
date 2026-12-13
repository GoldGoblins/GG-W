"""Keep the Windows Basic text controls' menus inside their existing scene."""
from __future__ import annotations

import os
from pathlib import Path


def configure(environment, *, project_root, platform):
    # Keep an explicitly selected unrelated style. GGControls inherits Basic
    # and changes only TextArea/TextField's attached editing menu.
    style = environment.get("QT_QUICK_CONTROLS_STYLE", "Basic")
    if platform != "win32" or style.casefold() not in {"basic", "ggcontrols"}:
        return False
    imports = str(Path(project_root) / "qml" / "styles")
    paths = [path for path in environment.get("QML_IMPORT_PATH", "").split(os.pathsep) if path]
    environment["QML_IMPORT_PATH"] = os.pathsep.join([imports, *[path for path in paths if path != imports]])
    environment["QT_QUICK_CONTROLS_STYLE"] = "GGControls"
    environment["QT_QUICK_CONTROLS_FALLBACK_STYLE"] = "Basic"
    return True
