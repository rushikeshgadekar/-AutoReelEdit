import os
import html
import time
import shutil
import tempfile
import datetime
import threading
import gradio as gr
import auto_reel
import ai_director
import media_downloader
import sfx_and_overlays

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
RULES_FILE = os.path.join(PROJECT_DIR, "director_rules.txt")
AUDIO_MODE_SOUNDTRACK = "Reference / Music Only (Recommended)"
AUDIO_MODE_BLEND = "Mix Clip Audio Under Reference / Music"
AUDIO_MODE_CLIPS_ONLY = "Mute Reference / Music (Raw Clip Audio Only for IG App)"
GPU_MODE_SAFE = "Safe & Cool (Single-Stream + 80°C Guard)"
GPU_MODE_MAX = "Max Speed (Parallel GPU Streams)"
DEFAULT_RULES = (
    "- Keep meme/reaction intro shots when the reference is a meme-to-reveal Reel.\n"
    "- Copy the exact reveal caption text from the riding shots (ignore small @usernames).\n"
    "- Keep daytime motorcycle footage bright and punchy (turn vignette off for daytime)."
)
APP_CSS = """
body { background: #080b12 !important; }
.gradio-container {
    width: 100% !important;
    max-width: 1580px !important;
    margin-left: auto !important;
    margin-right: auto !important;
    padding: 28px clamp(16px, 3vw, 44px) 40px !important;
    color: #e8edf5 !important;
    font-family: Inter, "Segoe UI", sans-serif !important;
}
.gradio-container .main.fillable.app {
    width: 100% !important;
    max-width: 1580px !important;
    margin: 0 auto !important;
}
.gradio-container .main.fillable.app > .wrap {
    width: 100% !important;
    max-width: none !important;
    margin: 0 !important;
}
.gradio-container .main.fillable.app > .wrap > main.contain {
    width: 100% !important;
    max-width: none !important;
    margin: 0 !important;
}
#studio-hero {
    position: relative;
    isolation: isolate;
    overflow: hidden;
    padding: 26px clamp(22px, 4vw, 48px) 32px;
    margin-bottom: 24px;
    border: 1px solid #273147;
    border-radius: 24px;
    background: linear-gradient(115deg, #121827 0%, #111621 55%, #171a2c 100%);
    box-shadow: 0 22px 70px #00000030;
}
#studio-hero::after {
    position: absolute;
    z-index: -1;
    top: -190px;
    right: -80px;
    width: 520px;
    height: 420px;
    border-radius: 50%;
    background: radial-gradient(circle, #7357ff30 0%, #31c5c510 45%, transparent 72%);
    content: "";
    pointer-events: none;
}
.hero-topline, .hero-brand, .hero-state, .hero-features {
    display: flex;
    align-items: center;
}
.hero-topline {
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 30px;
}
.hero-brand { gap: 11px; }
.hero-mark {
    display: grid;
    width: 38px;
    height: 38px;
    place-items: center;
    border: 1px solid #8e7aff70;
    border-radius: 12px;
    background: linear-gradient(145deg, #7357ff40, #39d6c020);
    color: #d7ceff;
    font-size: 13px;
    font-weight: 800;
    letter-spacing: -.05em;
}
.hero-brand-name {
    color: #f4f5fb;
    font-size: 14px;
    font-weight: 700;
    letter-spacing: .01em;
}
.hero-brand-caption {
    display: block;
    margin-top: 2px;
    color: #7f8ba0;
    font-size: 10px;
    letter-spacing: .13em;
}
.hero-state {
    gap: 8px;
    padding: 8px 11px;
    border: 1px solid #2a3848;
    border-radius: 999px;
    background: #0d131db0;
    color: #aab8c9;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: .04em;
}
.hero-state-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #54ddb0;
    box-shadow: 0 0 12px #54ddb080;
}
#studio-hero .hero-eyebrow {
    margin: 0 0 9px;
    color: #a99aff;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: .16em;
    text-transform: uppercase;
}
#studio-hero h1 {
    margin: 0 0 10px;
    color: #f6f7fb;
    font-size: clamp(32px, 4vw, 52px);
    font-weight: 750;
    letter-spacing: -.045em;
    line-height: 1.03;
}
#studio-hero h1 span {
    background: linear-gradient(95deg, #b1a3ff, #72dfd1);
    background-clip: text;
    -webkit-text-fill-color: transparent;
}
#studio-hero .hero-description {
    margin: 0;
    max-width: 660px;
    color: #a5b0c1;
    font-size: 14px;
    line-height: 1.65;
}
.hero-features {
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 22px;
}
.hero-feature {
    padding: 7px 10px;
    border: 1px solid #344052;
    border-radius: 999px;
    background: #0c121c80;
    color: #c1ccda;
    font-size: 11px;
}
#studio-main {
    align-items: flex-start;
}
#studio-main .studio-panel {
    border: 1px solid #283347 !important;
    border-radius: 19px !important;
    background: linear-gradient(150deg, #111722, #0e141e) !important;
    box-shadow: 0 12px 32px #00000020;
    padding: 16px !important;
}
.studio-section-title {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 4px 0 13px;
    color: #e8edf5;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: .08em;
}
.studio-section-title span {
    color: #9c8bff;
    font-size: 10px;
    letter-spacing: .14em;
}
#studio-main label,
#studio-main [data-testid="block-label"],
#studio-main [data-testid="block-info"] {
    border: 0 !important;
    background: transparent !important;
    box-shadow: none !important;
    color: #aab5c5 !important;
    font-size: 12px !important;
}
#studio-main input:not([type="checkbox"]):not([type="radio"]),
#studio-main textarea,
#studio-main select {
    border-color: #2a3548 !important;
    border-radius: 11px !important;
    background: #0d131d !important;
}
#audio-mode-radio,
#gpu-mode-radio {
    border: 1px solid #2b3548 !important;
    border-radius: 12px !important;
    background: #0d131d !important;
    padding: 10px 12px !important;
}
#studio-main .option-toggle {
    min-height: 48px;
    padding: 11px 13px !important;
    border: 1px solid #35445a !important;
    border-radius: 12px !important;
    background: linear-gradient(145deg, #111b29, #0d151f) !important;
    transition: border-color .16s ease, background .16s ease, box-shadow .16s ease;
}
#studio-main .option-toggle:hover:not(:has(input[type="checkbox"]:checked)) {
    border-color: #65758d !important;
}
#studio-main .option-toggle:has(input[type="checkbox"]:checked) {
    border-color: #43caa5 !important;
    background: linear-gradient(140deg, #12342e, #10202d) !important;
    box-shadow: inset 3px 0 #53d9b2, 0 8px 18px #3cd9ae12 !important;
    outline: 1px solid #43caa5 !important;
    outline-offset: -1px;
}
#studio-main .option-toggle .checkbox-container {
    display: flex !important;
    width: 100%;
    align-items: center;
    gap: 10px;
    color: #c0ccda !important;
    cursor: pointer;
}
#studio-main .option-toggle .checkbox-container:has(input[type="checkbox"]:checked) {
    color: #eefbf6 !important;
}
#studio-main .option-toggle .checkbox-container::after {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 34px;
    min-height: 21px;
    margin-left: auto;
    padding: 0 7px;
    border: 1px solid #3a4659;
    border-radius: 999px;
    background: #172131;
    color: #91a0b4;
    content: "OFF";
    font-size: 9px;
    font-weight: 800;
    letter-spacing: .08em;
}
#studio-main .option-toggle .checkbox-container:has(input[type="checkbox"]:checked)::after {
    border-color: #43caa570;
    background: #12392f;
    color: #6ee6c4;
    content: "ON";
}
#studio-main .option-toggle input[type="checkbox"] {
    appearance: none !important;
    -webkit-appearance: none !important;
    flex: 0 0 20px;
    width: 20px !important;
    height: 20px !important;
    margin: 0 !important;
    padding: 0 !important;
    border: 1.5px solid #728096 !important;
    border-radius: 6px !important;
    background: #0b111a !important;
    cursor: pointer;
    transition: border-color .16s ease, background .16s ease, box-shadow .16s ease;
}
#studio-main .option-toggle input[type="checkbox"]:checked {
    border-color: #4bd5b0 !important;
    background: #4bd5b0 !important;
    box-shadow: 0 0 0 3px #43caa526;
}
#studio-main .option-toggle input[type="checkbox"]:checked::after {
    display: block;
    width: 5px;
    height: 10px;
    margin: 2px 0 0 6px;
    border: solid #08221b;
    border-width: 0 2px 2px 0;
    content: "";
    transform: rotate(45deg);
}
#studio-main .option-toggle input[type="checkbox"]:focus-visible {
    outline: 3px solid #a99aff !important;
    outline-offset: 3px;
}
.option-note {
    margin: 0 0 10px !important;
    padding: 9px 12px !important;
    border-left: 2px solid #806cf0;
    border-radius: 0 9px 9px 0;
    background: #101927;
    color: #9eacbf !important;
    font-size: 11px !important;
    line-height: 1.55;
}
.option-note p {
    margin: 0 !important;
}
#reference-video {
    width: 216px !important;
    height: 384px !important;
    max-width: 100% !important;
    margin: 0 auto !important;
    overflow: hidden !important;
    border: 1px solid #2b3548 !important;
    border-radius: 16px !important;
    background: #090d14 !important;
}
#reference-video .wrap,
#reel-preview .wrap {
    width: 100% !important;
    height: 100% !important;
    border-color: #2b3548 !important;
    background: #090d14 !important;
}
#reference-video video,
#reel-preview video {
    width: 100% !important;
    height: 100% !important;
    aspect-ratio: 9 / 16;
    background: #090d14 !important;
    object-fit: contain !important;
}
#reel-preview {
    width: min(100%, 360px) !important;
    height: 640px !important;
    min-width: 0 !important;
    margin: 0 auto !important;
    overflow: hidden !important;
    border: 1px solid #2b3548 !important;
    border-radius: 19px !important;
    background: #090d14 !important;
    box-shadow: 0 18px 44px #00000035;
}
#clips-upload,
#music-upload,
#storyboard-preview {
    border: 1px solid #2b3548 !important;
    border-radius: 14px !important;
    background: #0b111a !important;
}
#clips-upload .wrap,
#music-upload .wrap {
    height: 100% !important;
    min-height: 0 !important;
    max-height: 100% !important;
    border-color: #35445a !important;
    background: #0b111a !important;
}
#storyboard-preview .wrap {
    border-color: #2b3548 !important;
    background: #0b111a !important;
}
#storyboard-preview img {
    object-fit: contain !important;
}
#generate-button,
#stop-button {
    margin-top: 4px;
}
#generate-button button {
    min-height: 52px;
    border: 0 !important;
    border-radius: 13px !important;
    background: linear-gradient(100deg, #7055f5, #4f8dff) !important;
    color: #fff !important;
    font-size: 15px !important;
    font-weight: 700 !important;
    box-shadow: 0 8px 26px #7258f533;
}
#generate-button button:hover:not(:disabled) {
    filter: brightness(1.12);
    transform: translateY(-1px);
}
#generate-button button:disabled {
    opacity: 0.55;
    cursor: not-allowed;
}
#stop-button button {
    min-height: 52px;
    border: 1px solid #6b2b39 !important;
    border-radius: 13px !important;
    background: linear-gradient(100deg, #4b1824, #6c1f30) !important;
    color: #ffdce3 !important;
    font-size: 14px !important;
    font-weight: 700 !important;
}
#stop-button button:hover:not(:disabled) {
    filter: brightness(1.15);
}
#stop-button button:disabled {
    opacity: 0.42;
    cursor: not-allowed;
}
#render-progress-panel {
    margin-top: 8px;
    margin-bottom: 10px;
}
.rp-card {
    padding: 13px 14px;
    border: 1px solid #2b364a;
    border-radius: 13px;
    background: linear-gradient(155deg, #0f1623, #0b111b);
}
.rp-top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 10px;
}
.rp-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: .09em;
    border: 1px solid #35445b;
    background: #141d2c;
    color: #b5c3d6;
}
.rp-badge.running {
    border-color: #6b58f2;
    background: #1d193a;
    color: #cfc6ff;
}
.rp-badge.complete {
    border-color: #43caa5;
    background: #11312a;
    color: #7ae9cb;
}
.rp-badge.stopped,
.rp-badge.error {
    border-color: #d15b72;
    background: #331620;
    color: #ffb8c6;
}
.rp-times {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    font-size: 11px;
    color: #9baac0;
}
.rp-chip {
    padding: 3px 8px;
    border: 1px solid #283447;
    border-radius: 8px;
    background: #0d131d;
    font-variant-numeric: tabular-nums;
}
.rp-chip strong {
    color: #e6edf7;
}
.rp-stage {
    font-size: 13px;
    font-weight: 700;
    color: #edf2fb;
    margin-bottom: 2px;
}
.rp-detail {
    font-size: 12px;
    color: #97a6bc;
    margin-bottom: 10px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.rp-bar-row {
    margin-top: 8px;
}
.rp-bar-meta {
    display: flex;
    justify-content: space-between;
    font-size: 11px;
    color: #a8b6ca;
    margin-bottom: 4px;
    font-variant-numeric: tabular-nums;
}
.rp-track {
    width: 100%;
    height: 9px;
    border-radius: 999px;
    background: #182233;
    overflow: hidden;
    border: 1px solid #263246;
}
.rp-fill-overall {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #7458ff, #44cfa8);
}
.rp-fill-stage {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #4b8bff, #57d6c6);
}
.studio-footer {
    padding: 20px 4px 0;
    color: #778398;
    font-size: 12px;
    text-align: center;
}
footer { display: none !important; }
@media (max-width: 900px) {
    .gradio-container {
        padding: 16px 14px 28px !important;
    }
    #studio-hero {
        padding: 22px 20px 26px;
        border-radius: 19px;
    }
    .hero-topline { margin-bottom: 23px; }
    #source-grid {
        flex-direction: column !important;
    }
    #source-grid > .column {
        width: 100% !important;
        flex: 0 0 auto !important;
    }
    #reference-video {
        width: min(100%, 216px) !important;
        height: auto !important;
        aspect-ratio: 9 / 16;
    }
    #reel-preview {
        width: min(100%, 360px) !important;
        height: auto !important;
        aspect-ratio: 9 / 16;
    }
}
@media (max-width: 1150px) {
    #studio-main {
        flex-direction: column !important;
        gap: 20px !important;
    }
    #studio-main > .column {
        width: 100% !important;
        flex: 0 0 auto !important;
    }
}
"""


