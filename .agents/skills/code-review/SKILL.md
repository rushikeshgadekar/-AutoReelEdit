---
name: code-review
description: >-
  Focused review checklist for AutoReel Studio diffs covering cancellation, FFmpeg filters,
  GPU/VRAM safety, Windows path escaping, and UI-to-backend wiring.
---

# Code Review Checklist

1. **Scope & Diff:** Inspect `git diff` or changed functions only; avoid re-reading untouched files.
2. **Thread & Cancellation Safety:** Long loops/subprocesses check `cancel_event`; temp dirs clean up in `finally`.
3. **FFmpeg Windows Paths:** Paths passed to `drawtext`, `lut3d`, or `ass` use `auto_reel.escape_ffmpeg_path(...)`.
4. **Audio/Video Integrity:** Audio streams normalized to 48 kHz stereo before `amix`; WebM alpha overlays decoded via `-c:v libvpx-vp9`.
5. **UI Parity:** `app.py` `generate_btn.click(inputs=[...])` matches `run_studio(...)` signature 1:1.
6. **Memory Hygiene:** Check that `memory/current-state.md` and `docs/` reflect any new files or contracts.
