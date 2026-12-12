# AutoReel Studio

**A local-first editor for turning raw riding footage into vertical `1080 × 1920` 60 fps Reels.** Upload clips or paste a Reference Reel / music URL, let local Vision AI direct the cut style and typography, add optional `faster-whisper` karaoke captions, beat-drop SFX, and HyperFrames animated overlays, and render on your NVIDIA GPU.

---

## Quick Start

1. **Run the UI:** Double-click `launcher_ui.bat` (or run `.\venv\Scripts\python.exe app.py`).
2. **Open the Studio:** Visit **[http://localhost:7860](http://localhost:7860)** (opens automatically).
3. **Add media:** Drop your raw riding clips, then add either a **Reference Reel** (file or URL) or a **Music track** (file or URL).
4. **Click `Generate Reel`** and preview or download the finished MP4 from `output/`.

---

## First-Time Environment Setup

If setting up on a fresh Windows PC:

- **Python (`3.14` recommended):**
  ```powershell
  py -m venv venv
  .\venv\Scripts\pip.exe install -r requirements.txt
  ```
- **System tools on `PATH`:**
  - **FFmpeg & FFprobe** (with `h264_nvenc`, `libvpx-vp9`, and `libass`)
  - **NVIDIA GPU** with NVENC drivers
  - **Ollama** (`ollama pull qwen3-vl:8b`) for Vision AI directing
  - **Node.js `22.x`** + **Google Chrome or Microsoft Edge** (for HyperFrames overlays):
    ```powershell
    Set-Location hyperframes_engine
    npm install
    ```

---

## Pipeline Overview

```mermaid
flowchart LR
    A(["Open AutoReel Studio"]) --> B["Add raw riding clips<br/>Required"]
    B --> C{"Reference Reel<br/>(Upload or URL)?"}

    C -->|Yes| D["Fetch / stage Reference Reel"]
    D --> E{"Use Vision AI?"}
    E -->|Yes| F["Ollama analyzes storyboard & typography"]
    E -->|No| G["Use Manual Overrides"]
    F --> H["Scan clips & match segments"]
    G --> H

    C -->|No| I["Music track (Upload or URL)"]
    I --> J["Librosa beat-sync intervals"]
    J --> H

    H --> K["Render shots (NVENC) + optional<br/>Whisper captions, SFX & HyperFrames"]
    K --> L(["1080 × 1920 · 60 fps MP4 in output/"])
```

---

## How to Use Every Studio Section

### 1. Source Media (`01 SOURCE MEDIA`)
- **Riding Clips:** Upload one or more raw `.mp4`, `.mov`, or `.mkv` riding videos (or leave empty to read from `clips/`).
- **Reference Reel (Upload or `yt-dlp` URL):** Upload a reference MP4/MOV, or paste an Instagram Reel / YouTube Short / TikTok link into **Reference Reel URL** and click **Fetch** (or just click **Generate Reel** to fetch automatically).
- **Music · Fallback Track (Upload or `yt-dlp` URL):** Used when no Reference Reel is provided or the Reference Reel has no audio. Paste a YouTube/audio link into **Music URL** and click **Fetch**, or upload an audio file.

### 2. AI Director
- **Auto-Direct with Vision AI:** Queries your local Ollama model (`qwen3-vl:8b` by default) on a storyboard grid to copy the reference's intro shot count, reveal caption text, vertical placement, font family/color/backing style (auto-downloading Google Fonts into `assets/fonts/`), and FX (`zoom_punch`, `beat_flash`, `speed_ramp`, `vignette`).
- **Saved Editing Rules (`director_rules.txt`):** Persistent instructions injected into every Vision AI prompt.
- **Your Watermark Handle:** Subtle bottom-centered handle burned onto riding shots.

### 3. Audio & Color
- **Audio Source:**
  - **Reference / Music Only (Recommended):** Clean soundtrack only (at 100% Music Vol without SFX or speed offsets, reference audio copies unchanged).
  - **Mix Clip Audio Under Reference / Music:** Blends exhaust/road audio under the soundtrack.
  - **Mute Reference / Music (Raw Clip Audio Only for IG App):** Keeps only source clip audio so you can attach trending audio inside Instagram.
- **Auto-Match Reference Color:** Generates a custom 3D `.cube` Lab LUT matching the reference Reel's color tone with a daytime/nighttime brightness clamp. Without a reference, uses any `.cube` file in `luts/`.
- **GPU Load Mode:** **Safe & Cool** runs single-stream NVENC/NVDEC with thermal pacing (`80°C` guard) and runs `faster-whisper` on CPU `int8` so VRAM stays free for Ollama and NVENC. **Max Speed** enables multi-stream rendering.

### 4. Captions, SFX & HyperFrames
- **Whisper Word-Timed Captions (`faster-whisper`):**
  - Transcribes speech/lyrics from the active audio window (`tiny`, `base`, `small`, or `medium`) and burns styled `.ass` subtitles matched to your caption font.
  - Enable **Word Highlight (Karaoke)** for active-word pop coloring and adjust vertical position with **Caption Y %**.
- **Add Beat-Drop & Transition SFX:**
  - Schedules a `riser` before the drop, `impact` on beat hits, and `whoosh` on rapid cuts/speed ramps.
  - Starter WAVs are generated automatically in `assets/sfx/` (`riser.wav`, `impact.wav`, `whoosh.wav`); replace them with your own `.wav`, `.mp3`, or `.m4a` files to customize.
- **HyperFrames Animated Overlay:**
  - Renders `1080 × 1920` transparent VP9 WebM overlays via HTML/CSS + GSAP and composites them onto the final Reel:
    - **None:** Fast `-c:v copy` stitch (when Whisper captions are also off).
    - **Kinetic Hook Card:** Animated drop-title card (replaces static FFmpeg hook text to avoid duplicates).
    - **Rider Telemetry HUD:** Animated corner ride badge + handle pill.
    - **Hook + Telemetry Combo:** Combines both layers.
  - Customize with **HUD Badge Text** (e.g., `ZX-10R · CANYON RUN`) and **Overlay Accent Hex**.

### 5. Manual Overrides & Render Controls
- Expand **MANUAL OVERRIDES** to control intro shot count, manual hook text, fallback duration, and FX toggles when Vision AI is off or running in beat-sync mode.
- Monitor real-time stage progress, ETA, storyboard preview, and logs; click **Stop Render** anytime to cancel active FFmpeg, `yt-dlp`, Whisper, or HyperFrames processes cleanly.

---

## Headless Folder Mode (`run_reel.bat`) & Utilities

For batch/folder-driven runs via `run_reel.bat`:

| Folder | Put This Here |
|---|---|
| `clips/` | Raw riding clips (`.mp4`, `.mov`, `.mkv`) |
| `reference/` | Optional reference Reel |
| `music/` | Optional fallback soundtrack (`.mp3`, `.wav`, `.m4a`) |
| `luts/` | Optional `.cube` color LUT |
| `assets/fonts/` | Custom `.ttf` / `.otf` fonts |
| `assets/sfx/` | Custom `riser.*`, `impact.*`, `whoosh.*` audio |
| `output/` | Finished Reels and AI storyboards |

### Diagnostic & Verification Commands
```powershell
# Inspect reference/output media stats and scene-cut thresholds
.\venv\Scripts\python.exe diagnose.py

# Syntax check & fast offline smoke tests
.\venv\Scripts\python.exe -m py_compile app.py auto_reel.py ai_director.py font_manager.py media_downloader.py whisper_captions.py sfx_and_overlays.py
.\venv\Scripts\python.exe tests\smoke_test.py
```

---

## Project Structure

- **App & Pipeline:** `app.py`, `auto_reel.py`, `ai_director.py`, `font_manager.py`, `media_downloader.py`, `whisper_captions.py`, `sfx_and_overlays.py`, `diagnose.py`
- **Launchers & Deps:** `launcher_ui.bat`, `run_reel.bat`, `requirements.txt`, `hyperframes_engine/`
- **Docs & Memory:** `GEMINI.md`, `AGENTS.md`, `docs/` (`architecture.md`, `file-index.md`, `api-contracts.md`, `decisions/ADR-001.md`), `memory/` (`project-summary.md`, `current-state.md`, `known-issues.md`), `.agents/skills/`
- **Tests:** `tests/smoke_test.py`
