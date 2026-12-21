"""Loaded desktop patch metadata; imported once before the first QML frame."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AppPatch:
    number: int
    changes: tuple[str, ...]


# One number per completed, coherent update. Keep the README patch ledger in
# sync before refreshing FILE-CATALOG.json. Existing processes keep their copy.
LOADED_PATCH = AppPatch(
    number=195,
    changes=(
        'Skriv @zoom universum i Logiklabb. Välj Punktvy för en egen ruta per punkt i det öppna fältet.',
        'Markera en ruta och välj Kopiera adress. Klistra in kommandot i Logiklabb för att öppna punkten igen.',
        'Välj Kurvan för att se punkten i ringen. B och N ångrar och gör om visningsbytet.',
    ),
)


def install_qml_patch_context(engine) -> None:
    """Pass immutable primitive snapshots, never a live read of source files."""
    context = engine.rootContext()
    context.setContextProperty("loadedAppPatchNumber", LOADED_PATCH.number)
    context.setContextProperty(
        "loadedAppPatchSummary",
        "Patch " + str(LOADED_PATCH.number).zfill(3) + "\n"
        + "\n".join("• " + change for change in LOADED_PATCH.changes),
    )
