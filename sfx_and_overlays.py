import glob
import html
import os
import shutil
import subprocess
import time
import wave
import numpy as np
from scipy.signal import butter, sosfilt
import font_manager
from ai_director import RenderCancelled

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
SFX_DIR = os.path.join(PROJECT_DIR, "assets", "sfx")
HF_ENGINE_DIR = os.path.join(PROJECT_DIR, "hyperframes_engine")
HF_CLI = os.path.join(HF_ENGINE_DIR, "node_modules", "hyperframes", "bin", "hyperframes.mjs")
HF_GSAP = os.path.join(HF_ENGINE_DIR, "node_modules", "gsap", "dist", "gsap.min.js")

OVERLAY_NONE = "None"
OVERLAY_KINETIC_HOOK = "Kinetic Hook Card"
OVERLAY_TELEMETRY_HUD = "Rider Telemetry HUD"
OVERLAY_COMBO = "Hook + Telemetry Combo"
OVERLAY_MODES = [OVERLAY_NONE, OVERLAY_KINETIC_HOOK, OVERLAY_TELEMETRY_HUD, OVERLAY_COMBO]


def _check_cancelled(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise RenderCancelled("Render stopped by user.")


def _write_stereo_wav(path, mono_or_stereo, sr=48000):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    arr = np.asarray(mono_or_stereo, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.column_stack([arr, arr])
    peak = float(np.max(np.abs(arr))) if arr.size else 1.0
    if peak > 0:
        arr = arr / max(1.0, peak) * 0.92
    pcm = np.clip(arr * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def ensure_default_sfx_pack(sfx_dir=SFX_DIR):
    """Create procedural studio-style riser/impact/whoosh WAVs if missing."""
    os.makedirs(sfx_dir, exist_ok=True)
    sr = 48000
    rng = np.random.default_rng(42)

    riser_path = os.path.join(sfx_dir, "riser.wav")
    if not any(glob.glob(os.path.join(sfx_dir, f"riser.{ext}")) for ext in ("wav", "mp3", "m4a")):
        dur = 1.25
        n = int(sr * dur)
        t = np.linspace(0.0, dur, n, endpoint=False)
        freq = 65.0 * (4.8 ** (t / dur))
        phase = 2.0 * np.pi * np.cumsum(freq) / sr
        tone = np.sin(phase) * 0.55 + np.sin(phase * 2.0) * 0.18
        noise = rng.normal(0.0, 1.0, n)
        sos = butter(2, [450.0, 4800.0], btype="bandpass", fs=sr, output="sos")
        air = sosfilt(sos, noise) * 0.50
        env = (t / dur) ** 2.4
        fade_end = np.ones(n)
        tail = int(0.025 * sr)
        fade_end[-tail:] = np.linspace(1.0, 0.0, tail)
        _write_stereo_wav(riser_path, (tone + air) * env * fade_end, sr=sr)

    impact_path = os.path.join(sfx_dir, "impact.wav")
    if not any(glob.glob(os.path.join(sfx_dir, f"impact.{ext}")) for ext in ("wav", "mp3", "m4a")):
        dur = 0.95
        n = int(sr * dur)
        t = np.linspace(0.0, dur, n, endpoint=False)
        freq = 34.0 + 95.0 * np.exp(-t * 18.0)
        phase = 2.0 * np.pi * np.cumsum(freq) / sr
        sub = np.sin(phase) * np.exp(-t * 4.2) * 0.95
        click_env = np.exp(-t * 95.0)
        click = sosfilt(butter(2, [180.0, 3200.0], btype="bandpass", fs=sr, output="sos"), rng.normal(0.0, 1.0, n)) * click_env * 0.85
        _write_stereo_wav(impact_path, sub + click, sr=sr)

    whoosh_path = os.path.join(sfx_dir, "whoosh.wav")
    if not any(glob.glob(os.path.join(sfx_dir, f"whoosh.{ext}")) for ext in ("wav", "mp3", "m4a")):
        dur = 0.42
        n = int(sr * dur)
        t = np.linspace(0.0, dur, n, endpoint=False)
        noise = rng.normal(0.0, 1.0, n)
        low_band = sosfilt(butter(2, [280.0, 1400.0], btype="bandpass", fs=sr, output="sos"), noise)
        high_band = sosfilt(butter(2, [1400.0, 4200.0], btype="bandpass", fs=sr, output="sos"), noise)
        env = np.sin(np.pi * t / dur) ** 1.6
        pan_l = 0.65 + 0.35 * np.cos(np.pi * t / dur)
        pan_r = 0.65 + 0.35 * np.sin(np.pi * t / dur * 0.5)
        sig = (low_band * 0.65 + high_band * 0.45) * env
        _write_stereo_wav(whoosh_path, np.column_stack([sig * pan_l, sig * pan_r]), sr=sr)


def _find_sfx_file(sfx_dir, name):
    for ext in ("wav", "mp3", "m4a"):
        p = os.path.join(sfx_dir, f"{name}.{ext}")
        if os.path.exists(p):
            return p
    return None


def resolve_sfx_events(shot_plan, keep_intro_count=0, total_dur=18.0):
    """Choose clean beat-drop riser, impact, and transition whoosh timestamps."""
    ensure_default_sfx_pack(SFX_DIR)
    events = []
    if not shot_plan:
        return events

    t_cursor = 0.0
    shot_starts = []
    for i, s in enumerate(shot_plan):
        shot_starts.append((i, t_cursor, float(s.get("duration", 1.5))))
        t_cursor += float(s.get("duration", 1.5))

    drop_idx = min(max(0, int(keep_intro_count)), len(shot_starts) - 1)
    drop_t = shot_starts[drop_idx][1]

    if drop_t >= 1.1:
        events.append({"kind": "riser", "time": max(0.0, drop_t - 1.20), "gain": 0.78})
    if drop_t < total_dur - 0.3:
        events.append({"kind": "impact", "time": drop_t, "gain": 0.95})

    last_whoosh_t = -99.0
    last_impact_t = drop_t
    for idx, st, dur in shot_starts[drop_idx + 1:]:
        if st >= total_dur - 0.4:
            break
        if dur <= 1.15 and (st - last_impact_t) >= 3.0:
            events.append({"kind": "impact", "time": st, "gain": 0.72})
            last_impact_t = st
        elif (st - last_whoosh_t) >= 1.6 and abs(st - drop_t) >= 0.9:
            events.append({"kind": "whoosh", "time": max(0.0, st - 0.16), "gain": 0.52})
            last_whoosh_t = st
        if len(events) >= 7:
            break

    return events


def build_sfx_mix(events, total_dur, sfx_volume=0.55):
    """Build FFmpeg extra inputs and filtergraph fragment for mixing SFX."""
    valid = []
    for ev in events or []:
        path = _find_sfx_file(SFX_DIR, ev["kind"])
        if path and 0.0 <= ev["time"] < max(0.2, total_dur - 0.15):
            valid.append((path, ev["time"], ev["gain"]))

    if not valid or sfx_volume <= 0.0:
        return [], "", None

    input_args = []
    filter_parts = []
    mix_labels = []
    for idx, (path, t_sec, gain) in enumerate(valid):
        in_idx = idx + 2  # 0=concat video/audio, 1=music
        input_args += ["-i", path]
        delay_ms = max(0, int(round(t_sec * 1000)))
        vol = max(0.02, min(1.5, float(sfx_volume) * float(gain)))
        lbl = f"[sfx{idx}]"
        filter_parts.append(
            f"[{in_idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},volume={vol:.3f}{lbl}"
        )
        mix_labels.append(lbl)

    return input_args, ";".join(filter_parts), mix_labels


def find_browser_executable():
    candidates = [
        os.environ.get("HYPERFRAMES_BROWSER_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return None


def is_hyperframes_available():
    return (
        shutil.which("node") is not None
        and os.path.exists(HF_CLI)
        and find_browser_executable() is not None
    )


def _build_overlay_html(
    mode,
    duration,
    hook_text="",
    telemetry_label="",
    watermark_text="",
    font_filename=None,
    accent_hex="#8B5CF6",
    text_hex="#FFFFFF",
    y_pct=20,
    start_delay=0.0,
):
    dur = max(1.2, min(12.0, float(duration)))
    y_px = int(1920 * max(10, min(84, int(y_pct))) / 100.0)
    safe_hook = html.escape((hook_text or "").strip() or "PURE ADRENALINE")
    safe_badge = html.escape((telemetry_label or "").strip() or "POV RIDE · 60FPS")
    safe_handle = html.escape((watermark_text or "").strip() or "@autoreel")
    accent = accent_hex if (accent_hex or "").startswith("#") and len(accent_hex) == 7 else "#8B5CF6"
    ink = text_hex if (text_hex or "").startswith("#") and len(text_hex) == 7 else "#FFFFFF"

    font_face_css = ""
    font_family = "system-ui, -apple-system, Segoe UI, sans-serif"
    if font_filename:
        font_face_css = (
            f"@font-face {{ font-family: 'ReelDisplay'; src: url('./{font_filename}'); font-weight: 100 900; }}"
        )
        font_family = "'ReelDisplay', system-ui, sans-serif"

    show_hook = mode in (OVERLAY_KINETIC_HOOK, OVERLAY_COMBO) and bool(safe_hook)
    show_hud = mode in (OVERLAY_TELEMETRY_HUD, OVERLAY_COMBO)

    hook_html = ""
    if show_hook:
        hook_html = f"""
        <div id="hook-wrap" class="clip" data-start="{start_delay:.2f}" data-duration="{max(0.8, dur - start_delay):.2f}" data-track-index="0">
          <div id="hook-pill">
            <div id="hook-kicker">FEATURED CUT</div>
            <div id="hook-title">{safe_hook}</div>
            <div id="hook-bar"></div>
          </div>
        </div>
        """

    hud_html = ""
    if show_hud:
        hud_html = f"""
        <div id="hud-card" class="clip" data-start="0" data-duration="{dur:.2f}" data-track-index="1">
          <div class="hud-dot"></div>
          <div class="hud-meta">
            <div class="hud-top">{safe_badge}</div>
            <div class="hud-sub">{safe_handle}</div>
          </div>
          <div class="hud-meter">
            <div class="hud-meter-fill"></div>
          </div>
        </div>
        """

    out_t = max(0.8, dur - 0.38)
    anim_lines = ["const tl = gsap.timeline({ paused: true });"]
    if show_hook:
        anim_lines += [
            f"tl.fromTo('#hook-wrap', {{ opacity: 0, y: 28, scale: 0.92, filter: 'blur(8px)' }}, "
            f"{{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 0.36, ease: 'power3.out' }}, {start_delay:.2f});",
            f"tl.fromTo('#hook-bar', {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.42, ease: 'power2.out' }}, {start_delay + 0.12:.2f});",
            f"tl.to('#hook-wrap', {{ opacity: 0, y: -14, duration: 0.32, ease: 'power2.in' }}, {out_t:.2f});",
        ]
    if show_hud:
        anim_lines += [
            "tl.fromTo('#hud-card', { opacity: 0, x: -36 }, { opacity: 1, x: 0, duration: 0.40, ease: 'power3.out' }, 0.10);",
            f"tl.fromTo('.hud-meter-fill', {{ scaleX: 0.18 }}, {{ scaleX: 1.0, duration: {max(0.6, dur - 0.5):.2f}, ease: 'power1.inOut' }}, 0.25);",
            f"tl.to('#hud-card', {{ opacity: 0, y: 16, duration: 0.30, ease: 'power2.in' }}, {out_t:.2f});",
        ]
    anim_lines += [
        "window.__timelines['main'] = tl;",
        "tl.seek(0);",
    ]

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <script src="./gsap.min.js"></script>
  <style>
    {font_face_css}
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    html, body {{
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: transparent;
    }}
    #root {{
      width: 100%;
      height: 100%;
      position: relative;
      background: transparent;
      font-family: {font_family};
    }}
    #hook-wrap {{
      position: absolute;
      top: {y_px}px;
      left: 50%;
      transform: translate(-50%, -50%);
      width: 860px;
      display: flex;
      justify-content: center;
      opacity: 0;
    }}
    #hook-pill {{
      padding: 24px 38px 20px;
      border-radius: 26px;
      background: rgba(11, 15, 25, 0.78);
      border: 2px solid {accent};
      box-shadow: 0 20px 48px rgba(0, 0, 0, 0.45);
      text-align: center;
      max-width: 100%;
    }}
    #hook-kicker {{
      font-size: 20px;
      font-weight: 700;
      letter-spacing: 0.22em;
      color: {accent};
      margin-bottom: 8px;
    }}
    #hook-title {{
      color: {ink};
      font-size: 54px;
      font-weight: 800;
      line-height: 1.12;
      letter-spacing: -0.02em;
      word-wrap: break-word;
    }}
    #hook-bar {{
      margin: 14px auto 0;
      width: 140px;
      height: 5px;
      border-radius: 999px;
      background: linear-gradient(90deg, {accent}, {ink});
      transform-origin: center;
    }}
    #hud-card {{
      position: absolute;
      left: 60px;
      bottom: 290px;
      display: flex;
      align-items: center;
      gap: 18px;
      padding: 16px 24px;
      border-radius: 20px;
      background: rgba(9, 13, 22, 0.80);
      border: 1.5px solid rgba(255, 255, 255, 0.18);
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.42);
      opacity: 0;
    }}
    .hud-dot {{
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: {accent};
      box-shadow: 0 0 14px {accent};
      flex: 0 0 auto;
    }}
    .hud-meta {{
      display: flex;
      flex-direction: column;
      gap: 3px;
    }}
    .hud-top {{
      color: {ink};
      font-size: 25px;
      font-weight: 800;
      letter-spacing: 0.08em;
    }}
    .hud-sub {{
      color: rgba(255, 255, 255, 0.72);
      font-size: 20px;
      font-weight: 600;
      letter-spacing: 0.03em;
    }}
    .hud-meter {{
      width: 110px;
      height: 8px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.14);
      overflow: hidden;
      margin-left: 8px;
    }}
    .hud-meter-fill {{
      width: 100%;
      height: 100%;
      border-radius: 999px;
      background: linear-gradient(90deg, {accent}, #38BDF8);
      transform-origin: left center;
    }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="{dur:.2f}" data-width="1080" data-height="1920" data-fps="30">
    {hook_html}
    {hud_html}
  </div>
  <script>
    {chr(10).join("    " + ln for ln in anim_lines)}
  </script>
</body>
</html>
"""


def render_hyperframes_overlay(
    out_webm_path,
    mode,
    duration=3.5,
    hook_text="",
    telemetry_label="",
    watermark_text="",
    font_name="",
    font_style="bold_sans",
    accent_hex="#8B5CF6",
    text_hex="#FFFFFF",
    y_pct=20,
    start_delay=0.0,
    log_cb=None,
    cancel_event=None,
):
    """Render a transparent 1080x1920 WebM overlay using HyperFrames + local GSAP."""
    log = log_cb or (lambda _m: None)
    _check_cancelled(cancel_event)
    if mode == OVERLAY_NONE:
        return None
    if not is_hyperframes_available():
        raise RuntimeError("HyperFrames overlay requires Node.js, hyperframes_engine, and Chrome/Edge.")
    if not os.path.exists(HF_GSAP):
        raise RuntimeError(f"Missing local gsap.min.js at {HF_GSAP}")

    browser_path = find_browser_executable()
    proj_dir = os.path.join(os.path.dirname(os.path.abspath(out_webm_path)), "hf_overlay_proj")
    if os.path.exists(proj_dir):
        shutil.rmtree(proj_dir, ignore_errors=True)
    os.makedirs(proj_dir, exist_ok=True)

    shutil.copy2(HF_GSAP, os.path.join(proj_dir, "gsap.min.js"))
    font_filename = None
    try:
        fpath = font_manager.resolve_caption_font(font_name=font_name, font_style=font_style, bold=True)
        if fpath and os.path.exists(fpath):
            font_filename = "reel_font" + os.path.splitext(fpath)[1].lower()
            shutil.copy2(fpath, os.path.join(proj_dir, font_filename))
    except Exception:
        font_filename = None

    html_src = _build_overlay_html(
        mode=mode,
        duration=duration,
        hook_text=hook_text,
        telemetry_label=telemetry_label,
        watermark_text=watermark_text,
        font_filename=font_filename,
        accent_hex=accent_hex,
        text_hex=text_hex,
        y_pct=y_pct,
        start_delay=start_delay,
    )
    with open(os.path.join(proj_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_src)

    env = os.environ.copy()
    env["HYPERFRAMES_BROWSER_PATH"] = browser_path
    env["DO_NOT_TRACK"] = "1"

    cmd = [
        "node",
        HF_CLI,
        "render",
        proj_dir,
        "--format",
        "webm",
        "--fps",
        "30",
        "--quality",
        "draft",
        "--workers",
        "1",
        "--frames-cache-dir",
        "off",
        "--quiet",
        "-o",
        out_webm_path,
    ]
    log(f"[HyperFrames] Rendering '{mode}' transparent overlay ({duration:.1f}s)...")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise RenderCancelled("HyperFrames render stopped by user.")
            time.sleep(0.25)
        stdout, stderr = proc.communicate()
    finally:
        shutil.rmtree(proj_dir, ignore_errors=True)

    if proc.returncode != 0 or not os.path.exists(out_webm_path):
        err_tail = (stderr or stdout or "").strip()[-800:]
        raise RuntimeError(f"HyperFrames overlay failed (exit {proc.returncode}): {err_tail}")

    log(f"[HyperFrames] Overlay ready: {os.path.basename(out_webm_path)}")
    return out_webm_path
