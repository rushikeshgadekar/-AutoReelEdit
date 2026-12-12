# System Architecture

AutoReel Studio is a local-first Windows pipeline that converts raw riding clips into 1080×1920 @ 60 fps vertical Reels on an NVIDIA GPU (`h264_nvenc`).

## Pipeline Stages (`auto_reel.render_reel`)
1. **Input Staging (`app.py` + `media_downloader.py`)**
   - Stages uploaded clips, reference Reel, and fallback music into a per-run temp workspace (`stage_root`).
   - If URLs are provided (`ref_url` / `music_url`), `yt-dlp` fetches MP4 video or M4A audio on demand.
2. **Stage 1 · Structure & AI Director (`auto_reel.py` + `ai_director.py`)**
   - *Reference mode:* `analyze_reference_reel` detects scene cuts via `scenedetect.ContentDetector` (falls back to `librosa` beat intervals if a single continuous shot). If `USE_AI_DIRECTOR`, `ai_director.plan_from_reference` builds a storyboard grid and queries Ollama (`qwen3-vl:8b`) for structured `EditBlueprint` JSON (intro shot count, caption text/position/typography, FX flags).
   - *Beat-sync mode:* `get_beat_intervals` finds peak-energy beat segments from `music_path`.
3. **Stage 2 · Clip Scan & Color Match (`auto_reel.py`)**
   - `analyze_clips_parallel` scores candidate riding windows for motion/sharpness/orientation and samples Lab color stats if `MATCH_REFERENCE_COLOR` is enabled.
   - `generate_reference_lut` writes a `.cube` LUT (`temp_segments/ref_style.cube`) when matching a reference Reel.
4. **Stage 3 · Segment Render (`auto_reel.py` + `font_manager.py`)**
   - `match_segments_to_plan` pairs shot durations to top-scoring clip segments.
   - `_render_one` encodes each intro/riding segment to `1080x1920`, `60 fps` with `h264_nvenc` (zoom punch, flash, speed ramp, LUT/eq, optional `drawtext` hook & watermark, thermal guard + `GPU_SAFE_MODE` single-stream pacing).
5. **Stage 3b · Optional Overlays & Captions (`sfx_and_overlays.py`, `whisper_captions.py`)**
   - *HyperFrames:* Renders transparent VP9 `.webm` overlays (`Kinetic Hook Card`, `Rider Telemetry HUD`, `Hook + Telemetry Combo`) via Node + local GSAP + system Chrome.
   - *Whisper:* Decodes target audio segment to 16 kHz mono float32 PCM via FFmpeg, runs `faster-whisper` (`cpu`/`int8` in safe mode), and writes styled `.ass` subtitles.
6. **Stage 4 · Audio Mux & Final Composite (`auto_reel.py`)**
   - Concatenates `seg_*.mp4`, optionally mixes clip audio, soundtrack, and `assets/sfx/` (`riser`, `impact`, `whoosh`) via `amix=normalize=0`.
   - Fast-paths `-c:v copy` when no HyperFrames/Whisper overlay is active; otherwise runs one `h264_nvenc` composite pass (`libvpx-vp9` alpha overlay + `ass=` filter).
