---
name: gg-live-eyes
description: Visually observe GG AI DESKTOP, Blender EXT or a video URL while working, using a bounded 25 fps RAM capture and timestamped frame sequences. Use for visual feedback or motion/video inspection, not as a substitute for measurement or a claim of complete understanding from sparse samples.
---

# GG live eyes

The screen is captured at **up to 25 fps**. Windows uses short on-demand
observations; Linux can keep a bounded capture service. Model interpretation is tool-driven;
capture speed is not reasoning speed. Motion previews occupy a ring of up to
six seconds, limited to 32 MiB of image data; detailed screens can shorten that
window. A single latest RGB detail frame uses at most another 32 MiB; native
detail images are encoded only on request. Status reports both allocations.
Pipeline working buffers and encoding need additional temporary RAM.
No video archive or persistent bitmap cache is
created. The capture expires after 15 minutes without observation requests or
four hours per session. KDE can reconnect on the next authorized observation;
use start if an older client needs it. Capture does not itself grant a new task.
MCP image delivery also starts the existing Codex bitmap-history guard for its
own home. That removes selected image payloads from durable rollouts after
delivery; do not describe this as a guarantee that Codex never writes them.

## Window and screen observation

Use the `gg-eyes` MCP tools when connected. The same tools are callable here:

```text
python3 -B gg-eyes start
python3 -B gg-eyes status
python3 -B gg-eyes frame
python3 -B gg-eyes clip --seconds 2 --fps 25
python3 -B gg-eyes stop
```

### Windows

Run `gg-eyes.cmd` from the workspace (the `python3` Windows Store alias may
not be a Python installation). `frame` and `clip --seconds 2 --fps 25` default
to GG's own window, including when other apps cover it. This uses the installed
Qt Windows.Graphics.Capture backend in a hidden, short-lived worker, without
asking the app's UI thread to render. `--target screen` explicitly selects the
primary screen through Win32/Pillow instead. There is no silent screen fallback.
The worker has a 256 MiB process memory
limit and an eight-second request deadline; a timeout stops only that helper
and its descendants. The app's Qt UI is never asked to render a screenshot.
The preview is at most 960×540, the JPEG ring at most 32 MiB / six seconds,
and no image files or background capture service are created.
Use this Windows path for observations. `gg-desk snapshot --visual` still
uses synchronous Qt capture and is not the Windows eyes provider.

Windows CLI images return an MCP-style `content` JSON envelope directly over
stdout. Parse that result inside a tool adapter and display each image block
with `image(...)`; print only the text metadata, never the base64 payload.
Do not pass this output to a disk image file. MCP also delivers images directly.
`start` reports `ready`, not `live`. During a request, `status` reports
`capturing`; the app shows **ÖGON · FÅNGAR**. After a successful request it shows
**ÖGON · NYSS** for three seconds (`observed`), then `off`. This short cue makes
single-frame observations visible without pretending a capture daemon is live.
Current fps/frame age are cleared after completion; explicitly named last-
observation fields describe the completed request. A failed request briefly
shows `error`. The stop control cancels active Windows screen workers and clears
the cue; stopped requests cannot publish a late success.
The desktop and CLI share at most 16 KiB of activity metadata in a named Windows
RAM mapping. It contains no images, URLs or credentials and creates no image
file or background capture service. The Windows video decoder workflow below
also publishes activity as **ÖGON · VIDEO**; stop cancels its owned resolver/
decoder. It is distinct from desktop screen capture and does not imply audio
analysis or a continuously watched screen.
A delivered observation reports its actual fps,
coverage, gaps and capture timestamps. On Windows `--age` is unsupported since
no frames survive the request. Inspect chronological clip sheets, or request a
fresh detail frame instead.

