# API Contracts

Internal Python module boundaries used across AutoReel Studio.

## `media_downloader.py`
- `download_media(url, dest_dir, kind="video", log_cb=None, cancel_event=None) -> str`
  - `kind`: `"video"` (MP4 up to 1920p) or `"audio"` (192k M4A).
  - Raises `ValueError` on invalid HTTP(S) URL, `ai_director.RenderCancelled` on `cancel_event`.

## `ai_director.py`
- `list_installed_models() -> list[str]` — queries Ollama; falls back to `["qwen3-vl:8b"]`.
- `plan_from_reference(ref_path, shot_plan, storyboard_path, model_name="qwen3-vl:8b", custom_rules="", log_cb=None, cancel_event=None) -> dict | None`
  - Returns `EditBlueprint.model_dump()` augmented with `drop_text`, `caption_bold`, `caption_italic`, `caption_size`, or `None` on failure.

## `font_manager.py`
- `resolve_caption_font(font_name="", font_style="clean_sans", italic=False, bold=True, log_cb=None) -> str`
- `resolve_watermark_font() -> str`

## `whisper_captions.py`
- `transcribe_words(audio_path, model_size="base", cpu_only=True, language=None, log_cb=None, cancel_event=None) -> {"text": str, "language": str, "words": list[dict]}`
- `group_words_to_phrases(words, max_words=4, max_chars=24, max_gap_sec=0.55) -> list[dict]`
- `resolve_ass_font_family(font_name="", font_style="bold_sans") -> tuple[str, str]` (`(family, fonts_dir)`)
- `write_ass_subtitles(phrases, out_ass_path, font_family="Poppins", primary_hex="#FFFFFF", highlight_hex="#FFD84D", bg_hex="#000000", box_style="soft_outline", y_pct=74, font_size=62, all_caps=True, karaoke=True, max_duration=None) -> int`

## `sfx_and_overlays.py`
- Constants: `OVERLAY_NONE`, `OVERLAY_KINETIC_HOOK`, `OVERLAY_TELEMETRY_HUD`, `OVERLAY_COMBO`, `OVERLAY_MODES`.
- `ensure_default_sfx_pack(sfx_dir=SFX_DIR) -> None`
- `resolve_sfx_events(shot_plan, keep_intro_count=0, total_dur=18.0) -> list[dict]` (`kind`, `time`, `gain`)
- `build_sfx_mix(events, total_dur, sfx_volume=0.55) -> tuple[list[str], str, list[str] | None]`
- `is_hyperframes_available() -> bool`
- `render_hyperframes_overlay(out_webm_path, mode, duration=3.5, hook_text="", telemetry_label="", watermark_text="", font_name="", font_style="bold_sans", accent_hex="#8B5CF6", text_hex="#FFFFFF", y_pct=20, start_delay=0.0, log_cb=None, cancel_event=None) -> str | None`

## `auto_reel.py` & `app.py`
- `auto_reel.render_reel(progress_cb=None, log_cb=None, cancel_event=None) -> str | None` — reads module-level runtime globals set by `app.run_studio(...)` and writes `OUTPUT_FILE`.
- `app.run_studio(...)` — Gradio streaming generator accepting 32 inputs from `generate_btn.click`; updates progress card, storyboard, logs, and output video.
