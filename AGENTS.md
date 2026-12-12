# AGENTS.md — Shared Agent Conventions

## Runtime & Entrypoints
- **Python venv:** `.\venv\Scripts\python.exe` (Python 3.14.3 on Windows).
- **UI launcher:** `launcher_ui.bat` -> `app.py` (`http://127.0.0.1:7860`).
- **Headless CLI:** `run_reel.bat` -> `auto_reel.py`.
- **Node/HyperFrames:** `node` (`v22.13.1`) + `hyperframes_engine/node_modules/hyperframes/bin/hyperframes.mjs` (`0.9.107`).
- Keep root `.py` module paths unchanged so `.bat` launchers and shortcuts keep working.

## Engineering Guardrails
1. **Cancellation:** Every long-running step (`ffmpeg`, `yt-dlp`, `faster-whisper`, `hyperframes`, `ollama`) must honor `cancel_event` and raise `ai_director.RenderCancelled`.
2. **GPU & VRAM Budget:** In `GPU_SAFE_MODE`, keep single-stream NVENC/NVDEC and run `faster-whisper` on CPU (`int8`) so RTX 3080 Ti VRAM stays free for `qwen3-vl:8b` and `h264_nvenc`.
3. **FFmpeg & Codec Contracts:**
   - Decode HyperFrames transparent `.webm` overlays with `-c:v libvpx-vp9` before `-i`.
   - Normalize audio streams to `48000 Hz` stereo before `amix=...:normalize=0`.
   - Pass 16 kHz mono `np.float32` audio decoded by FFmpeg into `faster-whisper` (do not pass file paths directly because `av>=19` breaks `decode_audio`).
4. **Windows Shell:** PowerShell 5.1 only (use `;`, not `&&`).

## Memory Maintenance
- After architectural changes, add an ADR in `docs/decisions/` and update `docs/architecture.md` / `docs/api-contracts.md`.
- After completed features or discovered bugs, update `memory/current-state.md` and `memory/known-issues.md`.