Both `frame` and `clip` accept `--region X Y WIDTH HEIGHT` on Windows. These
are physical pixels of the selected target, selected from an inspected full frame.
GG-window images return `image_to_window` mapping directly to GG's logical
client coordinates for its existing yellow pointer and virtual keyboard.
Use `gg-eyes.cmd frame --window-title "EXACT TITLE"` (or the same option on
`clip`) for a separate GG-owned Windows dialog. The title must match one
visible, unminimized window in the verified GG main process and its ownership
chain. The capture stays in RAM and does not focus the window. No match,
ambiguity, ownership loss or window replacement fails without screen fallback.
Returned `window_role` distinguishes `main` and `dialog`; a dialog's
`image_to_window.window_title` is the exact selector for
`gg-desk.cmd --window-title "EXACT TITLE" snapshot`, `find`, or ordinary input.
Use the default gg-desk target for the main window. Named dialog input needs
a normally restarted desktop with the v2 window-command reader; an older
desktop rejects this schema rather than applying the input to its main window.
The dialog must be a GG-owned Qt Quick dialog; native non-Qt windows are
unsupported. Re-observe after state changes and use the returned mapping for
that dialog. Default main-window capture and input remain unchanged.
For GG's Qt folder picker, `gg-desk.cmd --window-title "EXACT TITLE" key Ctrl+L`
opens its path editor. `key Ctrl+A`, then `key Backspace`, clears the selected
path; `type --x X --y Y "PATH"` types at the observed field coordinates.
`key Enter` follows the edited path before the normal Open/Cancel choice.
These two shortcut keys are dialog-only v3 commands and require a normally
restarted desktop with the matching reader. Older readers reject them before
input; they do not become main-window shortcuts. Typing retains the existing
focus, window, sensitive-field and active-task checks.
Capture does not activate GG or move the physical mouse. Keep `gg-desk` input
inside GG; use `gg-web` for its embedded page content. A minimized, replaced
or ambiguous GG window fails clearly. Native embedded-child coverage must be
verified visually for the surface being used. Static windows may produce fewer
new frames than requested; inspect actual coverage rather than assuming 25 fps.
Use a region to make moving details readable in the clip sheets. `frame --crop`
still crops the returned image. The optional region is Windows-specific; omit
it for Linux captures. Stop/end the observation workflow when the task ends.

### Linux

On this authorized KDE workstation, GG's dedicated native capture executable
connects directly to the same bound screen. Reuse it during the approved task;
do not ask the user to reapprove ordinary observations. Status reports
`provider: kde-native` and `requires_selection: false`. The capture service
survives an app restart and retains its bounded RAM buffers and expiry limits.
Other environments can use the visible portal selector. Report actual provider
state; an installed helper or a start request alone does not prove a live image.
The Linux CLI returns image paths on **tmpfs**; open them with the image tool. MCP
returns images directly. Do not print base64 into chat or copy RAM images into
the repository, ordinary temporary directories or research archives.

Fetch a frame before work and after meaningful mouse/key or modeling steps.
Actually inspect it before continuing. For motion fetch a clip: every selected
frame appears in chronological contact sheets, labelled with frame times and
IDs. Native KDE uses capture-completion timestamps and has no compositor PTS;
PipeWire/video can supply presentation timestamps. Check actual fps, coverage,
frame age and gaps. Expand critical
frames with `frame --age SECONDS` or crop the latest image with
`frame --crop X Y WIDTH HEIGHT` while the frame remains in the ring.
Stale images fail rather than silently masquerading as current views.

The default latest frame uses native resolution, capped at 4096×2160. Motion
frames, including `frame --age SECONDS`, are smaller previews. Crop coordinates
refer to the requested frame's pixels, not to the preview's pixels by default.
For pixel details crop the latest native frame rather than enlarging a preview.
On Windows GG-window images use `image_to_window` directly. On screen images,
use the returned `image_to_monitor` mapping when available; convert source size
and monitor position and subtract the app window origin before driving the
approved visible `gg-desk` mouse/keyboard. An image does not prove
mesh integrity, correct weights, UVs, or animation data; inspect those directly
as needed. End capture when the visual task ends.

## Video inspection

```text
python3 -B gg-eyes video URL_OR_FILE --start 120 --seconds 2 --fps 25
python3 -B gg-eyes video URL_OR_FILE --start 120.5 --seconds 0.08 --detail
```

The video tool resolves public media links and decodes only the requested
interval through FFmpeg pipes. It returns decoder timestamps, not fabricated
playback times, and retains no full video file. It supplies visual evidence;
**it does not transcribe audio**. Separate observed visuals, spoken explanations,
on-screen text and assumptions. Captions containing music/lyrics are not
technical narration. Never claim the entire video was watched from one clip.

For a long tutorial, establish sections from its available metadata, inspect
representative visual passages, then examine relevant demonstrations densely
and track what intervals were actually observed. For animation examine the
whole short action at 25 fps; expand details where sheets are too small. Say
which portions and audio were not examined. A native video API can supplement
this only when that provider is connected and its use is authorized; do not
silently obtain keys, install model weights or create large downloads.
