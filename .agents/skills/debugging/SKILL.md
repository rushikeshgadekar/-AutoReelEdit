---
name: debugging
description: >-
  Targeted debugging workflow for FFmpeg, NVENC, Ollama Vision, yt-dlp, faster-whisper,
  HyperFrames, and Gradio issues in AutoReel Studio.
---

# Debugging Workflow

1. Check `memory/known-issues.md` first for previously solved pitfalls.
2. Reproduce with the smallest input (`tests/smoke_test.py`, `diagnose.py`, or synthetic FFmpeg clip) rather than full Reel renders.
3. Isolate by stage:
   - **Reference/cuts/audio:** inspect `auto_reel.py` Stage 1 (`analyze_reference_reel`, `get_beat_intervals`) or run `diagnose.py`.
   - **Vision AI:** verify Ollama is up (`ollama list`) and inspect `ai_director.py` (`EditBlueprint`).
   - **URL download:** test `media_downloader.download_media` directly.
   - **Whisper captions:** verify FFmpeg 16 kHz `f32le` decode + `.ass` output in `whisper_captions.py`.
   - **HyperFrames:** verify `HYPERFRAMES_BROWSER_PATH`, `--workers 1`, and `-c:v libvpx-vp9` before `-i overlay.webm`.
4. Fix the root cause cleanly; add a regression check in `tests/smoke_test.py` and record non-obvious fixes in `memory/known-issues.md`.