def load_rules():
    if os.path.exists(RULES_FILE):
        with open(RULES_FILE, "r", encoding="utf-8") as f:
            return f.read()
    return DEFAULT_RULES


def save_rules(text):
    with open(RULES_FILE, "w", encoding="utf-8") as f:
        f.write(text or "")


def extract_path(item):
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        return item.get("video") or item.get("path") or item.get("name")
    return getattr(item, "name", None)


def stage_files(file_inputs, dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    if not file_inputs:
        return
    if not isinstance(file_inputs, list):
        file_inputs = [file_inputs]
    for idx, f in enumerate(file_inputs):
        src = extract_path(f)
        if not src or not os.path.exists(src):
            continue
        ext = os.path.splitext(src)[1] or ".mp4"
        dst = os.path.join(dest_dir, f"input_{idx:03d}{ext}")
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)


def open_output_folder():
    out_dir = auto_reel.OUTPUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    os.startfile(out_dir)
    return f"Opened folder: {out_dir}"


def refresh_models():
    models = ai_director.list_installed_models()
    preferred = next((m for m in models if "qwen3-vl" in m or "qwen2.5vl" in m), models[0])
    return gr.Dropdown(choices=models, value=preferred)


_render_lock = threading.Lock()
_active_cancel_event = None


def _fmt_sec(sec):
    if sec is None:
        return "--:--"
    total = max(0, int(round(sec)))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


