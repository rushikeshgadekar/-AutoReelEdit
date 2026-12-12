# GEMINI.md — AutoReel Studio Instructions

Local-first vertical Reel editor (Python 3.14, Gradio, FFmpeg/NVENC, Ollama Vision, `yt-dlp`, `faster-whisper`, HyperFrames).

## Token-Optimization Boot Sequence
1. Read `memory/current-state.md` and `docs/file-index.md` first for any non-trivial task.
2. Read `docs/api-contracts.md` before changing module interfaces or UI inputs.
3. Locate symbols with `Select-String` and read only the target function/block (`<= 150` lines).
4. Load the matching skill in `.agents/skills/<name>/SKILL.md` only when needed.

## Never Scan or Read
- `venv/`, `hyperframes_engine/node_modules/`, `__pycache__/`
- `output/`, `temp_segments/`, `clips/`, `reference/`, `music/`, `luts/`
- `.github/`

## Fast Verification Commands
```powershell
.\venv\Scripts\python.exe -m py_compile app.py auto_reel.py ai_director.py font_manager.py media_downloader.py whisper_captions.py sfx_and_overlays.py
.\venv\Scripts\python.exe tests\smoke_test.py
```
