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
    number=143,
    changes=(
        'Logiklabb kan träna samma AI på 102 korta svar skrivna av ChatGPT och 12 svar från Qwen4. Båda kan väljas var för sig under Modell.',
        'Vanliga AI-pass tar med ett ChatGPT-svar per kunskapsområde. Riktade faktorprov med Qwen4 använder en ledig plats för ett roterande ChatGPT-svar.',
        'Svaren finns lokalt. Egna kodade rättningar har företräde. Kunskapskontroller och sparformat är kvar.',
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