def build_progress_html(
    status="idle",
    stage_label="Ready to render",
    detail="Add a reference Reel and riding clips, then click Generate Reel.",
    overall=0.0,
    stage_frac=0.0,
    elapsed=None,
    eta_remaining=None,
    eta_total=None,
):
    overall_pct = max(0.0, min(100.0, overall * 100.0))
    stage_pct = max(0.0, min(100.0, stage_frac * 100.0))
    badge_map = {
        "idle": ("idle", "IDLE"),
        "running": ("running", "PROCESSING"),
        "stopping": ("stopped", "STOPPING"),
        "stopped": ("stopped", "STOPPED"),
        "complete": ("complete", "COMPLETE"),
        "error": ("error", "ERROR"),
    }
    cls, label = badge_map.get(status, ("idle", status.upper()))
    rem_prefix = "~" if (eta_remaining is not None and status == "running") else ""
    tot_prefix = "~" if (eta_total is not None and status == "running") else ""
    return (
        '<div class="rp-card">'
        '<div class="rp-top">'
        f'<span class="rp-badge {cls}">{html.escape(label)}</span>'
        '<div class="rp-times">'
        f'<span class="rp-chip">Elapsed: <strong>{_fmt_sec(elapsed)}</strong></span>'
        f'<span class="rp-chip">Est. Remaining: <strong>{rem_prefix}{_fmt_sec(eta_remaining)}</strong></span>'
        f'<span class="rp-chip">Est. Total: <strong>{tot_prefix}{_fmt_sec(eta_total)}</strong></span>'
        '</div>'
        '</div>'
        f'<div class="rp-stage">{html.escape(stage_label)}</div>'
        f'<div class="rp-detail" title="{html.escape(detail)}">{html.escape(detail)}</div>'
        '<div class="rp-bar-row">'
        f'<div class="rp-bar-meta"><span>Overall Completion</span><span>{overall_pct:.0f}%</span></div>'
        f'<div class="rp-track"><div class="rp-fill-overall" style="width:{overall_pct:.1f}%"></div></div>'
        '</div>'
        '<div class="rp-bar-row">'
        f'<div class="rp-bar-meta"><span>Current Step</span><span>{stage_pct:.0f}%</span></div>'
        f'<div class="rp-track"><div class="rp-fill-stage" style="width:{stage_pct:.1f}%"></div></div>'
        '</div>'
        '</div>'
    )


