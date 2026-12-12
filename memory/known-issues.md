# Known Issues & Verified Workarounds

1. **`faster-whisper` + `av>=19` `metadata_errors` TypeError**
   - *Symptom:* `av.open(..., metadata_errors="ignore")` fails on Python 3.14 (`av 19.0.2`).
   - *Workaround (implemented):* `whisper_captions.py` decodes audio via `ffmpeg` to 16 kHz mono `float32` PCM (`np.ndarray`) before calling `model.transcribe(...)`. Do not revert to passing file paths to `faster-whisper`.

2. **HyperFrames Node.js Version (`>=22.19` vs `v22.13.1`)**
   - *Symptom:* `hyperframes@0.10.x` aborts on Node `v22.13.1`.
   - *Workaround (implemented):* `hyperframes_engine/package.json` pins `hyperframes@0.9.107`. Do not upgrade `hyperframes` without upgrading system Node to `>=22.19`.

3. **HyperFrames Transparent WebM Alpha Decoding in FFmpeg**
   - *Symptom:* Default VP9 decode drops alpha (`yuva420p` stored via `ALPHA_MODE=1` tag).
   - *Workaround (implemented):* Always pass `-c:v libvpx-vp9` before `-i hf_overlay.webm`, and pass `HYPERFRAMES_BROWSER_PATH` + `--workers 1` (avoids 32s calibration) in `sfx_and_overlays.py`. Note: headless Chrome Crashpad fails inside restricted terminal sandboxes; run normally on Windows or outside sandbox.

4. **Mono Music Track + Stereo SFX `amix`**
   - *Symptom:* FFmpeg `amix` adopts the first stream's channel layout and defaults to `normalize=1` (ducking volume).
   - *Workaround (implemented):* Normalize `[0:a]`/`[1:a]`/`[sfx*]` to `48000 Hz` stereo and set `amix=...:normalize=0`.

5. **libass Font Weight Selection (`Bold=-1` Fallback)**
   - *Symptom:* Requesting `Bold=-1` (700) for SemiBold fonts like `Poppins-SemiBold.ttf` causes `libass` to fall back to `Arial-BoldMT`.
   - *Workaround (implemented):* `whisper_captions.py` sets `Bold=0` in the `ReelCap` ASS style so pre-resolved SemiBold/Bold font files match directly.
