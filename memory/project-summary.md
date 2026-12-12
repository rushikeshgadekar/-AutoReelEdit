# Project Summary

**AutoReel Studio** is a local-first Windows vertical video editor (`1080×1920`, 60 fps MP4 via `h264_nvenc`) for turning raw motorcycle riding clips into Instagram Reels.

## Entrypoints & Runtime
- **Web UI:** `launcher_ui.bat` -> `app.py` (Gradio Blocks on `http://127.0.0.1:7860`, 32-input `run_studio` generator).
- **Headless / Probe:** `run_reel.bat` -> `auto_reel.py`; `diagnose.py` probes `reference/` and `output/` metadata and cut thresholds.
- **Environment:** `.\venv\Scripts\python.exe` (Python 3.14.3), PowerShell 5.1, `ffmpeg`/`ffprobe` 9.1, Node `v22.13.1`, local Ollama (`qwen3-vl:8b`).

## Pipeline & Key Modules
1. **Input & URL Fetch (`app.py`, `media_downloader.py`):** Stages local uploads or downloads MP4/M4A via `yt-dlp` (`download_media`).
2. **Analysis & Direction (`auto_reel.py`, `ai_director.py`, `font_manager.py`):** Detects reference cuts (`scenedetect`) or beats (`librosa`), optionally queries Ollama Vision (`plan_from_reference` -> `EditBlueprint`), resolves/downloads fonts (`assets/fonts/`), scans raw clips via single-pass CUDA decode, and builds a 17³ `.cube` Lab color-match LUT.
3. **Render, Overlays & Mux (`auto_reel.py`, `whisper_captions.py`, `sfx_and_overlays.py`):** Encodes segments (`GPU_SAFE_MODE` single-stream + 80°C guard), optionally renders transparent VP9 `.webm` overlays (`hyperframes@0.9.107` + local `gsap`) and karaoke `.ass` captions (`faster-whisper` from 16 kHz FFmpeg PCM), mixes procedural/custom `assets/sfx/` (`riser`, `impact`, `whoosh`) with `amix=normalize=0`, and fast-paths `-c:v copy` when overlays/subtitles are off.

## Key Decisions & Guardrails
- Keep `.py` modules at project root so `.bat` launchers stay valid (`ADR-001`).
- Pass FFmpeg-decoded `np.float32` audio into `faster-whisper` (workaround for `av>=19`) and decode HyperFrames `.webm` overlays with `-c:v libvpx-vp9` to preserve alpha.
- Honor `cancel_event` (`ai_director.RenderCancelled`) across all long-running steps.

## Verification & Unknowns
- **Checks:** `.\venv\Scripts\python.exe -m py_compile ...` and `.\venv\Scripts\python.exe tests\smoke_test.py`.
- **Unknowns / Unverified End-to-End:** Live external `yt-dlp` downloads and a full `render_reel()` run with real riding footage and Ollama Vision have not been executed in automated tests.