def request_stop():
    with _render_lock:
        ev = _active_cancel_event
    if ev is not None:
        ev.set()
        card = build_progress_html(
            status="stopping",
            stage_label="Stopping render...",
            detail="Cancelling background work and terminating active FFmpeg process.",
            overall=0.0,
            stage_frac=0.0,
        )
        return card, gr.update(interactive=False)
    return gr.skip(), gr.update(interactive=False)


def fetch_reference_from_url(url):
    if not (url or "").strip():
        return gr.skip(), "[yt-dlp] Paste a Reference Reel URL first."
    dl_dir = os.path.join(PROJECT_DIR, "output", "_url_cache", "reference")
    try:
        path = media_downloader.download_media(url, dl_dir, kind="video")
        return path, f"[yt-dlp] Downloaded reference video: {os.path.basename(path)}"
    except Exception as exc:
        return gr.skip(), f"[yt-dlp] Reference download failed: {exc}"


def fetch_music_from_url(url):
    if not (url or "").strip():
        return gr.skip(), "[yt-dlp] Paste a Music URL first."
    dl_dir = os.path.join(PROJECT_DIR, "output", "_url_cache", "music")
    try:
        path = media_downloader.download_media(url, dl_dir, kind="audio")
        return path, f"[yt-dlp] Downloaded audio track: {os.path.basename(path)}"
    except Exception as exc:
        return gr.skip(), f"[yt-dlp] Audio download failed: {exc}"


