# GG-W — GG AI Desktop for Windows

**[Download Logiklabb.exe for Windows · 8.49 MiB](https://github.com/GoldGoblins/GG-W/releases/download/logiklabb-220/Logiklabb.exe)**

Desktop 220 · One file for the standalone Logiklabb model. You can run it without cloning the repository or installing GG AI Desktop. The portable view uses Microsoft Edge WebView2.

**Desktop 220** · [Omni precision and separate evaluation](GAME.md#omni-i-hyperspace) · [Patch notes](https://github.com/GoldGoblins/GG-W/releases/tag/logiklabb-220)

Use `/prov` for 96 separate examples and `/sök waterAt` to explore model dependencies. Water and wind answers now show the reference calculation alongside the model estimate.

Press **Starta**. Enter `/softspace` to inspect the shared student weights, `/qbit paritet 7 1` to test reversibility or `/colony` for the instruments. The Windows executable includes all six local modules. For an existing desktop checkout with Node 24, run `node packaging/build_colony.mjs --fetch` from the root to install the pinned modules.

Follow **Arbete** in chat or type /sammanfatta for a summary. Open **Omni** or type `/hjärna` to see the live 3D cloud. To use the built-in CPU view even on a computer with GG installed, run `.\Logiklabb.exe --portable`. Training in this mode lasts for the current session. [Explore the model](GAME.md#omni-i-hyperspace) · [Release notes](https://github.com/GoldGoblins/GG-W/releases/tag/logiklabb-219)

![GG AI Desktop](docs/gg-ai-desktop.png)

Windows repo: [github.com/GoldGoblins/GG-W](https://github.com/GoldGoblins/GG-W)

## Explore the islands in Logiklabb

**Desktop 219** · [Explore Omni in the live 3D cloud](GAME.md#omni-i-hyperspace) · [Try continuous learning and quick replies](GAME.md#löpande-inlärning-i-logiklabb) or [run the six CPU regression tests](#logiklabb-cpu-regression-test).

In Desktop 195, enter `@zoom universum` in Logiklabb and choose **Punktvy**. Each point in the current field gets its own square. Select one and use **Kopiera adress** to return to it later.

![Logiklabb with the universe and the projected stars of Bitcoin’s elliptic curve visible together](docs/LOGIKLABB-195-kurvan.png)

In Desktop 194, enter `@zoom universum` in Logiklabb. Choose **Båda** to see the universe and the curve together, **Kurvan** for the curve alone or **Universum** for the sky alone. Select a star to read its coordinates. [See the curve in Desktop 194](docs/LOGIKLABB-194-kurvan.png) · [Explore the scale controls](GAME.md#skala-i-bildfönstret) · [Optional world data](tools/world/SURVEY-CREDITS.md#optional-data-for-desktop-194)

Start at `@nätet` to explore the cosmic web. Press **G** to fly with Merlin. Hold the right mouse button to aim at a light and fly with **W**. Hold **Shift** for up to 3.5 seconds to build speed. Release Shift while moving to keep your throttle, hold **Alt** to fine-tune your approach, and press **S** to back away from a star.

[See the flight from the cosmic web to a star](docs/LOGIKLABB-180-flygning.jpg) · [Flight guide](GAME.md) · [Atlas and data sources](docs/LOGIKLABB-176.md)

The new atlas has **401,979 catalogue entries** plus **5,595 exoplanets**. Another **514,469 LGGS sources** in the Andromeda and Triangulum fields have measured sky coordinates and modelled depths. Entries can overlap. The game also generates **10²⁴ individually addressable model stars** around catalogue anchors. Each stellar light is a destination. Gas and dust form volumes you can fly through.

Return to the islands with `@strand`. See [the controls and setup guide](docs/PATCH-NOTES-2026-12-16.md), [Merlin in flight](docs/LOGIKLABB-173.md) and [the new local scenes](docs/LOGIKLABB-174.md).

![Merlin above the lagoon](docs/LOGIKLABB-173-kvast.jpg)

![Logiklabb running @strand with a dolphin beside a sailboat, a beach campfire and the live model readout](docs/gg-logiklabb-strand-160.png)

## Choose a platform

| Version | Repository | Start here |
|---|---|---|
| Linux desktop (same full source) | [GG-W](https://github.com/GoldGoblins/GG-W) | `run-gg-ai-desktop.sh`; see Linux setup below |
| Windows version | [GG-W](https://github.com/GoldGoblins/GG-W) | `setup-windows.cmd`, then `run-gg-ai-desktop.cmd` |

GG-W contains the Windows port, including ConPTY chat,
native WebView2 video, optional original uBlock Origin filtering, Windows
screen observation, TMoG meters and Qt audio. The same full source includes Linux desktop entry points and shared LAN joining. The Windows desktop core is verified; optional
features and remaining limitations are recorded in [WINDOWS-PORT.json](WINDOWS-PORT.json).

To get this version on Windows:

```powershell
git clone https://github.com/GoldGoblins/GG-W.git
cd GG-W
.\setup-windows.cmd
.\run-gg-ai-desktop.cmd
```

Updates use `git pull` in GG-W, followed by restarting the desktop.
Each installation uses its own local state and requires its own provider
sign-ins. Sessions, credentials, model weights and installed third-party tools
are not included in the repository.

## Windows desktop

Install Python 3.12 or newer, run `setup-windows.cmd`, then double-click
`run-gg-ai-desktop.cmd`. Windows dependencies live in `.venv-windows`;
the launcher prefers that environment and falls back to an existing `.venv`.
Windows pins PySide6/Qt to 6.11.2: a local regression test reproduces a crash
in 6.12.0 when a QObject-returning slot returns an absent optional object.
The launcher uses UTF-8 and Qt's Windows platform plugin and Basic controls.
The original Fedora launch scripts remain available.

### Full GG-W desktop on Linux

For the three-device LAN test, Linux uses this same full GG-W source checkout.
Clone `https://github.com/GoldGoblins/GG-W.git` (or run `git pull` in the existing
GG-W checkout), then run from that directory in the Linux graphical session:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python gg-setup --prepare
PYTHON="$PWD/.venv/bin/python" bash run-gg-ai-desktop.sh
```

The desktop currently uses Qt's xcb backend, so X11 or a working XWayland
`DISPLAY` is required. Missing system Qt libraries and optional native/game,
Blender or screen-capture helpers must be checked on that Linux installation;
these source changes do not claim complete Linux hardware parity.

In Linux Desktop choose **CRYPTO → NÄTVERK → DAGoblin → LAN**, set the node name,
enable private testtokens for the token test, and choose **Anslut med publik
bootstrap…** to read the Windows coordinator's `gg-lan-bootstrap.json`.
The Linux desktop keeps its own signer keys in RAM and shows its own LAN graph.
The phone uses GG-CLI in Termux. See the [three-device procedure](knowledge/dagoblin-lan.md).

### Follow-up · 2026-10-29 · Linux joining and desktop input

The follow-up after the complete October 29 patch adds the Linux Desktop
bootstrap join flow, puts startup task state under the current user's selected
profile, and fixes visible desktop clicks in popup controls by choosing the
actual visible owner window and supplying monotonic input timestamps.
The complete earlier patch and MEDIA/KNOWLEDGE history remain included.
Full physical three-device and Linux hardware validation are still pending.

### LAN recovery follow-up · 2026-10-29

The first observed Windows/Linux/Termux probe recorded 16 signed test transfers
and stopped with an error before a complete circle: the coordinator recorded
Windows 984, Termux 1016 and Linux 1000 GG-LAN(TEST). This is partial evidence,
not a passed three-device circle test or a statement of the later session's
current balances.

This follow-up separates cancellable socket polling from the deadline for a
complete frame, retains the shared work budget, and reports bounded transport
error details. Desktop now starts with batch **1** for **10 seconds**, with
explicit duration (1–60 seconds) and batch (1–16) controls. Start small before
increasing the batch. Failed/unsynchronized runs remain visibly incomplete.
Update and restart all three peers, pair them again, and repeat the physical
test immediately with batch 1. LAN startup leaves automatic proposal production
off during pairing and the token probe. Existing finite transport/session quotas
remain unchanged; this is still a bounded prototype. The existing session is not
silently restarted by installing source.


RESEARCH contains backlog, evidence, source/method memory, web-skill checks,
SQL previews, recorded evaluations, WASM, reverse engineering and game workflows.
Failed saves keep drafts, jobs support cancellation, and errors retain the last
usable report. The WASM runtime runs asynchronously with enforced memory,
table, time and input/output limits. EVALS records checks and results supplied
by the user; starting a trace does not itself run a test suite.

Windows reverse engineering uses REA 6.0.0 for JavaScript/Electron structure
and Ghidra 12.1.4 with Temurin JDK 25.0.4.1 for native functions, pseudocode,
search and references. Analysis uses a Windows AppContainer with no network
capabilities, read-only tool/input snapshots and disposable writable scratch.
Ghidra exchanges JSON through files so it needs no localhost exemption.
The analysis JVM includes a filesystem-metadata compatibility module generated
from the pinned JDK sources, with source integrity and filesystem limits checked
before use.
The selected program is parsed and is never launched.

Install these optional research engines explicitly, from official pinned releases:

```powershell
.\.venv-windows\Scripts\python.exe -B tools\install_research_engines.py
.\gg-research.cmd self-test
```

The per-user installer checks archive integrity and preserves packaged timestamps;
reruns check pinned versions and recorded critical-file integrity. The known-answer
test verifies specific JavaScript and native workflows, rather than arbitrary
conclusions about user programs. No downloads occur during desktop startup.
Restart the whole application after updating the Python backend.

On Windows every WEB tab uses the installed Microsoft Edge WebView2 runtime.
Qt WebView provides the default host; an optional small GG host adds native
extension support when WEB filtering is installed. This supplies H.264/AAC playback and Media Source streaming
across websites. Website cookies and logins use the current user's
`webview2-profile` directory under app state; the previous Qt browser profile
is retained, so sites may request a new sign-in after the engine changes.
SITE previews and Linux continue to use Qt WebEngine. The Windows regression
test checks decoded MP4, streamed fragmented MP4, separate origins, history,
cookies, new-tab links, visible captures and resizing without a page reload.
The address bar also follows same-document history and fragment changes using
the existing native-view bridge, without navigating again or restarting video.
The regression test types into the real workspace address field and covers
push/replace history, back/forward, ordinary navigation and HTTP redirects.
Clicking chat or other desktop controls returns Windows keyboard focus from
the native browser. A real Windows input regression covers typing during video
playback and using player shortcuts after clicking back into the browser.

WEB filtering uses the original, unmodified **uBlock Origin** Chromium release,
with its network filters, cosmetic filters and scriptlets. On Windows x64,
run `.venv-windows\Scripts\python.exe -B tools\install_web_filter.py` during an
approved setup/update task, then restart the desktop. The installer downloads
the official uBO archive (about 4.6 MB) and Microsoft WebView2 SDK (about 9.8 MB),
uses the installed MSVC Build Tools, and builds a roughly 128 KB GG host.
The extension and its settings live in the current user's state directory;
the extension is not redistributed in this source export. The existing browser
profile and logins are retained. Startup does not download extension software.
uBO maintains its normal filter-list updates.

The WEB address row shows **uBO PÅ / uBO AV**. The switch changes filtering for
that website and reloads the selected page. **⋯** opens uBO's own dashboard in
a WEB tab. The first navigation waits asynchronously for the filter engine to
be ready; a startup failure is visible instead of silently browsing unfiltered.
The integration was verified with WebView2 155 and uBO 1.75.0. Browser support
for Manifest V2 can change, and Firefox-specific uBO capabilities are not
provided by WebView2. Local integration tests verify blocked ad scripts,
cosmetic hiding, actual scriptlet execution, H.264/AAC and streamed playback,
fullscreen, site preferences across process restarts, and the toolbar/dashboard.
These fixtures do not establish that every advertisement on every live service
is blocked.

Windows MEDIA / UTILITIES has a shared application volume slider below
the EQ controls. Its 120-band frequency display follows actual GG audio from
media playback, games and owned browser/helper processes, even with radio
stopped. Windows audio sessions provide application-only gain and bounded
RAM-only PCM capture; other applications and the system volume are unaffected.
The volume preference is stored in the current user's private app state.
`tests/test_app_audio.py` verifies process isolation, helper audio, mute,
persistence and the visible controls; `tests/test_media_qt_audio.py` checks
decoded playback and frequency analysis.

TV playback selects a multiplexed HLS rendition before opening the decoder,
preserves separately hosted audio, and can fall back to a lower bitrate after
an interruption. Short buffer dips recover without restarting; frozen video
uses decoded-frame monitoring and bounded retries. Local HLS fault tests cover
server outages, quality fallback, fullscreen, pause and stop.

Fullscreen video has a compact timeline and volume row at the bottom. Its
34-pixel hover rectangle provides 10 pixels above and below the handles and
fades away outside that rectangle; dragging keeps the controls visible. Seeking
previews during dragging and commits once on release, including while paused.
Volume shares the Utilities application gain, with the existing media-volume
fallback when unavailable. Live sources without a seekable window retain
volume controls. Escape and the existing top-right button exit fullscreen.

TMOG's 60 Hz UI reads prepared telemetry instead of querying Windows from
the render loop. Meter sampling and page inventories use separate bounded
local workers on Windows, so even system calls that hold Python's GIL cannot
freeze the desktop. IO rates use 100 ms counter windows; adapter names are
cached. Diagram rasterization uses Qt's threaded Canvas path. Background
collection stays current independent of focus; hidden painting can pause.
Owned workers stop with the desktop.

Windows uses ConPTY for terminals and psutil for CPU, memory, process,
network and disk measurements. State defaults to
`%LOCALAPPDATA%\GoldGoblins\gg-ai-desktop`; `GG_DATA_HOME` can select a
separate state directory. `GG_WORKSPACE` overrides the exported repository's
workspace. GPTUI can use an existing native Codex installation, or an explicit
`GG_CODEX_BINARY` path. On Windows GPTUI requests approval and uses the
workspace sandbox. Authentication stays in Codex's existing home.

Startup restores the selected chat behind the loading screen and opens at the
newest messages once terminal output has caught up. GPTUI waits for the last
saved visible message and its live input prompt; a pause between history pages
does not reveal the replay. Only the selected chat is prepared.
If it takes longer than eight seconds, the desktop opens while the chat keeps
loading in its pane; **SHOW CHAT** lets you access a login prompt or slow CLI.
Both chat terminals keep the layout chosen before their session starts and fit
that existing terminal into the available pane. Windows maximize/restore,
fullscreen changes and ordinary window/pane resizing retain the process,
scrollback, scroll position and unfinished input without triggering a history
replay. The terminal scales down when its pane becomes smaller.

`AGENTS.md`, all seven GG knowledge profiles and the five canonical skills
are included. On Windows the shared skill paths use directory junctions.

**Current limits:** this public export contains no private
`qml/assets/authored` content. Missing optional world catalogs no longer stop
the desktop, but private character/content tests require those assets.
Windows supports private file ACLs, native locking and task-ledger ownership
checks, bounded workflow processes with Windows Job Objects, Qt media playback,
and Windows builds of the six native game libraries. Git, FFmpeg, Node.js,
Rust, MSVC, Podman and WSL are detected through their installed Windows paths.
Each computer keeps its own sessions and state; no connection to another
computer is required.

Windows screen observations use `gg-eyes.cmd frame` or
`gg-eyes.cmd clip --seconds 2 --fps 25`. A hidden, short-lived Win32/Pillow
worker captures directly into RAM, with no call into the desktop's Qt render
thread. Previews are at most 960×540; the image ring is bounded to 32 MiB and
six seconds. The worker has a 256 MiB process memory limit and an eight-second
deadline. CLI images use an inline MCP `content` envelope rather than disk
paths. `--region X Y WIDTH HEIGHT` selects primary-screen physical pixels.
`start` reports readiness. The shared activity indicator shows active capture
or video processing, then a three-second recent-observation cue. `stop` cancels
owned work; Windows does not retain frames for `--age`. The Linux capture
service is unchanged.

TMOG keeps its existing 60 Hz telemetry and display scheduling, with a
140 ms time constant for displayed meters (about 0.32 seconds to reach 90%
of a new value). CPU/core and disk/network motion use the same existing
critically damped spring. Windows hardware probes have separate bounded
intervals; raw observations are kept distinct from display motion. An already open desktop
loads the new QML after restarting the app.

The Windows radio player reopens an interrupted live stream at most three
times, after 1, 2 and 4 seconds. The retry budget belongs to the current Play
request; brief audio does not reset it. The media panel shows `Återansluter`
with the attempt count while reconnecting, then shows the actual failure if
the budget is exhausted. Pause, Stop and selecting another station cancel
pending retries. Local music and downloaded files do not reconnect.

**Remaining Windows work:** QML preflight and the Solana validator are not
verified Windows features. RESEARCH uses the verified Windows AppContainer;
SITE supports separately installed and verified native PHP/MariaDB tools. Podman's presence does not make local AI
or isolated tools ready: the configured immutable container images and model
weights must also exist. External application discovery has Windows support;
GIMP embedding has not been visually verified. Blender EXT now uses a Windows
native child window and background connection probes; QML status never waits
on Blender sockets. The sidecar receives partial requests without blocking its
viewport, and the existing live scene can be retained when reconnecting.
`gg-blender.cmd status`, `gg-blender.cmd scene` and
`gg-blender.cmd exec --code-file script.py` use the same GUI sidecar as the
newline-delimited MCP server (`gg-blender.cmd mcp`). Existing GG bridge framing
remains supported. The existing GG agent mouse and keyboard use Blender event simulation and the
same GG cursor pack over the native child. System pointer movement, system
keystroke injection and system clipboard access are excluded from this bridge.
The isolated EXT regression verifies actual gg-desk clicks and keys, MCP/CLI,
unchanged Windows foreground focus, tab reuse, resizing and safe detachment.
The visible integration regression is opt-in with `GG_TEST_BLENDER_LIVE=1`.
Optional game audio,
FrameXML and authored content are absent from this source export. Game UI
regression failures and the current verification results are recorded in
`WINDOWS-PORT.json`.
GPU utilization, temperature and package power are unavailable through the
current Windows metrics provider. Codex history maintenance does not rewrite
Windows history because active writers cannot yet be verified there.

The Windows platform integration checks can be run with:

```bat
.venv-windows\Scripts\python.exe -B tests\test_windows_platform.py -v
.venv-windows\Scripts\python.exe -B tests\test_windows_runtime.py -v
```

## Installation and application files

The complete application lives in this directory. It includes `AGENTS.md`,
all seven GG GPT knowledge packages, the bundled GG skills and their shared
support modules. [FILE-LAYOUT.md](FILE-LAYOUT.md) describes the directories,
installation and provider dependencies. `FILE-CATALOG.json` inventories the
current distributable sources.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python gg-setup --prepare
PYTHON="$PWD/.venv/bin/python" ./run-gg-ai-desktop.sh
```

Install and sign in to Codex for GPT TUI or Grok Build for GROK TUI. External
provider plugins are cataloged in `config/dependencies.json` and installed
through their respective provider clients.

## Knowledge Atlas · local material and clickable raster illustrations

Open **KNOWLEDGE** next to OSINT. **Lägg till** imports PDFs, UTF-8 notes
(`.md`, `.txt`, `.rst`, `.json`) and object images (`.png`, `.jpg`, `.webp`).
Search retains document and page references; click a passage to inspect the
original page. PDF extraction runs in a bounded background process. Pages
without extractable text are marked as needing OCR. Oversized files are
rejected with an import report instead of silently losing text.

The image view provides smooth zoom, pan, clickable details, back/reset and
source-page navigation. The included cell is an illustrative demonstration.
Your own raster scenes can link every explanatory hotspot to an exact quote
on a source page. A changed source marks its scenes for review. The secondary
map shows literal word mentions, rather than invented semantic relationships.

`gg-knowledge.cmd` on Windows (or `python3 -B gg-knowledge`) shares the panel's
store: `import`, `search`, `detail`, `page`, `publish`, and `scenes`. The bundled
`gg-knowledge-atlas` skill explains how the active agent turns material into
a cited raster scene. **Förbered visuell förklaring** stages that request in
the chat; Enter submits it through the normal chat workflow. New illustration
generation has a first-run cost and latency. Search, cached page rasters,
zoom and navigation use no model calls. A raster is not a physical simulation;
alternate object angles require additional authored images.

Restart the desktop after installing the backend update.

## Patch notes · 2026-12-22 · Desktop 219

**[Download Logiklabb.exe for Windows · 8.48 MiB](https://github.com/GoldGoblins/GG-W/releases/download/logiklabb-220/Logiklabb.exe)** · [Guide](GAME.md#omni-i-hyperspace)

| Patch | Changes |
| --- | --- |
| 222 | [Logiklabb](GAME.md#qwen4-som-lokal-språkmodell) adds a local Qwen4 XYZ importer, CPU worker and sparse 1T token addressing. [Download Logiklabb.exe](https://github.com/GoldGoblins/GG-W/releases/download/logiklabb-222/Logiklabb.exe) for Windows. Full language weights are a separate import. |
| 221 | [Logiklabb](GAME.md#omni-i-hyperspace) uses 40 projected Qwen4 gates to order Omni rehearsals. Try `/qwen4 vind 4 -2` and `/qwen4 prov` in the desktop or standalone chat. |
| 220 | [Logiklabb](GAME.md#omni-i-hyperspace) adds a precision readout for six tasks, simulator-backed answers, module dependencies and a separate evaluation with `/prov`. |
| 219 | [Logiklabb](GAME.md#omni-i-hyperspace) adds Qbit-compiled ternary comparisons, a verified Pbit register for Omni and six offline ColonyTech modules. |
| 218 | [Logiklabb](GAME.md#omni-i-hyperspace) reports training decisions, checked answers and periodic summaries in chat. Desktop adds eight groups of physics comparisons. |
| 217 | Text workers load terrain and camera data on demand. The standalone app opens the lagoon before generating the star field and planet map. |
| 216 | Curved pulses connect active neurons in the live cloud and `/hjärna`. Teal marks positive connections and violet marks negative ones. Turn off **Arbetsrörelse** to hold the pulses. |

## Patch notes · 2026-12-22 · Desktop 215

In **3D relationsmoln**, press **Starta** to follow Omni as it learns. Select a glowing point to inspect its value and connections. Select it again to follow the current computation. The standard cloud has 6,624 points. Omni reports its current neuron count separately.

**[Download Logiklabb.exe for Windows · 8.48 MiB](https://github.com/GoldGoblins/GG-W/releases/download/logiklabb-215/Logiklabb.exe)** · [Guide](GAME.md#omni-i-hyperspace)

| Desktop | Changes since 201 |
|---|---|
| 215 | [Omni in Hyperspace](GAME.md#omni-i-hyperspace) now lights up its neurons in the live 3D cloud. Select a point to inspect its value and links. Use `/hjärna` to switch between the shared coordinates and a layer diagram. |
| 214 | Start [Omni in Hyperspace](GAME.md#omni-i-hyperspace) to train continuously on local exercises, catalogue comparisons and module names. Track progress in the model panel. GG checkpoints the learned patterns and exercise position during training and on pause. The portable CPU view learns for the current session. |
| 213 | [Omni in Hyperspace](GAME.md#omni-i-hyperspace) shares ternary features across six tasks. Use `/hjärna` for the live graph, `/omni` for growth and `/hjärna #0` for the original student. GG also reuses sky directions when building Gaia and DESI layers. |
| 212 | [Logiklabb](GAME.md#geometrisk-elev-på-512-byte) opens a 512-byte ternary student with `/hjärna`. Inspect the two learned response networks in 3D, jump between weight states and reverse register steps in either edition. |
| 211 | [Logiklabb](GAME.md#chatt-och-tritminne) unifies chat and commands, adds a ternary arithmetic student, two local expert routing projections and streamed matrix import, and updates vehicles and the standalone CPU studio. |
| 210 | [Logiklabb](GAME.md#strand-och-3d-karta) zooms the game camera in perspective. M opens a 3D map and only the minimap keeps the isometric tile. The standalone launcher keeps DAGoblin in the hub and supports an offline beach map. |
| 209 | [Logiklabb](GAME.md#genererade-stjärnor-i-logiklabb) generates star fields without the survey. The 512-byte record preserves the file and weather weights and adds 72 learned sky values. |
| 208 | [Logiklabb](GAME.md#återställ-filer-i-logiklabb) restores all 512 learned values from 2,048 trits in XYZ memory without the training files. Exact file reconstruction still requires source data. |
| 207 | [Logiklabb file recovery](GAME.md#återställ-filer-i-logiklabb) adds `@återställ`. Inspect one XYZ address or reconstruct 525 files in memory from the local source and compare the results with the 512-byte profile alone. |
| 206 | [Bitcoin in Hyperspace](GAME.md#bitcoin-i-hyperspace) schedules five trillion logical jobs of 1,000 attempts each. Up to 4,000 jobs share a 128-byte WebGPU command and a 384-byte reply. The panel counts completed jobs. A local benchmark compares both formats on identical inputs. |
| 205 | [Bitcoin in Hyperspace](GAME.md#bitcoin-i-hyperspace) uses WebGPU with verified Aquarius Pbit and XYZ memory resets. Opt-in two-minute sessions now include shared DirectPool mining over unencrypted TCP. The panel reports average throughput, share responses and block candidates separately. |
| 204 | [Bitcoin in Hyperspace](GAME.md#bitcoin-i-hyperspace) adds local trials and opt-in two-minute BTC solo sessions. Up to eight CPU workers share one job across up to five trillion virtual lanes. The panel shows actual attempts, pool shares and block candidates. |
| 203 | [Garage and traffic](GAME.md#garage-och-trafik) adds 22 vehicle families, rally and street cars, a rebuilt racer, drivers on local and regional roads, and reactions from pedestrians and animals. |
| 202 | [Decimal atlas](GAME.md#decimaler-i-logiklabb) adds rings for π and e, reversible digit steps, a verified window at 57 million and a side-by-side arithmetic test. |

## Patch notes · 2026-12-21 · Desktop 201

Since Desktop 195, Logiklabb can answer short questions while GG trains. Open **3D relationsmoln → Modell**, press **Starta** and type **hej**. The green counters show which trials passed the checks and which changes were saved.

The quick-reply model adjusts word and word-pair weights during training. It accepts a change only when training and control loss both fall and previously correct control answers stay correct. The 26 phrases guide selection, so their scores describe this control set. Pausing saves accepted changes for the next run. Private chat stays separate.

| Desktop | Changes since 195 |
|---|---|
| 201 | [Continuous learning in Logiklabb](GAME.md#löpande-inlärning-i-logiklabb) adapts training steps and checks each change to quick replies against 26 Swedish phrases. Green counters show progress and confirmed saves. |
| 200 | [Fråga GG](GAME.md#fråga-gg) answers greetings and supported short questions during training. A compact student learns from verified examples. The panel shows response times, sources and Merkle checks for the model. |
| 199 | [Combined training](#training-gg-with-qwen3) brings five sources together automatically. Green counters show confirmed saves, error reduction and results by domain. [Fråga GG](GAME.md#fråga-gg) uses Hyperspace and Qwen3. |
| 198 | [Train GG with Qwen3](GAME.md#qwen3-som-lärare-i-logiklabb). Six areas share one local teacher. GG checks answers before training and counts saved improvements separately. |
| 197 | [Ask Qwen3 in Logiklabb](#qwen3-chat-in-logiklabb). The optional chat runs inside the model panel and keeps its history separate from GG training. |
| 196 | [Compare model sizes](GAME.md#skala-i-bildfönstret). Antal shows the stellar address count and approximate curve size alongside the number of loaded points or separate cells in Punktvy. |

### Logiklabb CPU regression test

- **Scope.** [Six tests](tests/test_logiklabb_core.py) exercise one vector of
  2,048 trits packed four per word. For 1,000 field pairs, the suite compares
  each forward result with unpacked block exchanges, checks the inverse and
  then undoes the entire chain. A separate JavaScript run checks all 6,144
  XYZ components and restores the vector on a fixture containing all 81
  four-trit patterns.
- **Measured run.** GG Desktop patch 201, Windows 11 x64, AMD Ryzen 7 7735HS,
  Python 3.13.16, psutil 7.2.2, Node.js 24.20.0. All six tests passed.
  The 500-round-trip process peaked at 25.082 MiB. The timed process peaked
  at 25.652 MiB and completed 10,000 round trips in 10.5832 s, or 1,889.8
  steps/s. A forward step includes projection. The inverse counts as one
  additional step. Results depend on hardware, runtime and load.
- **Reproduce from the project root.** Use Python 3.12+ with psutil and
  install Node.js for the JavaScript check. Without Node.js that check skips.
  On Windows run `.\.venv-windows\Scripts\python.exe -B -m unittest tests/test_logiklabb_core.py -v`.
  On Linux run `python3 -B -m unittest tests/test_logiklabb_core.py -v` in
  the project environment.
- **Limits.** Both CPU workers must stay below 32 MiB absolute peak RSS,
  including the interpreter. The timed run must exceed 1,000 steps/s.
  The test defines the block schedule. Logiklabb's `reference_words`
  executes the exchanges and their inverse, and `project_angles` produces
  the coordinates. Each exchange is its own inverse, so reversing the
  sequence restores the input. The test samples the state space. Its
  memory limits exclude the parent test runner, Node.js, the desktop UI,
  GPU resources and training models.

### Training GG with Qwen3

In **Logiklabb → 3D relationsmoln → Modell**, press **Starta**. The common
training loop uses Qwen3, supplied Qwen4 and ChatGPT exercises, Aquarius
and Hyperspace. **Exempel per källa** shows actual contributions to the
last completed language pass. Sources can still be loading, lack an eligible
example or have no free slot. GG keeps running if optional assets are absent.
After installing them, pause and start again.

The green counters separate attempts from confirmed saves. **Felminskning**
compares the current validation loss with the first reading of the run.
**Kontrollfel per område** shows the same comparison on four fixed examples
in each of the six areas. Lower is better. A zero change means no measured
gain at the displayed precision. These checks cover a limited set of tasks.

Qwen3 answers one training question at a time in the embedded page.
Logiklabb checks each answer against the exercise key. Up to six checked
answers rotate through ordinary training batches, one per batch. The teacher
has no access to the private chat or quiz. Hover over the counters for a
breakdown by domain. A saved pass means the whole batch passed GG's checks.
See [how questions are selected](GAME.md#qwen3-som-lärare-i-logiklabb).

### Qwen3 chat in Logiklabb

Open **Modell → Fråga GG · Hyperspace och Qwen3**. Press Enter to send
or Shift+Enter for a new line. Try “Hej!”, “Vad är summan av 37 och 25?”
or “Vilket atomnummer har järn?”. The status shows the source and elapsed
time to insert the answer into the panel. Qwen3 reports time to first text
and total time. The display refresh adds its own delay.

Logiklabb fits a small student from checked teacher labels as the geometric
view opens. A word and bigram classifier handles short Swedish messages.
The structured tasks use feature selection, unit ratios and noun edits.
The student can answer supported questions during a teacher exercise, even
without optional Qwen3 weights. It has a separate reversible XYZ bank and
rebuilds from bundled examples each time the page loads. It never writes
the user's conversation into the GG checkpoint.

**Underlag för snabbsvar** shows the examples that fit these tasks. The
word classifier uses 33 verified labels from 50 synthetic prompts sent to
Qwen3-1.7B in Logiklabb, plus authored examples. Replies to greetings are
templates. Structured tasks also use 7 Qwen4 and 100 ChatGPT exercises and
5,431 distinct TRAIN arithmetic expressions from the existing Qwen3-235B
and DeepSeek R1 dataset. No external model call is required to fit them.
GeoNames and IAEA answers use local reference data. Hyperspace handles
further numerical questions. See [examples and limits](GAME.md#fråga-gg).

**Merkle · Laser** counts verified model parts. Six subject records are
read back from XYZ memory and checked against the fitted records before
publication. The focus index reuses these immutable records on subsequent
questions. The same tree includes the verified GG checkpoint and the
numeric Hyperspace bank when available. Moving to a new checkpoint, updating
the numeric bank or undoing a change refreshes the corresponding branch.
The root describes this model snapshot. Transient training candidates,
reference catalogs, chat text and the optional teacher runtime are outside
it. The checkpoint format is unchanged.

With the optional local assets, set `GG_TEST_LOGIKLABB_DISTILL=1` and run
`python -B -m unittest tests.test_game_engine_qwen.LogiklabbChatTests.test_repeat_dialogue_teacher_in_logiklabb`
to compare all 50 teacher classifications with the captured labels. The
test sends only its built-in synthetic messages.

General chat and the teacher share one optional
[Qwen3-1.7B Q4_K_M](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF)
model through [wllama](https://github.com/ngxson/wllama) in the page's CPU
worker. Chat gets priority after the current exercise. The worker uses a
2,048-token context and returns up to 192 tokens. Up to three previous
exchanges fit in the chat prompt. **Ny chatt** clears the text. **Stoppa**
interrupts generation. **Frigör** releases an idle chat worker. When training
continues the teacher can reclaim that worker. Leaving the view releases
both uses. The page keeps the recent text until cleared or unloaded.
Chat has no scene controls, training writes or model server.

On a fresh installation, run `python packaging/install_logiklabb_language.py`
from the project root once with curl and internet access. This downloads
and verifies about 1.29 GB in `.runtime/logiklabb-language`. The assets
stay outside the source package, the 32 MiB atlas and the GG array meter.
Inference uses additional RAM. The page never downloads missing weights.
For the optional eight-question Swedish check, set `GG_TEST_LOGIKLABB_QWEN=1`
and run `python -B -m unittest -v tests.test_game_engine_qwen`. The test
clears history between questions and reports exact short answers after
normalizing case and surrounding punctuation. It only measures these prompts.

## Patch notes · 2026-12-21 · Desktop 195

In Desktop 194, stars could share a pixel in the 3D ring. **Punktvy** now lets you select them individually. The overview contains 4,096 points. Each square represents one point in the open field.

- Choose **Kopiera adress** to copy the exact coordinates as `@kurvpunkt x y`. Paste the command into Logiklabb to reopen the same point, even after changing fields.
- Choose **Kurvan** to see the selected point in the ring. Press **B** to undo a view change or **N** to redo it.

## Patch notes · 2026-12-21 · Desktop 194

Switch between **Båda**, **Kurvan** and **Universum** without moving the camera or losing the selected point. Undo and redo include layer changes. The ring is a visual projection. Its overview shows 4,096 sampled points, with more available in numbered fields.

![Logiklabb in curve-only mode. A ring of projected stars surrounds the centre of the view. Point 97 is selected and its coordinates are visible.](docs/LOGIKLABB-194-kurvan.png)

### Optional world data

The default installation uses the bundled survey atlas, regional roads, plant geometry and model data. Detailed observation archives and map tiles are separate downloads. Without those files, some areas have less detail and some measurements are unavailable. The [game guide](GAME.md) includes examples recorded with the full local data.

Choose a layer in the **[data guide and build commands](tools/world/SURVEY-CREDITS.md#optional-data-for-desktop-194)**. The source databases include [HydroLAKES](https://www.hydrosheds.org/products/hydrolakes) and [HydroATLAS](https://www.hydrosheds.org/hydroatlas) for inland water, [NOAA GHCNh](https://registry.opendata.aws/noaa-ghcnh/) and [GFS](https://registry.opendata.aws/noaa-gfs-bdp-pds/) for weather, [Overture Maps](https://docs.overturemaps.org/examples/overture-tiles/) for local geometry, [Copernicus land cover](https://zenodo.org/records/3939050) for vegetation and [Edenhofer et al.](https://zenodo.org/records/10658339) for interstellar dust. Run only the builders you need from the repository root. They convert source data into local files in `qml/components/engine/`. Restart Desktop to use them.

## Patch notes · 2026-12-21 · Desktop 193

[Change scale in the 3D view](GAME.md#skala-i-bildfönstret) and zoom the minimap independently. Try lifting a grain or a scoop of sand on the beach, inspect a plant and its leaf structure, or explore the curve as a field of selectable stars. The controls and atlas use the compass palette.

## Patch notes · 2026-12-20 · Desktop 192

[Explore Hyperspace](GAME.md) with `@zoom nätet`, follow Gaia and weather across scales and compare six learning domains with `@hyperspace överlapp`.

## Patch notes · 2026-12-20 · Desktop 191

[Try the beach experiments](GAME.md) with `@brasa` and `@tryck`. Fuel, moisture and oxygen drive the fire. Follow clouds from the shore into orbit, dig in sediment, compare waves at different scales and explore geological maps. The atlas now includes 456 moons. Use `@månar` to choose one or `@solstorm` to watch a modelled solar eruption.

## Patch notes · 2026-12-19 · Desktop 190

[Follow heat from seawater into clouds](GAME.md) with `@yta jorden` and `@hav`. Compare currents, tides and light through water, inspect field energy with `@plasma` and try molecular dynamics with `@bindningar`. Orion A now computes gas pressure from local heating and prepares its volume in the background.

## Patch notes · 2026-12-19 · Desktop 189

[Explore planetary surfaces and stellar plasma](GAME.md) in Logiklabb. Try `@jorden tokyo`, `@yta månen`, `@solfläck`, `@plasma`, `@hh30` and `@sgr` for modelled cities, terrain, convection, outflows and gravitational lensing.

## Patch notes · 2026-12-19 · Desktop 188

[Fly around Orion A](GAME.md) with `@orion a`, `@orionsida` and `@orionbak`. The filament and OMC-2 share one volume with a local gravity and gas pressure model. Use `@gasdata` to see which positions are estimated.

## Patch notes · 2026-12-19 · Desktop 187

[Fly around a coastal cloud in Logiklabb](GAME.md) with `@moln` and `@molnkant`. Switch from `@dag` to `@skymning` to see shafts of sunlight. Distance-aware sampling reduces banding in clouds, smoke and cosmic dust. Try `@orion a` for a view through the gas.

## Patch notes · 2026-12-19 · Desktop 186

[Fly through Orion A in Logiklabb](GAME.md) and explore 33,545 young model stars, circumstellar dust, stellar coronae and light bending near black holes. Try `@orionfilament`, `@gasdata` and `@sgr`.

## Patch notes · 2026-12-19 · Desktop 185

[Fly through Orion A in Logiklabb](GAME.md) with volumetric dust, directional scattering and optional 4K rendering. Try `@orion a`, then `@4k` or `@720p`.

## Patch notes · 2026-12-19 · Desktop 184

[Explore DESI DR1 in Logiklabb](GAME.md) with 173,224 individual DESI links and 20,241,899 positions modelled within observed cells. Try `@sök DR1`.

## Patch notes · 2026-12-18 · Desktop 183

[Space flight](GAME.md) keeps the selected throttle when you release Shift. Hold Alt for fine control. Atlas loading and star fields now reuse memory.

## Patch notes · 2026-12-18 · Desktop 182

[Space flight](GAME.md) now reads the local star catalogue in the game window. Preview a target at rest, hold Shift to accelerate over 3.5 seconds and release it for fine control.

## Patch notes · 2026-12-18 · Desktop 181

[Fly through the outer survey field](docs/LOGIKLABB-181-styrning.jpg) with W + Shift. The broom keeps following a light after you release the right mouse button.

## Patch notes · 2026-12-18 · Desktop 180

Hold the right mouse button and W + Shift to follow a light at the [edge of the survey](docs/LOGIKLABB-180-flygning.jpg) into its host galaxy and down to a star. S backs away from the surface.

## Patch notes · 2026-12-18 · Desktop 179

[Fly from the survey cones to a star](docs/LOGIKLABB-179-atlas.jpg) with `@nätet`, click and W + Shift. Explore 514,469 LGGS sources and a separate model with 10²⁴ stellar addresses.

## Patch notes · 2026-12-18 · Desktop 178

[Race at 400 km above Earth](docs/LOGIKLABB-178-racer.jpg) with `@omloppsbana`, P and W + Shift. Reach 12,000 km/h in 30 seconds, explore 66 moons and [watch the sky adapt as the Sun leaves the frame](docs/LOGIKLABB-178-ljus.jpg).

## Patch notes · 2026-12-18 · Desktop 177

[Fly from the cosmic web into a galaxy and up to a star](docs/LOGIKLABB-177.md) with the forward key. Modelled members are labelled in the sky search.

## Patch notes · 2026-12-18 · Desktop 176

Fly from `@nätet` to a catalogued star, explore `@pelarna` with `@filter` and compare [21 views and data sources](docs/LOGIKLABB-176.md).

## Patch notes · 2026-12-17 · Desktop 175

Fly from `@orions bälte` toward Alnilam with **Shift + Up**. [Star positions](GAME.md#från-jorden-till-orions-bälte) now match across sky views and close passes, including both stars of Zeta Reticuli.

## Patch notes · 2026-12-17 · Desktop 174

Residents now share Merlin’s rig across 72 outfits. [Six in-game views](docs/LOGIKLABB-174.md) show the new faces, wildlife, foliage, stonework and sand.

## Patch notes · 2026-12-17 · Desktop 173

Merlin now uses a shared eleven-joint mesh with animated eyelids, a seated grip, two detail levels and [ambient occlusion baked in Blender Cycles](docs/LOGIKLABB-173.md).

## Patch notes · 2026-12-17 · Desktop 172

[Logiklabb](docs/LOGIKLABB-172.md) fixes see-through carts and buildings, refines the wizard and priest, and lets the rider turn and tilt in space.

## Patch notes · 2026-12-17 · Desktop 171

[Logiklabb](docs/LOGIKLABB-171.md) refines nearby characters and market details, simplifies distant shadows and reduces stalls during fifth-layer training.

## Patch notes · 2026-12-17 · Desktop 170

- Logiklabb recovers from late worker replies, animates image-based figures, keeps riders visible in space and fixes offshore sailing. See [controls](GAME.md) and [local tests](docs/LOGIKLABB-170.md).

## Patch notes · 2026-12-17 · Desktop 169

- Logiklabb adds third-person travel, fleets, six optional societies, model-assisted job suggestions and linked stories from Camelot to Atlantis. See [controls](GAME.md) and [local tests](docs/LOGIKLABB-169.md).

## Patch notes · 2026-12-17 · Desktop 168

- Explore a 6,371 km radius home world with shared weather, layered vegetation and local flow in the lagoon. Gas rendering now follows visible volumes during flight.
- Meet a walker or the wolf with **E**. **V** switches the wolf's route. **B** and **N** step the scene clock. The lab tests 15 motion predictions and saves improvements in the model.
- [See the controls, measurements and limits of rewind](docs/LOGIKLABB-168.md).

## Patch notes · 2026-12-17 · Desktop 167

- Type `@varg` for the wolf on the forest trail. The wolf uses animated 3D Gaussians built from eight generated views.
- Watch a passing rain bank change the daylight on the ground and in the mist. Visit `@strand` for drifting campfire smoke.
- Rain haze uses a smaller buffer with depth-aware edges. The camera skips off-screen vegetation while preserving shadows and reflections.
- [See the reconstruction method, controls and measured limits](docs/LOGIKLABB-167.md).

## Patch notes · 2026-12-17 · Desktop 166

- Follow light reflected by nearby surfaces in `@rom` and `@skog`. The renderer traces one diffuse bounce using depth from both the camera and the sun.
- Compare firelight at `@strand` with the highlights at `@druvor`. On compatible GPUs, the HDR pass uses multi-scale bloom, autofocus and a short camera shutter.
- Walk along the new paving and through denser ground cover. Quiet water cells now need less work when the simulation catches up.
- [Check the lighting tests, scene timings and limits](docs/LOGIKLABB-166.md).

## Patch notes · 2026-12-17 · Desktop 165

- Inspect individual grapes and beads of dew in `@druvor`. On compatible GPUs, the lighting pass keeps bright reflections in HDR until display mapping.
- Watch the spray at `@delfin` and wet sand at `@strand`. Try `@regn`, `@dimma` and `@klart` from the same viewpoint.
- Type `@rymd` to explore the Solar System and selected deep-sky destinations. Compare microwave, infrared and near-UV survey maps with `@cmb`, `@ir` and `@uv`. Return with `@synligt`.
- [Read about the source data, attribution, approximations and checks](docs/LOGIKLABB-165.md).

## Patch notes · 2026-12-16 · Desktop 164

- Enter `@skog` and look down to see the new forest floor. Ferns, curved grass and image-coloured Gaussian splats sit on the terrain. Watch sunlight catch the fur of a nearby wolf.
- Fly through `@fjord` to see mist between the slopes. Visit `@rom` for bronze balances, linen awnings and woven fruit baskets.
- The renderer now estimates contact shadows and nearby reflected colour from depth. Selected models also store baked sky visibility. The beach uses new sand and granite samples.

[Six views rendered in GG](docs/gg-logiklabb-material-164.jpg) · [Method, sources and limitations](knowledge/research/aquarius-project-audit-2026-12-04.md)

## Patch notes · 2026-12-16 · Desktop 163

- Walk around two photo captures with `@snäcka` and `@växt`. The marble bust in `@byst` uses Gaussian splats converted from a mesh.
- Visit the forum in `@rom` and watch wolves, roe deer and birds in `@skog`. Nearby animals have a moving layer of fine fibres. Distant trees keep their crowns above the former cutoff.
- Offshore waves no longer leave a regular grid of white foam. A shared 3D texture adds detail to the ocean and materials on land.

The three static objects come from [Marcel Padilla’s Gaussian Splat Objects Dataset](https://github.com/marcelpadilla/splats) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Credits, modifications and visual review](knowledge/research/aquarius-project-audit-2026-12-04.md).

## Patch notes · 2026-12-16 · Desktop 162

- **Planet.** Terrain gains detail as you approach. Enter `@biomer` to
  visit forests, polar ice, fields, vineyards and ancient landmarks.
  Watch birds scatter as a hawk approaches.
- **Underwater.** Dive with Ctrl and swim with WASD. Space brings you
  back up. The seabed stops your descent. Try `@stim` for the large
  school in the lagoon or `@fjord` for a smaller one.
- **Island scenes.** Enter `@strand` to explore five inner islands, two
  lighthouse reefs and ten outer islands. Try `@skymning` by the campfire.
  The sky and its reflection share a 3D cloud field. Moving wildlife and
  floating objects leave wakes.
- **Views and controls.** The 3D model fills the workbench. The preview
  follows the enlarged scene, including the camera and lighting. Both use
  the same 1280 × 720 renderer. Frame rate varies with hardware and load.
- **Local learning.** Choose Aquarius, Qwen4 and ChatGPT examples under
  **Lär modellen**. GG tests changes to coastal paths and saves accepted
  adjustments with the model. The current shoreline stays fixed as you walk.

[Read the setup instructions, controls and test results for patches 144–164](docs/PATCH-NOTES-2026-12-16.md).

## Patch notes · 2026-12-16 · Desktop 160

- **Island scenes.** Enter `@strand` to explore five inner islands, two
  lighthouse reefs and ten outer islands. Try `@skymning` by the campfire.
  The sky and its reflection share a 3D cloud field. Moving wildlife and
  floating objects leave wakes.
- **Views and controls.** The 3D model fills the workbench. The preview
  follows the enlarged scene, including the camera and lighting. Both use
  the same 1280 × 720 renderer. Frame rate varies with hardware and load.
- **Local learning.** Choose Aquarius, Qwen4 and ChatGPT examples under
  **Lär modellen**. GG tests changes to coastal paths and saves accepted
  adjustments with the model. The current shoreline stays fixed as you walk.

[Read the setup instructions, controls and test results for patches 144–160](docs/PATCH-NOTES-2026-12-16.md).

## Patch notes · 2026-12-13 · Desktop 143, Logic Lab and offline learning

- Open **GAME ENGINE → LOGIKLABB → 3D RELATIONSMOLN → MODELL** to train
  one geometric model across six subjects. You can add exercises, try a
  prompt or pause and resume from a verified checkpoint. The display
  separates trained parameters from reserved capacity and shows training
  speed, frame delivery and job times separately.
- Two independent switches enable 12 local Qwen4 answers and 102 short
  answers written by ChatGPT. Both are on by default for compatible models.
  Your own coded corrections take priority. Training uses examples, and
  no teacher weights or online model service are required.
- The [local comparison](knowledge/research/aquarius-project-audit-2026-12-04.md)
  retained one update in 1,344 targeted trials with each configuration.
  Both scored 0 exact answers on the 24 separate questions. The trial
  showed no improvement in exact answers.
- The geometric guest can run, pause and resume in the same workspace.
  The optional Doom shareware data is separate. On Windows, run
  `python tools/build_geometric_doom.py --asset-only --install-shareware`
  in the desktop environment to install it. No game data is fetched at startup.
- Data Vault gains source-linked study material, OCR and collection checks.
  The [Firefox export](knowledge/firefox-research-export.md) and
  [research tools](knowledge/research-experiments.md) keep source references
  available for review.
- Shared terminal updates cover offline setup reviews, JSON help and
  receipt polling on an owned node. The [standalone CLI](https://github.com/GoldGoblins/GG-CLI)
  uses the same text filter without loading the desktop research tools.

## Patch notes · 2026-11-28 · Portable DAGoblin proofs and payment work windows

- Account and receipt lookups can pin the same certificate across nodes.
  Exported proofs carry the required verified committee transitions when
  available. GG-CLI can verify an account proof offline against an independently
  trusted network pin and the requested address.
- Inclusion analysis accepts signed SDK pages exported against a common end
  certificate. Adjacent pages can share an identical boundary block without
  counting its payments twice.
- Mining and work renewal check the current submission budget before hashing
  when even the smallest valid submission would exceed it. Queue status
  identifies the waiting payment without marking it as executed.

## Patch notes · 2026-11-28 · DAGoblin queued payments and SDK history

- Desktop can review a queued signed payment when an inactive Light relay
  inbox for another sender shares the producer. Active work and signing
  reservations still take priority.
- In GG-CLI, open **Betalningar / kvitton** and press `g` to review the exact
  signed payment at the front of the queue. Submission still requires
  confirmation, and receipts refer to the original transaction ID.
- The inclusion analyzer uses signed SDK header windows to distinguish
  certified heights with no payments from gaps in the observed history.

## Patch notes · 2026-11-28 · DAGoblin payment queue and work windows

- A validator can recheck an unavailable epoch predecessor at the same
  certified height. Work still depends on verified certificate context.
- New multi-payment batches use the verified work window when selecting
  their size for local and pool production. This reduces work started too
  close to an epoch change.
- Desktop can review one exact queued signed payment in the existing
  payment dialog. Sending requires confirmation and keeps the wallet
  signature. If the submission response is missing, the payment stays
  unresolved for receipt lookup.

## Patch notes · 2026-11-28 · DAGoblin, wallet and Data Vault

**DAGoblin TESTNET.** Desktop and GG-CLI share the payment, proof and receipt
runtime. The patch adds certified network and account recovery improvements,
configurable CPU/GPU mining, and better reporting of producer waits and
payment inclusion. Retained signed originals keep their identity through
reconciliation. A new wallet payment can use a configured signed relay when
local producers are busy. Confirmation uses the connection that was reviewed.

**Wallet and network.** GGScan and per-asset wallet history surface verified
payments and receipts. The network dashboard can reuse an incrementally
maintained, verified GG turnover total. Recovery views show measured work
when the engine has a known total.

**Desktop.** Data Vault browses the application's original folders and can link
an existing Obsidian vault. Open text in CODE to edit the original. This
update also includes startup, chat restoration and Crypto view fixes.

This is a source update for the existing test network. Continuous two-minute
payment throughput and acceptance on separate physical devices remain open.
Run `git pull` in GG-W and restart the app to load the patch.

## Patch notes · 2026-10-29 · complete desktop, network and CLI update

This update includes the complete distributable source delta since the latest
published GG-W patch of October 26. It retains the released MEDIA/KNOWLEDGE work
alongside the shared CRYPTO/wallet/marketplace,
local EVM and certified-ledger labs, real DAG history and priority Stop, shared
64-colour controls, the MODEL LIMIT/reset meter, and Windows/Linux/Termux headless
installation sources. Read the [complete patch notes](docs/PATCH-NOTES-2026-10-29.txt)
for behavior, verification boundaries and the three-device LAN procedure.

Private LAN pairing exchanges signed public invitations and uses two own producer
keys per peer. Optional GG-LAN(TEST) transfers use each peer's own signer and
coordinator-ordered receipts, with a bounded ring test and shared-state checks.
Physical Windows/Linux/Termux token-circle validation remains
pending; local test processes are not reported as physical devices. Public/mainnet
readiness, canonical DAG finality, PQC and a guaranteed universal frame rate are
not claimed. A source update contains no credentials, private sessions or wallets.

Use `git pull` in the Windows checkout, then restart the whole application.
RELOAD alone does not load the changed Python backend.

## Patch notes · 2026-10-26 · MEDIA languages, source controls and next episode

MEDIA now lets you choose which languages and media types to find, inspect
broken sources, and move through the playing list without selecting each row.

- **Language filters** show full language names, with Swedish and English as
  the default selection. Browsing and discovery have separate saved language
  choices. Missing tags are investigated using provider metadata, explicit
  audio labels and HLS audio-language tags. Unresolved entries remain stored
  for further checking; an English-looking title alone is not treated as proof
  of spoken language.
- **Sökfilter** selects one, several or all media types: channels, films,
  series, music, radio, completed downloads and games. Search and **UTÖKA** use
  that selection independently of the open tab. Results appear in their
  corresponding tabs, and the discovery counter reflects the selected scope.
- Each title has a small **diagnose** button and **remove** button. Diagnosis
  checks the chosen link and up to three alternatives for the same title.
  Removal is reversible and survives rediscovery. The icons stay faint until
  hovered or focused, leaving titles easy to scan.
- **Källkontroll** starts, pauses and resumes checks of the saved library
  without searching for new material. A fresh cycle can recheck previously
  healthy sources. It follows the selected languages and media types, shares
  the bounded background worker with UTÖKA, and preserves progress when paused.
  Each start remains limited to five minutes and 240 source-check jobs.
- **Previous / Next** above Källkontroll follows the playing list across loaded
  page boundaries, including episodes, films, tracks and channels. Browsing
  elsewhere does not replace that queue, and reaching its end stops playback.
- **Auto nästa** is a saved, opt-in setting for series episodes. It advances
  after an episode finishes, uses numeric episode order and respects a chosen
  season. It does not advance on a playback error, an early end signal or a
  pause, and duplicate end signals cannot start another episode twice.
- MEDIA service definitions load with the backend behind the startup screen,
  keeping their first import out of the interactive status request. Catalogue
  reads and source work continue to run on workers.

Verification covers 238 MEDIA tests, including the production QML controls,
language and media-type routing, pause/resume, playback order and a 50,000-row
library. Release packaging and relocation checks are recorded in
`WINDOWS-PORT.json`. Source checks indicate current reachability; they do not
guarantee complete playback, permanent availability or a spoken language when
no reliable language metadata exists. Games are checked as resources, not by
running them. Personal libraries, removal history and audit state stay local.

Update with `git pull` in GG-W, then close and restart the entire desktop.
RELOAD alone does not replace the Python backend. Select the desired languages
and media types in Sökfilter before searching or enabling UTÖKA; use
Källkontroll to check what is already saved.

## Patch notes · 2026-10-26 · MEDIA playback, radio and local music

This follow-up patch keeps MEDIA responsive while restoring immediate access
to radio and local music. It updates the source-check policy from the earlier
MEDIA patch: browsing no longer requires a decoded playback sample.

- Channel clicks retain the selected row and scroll position. Background
  additions wait while a scrolled list is being browsed; withdrawing a broken
  source preserves the nearest surviving row and accepts the new cursor before
  loading the next block.
- **UTÖKA · AV/PÅ**, above Search, starts or pauses catalogue discovery and
  source checks. Progress separates discovered candidates from newly checked
  films, series and episodes. Each start is limited to five minutes, two check
  workers and 240 check jobs; another start resumes the saved queue. Opening
  MEDIA starts no bulk work. Closing the app cancels work owned by the app.
- Fullscreen video has a compact, hover-revealed timeline and shared volume
  control. The fixed control rectangle adds a 10-pixel buffer around its
  handles, remains visible during dragging and supports paused seeking and
  seeking to zero. Live streams retain volume control; seeking requires a
  seekable source. Escape and the existing fullscreen button both exit.
- RADIO shows presets and last-good station metadata immediately, without
  fetching every station when the tab opens. MUSIC scans the configured local
  library roots without the former depth/count truncation, caches artist,
  title and album tags, and clearly marks local tracks. Artist selection,
  alphabetical title filtering and search work together; separate files with
  the same title remain separate tracks. Online entries remain distinct.
- Fast file and bounded HTTP/HLS checks replace mandatory pre-play decoding
  across MEDIA. Definite broken responses are temporarily withdrawn until
  retry; inconclusive responses keep the entry visible and let the actual
  player try. Availability labels distinguish metadata, quick reachability
  and decoded playback. FFmpeg/ffprobe remain optional for deep diagnostics.

Verification covers 1,500-track artist browsing, 50,000 catalogue rows,
selection/scroll stability, the background switch, quick source checks and
real Qt fullscreen seek/volume. Results are recorded in `WINDOWS-PORT.json`.
Quick reachability does not guarantee codec compatibility or permanent source
availability. The video area, Utilities, EQ and reactive audio sources remain
unchanged. Private libraries, sessions, credentials and audit state are not
distributed.

Update with `git pull` in GG-W, then close and restart the entire desktop.
RELOAD alone does not replace the Python backend. Local music and saved radio
metadata are browseable immediately; use UTÖKA when you want background work.

## Patch notes · 2026-10-26 · MEDIA library, smooth browsing and KNOWLEDGE

This patch contains the complete distributable source delta since the previous
GG-W patch, checked against the three latest saved sessions and current GitHub
sources.

- MEDIA brings channels, films, series, music, radio and completed FETCH files
  into the same browsing flow. Combine A–Ö, title, category and language filters;
  series open numerically ordered seasons and episodes in the existing list.
- Large libraries use a local index and continuous 80-row chunks, with 80–160
  rows prefetched ahead. Opening a series replaces recycled rows immediately.
  Back preserves selection and scroll position; catalogue additions do not shift
  a list being browsed. The loading regression exercises 50,000 items without
  database scans, source requests or decoder probes on the GUI thread.
- Source checks require matching provider/file metadata and actual decoded
  samples. VOD gets a larger bounded probe; public stream headers and supported
  HLS formats reach the real player. A failed source is withdrawn, with up to
  three already checked alternatives available for the same title. Corrected
  encoding grouping keeps separate episodes from a shared torrent/ZIP origin.
- Swedish and US nostalgia bundles add provider-file metadata for 37 films and
  33 series groups from 1980–2009, alongside the existing catalogue. These are
  candidates until checked on each installation. Counts represent checked titles,
  not a large inventory of unchecked links. Availability depends on the source,
  region and network; a decoded sample does not establish whole-programme or
  permanent availability.
- New installations build their own checked library from the public bundles.
  While MEDIA is visible, the first check runs on workers for at most five
  minutes and 240 jobs, with two check workers. Hiding MEDIA or closing the app
  cancels its work. Refresh can continue that initial check; existing manual or
  stopped audits remain under their original control. FFmpeg and ffprobe are
  required for source validation; missing tools produce an installation notice.
- Utilities playback position, pause and seek follow the actual decoder clock.
  The video area, EQ and reactive audio rendering retain their existing layout
  and appearance. Completed local FETCH files use the same player; no new
  torrent client or automatic third-party installation is included.
- KNOWLEDGE imports local PDFs, text and images, searches pages and opens the
  original source. Cached raster explorations support zoom, pan and clickable
  source citations; changed sources are marked for review. The bundled cell
  demonstration works without personal documents. Optional teaching views use
  each user's own learning bundles.
- Motor menus consistently offer GROK TUI, GPTUI and FLOW TUI, with small frame
  label and close-control refinements.

Verification covers the source-check pipeline, real local Qt playback/seek,
first-install validation, continuous QML lists, the 50,000-item loading fixture,
50 KNOWLEDGE tests and a fresh isolated Windows desktop start. Release check
results are recorded in `WINDOWS-PORT.json`. Public services are not guaranteed
by offline fixtures. No private sessions, audit databases, documents, generated
personal illustrations, credentials or workstation settings are distributed.

Update with `git pull` in GG-W, then close and restart the entire desktop.
RELOAD alone does not replace the Python backend. Install FFmpeg, including
ffprobe, if MEDIA reports missing tools, then choose Refresh in MEDIA. The first
source checks populate the local list progressively; another computer's checked
catalogue is not copied.

## Patch notes · 2026-10-25 · CRYPTO, background telemetry and live-eyes

This patch includes the complete distributable source delta since the previous
GG-W patch, checked against the three latest saved sessions and current GitHub
sources. It ships the final implementations described below.

- CRYPTO, the wallet menu and status rail share a bounded asynchronous lane.
  Network requests and large serialization stay outside the GUI thread. Chart
  refreshes discard superseded results, preserve extrema and expose stale/error
  states. Account, signer, atomic-state and LAB process ownership checks recover
  without erasing existing ledgers or silently substituting zero balances.
- PUMP adds mint/curve/PumpSwap inspection, Token-2022 risk flags, exact wallet-net
  quotes, dynamic fee/slippage bounds and six hypothetical stress scenarios.
  Bounded unsigned RPC simulation is separate from an isolated paper ledger with
  exact units, atomic saves and one-use observations. It never signs or broadcasts
  mainnet transactions. Unsupported layouts/routes/extensions fail explicitly.
  Factory research adds historical block-bootstrap uncertainty and executable
  prefix checks after freezing strategy selection and its held-out result.
- CRYPTO, wallet and rail follow the existing gray Obsidian/Ledger theme: light
  frame legends, monospace labels, neutral controls and small data accents.
  Holdings search/sort, token-to-Pump inspection, keyboard actions, narrow layouts
  and scrollable reports use the shared native UI without a new package stack.
- Desktop shutdown stops owned timers and resources, with a 15-second fallback
  for a process stuck after an accepted close. Terminal output permits one
  expanded snapshot in flight and bounds unread GUI delivery without dropping
  UTF-8 or the final child output. Idle chat retirement keeps shared services.
- Real telemetry, lamps and active audio meters keep updating while GG is
  unfocused, covered or minimized. Hidden/unchanged canvases avoid redundant
  paints, silent audio skips FFT work and editor position follows text/cursor
  events. Background data production is independent of painting.
- Windows probes have separate bounded sampling intervals and valid baselines.
  TMOG retains its original approximately 60 Hz display timer, curve geometry,
  history axis and damped motion. CPU/core plots reuse the existing disk/network
  spring; its equations and constants remain unchanged. Numeric labels show
  current measurements, preserve valid zero and show `--` for failed/stale data.
  Compact core legends, MHz/watt precision and process/sensor labels are corrected.
- The shared ÖGON indicator follows real Windows CLI/worker activity: FÅNGAR,
  VIDEO, a three-second NYSS cue or FEL. Metadata uses a bounded RAM-only channel;
  images retain RAM/stdout transport. Stop cancels owned work and late replies
  cannot relight the indicator. Completed observations do not claim current fps.

Research and implementation details: [CRYPTO runtime](docs/CRYPTO-RESEARCH-2026-10-24.txt),
[Pump and research](docs/CRYPTO-PUMP-AND-RESEARCH-2026-10-25.txt),
[Ledger design](docs/CRYPTO-LEDGER-DESIGN-2026-10-25.txt),
[memory and background activity](docs/DESKTOP-MEMORY-AND-BACKGROUND-2026-10-25.txt),
[TMOG sampling and labels](docs/DESKTOP-LOAD-DIAGNOSIS-2026-10-25.txt) and
[live-eyes](docs/LIVE-EYES-INDICATOR-2026-10-25.txt).

Verification uses isolated offline crypto/state/signing fixtures, real QML
controls, shutdown/backpressure and telemetry regressions, Windows shared-memory
activity tests and fresh full desktop startup. Screen observation/progress/stop
were exercised with real capture; video tests use mocked media. Exact release
check results are recorded in `WINDOWS-PORT.json`. Tests establish the stated
behaviors, not flawless timing on every computer or live trading correctness.
The optional local Solana validator remains unverified; no new framework or
vendor runtime is bundled. No private sessions, workstation inventories, captures,
credentials, personal assets or per-computer settings are published.

Update with `git pull` in GG-W, then close and restart the entire desktop.
RELOAD alone does not replace the Python backend or persistent window components.

## Patch notes · 2026-10-24 · verified native Windows SITE runtimes

SITE can use verified per-user PHP 8.5.12 x64 NTS and MariaDB 12.3.3 LTS from
their official ZIP distributions. The installer checks pinned archive digests,
installed files and the managed PHP configuration before launching tools. It
does not register a service or change the system PATH. Interrupted setup can
resume by rechecking already-published vendor files.

```powershell
.\.venv-windows\Scripts\python.exe -B tools\install_site_runtime.py
.\.venv-windows\Scripts\python.exe -B tools\verify_site_runtime.py
```

Managed PHP loads an explicit configuration and an empty additional-INI
directory, with mysqli and the bundled SITE image/text/archive extensions.
PHP2Shell's corrected soft/hard memory limits are configured and checked.
SITE preview processes receive a restricted environment, and the health panel
includes configuration identity when deciding whether a restart is needed.
Plain PHP/HTML previews do not require a WordPress database configuration.

A new local database is initialized offline before opening its loopback port.
Its administrator secret is stored in the current user's Windows Credential
Manager and passed to clients only in memory. Existing unmarked databases are
not reset or silently migrated. Server reuse checks the real process/listener;
app shutdown stops only a database child that instance started.
Imports require a separate application account and schema, preserve the vault
administrator, and synchronize the configured application password on reimport.

Real isolated tests cover native initialization, authenticated mysqli readback,
custom WordPress table prefixes, URL postconditions, cancellation, failed import
and retry, persistence across restart, and graceful shutdown. The synthetic
PHP/database page was also verified through the visible GG WEB tab. This proof
does not inspect or change an imported user's website or a hosting provider.
Restart the entire desktop after updating the Python backend.

## Patch notes · 2026-10-23 · imports, web actions and failure recovery

**SITE.** File imports stage and validate a replacement before switching the
active site, with recovery bookkeeping, decoded-content budgets and cancellation.
Background import jobs keep the interface responsive. Database imports stream
their input, check the configured WordPress table prefix and local URL rewrite,
and report partial completion when a later step fails. PHP health identifies the
selected local runtime and distinguishes upstream version evidence from an
unverified vendor backport or a running preview that needs restarting.
Automatic config updates accept supported literal WordPress settings and the
canonical bootstrap. Dynamic, conditional or ambiguous database bindings require
manual review; they are never executed or silently rewritten by the importer.

**WEB.** One operator click uses one activation path. Pending scripts, pointer
actions and captures are tied to their operation and document. Command claims,
expiry and matching results prevent stale completion from clearing a newer
operation; interrupted effects are not automatically replayed after restart.

**RESEARCH.** A finding's source, evidence, optional method and bounded redacted
report snapshot commit together. Shape checks are labelled `STRUCTURE_CHECKED`;
only a passing fixture test bound to the unchanged method can confer
`FIXTURE_TESTED`. Legacy or caller-supplied verification flags do not establish
test evidence. The reference workflows include an original interrupted-state
review method inspired by the published PHP2Shell research.
Evidence cards can reopen their saved report after the temporary analysis cache
or job history has expired, without claiming that the current source was retested.

The built-in PHP source reviewer inventories declarations, lexical call
references and input/shared-state/error API locations without executing PHP.
Select a `.php` file with `analyze`, `function`, `search` or `xrefs`; use
`php_analyze` for a PHP project directory. The same operations are available
through `gg-research.cmd`. This bounded lexical inventory does not resolve
framework routing or dynamic dispatch and does not establish vulnerabilities.
Configuration, hidden and vendor files are omitted from project snapshots.

**Assets.** An internal decoder panic retires its process. Texture admission
checks decoded dimensions and memory before pixel allocation. Blender UV output
is validated before publication, preserves the previous scene on failure and
uses the platform's installed Blender. Recovery checks use synthetic assets;
private authored game fixtures remain installation-specific.
Windows FFmpeg audio streams also use the installed decoder with native process
limits; stopping a stream waits for its child processes to release their inputs.

Restart the whole desktop after updating; workspace reload does not replace
the running Python backend. These local changes do not update remote PHP
servers or verify a hosting provider's installed patch status.

## Patch notes · 2026-10-12 · GG AI Desktop updates since 2026-09-24

**Chat and desktop.** Shared GROK TUI, GPTUI and FLOW TUI sessions now have
updated history handling, context compilation and input behavior. The desktop
also includes settings, workspace controls and task-scoped operator updates.
The startup launcher paints the desktop before loading the Python backend.

**RESEARCH.** Research, the QIP/WASM lab and GAMES share one workspace with
supervised jobs and retained working state. The tools add asset discovery,
dependency tracking, bounded collection batches, source context, candidate
verification, route editing, rig trials and scene profiling. GPT, Grok,
command-line tools and Blender use the same workflows.

**OSINT.** The globe adds optional terrain and buildings, progressive feed
loading and Swedish news. Navigation adds own-position accuracy, FOLLOW and
route guidance. Optional nearby-radio information uses existing local
NetworkManager/BlueZ caches with visible freshness information.

**GAME ENGINE.** The engine workspace updates its shared renderer, camera,
input and traversal handling, bounded asset import and dependency validation.
Native world and presentation adapters, Lua/UI integration and inspection tools
extend the engine's existing simulation and rendering interfaces.

**CRYPTO.** The crypto workspace adds portfolio views, paper-bot improvements,
strategy and indicator updates, and stronger handling of unreliable inputs.

**EXT and tools.** Blender integration and shared authoring/analysis helpers
are updated. Live visual observation is available through the desktop tools.

Update with `git pull` and restart GG AI Desktop to load the new backend.


## Patch notes · 2026-10-10 · local asset workflow improvements

The [implemented priorities and verification](docs/local-asset-improvements-2026-10-10/REPORT.txt)
extend the earlier corpus study. The editor and runtime now use one local
resource policy for shared buffers; editor metadata/image caches also observe
external buffer/image changes. Scout reads bounded OBJ topology, DAE skin and
id/name/sid aliases, SMD pose samples and checked GGFLORA1 vertices/indices.
Document, buffer, image and material-library identities form a dependency graph;
annotations bind to that complete identity. Incomplete references stay visible
as incomplete, and changed dependencies exclude stale matches.

The app's catalog contains 25,930 entries from 24 collections, built in 225
bounded batches. Twelve oversized authoring files, nine incomplete reference
models and one unreadable existing image are explicitly reported. Source
stamps stayed unchanged. A keyed FTS row mapping avoids scanning the entire
catalog for each update; refreshing all search rows took about 2.3 seconds in the
recorded run. Collections commit only after all batches and source checks pass.

RESEARCH → GAMES adds collection planning, batch continuation/discard, dependency
links, **Rig trial** and **Scene profile**. Rig trial creates a separate GLB
with explicit caller FPS/basis, preserved corner normals/UVs/material groups,
raw weights and coincident faces. Qwark matched 92 joint aliases and retained
3,190 triangles across bind/first/middle/last Blender samples. Helga's two
inconsistent bind matrices produce a diagnostic failure before conversion.
Neither name matching nor a successful preview automatically retargets a GG rig.

Scene profile prepares an admitted model/LOD plan; **MEASURE QT** runs a finite
separate View3D window through the supervised worker. A three-model OpenGL
sample measured 16 draw calls in FULL, 11 in VISIBILITY, and 16 in LOD. GPU
timing was unavailable and remains explicit; source triangle/material counts
are kept separate from measured counters. Original native readers, animation
clocks and game-reference files retain their existing behavior and bytes.

```bash
python3 gg-game-workflows scout-collections qml/assets
python3 gg-game-workflows scout-search rigg --game 'GG local library' --kind model
python3 gg-game-workflows scout-batch qml/assets/authored/flora --game GG
python3 gg-game-workflows asset-profile qml/assets/authored/characters/gg-crew-briarstride-articulated.glb --lod qml/assets/authored/characters/gg-crew-briarstride-compact.glb
```

Batch results carry a continuation cursor for the next CLI call; GAMES retains
it internally. A collection plan specifies recursive/shallow and hash-partition
parameters for large flat directories. Rig trials require `--fps` and `--basis`;
neither is guessed from an undeclared SMD. The Blender reviewer is
`tools/blender/verify_game_rig_trial.py`; scene plans also run with
`tools/research/profile_game_asset_scene.py`. Updated desktop sources must be
loaded for the new controls; the command line works immediately.

## Patch notes · 2026-10-10 · game independent asset and analysis workflows

RESEARCH → GAMES now shares four workflows between the desktop, GPT/Grok tools
and Blender: discover assets, assemble function context, review a candidate,
and author routes. The original requirement is to reuse the working steps across
PS2, RenderWare, WoW, Jak, Ratchet, Vexx, Sly and other games. A game label records
provenance; the file format and its version select the reader.

These are GG implementations of the workflows reviewed in
[GTA Scout](https://github.com/Dryxio/gta-scout),
[Ghidra Bridge](https://github.com/Dryxio/ghidra-bridge),
[Reagent](https://github.com/Dryxio/reagent) and
[GTA Flow](https://github.com/Dryxio/gta-flow).
The upstream packages are not installed or vendored by this change. No game
assets or model weights are bundled. Existing GG Ghidra jobs, GgEngine readers,
asset validation and Blender authoring remain the integration points.

| Workflow | Implemented behavior | Practical scope |
| --- | --- | --- |
| Scout | Incremental SQLite/FTS5 catalog, Swedish/English lexical hints, game/kind filters, source-bound annotations, stale-file exclusion, distinct duplicate locations, pixel contact sheets | Metadata and evidence retrieval; semantic embeddings and automatic model rendering are not installed |
| Function context | Reuses completed local function/decompile/xref jobs; accepts exact-name/address offline JSON exports; carries available dependencies, types, P-code, CFG and assembly | Address spaces and 64-bit addresses are preserved; imported exports retain unverified provenance |
| Candidate review | Stores a separate candidate packet, checks simple source structure and representable integer returns, optionally compiles C11 syntax inside network-isolated bubblewrap | Behavior remains UNKNOWN without an independent test; no automatic source patch or acceptance |
| Route authoring | Stable node/edge/route IDs, explicit units and axes, directed traversal, 3D paths, loops, ping-pong and dwell steps, deterministic compilation and an independent serialized-graph checker | GG world/settlement adapters preserve stop metadata and authoring scale; proprietary game route tables require their own adapter |

The initial format adapters inspect glTF/GLB document metadata, image headers,
RenderWare chunk structure, M2/BLP headers and ELF architecture/entry identity.
The optional WoW reader uses the installed, verified GgEngine implementation for
its supported versions. RenderWare native PS2 geometry/raster plugins, later WoW
variants and title-specific Jak/Ratchet/Vexx/Sly archives are not silently decoded
through a GTA reader. Extracted common-format assets use the same workflow;
unrecognized files remain explicitly opaque. A MIPS ELF header identifies an
architecture, not a verified PS2 runtime.

A [local asset and GgEngine study](docs/local-asset-study-2026-10-10/REPORT.txt)
now measures 25,942 existing asset files, exported rigs and separate animation
resources. Its [geometry comparison](docs/local-asset-study-2026-10-10/mesh-study.png)
and saved evidence identify shared-resource editor rejection, layered faces and
the missing OBJ/DAE/GG mesh catalog metadata. These are measured findings and
priorities; the later implementation above addresses them while the original
study remains a record of the earlier state.

The new surface is available when the desktop loads the updated sources. The
shared command line is usable immediately from the workspace root:

```bash
python3 gg-game-workflows tools
python3 gg-game-workflows scout-index qml/assets/authored/props --game GG
python3 gg-game-workflows scout-search grapple --game GG
python3 gg-game-workflows flow-import qml/assets/authored/world/world-places.json --game GG
python3 gg-game-workflows --help
```

GAMES → Function context can collect the last completed function analysis from
REVERSE. For an offline export, select its function JSON or a bounded export
directory, select the original artifact, and supply the exact name or address.
Function files accept `name`/`full_name`, `address`, `pseudocode`/`decompiled`/
`decompiled_code`/`code`, and optional `callers`, `callees`, `strings`, `globals`,
`types`, `pcode`, `cfg` and `asm` fields. Selection attaches an unbound external
export to the chosen artifact; it does not verify that export's producer.

Use the saved context packet in Candidate review and select one proposed C/C++
function. The optional compiler gate checks C11 syntax only. Its result does not
test linking, game ABI, MIPS/vector-unit behavior or memory effects. Candidate
commands return a nonzero exit code while acceptance is UNKNOWN or REJECTED so
automation cannot treat structural consistency as successful reconstruction.

Generic route files use `gg.game-workflows.flow.v1`, with explicit `coordinates`
(`up` Y/Z, `handedness` right/left, `meters_per_unit`), `nodes`, `edges` and
`routes`. Node positions have three components. Edges name their `from` and `to`
node IDs and can include a polyline, `directed`, `width_m` and an arbitrary agent
label. Widths use world metres; input positions use the declared scale. Left
handed input mirrors X before axis conversion. Crossings never imply junctions.
Coincident activity stops use explicit DWELL transitions; zero-length MOVE
segments are rejected. The checker verifies graph structure and traversal,
not collision or game-engine behavior.

In Blender, [gg_game_workflow_routes.py](tools/blender/gg_game_workflow_routes.py)
imports a flow packet into a new collection of tagged nodes and editable POLY
curves. `export_flow(collection)` previews and validates; `apply=True` saves a
new workflow packet. Renaming an object preserves its ID. Shared endpoint edits
must agree. A changed source requires reimport. GG map export writes a separate
candidate and rejects edits that its 2D map schema cannot preserve. It never
replaces the live map; applying a reviewed candidate uses the established map
authoring/build pipeline.

Workers admit one job at a time, have a 60-second wall limit and retain eight
job records. Each scan is limited to 2,048 files, 256 MiB total and 32 MiB per
file; the catalog holds up to 8,192 occurrences. Oversized files are reported as
skipped. A scan that exceeds its file/byte/time budget preserves the previous
catalog. Evidence packets are limited to 512 files/64 MiB and fail explicitly
when full instead of silently deleting saved evidence. Source bytes are checked
again before retrieval, annotation, context reuse and visual evidence creation.

Validation covers cross-format fixtures, changed files, export ambiguity,
RenderWare length errors, actual GgEngine BLP/M2 decoding, isolated compiler
syntax, independent route-output corruption, real GG map round trips, actual
QML buttons/workers, actual Blender curves and local Ghidra context creation:

```bash
python3 -B -m unittest discover -s tests -p test_game_workflows.py
python3 -B tests/test_game_workflows_ui.py
python3 -B tests/test_game_workflows_engine.py
# Run with the installed Blender executable:
blender --background --factory-startup --python-exit-code 1 --python tests/test_game_workflows_blender.py
```

## Patch notes · 2026-10-01 · own position, NAV guidance and nearby radios

OSINT now offers an explicit POS switch, an own-position marker with reported
accuracy, and FOLLOW in NAV. Planned road maneuvers, remaining distance and
arrival use the existing OSRM route. Approximate, stale and off-route positions
are distinguished. Manual panning releases camera following.

Overview position uses lower accuracy and throttled marker updates. NAV routes
or zoom 15 and above enable detailed position mode; hiding the globe disposes
the location watcher. Optional NEARBY reads existing NetworkManager/BlueZ cache
on a worker only in those detailed views, with unknown cache age shown. It does
not estimate other devices' locations or identify trackers. See the
[Fieldwatch reference and implementation checks](docs/OSINT_NAV_POSITION_NEARBY.md).

## Patch notes · 2026-10-01 · OSINT globe and Swedish news

The existing MapLibre globe now has optional elevation terrain with hillshade
and 3D buildings. Terrain is fetched only when enabled and zoomed in; building
volumes use the existing basemap. Map updates coalesce and avoid unchanged
source uploads, and the optional basemap loads alongside the local globe.
Feed results appear progressively instead of waiting for the slowest source.

The intelligence panel now separates news from signals and offers a Swedish
filter. SVT, SR Ekot and BBC World retain publisher, publication time and
per-feed cache status. Headlines wrap, panels remain readable over detailed
maps, and source health exposes each news feed. See the
[Osiris comparison and verification](docs/OSINT_GLOBE_COMPARISON.md).

## Patch notes · 2026-10-01 · OSINT, Research and QIP

OSINT now contains Research and QIP subpages using the existing components.
Selected feed observations can be saved to Research with source, collection
time, event time and location precision preserved. Reference locations stay
references; observations await independent corroboration. Repeated saves of
the same record do not create duplicate evidence cards.

Source health distinguishes fetch attempts from successful retrievals, ages
cached records, and reports partial camera failures. ADS-B fallback records
retain their actual provider. Analysis pages preserve their local drafts and
file selection while navigating inside OSINT and do not refresh public feeds.
The map engine pauses while those analysis pages are visible. Research now
exposes its imported source library. Existing standalone tabs remain available.

The [research and implementation note](docs/OSINT_RESEARCH_INTEGRATION.md)
explains the derivation from existing code and the assessment of NSA projects,
including Ghidra, LemonGraph, DataWave, Emissary and QGIS plugins.

## Patch notes · 2026-09-26 · grapple swing and authored locomotion

Q launches a visible grappling hook toward a clear anchor. The hook travels
before it attaches; pressing Q again releases the rope. Its 428-triangle head
is authored and exported through Blender. A fixed-step pendulum keeps swing
momentum, allows directional pumping and resolves against the island's ground
height. Space supports a second air-jump impulse with its own short
Blender-authored somersault. The nine original GG character exports now carry
the shared 90-bone rig and eleven Blender-authored motion clips. No proprietary
game assets are included.

## Patch notes · 2026-09-26 · first Sandover exploration route

The separate game client now offers quests from the nearby character who gives
them and keeps the current objective, progress and distance in a field journal.
Two starting expeditions let the player choose the west windmill ridge or the
south cove; the cove route continues past its waterwheel to a new Blender-built
tide beacon. Visit triggers use the same world coordinates and ground movement
as the shared terrain and navigation; the beacon also has a simulation
collision. No screenshot is included.

## Patch notes · 2026-09-26 · trailing camera and freer movement

The third-person camera now follows the player's heading and stays behind the
character by default; right-mouse orbit remains available around the player.
W/S move forward and backward while A/D always rotate the character, whether
standing or moving. E interacts with the world; Q fires or releases the
grappling hook. Jumps support a short input buffer, a small ledge grace window,
variable height while Space is held, and a second jump in mid-air. No new
image asset is included in this patch.

## Patch notes · 2026-09-25 · cove village and island terrain

The GAME ENGINE's first island now has a distinct sheltered cove, low village
green, raised windmill headland and an uneven coastline. One continuous height
field still drives the rendered ground, movement, navigation and water depth.
Near terrain blends beach, grass and exposed rock with per-vertex colors; far
HLOD tiles keep their small shared biome palette.

The original 32-prop scene now uses four roof silhouettes and colors across
the enterable stilt huts, a market stall, fish rack, skiff, connected boardwalk
and pier, stone steps, a shrine, barrel, rock outcrops, palms and mangroves.
Existing house deck, doorway, collision and prop-pool limits stay intact. The
village layout is informed by reachable landmarks and readable routes in classic
adventure worlds; it uses original GG geometry and does not copy game assets.
No screenshot or new image asset is included in this patch.

## Patch notes · 2026-09-24 · shared sequential FLOW TUI

**FLOW TUI.** GROK TUI and GPTUI share one task ledger in the same chat and
take distinct turns: GROK scopes and assigns the work, GPTUI completes that
assignment, and GROK reviews it. If review finds a gap, FLOW allows one GPTUI
repair pass and one final GROK review. Missing handoffs, timeouts, and truncated
responses stay explicitly incomplete. Each turn receives the original request,
the prior handoff and work, recent FLOW context, and matching shared-memory
lessons. Only one motor is active at a time.

## Patch notes · 2026-09-10 · wallet box, CRYPTO desk, FLOW TUI, house chrome

What GitHub had until this push: same-task thought desk, paper CRYPTO DESK,
WEB hang guard, OSINT globe, GAME ENGINE, QIP lab, FACTORY/POLY research and
OmniGPT profiles.

**House chrome is wallet-quality boxes.** Frames are real rectangles: even
1 px `#4a4a4a`, radius 4, antialiased corners. Hanging legends sit *on* the
border (CHAT · UNIVERSAL OPERATIONAL STREAM, CODE tabs, MEDIA / UTILITIES),
not on an inner title strip. That is the default for every box, not a
one-off for wallet.

**Wallet is a window.** The top-bar `WALLET` chip opens a real overlay.
`WALLET` goes green when an account is connected; the address is the
logged-in signal. Drag by the six-dot grip (`⋮⋮`) left of close. Close with
`✕` or the chip. Clicking elsewhere does not dismiss it. Solana TESTNET /
OBSERVE lives in the wallet. The CRYPTO rail lists known accounts (green =
active); click to switch. CREATE / IMPORT / CONNECT adds to that list. No
SIGNER badge. WATCH only appears as `addr · WATCH` when there is no key on
disk.

**CRYPTO nav matches TMOG / OSINT.** Left sidebar with accordion children:
books under Backtest and Trader, Kaspa Paper / Kaspa TN / Kaspa live,
Polymarket SUMMARY / TRADES / TOUCH / SCAN. Mainnet is observe-only; sends,
airdrop and arb stay on testnet/lab. Kaspa paper Counter covenant is the
UTXO analog of the Solana lab (successor output, covenant id stays). Tape
keeps the chart engine alive and skips identical payloads so the SOL spark
does not flicker.

**FLOW TUI.** Additive motor after GPTUI. Two named motors in one house,
merge, then a reflect pass. GROK TUI and GPTUI stay usable if FLOW breaks.
The chat legend is still `CHAT · UNIVERSAL OPERATIONAL STREAM`.

**Long memory.** Compact lessons on the laser-Merkle tree. `/flush` writes
session notes; `/dream` rebuilds the bounded working set. Idle learn stays
local; a bounded public GET tick exists for allowlisted feeds.

**Screenshot.** `docs/gg-ai-desktop.png` is this drop: wallet box, hanging
legends, CRYPTO rail accounts, GROK TUI, MEDIA/UTILITIES.

Unchanged: GROK TUI as default motor, no GGUF in git, `PARALLEL_AGENT_BRAIN`
forbidden, `GENERAL_ACTION_AUTHORITY` NONE. Python host edits still need a
desktop restart; QML often RELOAD. Live sends stay off.

## Patch notes · 2026-09-09 · same-task desk, paper trading desk, WEB hang guard

What GitHub had until this push: the OSINT globe, GAME ENGINE playground, QIP
lab, FACTORY/POLY crypto research, OmniGPT profiles and the current desktop
screenshot. This patch does not replace that screenshot.

**Same-task thought desk.** The existing OmniGPT / Idékompassen prompt layer
now compiles a `SAME_TASK_DESK` board every turn: INTENT, RISK, EVIDENCE,
CRITIC, BUILDER and a Front Man. Seats look at the *same* task at the same
time instead of walking A then B. Extra loops spend more compute on those
seats when they disagree. This is not a second agent brain —
`PARALLEL_AGENT_BRAIN` stays forbidden, model-agent spawning stays off, and
the veto lives in code. Linear “do this, then that” plans are flagged and
rewritten toward parallel same-task work. Compact resident prompts reserve
space so the board is not clipped.

**CRYPTO paper DESK.** A new `DESK` page sits after FACTORY. Numbered
specialist seats (volume-leads-price, crowd-spike, vol-aware size,
invalidation, reporter) vote independently; a Front Man kill switch in code
can go RED. Volatility uses GARCH(1,1) plus a two-state HMM so size follows
the vol regime instead of treating direction as the edge. FACTORY keeps a
graveyard of REJECT/WATCH results and a KEEP/REVERT autoresearch pass on
momentum buffer. POLY adds a read-only `SCAN` query that ranks archive
markets by spread. Nothing here places orders or arms mainnet.

**SFTP allowlist and IPv4.** PUT/GET still require a task-scoped grant and
ssh-agent. The allowlist now includes BlankSlate `header.php` and
`page.php` beside `robots.txt` and `gg-site-completion.php`. The client
forces `IdentitiesOnly` and IPv4 (`AddressFamily=inet`); a `run()` helper
executes the planned batch and never prompts for a password.

**WEB hang and login cookies.** A stuck page is aborted after 60 seconds
with a visible overlay; background WEB tabs drop their Chromium engine
instead of keeping several renderers alive. Chromium is started with
`--renderer-process-limit=4`. WEB uses a persistent on-disk profile so
login cookies survive. A site `window.open` / wp-admin popup is adopted as
a real WEB tab. The gold pointer no longer swallows mouse events before
the page. QML reload of WEB panes is keyed by `shellNonce`.

**Chat ja/nej.** If several native-chat approvals are waiting, `ja`/`nej`
applies to the latest one and older waiting tasks are superseded. A live
or local work line is no longer deleted from the TUI as if it were an
approval. GROK TUI only captures keys when that hole actually has focus.

## Patch notes · 2026-09-09 · OSINT globe, shared chrome fonts, one live map

What GitHub had until this push: TMoG dashboard parity, first-try native TUI
input, GPTUI scrollback/copy, and the current desktop screenshot. This patch
does not replace that screenshot.

**OSINT is a real dark globe.** Overview and Event Map share one MapLibre
WebGL globe (the same engine family as [OSIRIS](https://osirisai.live/)). A
bundled Natural Earth land layer is always present so continents stay
visible even offline. When the network is up, OpenFreeMap dark tiles cover
that land with country names, coastlines and a cartographic globe instead of
a grey placeholder sphere. The dark local land paints first so the previous
blue style no longer sits behind a second copy.

**Public-read-only feeds.** OpenSky aircraft, USGS earthquakes, NASA EONET
fires, GDELT geolocated headlines, a reference conflict watchlist, and a
bundled sample of OSM/DeFlock ALPR *location pins* (not live video). The
intelligence stream is liveuamap-style: click a row to fly the globe and
open a detail pane. Aircraft heading ticks only appear after zoom 4.

**NAV lives in the stream pane, not on the map.** FROM / stops / TO as the
same chip style, drag-and-drop reorder, Enter/ROUTE, and waypoint dots on
the globe. Routing is Nominatim + OSRM through the host allowlist. GPS/Wi‑Fi
location can be used as FROM.

**Desktop chrome is monospace; the map keeps its own labels.** GG AI Desktop
UI text uses a monospace stack across tabs. OpenStreetMap place names on the
globe keep the map style's own font. The desktop still does not open camera
streams, scan IPs, or accept user-supplied targets. No credentials, session
state or model weights are added to git.

## Patch notes · 2026-09-09 · separate GAME ENGINE playground

The workspace now has a `GAME ENGINE` tab directly after `DRAW`. It is a
separate surface from `MEDIA → GAME`, which remains the lightweight
media/emulator player. The first engine slice is a local, asset-light
playground built around a fixed 60 Hz simulation, bounded data-oriented
entity and particle pools, a spatial-grid broadphase, chunk interest data,
live performance inspection, pooled debris bursts and deterministic input
record/replay.

The scene uses QtQuick3D primitives so it can be exercised immediately on
the existing desktop without adding a native compiler or shipping proprietary
game assets. A visible local-loopback network seam documents the future MMO
boundary, but no sockets, server, account access or live multiplayer are
enabled. The architecture takes inspiration from the requested fast,
gameplay-first engines while remaining original code; no source code or
assets from those projects are bundled.

Physics stays at a deterministic 60 Hz. The visible QML surface consumes a
bounded 60 Hz render snapshot (20 Hz in stress mode), pauses the local runtime
when the surface is hidden, and uses QtQuick3D's native `Repeater3D` with a
compact primitive scale. OSINT is a separate read-only surface and is not a
Game Engine data or rendering dependency.

## Patch notes · 2026-09-13 · world-scale foundation

The GAME ENGINE now exposes a versioned world contract for the long-term MMO
direction: deterministic cell keys, invisible cell streaming, camera-relative
rendering, a provisional planet frame, projected-error LOD metadata and the
reachable-terrain rule. The local player also has one shared movement contract
with `GROUND`, `SWIM` and `FLY` modes, while the original fixed-step replay
path remains compatible.

The visible surface exposes the three modes with buttons and keyboard
shortcuts. This is still a local preview: it does not claim to be a globe
renderer, MMO server or native GPU renderer yet. The next renderer pass can
consume the same world cells for visibility, instancing, AI, networking and
the future in-game editor.

The same pass now also contains a versioned, data-driven content catalogue:
three movement abilities, deterministic affix loot, two enchantments, a recipe,
races/specs/talents and level/ascension/paragon state. The PLAY and SCENE pages
can fire abilities, roll and enchant loot, craft a ration, place bounded live
props/ramps and undo them. The NET page exposes a memory-only save/load seam;
there are still no sockets, accounts or filesystem save writes.

Rendering policy is now explicit rather than implied: POTATO, BALANCED, MODERN
and CINEMATIC profiles carry resolution, AA, upscaler, shadow, texture and
visible-instance budgets. The current surface uses QtQuick3D through Qt RHI and
applies NoAA/MSAA/SSAA plus optional temporal AA through SceneEnvironment;
View3D exposes Qt's frame/render timing while the host reports CPU snapshot
timing. Vendor upscalers (DLSS/FSR/XeSS), GPU timestamp queries and a native
QQuick3D instancing subclass remain optional runtime layers, so the preview
does not pretend a GPU feature is active when it is not.
The same GAME ENGINE slice now generates a deterministic analytic heightfield
for the loaded cells. Each cell carries a stable seed, biome, corner/center
height samples, an LOD-sized height grid, water depth, movement modes, patch
geometry choice and render/physics visibility policy. A lazy QtQuick3D geometry
cache turns the grids into indexed low-polygon terrain meshes with normals, so
the scene shows slopes and hills rather than one cube slab per cell; a shared
sea-level surface still handles water. Character-like entities use one shared
low-poly body mesh plus a small head material, while props remain rounded
low-cost primitives. Terrain meshes add shallow edge skirts to hide only
cross-LOD T-junction cracks; the authoritative heightfield and physics remain
unchanged. The stage fills the body and its navigation and inspector cards
float above the render, matching the information-dense OSINT composition.
This is intentionally a small world primitive; richer authored terrain, boats,
NPC schedules/dialogue/combat and a native globe renderer remain later layers.
The SCENE page also exposes bounded terrain authoring commands (raise, lower,
land, water, reef, island, clear and undo); these are stored as cell patches
and included in the memory-only save/load seam. `SHIFT+CLICK`/drag in the
viewport targets any currently loaded cell, while `BRUSH ON` emits compact
sub-cell height stamps as the pointer moves. Radius (`0.75`–`20` m) and
falloff (`SMOOTH`, `LINEAR`, `SHARP`, `GAUSSIAN`) are visible in the inspector;
the backend clamps them, indexes touched cells for cheap evaluation, and
persists the stamps with undo. The backend revalidates every target against the
current interest set. Height edits use one continuous analytic field, so
stamps may cross streamed cell edges without seams or a per-pixel sculpt
buffer.
The ten-layer implementation contract and its remaining boundaries are kept in
[`GAME_ENGINE_ARCHITECTURE.md`](GAME_ENGINE_ARCHITECTURE.md).

The terrain preview now keeps the low-resolution seabed mesh alive in water
cells as well. The shared sea-level surface covers submerged geometry while
shallow cells retain their shoreline shape, and normals come from the global
heightfield so LOD changes do not create a lighting break at a cell edge.

## Patch notes · 2026-09-13 · deterministic NPC vertical slice

The GAME ENGINE now seeds three readable NPC archetypes in the same bounded
runtime pool as the player: a WANDERER, GUARDIAN and CRITTER. Their compact
state machine uses deterministic radial perception and exposes `WANDER`,
`FOLLOW`, `ALERT` and `FLEE` states. Decisions run at 20 Hz while steering and
terrain-following movement stay on the fixed 60 Hz simulation. The local
steering target is clamped to each NPC's authored home radius, so the preview
gets visible life without pretending that a remote server authority is already
connected.

NPCs are also available from the in-game SCENE editor. A placed NPC is a real
character-like figure, participates in the same editor undo and memory save/load
path, and is represented in the OSINT-like overlay with its state, perception
cadence and navigation boundary.

The first navigation layer is now present as a bounded tiled heightfield: 4 m
walk tiles inherit the terrain height/normal contract, reject excessive slopes
and steps, and expose deterministic four-connected A* over the currently
streamed cells. Tile construction is cached until the cell set, movement mode
  or terrain-edit revision changes. The player now has a separate WoW-style
  third-person controller with a trailing camera, W/S character-facing
  movement, A/D turning, E interaction, Q grappling, sprint and buffered
  variable-height jumps. NPC decisions now consume short
  bounded A* routes over the same loaded heightfield when possible, with
  bounded direct steering as fallback; schedules, dialogue, combat and crowd
  avoidance remain later layers.

## Patch notes · 2026-09-13 · low-cost locomotion pose seam

Character-like entities now carry a deterministic root-pose contract with
`IDLE`, `WALK`, `SPRINT` and `AIR` states. The current shared low-poly body
uses bounded bob, lean, sway and squash accents, driven by fixed-step time and
speed. Eight cached phase variants now move the limbs inside the same single
body draw path, so walking and sprinting read as motion without a skeleton,
texture set or per-limb render fan-out. A future skinned asset can reuse the
same state and phase.

## Patch notes · 2026-10-07 · shared crew character resources

The nine crew characters each retain one rig with 58 animation clips. Changing
clips reuses the imported model; it does not load a new character mesh. Their
36 appearance choices now reference shared animation, skinning, topology and
texture resources under `qml/assets/authored/characters/shared/`. Only shape
data that actually differs between appearances is stored separately. The
compact rig for distant NPCs remains available.

Existing runtime GLB paths still work. Historical `animated` paths alias the
articulated assets instead of keeping a third export bank. Source `.blend`
files and original appearance meshes are preserved. The articulated exporter,
grip refinement and variant compiler all finish by packing shared resources,
so future animation changes update the appearances without retaining copied
banks. GLB descriptors include a small BIN stub for Qt import compatibility;
on Btrfs their common metadata blocks also share disk storage.

## Patch notes · 2026-09-14 · authored/skinned asset import

The preview now has a bounded local glTF 2.0/GLB asset seam. A backend
validator admits only allowlisted local files and checks source, buffer, mesh,
vertex, joint and animation budgets once at startup. Character rows keep the
same animation state and phase, while adding only an asset binding and an
instance rank. QtQuick3D `RuntimeLoader` can take over the first eight slots;
the existing pose mesh remains visible until loading succeeds or if loading
fails.

The player and NPCs now use the original rigged GG Codex characters from the
Blender scene, exported as bounded skinned GLBs under
`qml/assets/authored/characters/`. They include the Blender `Idle`, `Walk`,
`Sprint` and `Air` clips, and the player has six equipment sockets. Named
roles get their own Blender variants; the regular crowd cycles seven variants
within the existing eight-character RuntimeLoader budget. The historical
`qml/assets/gg-authored-hero.gltf` path is a temporary compatibility alias for
already-running desktop hosts and does not create a second character body.

## Patch notes · 2026-09-14 · living item/world-state slice

The next layer turns the scene into a small data-driven world: ten item
definitions, seven rarity levels (`TRASH` through `ARTIFACT`), two deterministic
loot tables, a supply crate, player equipment and an NPC pocket state. The
same item instance can move between ground, container, inventory, equipped and
pocket contexts while keeping its own owner, quantity, condition and 3D visual
binding.

The PLAY page now renders visible rarity-colored 3D drops and an equipped
weapon, and exposes `INTERACT`, `PICKUP`, `EQUIP`, `OPEN CACHE`, `LOOT CACHE`
and `DROP`. Ground items are visual-only and do not consume the fixed physics
or NPC pool. Proximity is revalidated by the backend, and the item graph is
included in the local memory save/load round trip.

The first item meshes are native QtQuick3D primitives so the world is alive
immediately; the asset IDs and context states are ready for authored sword,
armor, crate and creature meshes later. This keeps the user-facing vision
moving now while preserving the authored/skinned import seam and its render
budget.

Four deterministic ambient-life proxies also circulate around the starter
island using authored fisher/traveler/scout/carrier routes. Their separate
life contract exposes a 120-second day clock, day/night activities and a
bounded `PLAYER_NEAR` stimulus in the inspector. They are deliberately
render-only until schedules, perception and promotion into the bounded NPC
pool are expanded.

## Patch notes · 2026-09-14 · authored static item takeover

The item seam now has two real local glTF 2.0 fixtures: `gg-authored-saber.gltf`
and `gg-authored-crate.gltf`. The same allowlisted validator that admits the
hero asset inspects them as `AUTHORED_STATIC`, and the runtime publishes a
separate bounded budget for item loaders. The saber can appear on the ground or
in the player's main hand; the crate can replace its ground primitive. All
other starter items retain their native QtQuick3D primitive until an authored
mesh is available.

`RuntimeLoader` takes over only after a successful decode. During loading or an
error, the original rarity-colored primitive remains visible, so importing a
mesh cannot make an item disappear. The offscreen QML regression now checks
both static-item takeovers and the live character fallback path across the
player, NPCs and ambient-life figures.

## Patch notes · 2026-09-14 · presentation-only DOS failover

The GAME ENGINE now has a second `DOS_2D` presentation stage. It renders the
same authoritative snapshot through a terminal-style canvas if the rich 3D
stage is unavailable; changing stages never resets or forks simulation,
inventory, gear, loot or NPC state. This is an in-process graphics failover
today; a future outer process watchdog can cover a complete QtQuick3D/plugin
crash.

The fallback also accepts a bounded command grammar. `MOVE`/`TURN` use finite
fixed-step impulses, and item, NPC, trade, crafting, persistence and presentation
commands dispatch to the same runtime methods as rich-mode controls. The
parser does not execute shell text or maintain a second DOS world.

## Patch notes · 2026-09-14 · authoritative event journal

The GAME ENGINE now records real state transitions in a bounded
`gg.game-engine.events.v1` journal. Each row has a monotonic sequence, fixed
step time, actor/subject/target IDs, outcome text and a sanitized payload.
Loot, crafting, sockets, enchants, item movement, NPC interactions, NPC world
intents and memory SAVE/LOAD boundaries are recorded from the canonical state
path; the journal is not a fake progress layer or a second simulation.

The structured history is persisted with the existing memory-only payload and
the latest rows are also rendered in the DOS terminal fallback. The old
compact event list remains for existing UI panels while the new journal gives
future logs, replay inspection and NPC world actions a stable data contract.

## Patch notes · 2026-09-14 · committed NPC world actions

NPC decisions now have a bounded commit phase. Nearby `GATHER`/`HAUL` actions
move real world item instances into the NPC pocket, food is actually
consumed, water need is actually refilled at a valid water/cooking station,
and `CRAFT` consumes and produces the recipe IDs held by that individual. Rest,
observation and inspection update durable needs, relationships or memory.
Failed actions remain no-ops and are journaled with a bounded reason; no
synthetic inventory or progress is created. The NPC tracker exposes the last
committed outcome.

NPC identity inventory/equipment references are now materialized into real
`POCKET`/`EQUIPPED` item instances and reconciled on reset/load. A nearby
physical NPC can exchange one real player inventory instance for one real NPC
pocket instance through `TRADE`; proximity, LOS, ownership, quest/container
binding and rollback are validated before mutation. Counts, identity refs,
NPC memory, `NPC_TRADE` audit rows and the latest trade snapshot use the same
canonical state, and DOS/QML dispatch to that operation. The first vendor
economy now reuses the same physical stock: `BUY` and `SELL` validate a live
nearby vendor, exact item instances, bounded gold and inventory capacity, then
commit the item, NPC identity, wallet, vendor account, memory and journal under
one atomic transition. Vendor stock is never a second fake list; it is the
NPC's materialized `POCKET`.

The starter economy exposes Mira's Shore Stall (`vendor.mira`) with `GOLD`,
explicit buy/sell price rows and a memory-only wallet. DOS accepts
`BUY|SELL [vendor-id] instance-id`; omitted vendor IDs resolve the nearest
configured vendor. Currency and vendor state persist through SAVE/LOAD while
the outer account/database layer remains intentionally disconnected. Vendor
stock now replenishes from the existing deterministic loot tables at a bounded
fixed-step interval, with provenance stored on each physical instance. Current
prices respond to real stock and per-item demand memory; the QML BAG panel
shows the live stock limit/restock count and only dispatches actual offer IDs.
Each vendor also carries bounded authored preferences and need thresholds. Mira
reads her live NPC needs before a restock, can hold when hunger/thirst/fatigue
is urgent, and otherwise chooses among valid rolls from the real loot table by
target stock and preference. Those decisions, selected definitions, actual
needs and hold counts persist with the vendor account and appear in both the
rich panel and DOS-backed snapshot; no synthetic item or hidden stock cache is
created.

## Patch notes · 2026-09-13 · WoW input and OSINT addon overlay

At the time of this patch, ground control used the classic WoW grammar:
`W/S` moved forward/back, `A/D` rotated in place and `Q/E` strafed. The later
2026-09-26 control update freed those keys for `Q` grappling and `E`
interaction. A bounded keybinding registry exposes the same action names to
QML, replay data and the future in-game editor; the UI page can capture a new
key and restore defaults.
This project pins that classic behavior deliberately; current live WoW
defaults can change independently of the documented classic layout.

The stage now has a compact PitBull/oUF-inspired unit-state overlay for player,
resource, cell and target information. Built-in views are registered as
data-only, event-driven addons with explicit kilobyte budgets: unit frames,
action bar, NPC tracker, loot/craft ledger, world navigator and terrain
authoring. The UI panels use approximately 24–30% background opacity so the
scene remains the primary surface, in the same information-dense spirit as
the OSINT view. Third-party scripting is deliberately a later sandbox/ABI
boundary, not silently executed in this local preview.

The research pass cross-checked the requested
[Renkai Games PS2 retrospective](https://www.youtube.com/watch?v=QUBrrCTKOmQ),
[Blizzard's basic movement guide](https://worldofwarcraft.blizzard.com/en-us/news/20151231),
the [oUF unit-frame documentation](https://ouf-wow-ouf.mintlify.app/), and
the [Ratchet & Clank postmortem](https://www.gamedeveloper.com/game-platforms/postmortem-insomniac-games-i-ratchet-clank-i-).
The implementation takeaway is consistent across them: validate readable
movement and silhouettes early, spend memory explicitly, reuse/instance what
can be reused, and let presentation and information density carry more of the
experience than uncontrolled geometry or opaque interface chrome.

## Patch notes · 2026-09-13 · NPC sight and interaction seam

NPC perception now performs a bounded line-of-sight check against the local
static scene and retains a short last-seen stimulus memory. This makes a
guardian investigate a remembered position while keeping the 20 Hz decision
pass cheap; no full behavior-tree or LLM loop is involved. The PLAY overlay
shows `LOS`/`NO-LOS`, stimulus state and the current interaction affordance.

`INTERACT` selects the nearest NPC inside a 3.5 m talk radius, validates the
line of sight and returns either a deterministic content response or an
explicit occlusion result plus an event-stream entry. It is a small seam for
future dialogue, quests, faction and combat signals rather than a hard-coded
conversation system.

## Patch notes · 2026-09-13 · TSEU-inspired energy bookkeeping

The GAME ENGINE now exposes a small, honest field-energy ledger inspired by
the proposed TSEU formulation. It sums tagged rest/kinetic energy and reports
an explicit game-mass equivalent through `E / c_game²`; charge remains a
separate gameplay channel and gravity/electromagnetism solvers are not
pretended to be active. The log/exp identity is available for guarded real
n-th roots, inverse powers and small-dimensional norms, while the p=2 hot path
keeps direct `sqrt` for speed. This is a simulation/accounting contract, not a
new GR mass definition or a claim to have unified the fundamental forces.

## Patch notes · 2026-09-08 · bounded crypto research + QIP/WASM lab

Crypto now has a `FACTORY` page for bounded, paper-only strategy research.
It evaluates a small catalogue of transparent candidates with explicit fees
and slippage, no-lookahead signals, train/validation/test splits and visible
PASS/WATCH/REJECT evidence. The research board exposes separate researcher,
data-validator, implementer, reviewer and risk lanes, but keeps model-agent
spawning disabled and does not connect to an order path.

The implementation takes the useful workflow ideas from
[ECC](https://github.com/affaan-m/ECC)—plan, test, review, verify and retain
evidence—without installing its alpha harness into the desktop. Hype claims
from public crypto posts are not treated as trading evidence.

The workspace also has a `QIP` tab between `OSINT` and `MEDIA`. It is a local
QIP/WASM component lab inspired by
[qip.dev](https://qip.dev/), its
[component debugger](https://qip.dev/component-debugger) and
[royalicing/qip](https://github.com/royalicing/qip): import-free modules only,
bounded memory/table/module sizes, explicit UTF-8 input, deterministic output
checking and no network or host I/O. The first slice supports a narrow
`render` ABI through the installed Node runtime; the QIP instruction-stepper
is deliberately left as a later, separately bounded slice.

This directory **is** the program. GROK TUI and GPTUI are two motors in the
same workspace. They use the same files, shared session catalog and laser-
Merkle knowledge tree; switching the motor does not switch the workspace.
Local Qwen GGUF files are not in git and are not required for GROK TUI.

```text
git clone https://github.com/GoldGoblins/GG.git
cd GG
chmod +x run-gg-ai-desktop.sh
./run-gg-ai-desktop.sh
```

Needs: Python 3, PySide6 + Qt WebEngine, Grok Build CLI, `grok login`.
Update: `git pull`. Push new features from this tree after they land here.

## Patch notes · 2026-09-08 · read-only Polymarket research

Crypto now has a `POLY` page for bounded market research against one selected
UTC hour in Pendulumflow's V3 Parquet archive. `SUMMARY`, `TRADES` and
`TOUCH` use fixed, visible DuckDB queries; the selected archive URL and SQL
preview remain visible for auditability.

The page is intentionally separate from the Solana wallet and all trading
paths. It does not place orders, request credentials or start `poly_data`
sync. DuckDB is optional; without it the desktop still starts and shows the
validated query preview. The public `poly_data` repository is documented as
an optional future ingestion source rather than vendored into the app.

## Patch notes · 2026-09-08 · native OSIRIS / OSINT surface

The desktop now includes an `OSINT` tab between `TMOG` and `MEDIA`, based on
the public, MIT-licensed [simplifaisoul/osiris project](https://github.com/simplifaisoul/osiris).
It keeps the OSIRIS idea and information architecture while rendering it as a
native Obsidian/Ledger surface instead of embedding a second Next.js app.

**Live public feeds.** The native panel can collect bounded, read-only data
from USGS earthquakes, OpenSky aircraft, NASA EONET events, CelesTrak station
objects, NOAA space weather and BBC World news. Every source has an explicit
health row, response limits and a visible status; network work runs away from
the Qt GUI thread and only starts when the OSINT surface is opened.

**OSIRIS-style views.** Overview, Event Map, Flights, Seismic, Fires, Space
Weather, News, Conflict watch, Sources and Recon boundary are available from
the new sidebar. The map uses the same dark dashboard language as TMoG and
shows bounded data points, while the reference conflict layer is clearly
labelled as a watchlist rather than live verified intelligence.

**Safe native boundary.** The integration intentionally does not expose port
scans, IP sweeps, arbitrary target probing or credential access. The Recon
page explains that boundary and the source panel makes public references
copyable without accepting a user-supplied URL or target.

## Patch notes · 2026-09-08 · TMoG parity, native input and approval stability

What GitHub had until this push: GPTUI scrollback, copy, the existing
task-scoped approval flow and the first functional TMoG surface.

What this patch adds:

**First-try native input.** GPTUI and GROK TUI keep keyboard focus after PTY
output and after a submitted line, so the next message does not need a second
attempt.

**Approval answers stay in the right lane.** A bare `ja`/`nej` is routed to
the task-scoped approval handler only when a matching approval is actually
waiting. Otherwise it remains ordinary conversation. When a waiting approval
is intercepted, the native line is cleared with the terminal line-kill
control rather than Ctrl-C, so the TUI prompt remains usable.

**Coverage.** Regression coverage now exercises native host ingress, focus
handoff, visible approval feedback and first-try `ja`/`nej` handling. The
desktop flow was also verified through the visible pointer and keyboard path.

**TMoG is a real dashboard surface.** Summary, Performance, Processes, System
Info, Startup apps, Users, Services, Power & Freq, Flight Recorder,
Connections, Installed Apps, Drivers, Disk Space and Benchmarks now have the
same live rows, meters, sorting and history-oriented structure as the actual
TMOG view, presented in the GG Obsidian/Ledger visual language.

**Full TMOG is safe to open.** `OPEN FULL TMOG` launches the real TMOG window
as an independent process instead of trying to reparent a native window into
Qt. That keeps the desktop alive when the button is pressed. Reload hydration
also completes without leaving the visible hydration state stuck.

**Screenshot.** `docs/gg-ai-desktop.png` is updated from the current desktop
capture, including GPTUI and the expanded TMOG dashboard. No credentials,
session state or model weights are added to git.

## Patch notes · 2026-09-06 · GPTUI scrollback, copy and approval flow

Previous public patch (`5edae4f`, documenting published source `aefff5b`)
already made GPTUI a first-class motor beside GROK TUI. This patch keeps that
architecture and finishes the parts that were still rough in daily use.

**Real GPTUI scrollback.** GPTUI now keeps bounded, row-based terminal
scrollback from the VT layer, including Codex's top-anchored inline scroll
regions. Older text is shown inside the fixed chat frame; the frame itself
does not move, empty screen snapshots are never used as history, and wheel
events cannot leak into the live prompt. The scrollbar is clamped to the real
viewport and follows the normal direction: top is older text, bottom is the
live tail.

**Normal terminal copy.** Drag selection is copied with Ctrl+C. Right-clicking
a selection opens the standard Copy context menu. Ctrl+C without a selection
keeps its normal terminal meaning and sends the interrupt character to the
PTY; Ctrl+Shift+C remains harmless when there is no selection. Grok TUI's
alternate-screen mouse handling remains unchanged.

**Universal Operational Stream remains authoritative.** Direct user messages
in the shared chat stream are the active task instruction, while
`AGENTS.md`, approval contracts and explicit red/yellow boundaries remain
the agent's guardrails. An operation approval is requested in the stream and
applies only to the current operation. A concrete action written in normal
chat creates that request automatically; the user answers only `ja`/`yes` or
`nej`/`no`. Hashes and slash approval commands are internal compatibility
details, not part of the user interaction.

**Long GPTUI sessions.** For extended interactive work, the recommended model
is `gpt-5.6-luna xhigh`; select it with GPTUI's `/model` command when it is
available to the account. It is recommended for near-continuous use with more
headroom before the account's five-hour token limit. The model choice is a
recommendation, not a credential or a change to the approval boundaries, and
account quotas still apply.

Unchanged: no credentials, login state, model weights or local session state
are added to git; GROK TUI remains available. Network, credentials,
production, one.com, deploy and writes are task-scoped effect classes when
explicitly named in the approved task. The default publishing scope excludes
GA4/GSC, payment/customer/order data, DNS, e-mail, other roles,
plugin/theme updates and sudo unless separately named and approved. After
`MANDATE_VALID`, the current internal hash-bound grant covers all explicitly
named effects for that task.

## Patch notes · 2026-09-06 · GPTUI, media and workspace consolidation

What GitHub had until this push (`aefff5b`, earlier 2026-09-06): the
program-wide gold pointer, MARKETPLACE catalog, work lamps, mandate rail,
visible WEB operator and GROK TUI workspace.

What landed on top of that (source commit `dbf285a`):

**GPTUI is now a first-class motor.** Codex CLI runs in its own native
terminal grid beside GROK TUI. Both motors use the same workspace, settings,
chat catalog and laser-Merkle knowledge tree. GPTUI resumes Codex sessions,
shares the memory commands (`/flush`, `/dream`, `/memory`, `/remember`), and
keeps the existing approval and workspace boundaries.

**GPTUI image storage (2026-10-07).** Durable session logs keep image metadata
instead of inline bitmaps, including copies in compaction history. Original
image files and live model input are left intact. Reopening an old image
requires its original file to still exist. A worker attached to the desktop
checks changed logs every 30 seconds, off the Qt event loop. Closed logs are
replaced atomically under Codex's session lock. Open append-only legacy logs
keep their inode; a brief writer pause, recovery journal and independent
watchdog protect the commit. Recovery runs before opening an interrupted log.

**Chat and terminal handling are steadier.** QML reloads rebind the terminal
hosts cleanly, terminal scroll metrics are exposed to the custom scrollbar,
and streaming output no longer pulls the reader back to the newest message
after a manual scroll. The desktop can also enter and leave fullscreen.

**MEDIA is live and recoverable.** IPTV catalogs load concurrently with a
last-good cache fallback. Radio keeps a larger jitter buffer, the spectrum
updates live at 60 Hz, and stalled video streams get a bounded retry instead
of leaving the player frozen.

MEDIA now has one alphabetic browsing flow for **Kanaler, Filmer, Serier,
Musik, Radio and Hämtat**. Select an A–Ö letter (or `#`), optionally narrow
the category/language, and click a title to play. Film/series selection can
be combined with the letter and current search. Series open their seasons
and numerically sorted episodes in the existing catalog column; the video
area keeps its width and gains height. The MEDIA / UTILITIES EQ and reactive
audio display are unchanged.

`config/media-channels.m3u` ships a ready channel snapshot from
[iptv-org](https://github.com/iptv-org/iptv). `config/media-library.json`
contains a curated Internet Archive video snapshot, including Swedish Media
Dubb TMHT episodes, with original source pages and file metadata. Archive
discovery uses the [public metadata API](https://archive.org/developers/md-read.html).
UTÖKA runs bounded discovery and source checks in the background on explicit
start; submitted TV searches can fetch matching metadata independently. The
refresh button republishes the saved list. Source availability can change; a listing or metadata response
does not guarantee that every stream is playable in every region. Finished
downloads play in the same viewer; entering Hämtat no longer launches a
terminal. Torlink remains an optional explicit tool when installed.

MEDIA browsing uses a persistent SQLite index and sends at most **80 rows**
to QML. Opening MEDIA, changing mode, reading player status and looking up an
unknown ID do not scan files, probe installed tools, query the database or
perform HTTP on the GUI thread. Letter, type, season and search filters are
worker queries; typing is debounced and late pages cannot replace newer views.
The loading checks exercise actual 50,000-row ingestion and paging while Qt
heartbeats continue. Utilities, EQ and spectrum rendering are preserved.

The saved catalogue appears immediately. Imported titles, station metadata and
local files are selectable without a mandatory playback probe. Local audio is
labelled LOCAL and grouped by artist; its tag cache follows file size and
modification time. A source's quick availability and any optional decoded
diagnostic remain distinct. Definitive failures are hidden until retry, while
an inconclusive response does not establish that a source is broken.
List blocks contain only titles, categories and identifiers. Opening
Kanaler, Filmer or Serier, switching pages and filtering start no HTTP,
metadata expansion, bulk import, player probing or playback validation.
The local bundled snapshot is indexed once, then reused across app starts.
A bounded 24-page cache makes repeat visits inexpensive and is invalidated by
persisted catalogue revisions. The list scrolls continuously: its first 80 rows
appear promptly and the next block is prepared immediately. Scrolling then
keeps 80–160 rows ahead according to velocity, with at most 80 summaries in each
transfer. Two small backend buffers warm ahead of the viewer. The worker retains
only ordered group identities for the current browsing session, so new catalogue
admissions cannot shift the continuation point or force manual refresh at row 80.
Actual proof withdrawals invalidate buffered data and trigger a coherent local
refresh; merely finding another source does not reset a deep scroll position.
Visited metadata remains available for backwards scrolling; ListView creates
only visible delegates. Each transfer is capped at 80 rows and previously
visited blocks are not rebuilt on append. Invalidated source membership drops
obsolete tail rows and rejects late chunks so withdrawn sources cannot linger.
Returning from an episode list restores its parent filters and scroll position.
The parent browsing session also retains its continuation cursor. Entering a
series switches the model identity and flushes recycled parent delegates before
showing episodes, so correct episode rows appear without needing a scroll.
Superseded filter scans and speculative reads cancel inside SQLite workers.
Only opening a series can fetch its missing episode metadata; cached episodes
appear directly. Clicking an episode resolves and checks that episode.
Explicit refresh and submitted searches may
update candidate metadata on separate workers without blocking local paging.
The Utilities timeline reads the decoder clock separately from its static
controls: the handle advances during playback, remains still while paused, and
previews a drag before committing one seek on release. Paused seeks and seeking
to zero update the live cache immediately. These controls are checked together
with the actual video decoder using a local video fixture; EQ and the reactive
audio display retain their existing rendering. Transport controls still reach
the video decoder when MEDIA is hidden behind another workspace tab, and the
final decoder position is reported when a film ends. The library total counts
catalogue titles; source-check progress and confirmed availability are separate.

`config/media-library-sv.json` adds source metadata for Swedish classics,
including c/o Segemyhr, Rena rama Rolf, Tre Kronor, Skärgårdsdoktorn, Pistvakt,
Sunes jul and Swedish feature films. These are catalogue entries with source metadata.
Bundled snapshots are fingerprinted and imported once when their content changes.
The separate nostalgia bundles add actual provider-file metadata spanning
Swedish and US media from 1980–2009: 37 films, 33 series groups and 1,615 episode
or programme-part files. Examples include Strul, Drömkåken, Fanny och Alexander,
Tusenbröder, Trazan och Banarne, Wallander, Married… with Children, Animaniacs,
Darkwing Duck, Powerpuff Girls, Ghostbusters and Back to the Future. Their
source metadata is retained; no prior decoded sample is required for browsing.
Encoding ancestry stops at a real video file: a shared torrent/ZIP origin can
no longer collapse hundreds of separate episodes into one encoding choice.
Legacy expansion caches are refreshed once under this corrected rule.

A selected source uses a worker with a 64 KiB byte budget and a four-second
quick-check deadline. Local files need file/readability information; HTTP checks
use media response information and HLS playlist/segment availability, without
starting FFmpeg or ffprobe. An OS DNS stall can outlast the socket timeout.
Inconclusive fast results still allow the actual player to try. Live checks expire
after 15 minutes; VOD checks after 24 hours. These deadlines trigger a new
playback check instead of silently removing a previously working title from
the catalogue. Failed selections leave previous
playback running; failures withdraw the source from the public library.
If the chosen source fails, selection can try up to three fresh, already checked
alternatives for that same title/channel without another click. It never starts
checking unknown alternatives or abandons a newer user selection to do so.
Source, title, language, archive file and episode identity bind each proof, so
renaming a programme under an unchanged URL invalidates its former approval.
Published public User-Agent/referrer hints also bind that proof. The same hints
reach the actual Qt player through an opaque loopback relay for the selected
HTTP source, including nested HLS playlists, public keys and media segments. The
relay streams fixed buffers, bounds manifests to 1 MiB and closes active
upstream connections on stop; it does not save videos or keys. It handles
zero-offset Range rejection and derives missing HLS target durations from
the playlist's own segment durations so the decoder and verifier agree. Source checks
handle ordinary public AES-128 HLS, gzip playlists, packed AAC and playable
progressive HTTP 200 responses. DRM/SAMPLE-AES and unsupported transports remain
unconfirmed. Successful samples do not claim that seeking is supported unless
ranges were actually checked.

An absent provider language or season/episode field no longer establishes a
broken video. Unsupported labels are normalized to unknown, with the exact
provider file label retained. Structural source/file conflicts remain rejected.
TV discovery recognizes
all numbered seasons, full/entire series and named archival VHS/WOC episodes;
bare episode filenames, advertising compilations and gameplay do not become
fictitious series.

The standalone channel importer uses the official [IPTV.org API](https://github.com/iptv-org/api)
in batches of 200, retaining channel/feed grouping and public request hints.
Opening or scrolling a catalogue never triggers that import. The standalone
`python -B -m backend.media_sources import` performs the same finite metadata
refresh; it makes no playback claims and does not start downloads. Existing
completed FETCH files can enter the same checked library. Torlink search
results or pending torrent downloads never count as immediately playable.

The separate `backend.media_health_audit` CLI has `start`, `status`, `run`,
`repair`, `include` and `stop` operations. It audits a finite saved snapshot with URL
deduplication, checkpoints, worker leases, cancellation and bounded runs
(at most 24 workers and 12 hours per invocation, with at most 12 checks for
Archive and 2 for any other provider at once). Separate content lanes reserve
capacity for channels, films and series. Series groups receive a first sample
before the queue exhausts all episodes of one show. Short SQLite writes are
serialized separately from concurrent availability work. Transient source
or metadata failures get one later retry; an isolated worker error cannot stop
the rest of the catalogue. `repair` reconciles changed snapshot identities and
older transient failures within the same two-attempt limit; each
corrected identity receives its own structural source and quick availability check.
Old VOD failures under the former 4 MiB/12-second limits receive one explicit
recheck under the new bounded profile; saved limits prevent repeated migration.
`include` explicitly adds the current locally imported candidates to that
finite run; ordinary resume and browsing never expand its snapshot. Different
effective public request headers require independent availability checks even when
their URL matches. Known corrected failures receive priority within each lane.
`run --lanes movies,series` concentrates the finite audit on films and episodes
while keeping remaining channel work checkpointed. Footer progress then counts
only those active lanes. Nostalgia sources can be prioritized without treating
unverified metadata as an available programme.
Same-source provider expansion preserves the saved canonical labels and proofs.
New admissions update the local first block without starting source work;
a scrolled continuous list retains its current snapshot until returning to the top.
Archive descriptors expand into finite child sources within that run. Ordinary
checks use file/HTTP media availability without decoding; success does not claim
whole-programme semantics, codec compatibility or permanent availability. The
footer separates `Källkontroll X/Y` source-work counts from `Bibliotek Z`
catalogue-title counts. Quick results and optional deeper decoder evidence have
distinct scopes. Extended metadata/decoder diagnostics remain available through
`MediaHealthAudit(..., deep_checks=True)` and never gate ordinary browsing.

Candidate discovery has no fixed film/series total. Each explicitly started pass
resumes its checkpoint until the provider is exhausted. Duplicate encodings
and episodes do not count as additional series. New metadata becomes browseable;
confirmed-availability progress remains a separate count.

**New local state is explicit.** Codex session discovery/resume and the GPT
memory bridge live in dedicated backend modules; no model weights or login
state are added to git.

Unchanged: GROK TUI remains available as the default motor, no GGUF in git,
and ambient `GENERAL_ACTION_AUTHORITY` remains NONE. The active approved grant
reports `TASK_SCOPED` with `ALL_TASK_SCOPED_EFFECTS`.

## Patch notes · 2026-09-05 · program-wide gold pointer

What GitHub had until this push (`d86aacd`, earlier 2026-09-05): MARKETPLACE catalog, colored work lamps, mandate rail, WEB operator OPEN / SNAPSHOT / CLICK / TYPE / RELOAD / BACK, site-import drop, SFTP plan, hanging MEDIA/UTILITIES legends.

What landed on top of that (this is the full `d86aacd` → HEAD delta, not only the WEB-cursor slice):

**Gold pointer is the whole desk.** `gg-desk` drives GG AI Desktop with a visible Breeze Light gold cursor, not a web-only gadget. MOVE / CLICK / HOVER / TYPE / KEY / SNAPSHOT / FIND. SNAPSHOT returns a label map of visible chrome (`WEB @763,863 [workspaceKindWEB]`). FIND walks QML `childItems` only — never `QObject.children()` into Chromium. Heavy surfaces (WebEngine, TUI cell grid, code editor) are skipped; workspace chrome is seeded from the workspace Loader so CODE / TERMINAL / WEB / SITE / the address field stay findable.

**WEB tab is hands after eyes.** An approved visible-WEB action automatically
switches the workspace to WEB and waits for the pane; you do not need to
manually focus the tab. Then page DOM: snapshot, hover, click, type, scroll.
`open URL` types the address bar and goes. New tabs: click `+` or middle-click
a link. The command/result bridge uses the per-user writable runtime
directory, so a read-only model workspace cannot break the visible WEB
transport. Secret values never enter chat or logs. one.com / wp-admin stay RED
and require the active task-scoped authorization. No hidden HTTP.

**Visible WEB drive.** MOVE / HOVER / SCROLL / WAIT / STAGE / FORWARD / TAB_*. Gold 24px cursor pack. After in-page scroll, `view.png` is grabbed after a paint so it matches the new viewport, not the old top. WebEngine loads only when the WEB tab is current.

After visible login/2FA, `klar`, `fortsätt` or `prova igen` resumes the latest
already approved chat task. Those short handoff words never approve a waiting
task; a waiting task still accepts only `ja`/`nej`.

**TUI prompt is the `>` box.** Overlay `grokTuiPrompt` sits on the input row, not the hint row. TYPE clicks the target then sends keys character-by-character so the GUI does not deadlock.

**Stability.** Terminal grid paint clamps overflow. FIND/CLICK miss returns nearby names. Python host edits still need a desktop restart; QML often RELOAD.

Drive it from Grok TUI:

```text
python3 gg-desk snapshot
python3 gg-desk click --name workspaceKindWEB
python3 gg-web snapshot
python3 gg-web click "text=RINGAR"
```

`stage` still loads a local rehearsal page. Live `goldgoblins.se` OPEN is RED
and pauses for the active task-scoped approval in chat; the visible operator
carries the internal authorization binding after approval.

**Screenshot.** Same desk capture as the previous drop (`docs/gg-ai-desktop.png`). No new picture this round.

Unchanged: GROK TUI as motor, no GGUF in git, `GENERAL_ACTION_AUTHORITY` NONE.

## Patch notes · 2026-09-05 · marketplace, work lamps, mandate rail, WEB operator

What GitHub had until this push (`269f430`, 4 Sep 2026): 60 Hz TMOG meters, live spectrum, FM dial, a MARKETPLACE *tab* between CRYPTO and TMOG, BufferMark on frames that wait, GROK TUI default.

What landed on top of that (this is the full `269f430` → HEAD delta, not only the mandate/WEB slice):

**MARKETPLACE is a catalog.** Pages CATALOG / REGISTER / RECEIPT / ELEMENTS / LIVES / ACTIVITY. Listings are ELEMENT, SUBSTANCE or OBJECT. Periodic elements mint as paper receipts (`list_element`). Objects carry composition (parts + mass) and previous lives; `rebirth_item` mints a new object that inherits those parts. Identity-hash stays on paper buy; state-hash moves. Merkle catalog, paper/testnet only, authority NONE. No nested MARKETPLACE GgFrame.

**Colored work lamps.** Chat footer has five dots — CPU (green), GPU (purple when present), NET (gold), DISK (red), CHAT (silver). They blink from the same 60 Hz `tmogPulse` when that resource is actually working. CHAT also follows GROK TUI I/O (`chatIoActive`) without double-stepping the pulse. Composer Send becomes a marching BufferMark + Stop while busy. TMOG DISK card has a red lamp on the hanging legend when disk I/O is live. GgFrame BufferMark still only shows when that frame is waiting.

**TMOG list pages are real rows.** SYSTEM / USERS / CONNECTIONS / DISK / FREQ / STARTUP / APPS / SERVICES fill with dict rows, not bare strings. `TmogRow` for lists, `TmogRail` hanging legends, right-click copy, scroll inside the frame. IPv4/IPv6 decode, `core_count`, `gpu_busy`, RAPL energy. Disk fill bar and spring-damped net/disk sparks stay.

**Mandate rail.** The visible **AUTHORITY** lane is always `TASK_SCOPED` for
the active chat/task. A separate **MANDATE** row shows `NONE`, `WAIT`, or the
approved task state and then reports `ALL_TASK_SCOPED_EFFECTS`. Yellow/red
work pauses in the same chat for a simple human `ja`/`nej`; the internal grant
remains bound to that task. Once approved, the internal task token is attached
automatically to the visible WEB, desktop and SFTP operator helpers.

**Visible WEB operator.** Agent web actions (OPEN, SNAPSHOT, CLICK, TYPE, RELOAD, BACK) run in the workspace **WEB** tab, not a hidden browser. RED one.com / wp-admin actions carry the active task-scoped authorization; secret values never enter chat or logs.

**Site import drop.** Drop a zip in the local `site-import/` folder; it unpacks into the local SITE copy and skips `wp-config.php`.

**SFTP plan.** `sftp_operator` builds BatchMode get/put for `robots.txt` and `gg-site-completion.php` using `ssh-agent`. No password in config. Live PUT is RED and requires the active task-scoped authorization.

**MEDIA / UTILITIES chrome.** `MEDIA / UTILITIES` and `RADIO · NO RF` hang on the strip frame like the other GgFrames.

**Screenshot.** `docs/gg-ai-desktop.png` is the desk capture for this drop: mandate row, WEB host, hanging MEDIA/UTILITIES legends, GROK TUI. Marketplace pages and the work lamps are in the tree the screenshot sits on.

Unchanged: GROK TUI as motor, no GGUF in git, `GENERAL_ACTION_AUTHORITY` NONE. Python host edits still need a desktop restart; QML often RELOAD.

## Patch notes · 2026-09-04 · 60 Hz TMOG + live spectrum

What GitHub had until this push (`6bdf2a8`, 2 Sep 2026): GROK TUI default chat, PTY GUI-spin fix, 18-dot spectrum, 1 s radio buffer.

What this patch changes on top of that:

**TMOG is 60 Hz live meters.** Summary/performance/list are Loaders (only the open page exists). Sparks paint `Canvas.Immediate` with antialiasing. `tmogPulse()` is a cheap ~0.3 ms tick; the process table still snapshots about once a second. nvme/pch hwmon stays off the live path.

**Spectrum follows the audio.** FFT bands pump on their own (~125 Hz), not behind a status IPC. The strip paints every 8 ms. Each of the 120 columns is its own LED stack: punch up, fall LED by LED. SPECTRUM/CLIAMP labels and extra buffer marks are gone so the meters get the width. `playing` comes from the live pulse, so LEDs light while you hear the station.

**FM dial.** 87.5–108 MHz under the LEDs. Click snaps to the nearest SR preset. `probe_rf_frontend` is `NO RF` on this HP (RTL8822BE is 2.4/5 GHz WiFi, not FM). An RTL-SDR (`0bda:2838`) or `/dev/radio0` is the real RF path; do not pretend WiFi can demodulate broadcast radio.

**MARKETPLACE** sits between CRYPTO and TMOG. Buffer marks on frames that are actually waiting.

**Screenshot.** `docs/gg-ai-desktop.png` is this drop: TMOG 60 Hz meters, live spectrum, FM dial, MARKETPLACE, MEDIA/UTILITIES, CRYPTO, GROK TUI.

Unchanged: GROK TUI as motor, no GGUF in git, ACTION_AUTHORITY NONE, network NONE. Python host edits still need a desktop restart; QML often RELOAD.

## Patch notes · 2026-09-02 · lag pass

What GitHub had until this push (`fd6e733`, earlier 2026-09-02):

- DRAW desk, interactive desktop, MEDIA/UTILITIES strip, CRYPTO, ledger chrome, shell load
- GROK TUI on a native grid, but it was not guaranteed to be the chat from the first frame
- Typing and clicks inside this program could lag 0.25–0.5 s while other apps stayed fine

What this patch changes on top of that:

**GROK TUI is the default chat.** Start the program and Grok is already in the terminal. QWEN and GROK WORKER are opt-in. Chromium/WebEngine does not boot with the process.

**PTY no longer pegs the GUI thread.** Qt6 `QSocketNotifier.activated` was overwriting the terminal id with `Type.Read`, so the PTY never drained and the main thread spun ~80 % CPU. Keys and clicks waited on that loop.

**Spectrum is LED dots again.** 120 columns × 18 stacked LEDs, color by height — not solid bars that recolor as a whole.

**Radio.** Stream buffer is 1 s (3 s was audible lag; 750 ms underran). The bottom MEDIA/UTILITIES strip follows RADIO when you start a station in the workspace.

Still open: the desk is not fully AAA or lag-free. Function first, visualization as a cheap overlay.

## Patch notes · 2026-09-02 · DRAW / media strip

What GitHub had until that push (`7ca8453`, 27 Aug 2026):

- Workspace hosts CODE, TERMINAL, WEB, EXTERNAL, SITE, **MEDIA**, **CRYPTO**, **TMOG**
- GROK TUI on a native terminal grid (not Chromium)
- Screenshot of that drop (`docs/gg-ai-desktop.png`)
- Control plane, Safe Tools, Limited Write, task-bound autonomy as before

What this patch adds on top of that:

**DRAW.** New workspace host. Built-in sketch pad (brush, eraser, shapes, layers, undo, PNG) plus real desks when they are on PATH: Krita, GIMP, Inkscape, darktable, KolourPaint. Chat intents like `rita`, `draw`, `gimp` switch to DRAW.

**Interactive desktop.** Settings → Layout → Interactive desktop. The window goes frameless, stays below other windows, and fills the work area. SETTINGS in the header, DESKTOP there to return to a normal window.

**MEDIA / UTILITIES strip.** The bottom bar is a real player, not a reserved placeholder. MUSIC / RADIO / TV / GAME / FETCH, transport, volume, 120-bar spectrum with peak hold, 10-band EQ, seek when duration is known. Radio uses cliamp. TV/video stays in the workspace hole. GAME uses libretro in-hole for GB/GBC/GBA/NES plus the user's own files under `~/ROMs/`.

**CRYPTO desk.** Live Lightweight Charts, watch-only Solana pubkey, paper books GG / STOCH+RSI / DCA / DCA+SWING, flash-arb lab, trader lots on the local test validator. Telemetry rail shows CRYPTO holdings. Mainnet stays `MAINNET_NOT_ARMED`.

**Ledger chrome.** Stock Qt Fusion buttons, switches, sliders, checkboxes and fields are replaced by `GgButton`, `GgSwitch`, `GgSlider`, `GgCheck`, `GgField` and an interactive `GgScrollBar`. Settings, Live Aid, DRAW, WEB address, crypto pubkey and the terminal line use the same language as the frames.

**Shell load.** Startup walks the real QML dependency graph. No fake timer, no unrelated vendor dump in the load queue. RELOAD still uses `shellNonce`.

Unchanged: GROK TUI as motor, no GGUF in git, no `/shell` or `/exec`, network authority NONE, ACTION_AUTHORITY NONE.

## Control & Bootstrap Plane v1

The Workbench now has a typed local control plane. Control commands are parsed
before the single-process busy gate, so an active model or runner can always be
inspected or stopped without waiting for normal chat routing.

```text
/help | /commands
/status [TASK_ID]
/tasks
/inspect TASK_ID
/stop [TASK_ID]
/logs TASK_ID [TAIL]
/diff TASK_ID
/resume TASK_ID
/cleanup TASK_ID
/doctor
/context
```

`/stop` is also exposed as a real composer button. It sends TERM and schedules
a KILL fallback after 3000 ms. A stop with no active work is idempotent. The
small critical section used for an already approved atomic file replacement is
deliberately not interruptible; its rollback contract must finish.

Bootstrap development reuses the existing task-bound `SELFDEV_MAIN_PY_V1`
candidate engine:

```text
/bootstrap GOAL
/diff TASK_ID
/approve-task TASK_ID CANDIDATE_SHA256 BASE_HEAD
/reject-task TASK_ID CANDIDATE_SHA256
```

`/bootstrap` may change only the runtime candidate for
`main.py`. The model cannot select a path, executable,
command, environment, network target, authority or approval. Its semantic
grammar is finitely bounded to prevent an unclosed WHY field from consuming the
entire prediction budget. Persistent apply requires the exact task id,
candidate SHA-256 and base HEAD; the apply runner then revalidates the clean
repository, all bound hashes, Python compilation and the fixed regression
suite before an atomic replacement. It has no commit authority.

There is intentionally no `/shell`, `/exec`, arbitrary argv/path authority or
network authority.

This source slice extends the contract-locked GG AI Desktop product baseline.
The local chat bridge, fixed GREEN Safe Tools, explicit current-QML Limited
Write, task-bound autonomy and the typed control plane are connected. Network,
the external orchestrator, Operator Terminal input, arbitrary commands and
arbitrary paths remain disconnected.

## Canonical product grammar

```text
CHAT
= UNIVERSAL OPERATIONAL STREAM

WORKSPACE
= VISUAL MULTI-OBJECT SURFACE

PRIMARY INPUT
= USER INTENT
```

The UI is intent-native. Chat owns conversation, operational context and
contextual work objects. Workspace owns visual objects being viewed or edited.

## Real UI state versus synthetic fixture

Two provenance classes are mandatory:

```text
REAL_UI_STATE
SYNTHETIC_UI_FIXTURE
```

A real composer submission is `REAL_UI_STATE`. It inserts the user's message
into the local UI stream together with the deterministically resolved
workspace target.

The Local Chat Bridge emits only validated runner output. If the local runner
cannot produce a bound response, the next real UI node reports the blocker
truthfully:

```text
LOCAL CHAT BRIDGE · RESPONSE VALIDATION FAILED
runner evidence retained locally
```

No synthetic model answer is generated.

`SYNTHETIC_UI_FIXTURE` exists only to demonstrate future CODE, TERMINAL,
RUNNER, Live Aid and workspace renderers. Every fixture is visibly marked
`DEMO / SAMPLE` and may not claim real execution, real authority, real PASS,
or fabricated progress.

## Composer / future bridge seam

Composer submit already carries:

```text
text
resolved_context_reference
resolved_workspace_object_id
```

This is the stable seam used by the connected local bridge handler.

## Workspace objects and @current

Workspace tabs have stable object IDs. The selected object determines
`@current`. A tab change is real local UI state even when the displayed
renderer content is a sample fixture.

## Activity grammar

`GG_NEVER_SILENT_WHILE_BUSY=TRUE`

Supported states:

```text
IDLE
QUEUED
STARTING
RUNNING
STREAMING
GENERATING
WAITING
WAITING_FOR_USER
BLOCKED
STOPPING
PASS
FAIL
CANCELLED
TIMED_OUT
```

`FAKE_PROGRESS=FORBIDDEN`.

A percentage is displayed only when a real percentage is known. Otherwise the
UI uses an indeterminate activity indicator plus phase, elapsed time and last
activity when those real values exist.

## Visual language

The first theme is `GG Obsidian / Ledger`:

- dark neutral graphite surfaces;
- thin silver/grey borders;
- editorial monospace labels;
- restrained semantic accents;
- border legends as component syntax;
- compact peripheral telemetry;
- no neon dashboard treatment.

Keep this language consistent across tabs. Use the shared frame syntax and
the existing TMOG navigation as references: white/light gray border legends,
neutral button fills, gray focus outlines and gray selected tabs. Accent colors
belong in semantic text, small status lamps and plotted data; do not fill whole
buttons or major panels with an accent color. External product research may
improve information hierarchy and workflows without creating a separate theme.

## Safety boundary

```text
THINKING_AUTHORITY != ACTION_AUTHORITY

GENERAL_ACTION_AUTHORITY=NONE
NETWORK_AUTHORITY=NONE
MODEL_INTEGRATION=ENABLED_LOCAL_CHAT
ORCHESTRATOR_INTEGRATION=DISABLED
OPERATOR_TERMINAL_PROCESS=DISABLED
REAL_COMMAND_EXECUTION=FIXED_GREEN_SAFE_TOOLS_ONLY
ARBITRARY_EXEC_AUTHORITY=NONE
SHELL_AUTHORITY=NONE
```

The published local model runner remains byte-frozen and is reachable only
through the validated local chat request/response contract.

## Phase lifecycle

This source is Phase A only:

```text
PHASE A
source/config/tests
→ Code Gate
→ offscreen runtime
→ implementation commit
→ STOP

PHASE B
separate visible Wayland preview
→ operator evidence
→ STOP

PHASE C
SYSTEMSTATUS COMPLETE_LOCAL
→ separate closure commit
```

`COMPLETE_LOCAL` is intentionally not asserted by this source slice. Visible
preview evidence is required first.

## Source layout

The QML entrypoint remains `qml/Main.qml`. Reusable product grammar now lives
under `qml/components/`:

- `GgFrame.qml`, `GgButton.qml`, `GgSwitch.qml`, `GgSlider.qml`, `GgCheck.qml`, `GgField.qml`, `GgScrollBar.qml`
- `ActivityStrip.qml`
- `ChatNode.qml`
- `WorkObject.qml`
- `WorkspaceSurface.qml`
- `TelemetryRail.qml`
- `ContextComposer.qml`
- `UtilitySurface.qml`, `MediaSurface.qml`, `CryptoSurface.qml`, `TmogSurface.qml`, `DrawSurface.qml`

The frozen local-AI contract, schemas and published model runner remain
unchanged.

## Current functional path

```text
LOCAL CHAT BRIDGE
→ LOCAL MODEL IN REAL CHAT
→ FIXED GREEN SAFE TOOLS
→ EXPLICIT LIMITED WRITE
→ TASK-BOUND AUTONOMY / BOOTSTRAP
→ TYPED CONTROL, STOP, RESUME AND EXACT APPROVAL
→ OBSERVE → REPAIR → VERIFY
```

## GPTUI (Codex)

Select **GPTUI** beside **GROK TUI** in the lower-left chat footer (also in Settings). Codex CLI runs inside Universal Operational Stream with its own PTY and terminal grid. Switching engines preserves both running terminal sessions. The selected engine is saved with desktop settings.

Requires `codex` on PATH. Sign in through Codex when prompted; use `/model` to select a model available to your account and `/resume` to reopen a Codex conversation. GPTUI sessions are saved in the same local chat catalog as Grok and resume in the shared GoldGoblins workspace. Both motors read the workspace `AGENTS.md`, which points at the live knowledge-tree HEAD and its verified sources. GPTUI starts Codex with `--dangerously-bypass-approvals-and-sandbox` (YOLO): Codex has no sandbox boundary and does not pause for its normal CLI approvals. The existing `CODEX_HOME`, `AGENTS.md`, OmniGPT profile layer, agents, skills and plugins remain enabled; the flag changes execution permissions, not instruction or authority precedence. Restart GG AI Desktop after installing this Python backend change.

## GAME ENGINE · NPC progression and gear pursuit

NPCs now have persistent level, XP, stats, spec/talents, professions, paragon,
ascension and derived power. Their power comes from the real equipped item
instances, including rarity, quality, sockets, runes/runewords, enchants and
rolled affixes. NPCs with a scavenging role seek real ground/container loot,
compare it against their current slot and equip only a genuine upgrade; trade,
vendor sales and NPC crafting use the same atomic path.

The living-world loop now also has real bounded combat, retaliation, defeat
loot, quest objectives/rewards, faction reputation and occupation schedules.
Rich 3D and DOS mode consume the same state, including SAVE/LOAD of the
simulation clock; the next layers are richer dialogue, population-scale
crowds and more authored assets/content.

## Standalone game client and launcher

GAME ENGINE and EXT remain the creation tools. The separate Gold Goblins
player window loads the same world and Blender-exported runtime assets, then
shows its own HUD, ability bar, pause menu, graphics settings, interface
options and built-in addon toggles. It does not show the workbench navigation,
diagnostics or authoring inspector.

Run `packaging/game/run-gg-game.sh` to open the launcher from the current
workspace. In development mode it always uses the current local source. Run
`packaging/game/install-gg-game-desktop.sh` to add its icon and desktop shortcut.
For another Linux x86-64 computer, build
`python3 tools/package_gg_game_release.py --version v0.1.0`, attach the
resulting `gg-game-linux-x86_64.tar.gz` to a stable GitHub Release, and install
that archive. Installed launchers check releases at startup, download the
matching package, verify its SHA-256 digest, and keep versioned local copies.
Remote changes are available only after a game package is published; the local
development launcher never writes over the editor checkout.
