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
    number=201,
    changes=(
        'GG jämför träningssteg i de sex kunskapsområdena medan Logiklabb arbetar.',
        'RSI förbättrar snabbsvar genom att justera hur ord och ordpar vägs. Gröna rader visar försök, kontrollfel, rätta svar och sparade generationer.',
        'Pausa sparar godkända ändringar i samma modellfil. Nästa start fortsätter från de sparade vikterna och steglängden.',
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