def run_studio(
    ref_video,
    ref_url,
    raw_clips,
    music_file,
    music_url,
    use_ai_director,
    vision_model,
    custom_rules,
    watermark_text,
    audio_mode,
    engine_volume,
    music_volume,
    match_ref_color,
    style_strength,
    cut_sensitivity,
    gpu_mode,
    enable_whisper,
    whisper_model,
    whisper_karaoke,
    whisper_y_pct,
    enable_sfx,
    sfx_volume,
    hf_overlay_mode,
    hf_telemetry_label,
    hf_accent_hex,
    manual_intro_shots,
    manual_hook_text,
    manual_zoom,
    manual_flash,
    manual_ramp,
    manual_vignette,
    target_duration,
):
    global _active_cancel_event
    stage_root = tempfile.mkdtemp(prefix="autoreel_ui_")
    save_rules(custom_rules)

    cancel_event = threading.Event()
    with _render_lock:
        _active_cancel_event = cancel_event

    state_lock = threading.Lock()
    wake = threading.Event()
    logs = ["[UI] Staging dropped files..."]
    state = {
        "prog": {
            "overall": 0.01,
            "stage_frac": 0.10,
            "stage_label": "Preparing workspace",
            "detail": "Staging dropped media files...",
            "elapsed": 0.0,
            "eta_remaining": None,
            "eta_total": None,
            "storyboard": None,
        },
        "done": False,
        "cancelled": False,
        "error": None,
        "storyboard": None,
    }

    def append_log(msg):
        with state_lock:
            logs.append(str(msg))
        wake.set()

    def on_progress(info):
        with state_lock:
            state["prog"] = dict(info)
            if info.get("storyboard"):
                state["storyboard"] = info["storyboard"]
        wake.set()

    started_at = time.monotonic()
    out_path = None
    last_sb = None
    last_log_count = 0
    last_card = None

    try:
        init_card = build_progress_html(
            status="running",
            stage_label="Preparing workspace",
            detail="Staging dropped media files...",
            overall=0.01,
            stage_frac=0.15,
            elapsed=0.0,
        )
        last_card = init_card
        last_log_count = len(logs)
        yield (
            gr.skip(),
            gr.skip(),
            init_card,
            "\n".join(logs),
            gr.update(interactive=False),
            gr.update(interactive=True),
        )

        # Raw clips: directly from UI dropzone (falls back to clips/ only if empty)
        if raw_clips:
            stage_clips = os.path.join(stage_root, "clips")
            stage_files(raw_clips, stage_clips)
            auto_reel.CLIPS_DIR = stage_clips
        else:
            auto_reel.CLIPS_DIR = os.path.join(PROJECT_DIR, "clips")

        # Reference Reel: directly from UI dropzone or URL
        if ref_video:
            stage_ref = os.path.join(stage_root, "reference")
            stage_files(ref_video, stage_ref)
            auto_reel.REFERENCE_DIR = stage_ref
        elif (ref_url or "").strip():
            stage_ref = os.path.join(stage_root, "reference")
            append_log("[yt-dlp] Fetching Reference Reel from URL...")
            media_downloader.download_media(
                ref_url, stage_ref, kind="video", log_cb=append_log, cancel_event=cancel_event
            )
            auto_reel.REFERENCE_DIR = stage_ref
        else:
            auto_reel.REFERENCE_DIR = os.path.join(stage_root, "no_ref")

        # Fallback music (used when no Reference Reel or no ref audio)
        if music_file:
            stage_music = os.path.join(stage_root, "music")
            stage_files(music_file, stage_music)
            auto_reel.MUSIC_DIR = stage_music
        elif (music_url or "").strip():
            stage_music = os.path.join(stage_root, "music")
            append_log("[yt-dlp] Fetching audio track from URL...")
            media_downloader.download_media(
                music_url, stage_music, kind="audio", log_cb=append_log, cancel_event=cancel_event
            )
            auto_reel.MUSIC_DIR = stage_music
        else:
            auto_reel.MUSIC_DIR = os.path.join(PROJECT_DIR, "music")

        # Apply Ollama AI Director + UI settings
        auto_reel.USE_AI_DIRECTOR = use_ai_director
        auto_reel.VISION_MODEL = vision_model
        auto_reel.AI_CUSTOM_RULES = custom_rules

        export_for_ig_audio = (audio_mode == AUDIO_MODE_CLIPS_ONLY)
        keep_engine_audio = (audio_mode == AUDIO_MODE_BLEND)

        auto_reel.WATERMARK_TEXT = watermark_text.strip()
        auto_reel.EXPORT_FOR_IG_AUDIO = export_for_ig_audio
        auto_reel.KEEP_ENGINE_AUDIO = keep_engine_audio
        auto_reel.ENGINE_VOLUME = float(engine_volume)
        auto_reel.MUSIC_VOLUME = float(music_volume)
        auto_reel.MATCH_REFERENCE_COLOR = match_ref_color
        auto_reel.STYLE_STRENGTH = float(style_strength)
        auto_reel.CUT_SENSITIVITY = float(cut_sensitivity)
        auto_reel.GPU_SAFE_MODE = (gpu_mode == GPU_MODE_SAFE)

        # Whisper captions, SFX, and HyperFrames overlays
        auto_reel.ENABLE_WHISPER_CAPTIONS = bool(enable_whisper)
        auto_reel.WHISPER_MODEL_SIZE = str(whisper_model or "base")
        auto_reel.WHISPER_KARAOKE = bool(whisper_karaoke)
        auto_reel.WHISPER_Y_PCT = int(whisper_y_pct)
        auto_reel.ENABLE_SFX = bool(enable_sfx)
        auto_reel.SFX_VOLUME = float(sfx_volume)
        auto_reel.HYPERFRAMES_OVERLAY_MODE = str(hf_overlay_mode or sfx_and_overlays.OVERLAY_NONE)
        auto_reel.HYPERFRAMES_TELEMETRY_LABEL = (hf_telemetry_label or "").strip()
        auto_reel.HYPERFRAMES_ACCENT_HEX = (hf_accent_hex or "#8B5CF6").strip()

        # Manual fallbacks (used when AI Director is unchecked or no Reference Reel)
        auto_reel.KEEP_REF_INTRO_SHOTS = int(manual_intro_shots)
        auto_reel.ENABLE_HOOK_TEXT = bool(manual_hook_text.strip())
        auto_reel.HOOK_TEXT = manual_hook_text.strip()
        auto_reel.ENABLE_ZOOM_PUNCH = manual_zoom
        auto_reel.ENABLE_BEAT_FLASH = manual_flash
        auto_reel.ENABLE_SPEED_RAMP = manual_ramp
        auto_reel.ENABLE_VIGNETTE = manual_vignette
        auto_reel.TARGET_DURATION = float(target_duration)

        os.makedirs(auto_reel.OUTPUT_DIR, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(auto_reel.OUTPUT_DIR, f"reel_{stamp}.mp4")
        auto_reel.OUTPUT_FILE = out_path

        append_log(
            f"[UI settings] Vision AI: {'ON' if use_ai_director else 'OFF'}; "
            f"Audio mode: {audio_mode}; "
            f"Reference color match: {'ON' if match_ref_color else 'OFF'}; "
            f"GPU mode: {gpu_mode}; "
            f"Manual intro shots: {int(manual_intro_shots)}."
        )

        def _worker():
            try:
                sb = auto_reel.render_reel(
                    progress_cb=on_progress,
                    log_cb=append_log,
                    cancel_event=cancel_event,
                )
                with state_lock:
                    if sb:
                        state["storyboard"] = sb
            except auto_reel.RenderCancelled:
                with state_lock:
                    state["cancelled"] = True
                    logs.append("\n[STOPPED] Render cancelled by user. Partial temp files cleaned up.")
            except Exception as exc:
                with state_lock:
                    state["error"] = exc
                    logs.append(f"\nERROR: {exc}")
            finally:
                with state_lock:
                    state["done"] = True
                wake.set()

        worker = threading.Thread(target=_worker, daemon=True)
        worker.start()

        while True:
            wake.wait(timeout=0.85)
            wake.clear()
            with state_lock:
                done = state["done"]
                cancelled = state["cancelled"]
                err = state["error"]
                prog = dict(state["prog"])
                sb_path = state["storyboard"]
                cur_log_count = len(logs)
                log_text = "\n".join(logs) if (cur_log_count != last_log_count or done) else None

            live_elapsed = max(0.0, time.monotonic() - started_at)
            if prog.get("eta_total") is not None and not done:
                eta_rem = max(1.0, prog["eta_total"] - live_elapsed)
                eta_tot = live_elapsed + eta_rem
            else:
                eta_rem = prog.get("eta_remaining")
                eta_tot = prog.get("eta_total")

            sb_update = sb_path if (sb_path and sb_path != last_sb and os.path.exists(sb_path)) else gr.skip()
            if sb_update is not gr.skip():
                last_sb = sb_path

            if done:
                if cancelled:
                    card = build_progress_html(
                        status="stopped",
                        stage_label="Render stopped by user",
                        detail="Background FFmpeg/analysis tasks terminated cleanly.",
                        overall=prog.get("overall", 0.0),
                        stage_frac=0.0,
                        elapsed=live_elapsed,
                        eta_remaining=0.0,
                        eta_total=live_elapsed,
                    )
                    yield gr.skip(), sb_update, card, log_text, gr.update(interactive=True), gr.update(interactive=False)
                elif err is not None:
                    card = build_progress_html(
                        status="error",
                        stage_label="Render failed",
                        detail=str(err),
                        overall=prog.get("overall", 0.0),
                        stage_frac=0.0,
                        elapsed=live_elapsed,
                        eta_remaining=0.0,
                        eta_total=live_elapsed,
                    )
                    yield gr.skip(), sb_update, card, log_text, gr.update(interactive=True), gr.update(interactive=False)
                else:
                    card = build_progress_html(
                        status="complete",
                        stage_label="Render Complete",
                        detail=f"Saved {os.path.basename(out_path)}",
                        overall=1.0,
                        stage_frac=1.0,
                        elapsed=live_elapsed,
                        eta_remaining=0.0,
                        eta_total=live_elapsed,
                    )
                    yield out_path, sb_update, card, log_text, gr.update(interactive=True), gr.update(interactive=False)
                break

            overall = float(prog.get("overall", 0.0))
            stage_label = prog.get("stage_label", "Processing...")
            detail = prog.get("detail", "Working in background...")
            status_kind = "stopping" if cancel_event.is_set() else "running"
            if cancel_event.is_set():
                stage_label = "Stopping render..."
                detail = "Waiting for active FFmpeg/analysis step to terminate..."
            card = build_progress_html(
                status=status_kind,
                stage_label=stage_label,
                detail=detail,
                overall=overall,
                stage_frac=float(prog.get("stage_frac", 0.0)),
                elapsed=live_elapsed,
                eta_remaining=eta_rem,
                eta_total=eta_tot,
            )
            card_update = card if card != last_card else gr.skip()
            if card_update is not gr.skip():
                last_card = card
            if log_text is not None:
                last_log_count = cur_log_count
                log_update = log_text
            else:
                log_update = gr.skip()
            if card_update is gr.skip() and log_update is gr.skip() and sb_update is gr.skip():
                continue
            yield gr.skip(), sb_update, card_update, log_update, gr.skip(), gr.skip()

    except GeneratorExit:
        cancel_event.set()
        raise
    except Exception as e:
        live_elapsed = max(0.0, time.monotonic() - started_at)
        card = build_progress_html(
            status="error",
            stage_label="Render setup failed",
            detail=str(e),
            overall=0.0,
            stage_frac=0.0,
            elapsed=live_elapsed,
            eta_remaining=0.0,
            eta_total=live_elapsed,
        )
        yield gr.skip(), gr.skip(), card, "\n".join(logs) + f"\nERROR: {e}", gr.update(interactive=True), gr.update(interactive=False)
    finally:
        with _render_lock:
            if _active_cancel_event is cancel_event:
                _active_cancel_event = None
        shutil.rmtree(stage_root, ignore_errors=True)


installed_models = ai_director.list_installed_models()
default_model = next((m for m in installed_models if "qwen3-vl" in m or "qwen2.5vl" in m), installed_models[0])

with gr.Blocks(title="AutoReel AI Studio") as demo:
    gr.HTML(
        """
        <header id="studio-hero">
            <div class="hero-topline">
                <div class="hero-brand">
                    <div class="hero-mark">AR</div>
                    <div>
                        <div class="hero-brand-name">AutoReel Studio</div>
                        <span class="hero-brand-caption">CREATOR WORKSPACE</span>
                    </div>
                </div>
                <div class="hero-state"><span class="hero-state-dot"></span>LOCAL & PRIVATE</div>
            </div>
            <div class="hero-eyebrow">AI-ASSISTED VIDEO EDITING</div>
            <h1>Make the ride <span>the story.</span></h1>
            <p class="hero-description">Shape raw riding footage into a polished vertical Reel. Match a reference edit, or build a fast, beat-synced montage.</p>
            <div class="hero-features">
                <span class="hero-feature">1080 × 1920 export</span>
                <span class="hero-feature">Local GPU rendering</span>
                <span class="hero-feature">Reference-aware editing</span>
            </div>
        </header>
        """
    )

    with gr.Row(elem_id="studio-main"):
        with gr.Column(scale=7):
            gr.HTML('<div class="studio-section-title"><span>01</span> SOURCE MEDIA</div>')
            with gr.Group(elem_classes=["studio-panel"]):
                with gr.Row(elem_id="source-grid"):
                    with gr.Column(scale=3):
                        ref_video = gr.Video(
                            label="REFERENCE REEL",
                            sources=["upload"],
                            width=216,
                            height=384,
                            elem_id="reference-video",
                        )
                        with gr.Row():
                            ref_url = gr.Textbox(
                                label="Reference Reel URL (yt-dlp)",
                                placeholder="Paste IG Reel / YT Short / TikTok URL",
                                scale=3,
                            )
                            fetch_ref_btn = gr.Button("Fetch", size="sm", scale=1)
                    with gr.Column(scale=5):
                        raw_clips = gr.File(
                            label="RIDING CLIPS · SELECT MULTIPLE",
                            file_count="multiple",
                            file_types=["video"],
                            height=138,
                            elem_id="clips-upload",
                        )
                        music_file = gr.Audio(
                            label="MUSIC · FALLBACK TRACK",
                            sources=["upload"],
                            type="filepath",
                            elem_id="music-upload",
                        )
                        with gr.Row():
                            music_url = gr.Textbox(
                                label="Music URL (yt-dlp)",
                                placeholder="Paste YouTube / audio URL",
                                scale=3,
                            )
                            fetch_music_btn = gr.Button("Fetch", size="sm", scale=1)

            with gr.Accordion(
                "AI DIRECTOR",
                open=True,
                elem_classes=["studio-panel"],
            ):
                gr.Markdown(
                    "Vision AI uses an uploaded reference Reel to guide the edit. "
                    "Without a reference Reel, AutoReel uses beat-sync mode instead. "
                    "With Vision AI off, the manual fallback keeps one opening reference shot by default.",
                    elem_classes=["option-note"],
                )
                with gr.Row():
                    use_ai_director = gr.Checkbox(
                        label="Auto-Direct with Vision AI",
                        value=True,
                        info="Only takes effect when a Reference Reel is uploaded.",
                        elem_id="ai-director-toggle",
                        elem_classes=["option-toggle"],
                    )
                    vision_model = gr.Dropdown(
                        choices=installed_models,
                        value=default_model,
                        label="Ollama Vision Model",
                        allow_custom_value=True,
                    )
                    refresh_btn = gr.Button("Refresh Models", size="sm")
                custom_rules = gr.Textbox(
                    label="Saved Editing Rules (Your Permanent AI Style Guide)",
                    value=load_rules(),
                    lines=4,
                    placeholder="Write any style rules here—saved automatically on every run.",
                )
                watermark_text = gr.Textbox(label="Your Watermark Handle", value="@gamer.onbike")

            with gr.Accordion("AUDIO & COLOR", open=True, elem_classes=["studio-panel"]):
                gr.Markdown(
                    "Reference mode keeps the complete reference Reel audio track by default. "
                    "At 100% Music Vol with **Reference / Music Only**, the reference audio stream is copied unchanged. "
                    "Only choose **Mute Reference / Music** if you want silent intro + raw riding-clip audio.",
                    elem_classes=["option-note"],
                )
                audio_mode = gr.Radio(
                    choices=[
                        AUDIO_MODE_SOUNDTRACK,
                        AUDIO_MODE_BLEND,
                        AUDIO_MODE_CLIPS_ONLY,
                    ],
                    value=AUDIO_MODE_SOUNDTRACK,
                    label="Audio Source",
                    info="Use Reference / Music Only to keep the reference Reel's audio without riding-clip noise.",
                    elem_id="audio-mode-radio",
                )
                with gr.Row():
                    engine_volume = gr.Slider(0.0, 1.0, value=0.22, step=0.05, label="Clip Audio Vol")
                    music_volume = gr.Slider(0.0, 1.0, value=1.0, step=0.05, label="Music Vol")
                with gr.Row():
                    match_ref_color = gr.Checkbox(
                        label="Auto-Match Reference Color (Day/Night Safe)",
                        value=True,
                        info="Only applies with an uploaded Reference Reel.",
                        elem_id="reference-color-toggle",
                        elem_classes=["option-toggle"],
                    )
                    style_strength = gr.Slider(0.0, 1.0, value=0.65, step=0.05, label="Color Strength")
                    cut_sensitivity = gr.Slider(15.0, 45.0, value=27.0, step=1.0, label="Cut Sensitivity")
                gpu_mode = gr.Radio(
                    choices=[GPU_MODE_SAFE, GPU_MODE_MAX],
                    value=GPU_MODE_SAFE,
                    label="GPU Load Mode",
                    info="Safe & Cool runs 1 GPU stream at a time with cooldown pacing and an 80°C thermal guard.",
                    elem_id="gpu-mode-radio",
                )

            with gr.Accordion("CAPTIONS, SFX & HYPERFRAMES", open=True, elem_classes=["studio-panel"]):
                gr.Markdown(
                    "Enhance your edit with **faster-whisper** word-timed captions, **beat-drop SFX** "
                    "(customize `assets/sfx/`), and **HyperFrames** HTML/GSAP animated transparent overlays.",
                    elem_classes=["option-note"],
                )
                with gr.Row():
                    enable_whisper = gr.Checkbox(
                        label="Whisper Word-Timed Captions",
                        value=False,
                        info="Transcribes voice/lyrics into timed .ass captions.",
                        elem_classes=["option-toggle"],
                    )
                    whisper_model = gr.Dropdown(
                        choices=["tiny", "base", "small", "medium"],
                        value="base",
                        label="Whisper Model",
                    )
                    whisper_karaoke = gr.Checkbox(
                        label="Word Highlight (Karaoke)",
                        value=True,
                        elem_classes=["option-toggle"],
                    )
                    whisper_y_pct = gr.Slider(15, 85, value=74, step=1, label="Caption Y %")
                with gr.Row():
                    enable_sfx = gr.Checkbox(
                        label="Add Beat-Drop & Transition SFX",
                        value=False,
                        info="Mixes riser, impact, and whoosh SFX on drops and fast cuts.",
                        elem_classes=["option-toggle"],
                    )
                    sfx_volume = gr.Slider(0.0, 1.0, value=0.55, step=0.05, label="SFX Vol")
                with gr.Row():
                    hf_overlay_mode = gr.Dropdown(
                        choices=sfx_and_overlays.OVERLAY_MODES,
                        value=sfx_and_overlays.OVERLAY_NONE,
                        label="HyperFrames Animated Overlay",
                    )
                    hf_telemetry_label = gr.Textbox(
                        label="HUD Badge Text",
                        value="",
                        placeholder="e.g. ZX-10R · CANYON RUN",
                    )
                    hf_accent_hex = gr.Textbox(
                        label="Overlay Accent Hex",
                        value="#8B5CF6",
                    )

            with gr.Accordion("MANUAL OVERRIDES", open=False, elem_classes=["studio-panel"]):
                gr.Markdown(
                    "Used for beat-sync edits and when Vision AI is off. Vision AI may choose "
                    "different effects for reference-led edits. In manual reference mode, keep one "
                    "opening shot for a meme/setup hook, or set this to 0 if the reference starts on the riding footage.",
                    elem_classes=["option-note"],
                )
                with gr.Row():
                    manual_intro_shots = gr.Slider(
                        0, 3, value=1, step=1, label="Keep Ref Intro Shots",
                        elem_id="keep-ref-intro-slider",
                    )
                    manual_hook_text = gr.Textbox(
                        label="Manual Hook/Drop Text",
                        value="",
                        placeholder="Optional (e.g. Skills I Have); Vision AI can extract text when enabled.",
                    )
                    target_duration = gr.Slider(8.0, 45.0, value=18.0, step=1.0, label="Fallback Length (s)")
                with gr.Row():
                    manual_zoom = gr.Checkbox(
                        label="Zoom Punch", value=True,
                        elem_id="zoom-punch-toggle", elem_classes=["option-toggle"],
                    )
                    manual_flash = gr.Checkbox(
                        label="Beat Flash", value=True,
                        elem_id="beat-flash-toggle", elem_classes=["option-toggle"],
                    )
                    manual_ramp = gr.Checkbox(
                        label="Speed Ramp", value=True,
                        elem_id="speed-ramp-toggle", elem_classes=["option-toggle"],
                    )
                    manual_vignette = gr.Checkbox(
                        label="Vignette", value=False,
                        elem_id="vignette-toggle", elem_classes=["option-toggle"],
                    )

            with gr.Row(elem_id="action-row"):
                generate_btn = gr.Button(
                    "Generate Reel",
                    variant="primary",
                    size="lg",
                    scale=3,
                    elem_id="generate-button",
                )
                stop_btn = gr.Button(
                    "Stop Render",
                    variant="stop",
                    size="lg",
                    scale=1,
                    interactive=False,
                    elem_id="stop-button",
                )

        with gr.Column(scale=5):
            gr.HTML('<div class="studio-section-title"><span>02</span> LIVE PREVIEW</div>')
            with gr.Group(elem_classes=["studio-panel"]):
                output_video = gr.Video(
                    label="FINAL CUT · 9:16",
                    width=360,
                    height=640,
                    buttons=["download"],
                    elem_id="reel-preview",
                )
                gr.HTML('<div class="studio-footer">Portrait preview · Full-resolution export saved to output</div>')
                open_folder_btn = gr.Button("Open output folder", size="sm")
            with gr.Group(elem_classes=["studio-panel"]):
                storyboard_preview = gr.Image(
                    label="AI DIRECTOR · STORYBOARD",
                    height=220,
                    elem_id="storyboard-preview",
                )
                render_progress_html = gr.HTML(
                    value=build_progress_html(),
                    elem_id="render-progress-panel",
                )
                status_log = gr.Textbox(
                    label="RENDER STATUS · LIVE LOGS",
                    lines=9,
                    interactive=False,
                    autoscroll=True,
                    elem_id="render-status",
                )

    refresh_btn.click(fn=refresh_models, outputs=vision_model)
    open_folder_btn.click(fn=open_output_folder, outputs=status_log)
    fetch_ref_btn.click(fn=fetch_reference_from_url, inputs=ref_url, outputs=[ref_video, status_log])
    fetch_music_btn.click(fn=fetch_music_from_url, inputs=music_url, outputs=[music_file, status_log])
    generate_btn.click(
        fn=run_studio,
        inputs=[
            ref_video, ref_url, raw_clips, music_file, music_url,
            use_ai_director, vision_model, custom_rules, watermark_text,
            audio_mode, engine_volume, music_volume,
            match_ref_color, style_strength, cut_sensitivity, gpu_mode,
            enable_whisper, whisper_model, whisper_karaoke, whisper_y_pct,
            enable_sfx, sfx_volume, hf_overlay_mode, hf_telemetry_label, hf_accent_hex,
            manual_intro_shots, manual_hook_text,
            manual_zoom, manual_flash, manual_ramp, manual_vignette, target_duration,
        ],
        outputs=[output_video, storyboard_preview, render_progress_html, status_log, generate_btn, stop_btn],
        show_progress="hidden",
        stream_every=0.8,
    )
    stop_btn.click(
        fn=request_stop,
        outputs=[render_progress_html, stop_btn],
        queue=False,
        show_progress="hidden",
    )
    gr.HTML('<div class="studio-footer">Your media stays on this device · 1080 × 1920 vertical export</div>')

if __name__ == "__main__":
    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        inbrowser=True,
        theme=gr.themes.Soft(primary_hue="violet", neutral_hue="slate"),
        css=APP_CSS,
    )