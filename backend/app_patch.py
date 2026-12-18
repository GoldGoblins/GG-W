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
    number=183,
    changes=(
        'På kvasten i rymden ger W + Shift full gas på 3,5 sekunder. Släpp Shift med W kvar för att behålla gasnivån.',
        'Håll Alt för låg fart och finstyrning. Släpp Alt för att återgå till sparad gas. Släpp rörelseknapparna för att stanna.',
        'Stjärnkatalogen läses med mindre minne och bildmotorn återanvänder buffertar mellan stjärnfält.',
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
