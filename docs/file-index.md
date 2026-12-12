# File Index

Runtime `.py` modules stay at project root so `launcher_ui.bat` and `run_reel.bat` remain valid.

| Path | Size | Role |
|---|---|---|
| `app.py` | 1292 lines | Gradio UI (`localhost:7860`), URL fetch handlers, live progress HTML, cancel lock, `run_studio` |
| `auto_reel.py` | 1284 lines | Core pipeline (`render_reel`), scene/beat analysis, GPU clip scan, LUTs, NVENC segment render, Stage 4 mux/composite |
| `ai_director.py` | 197 lines | `EditBlueprint` Pydantic schema, storyboard generator (`build_storyboard`), Ollama Vision planner (`plan_from_reference`), `RenderCancelled` |
| `font_manager.py` | 199 lines | Font alias map, Google Fonts downloader (`assets/fonts/`), `resolve_caption_font`, `resolve_watermark_font` |
| `media_downloader.py` | 80 lines | `yt-dlp` video/audio fetcher (`download_media`) with cancel hooks |
| `whisper_captions.py` | 254 lines | `faster-whisper` transcription via FFmpeg PCM (`transcribe_words`), phrase grouping, karaoke `.ass` subtitle writer |
| `sfx_and_overlays.py` | 459 lines | Procedural WAV SFX generator (`ensure_default_sfx_pack`), SFX scheduler/mixer, HyperFrames HTML/GSAP transparent WebM renderer |
| `diagnose.py` | 76 lines | Standalone CLI probe for `reference/` and `output/` metadata, brightness/motion stats, and cut thresholds |
| `tests/smoke_test.py` | — | Fast offline verification for imports, URL checks, SFX mix, and ASS output |
| `launcher_ui.bat` / `run_reel.bat` | 23 / 12 lines | Windows launchers for Gradio UI (starts Ollama if needed) and headless `auto_reel.py` |
| `director_rules.txt` | 1 line | Persisted custom AI Director style rules edited via the UI |
| `requirements.txt` | 10 lines | Python package dependencies for `venv/` |
| `hyperframes_engine/` | Node pkg | Local `hyperframes@0.9.107` + `gsap` runtime (do not scan `node_modules/`) |
| `assets/fonts/`, `assets/sfx/` | Media | Cached `.ttf`/`.otf` fonts and `riser.wav` / `impact.wav` / `whoosh.wav` SFX |
