import os
import glob
import time
import shutil
import tempfile
import threading
import subprocess
import concurrent.futures
import cv2
import numpy as np
import librosa
from scenedetect import open_video, SceneManager
from scenedetect.detectors import ContentDetector
import ai_director
import font_manager
import whisper_captions
import sfx_and_overlays
from ai_director import RenderCancelled

# ==================== RUNTIME CONFIG (CONTROLLED BY UI) ====================
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(PROJECT_DIR, "assets")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
CLIPS_DIR = os.path.join(PROJECT_DIR, "clips")
REFERENCE_DIR = os.path.join(PROJECT_DIR, "reference")
MUSIC_DIR = os.path.join(PROJECT_DIR, "music")
LUTS_DIR = os.path.join(PROJECT_DIR, "luts")
OUTPUT_DIR = os.path.join(PROJECT_DIR, "output")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "reel_ready.mp4")
STORYBOARD_OUT = os.path.join(OUTPUT_DIR, "last_storyboard.jpg")
TEMP_DIR = os.path.join(PROJECT_DIR, "temp_segments")

USE_AI_DIRECTOR = True
VISION_MODEL = "qwen3-vl:8b"
AI_CUSTOM_RULES = ""

KEEP_REF_INTRO_SHOTS = 1
MATCH_REFERENCE_COLOR = True
STYLE_STRENGTH = 0.65
CUT_SENSITIVITY = 27.0
MIN_REF_SHOT_SEC = 0.40

TARGET_DURATION = 18.0
MIN_CUT_SEC = 0.9
MAX_CUT_SEC = 2.0

ENABLE_ZOOM_PUNCH = True
ENABLE_BEAT_FLASH = True
ENABLE_SPEED_RAMP = True
ENABLE_VIGNETTE = False

ENABLE_HOOK_TEXT = True
HOOK_TEXT = ""
HOOK_DURATION = 2.8

EXPORT_FOR_IG_AUDIO = False
KEEP_ENGINE_AUDIO = False
ENGINE_VOLUME = 0.22
MUSIC_VOLUME = 1.0

WATERMARK_TEXT = "@gamer.onbike"
DEFAULT_FONT_PATH = "C:/Windows/Fonts/arialbd.ttf"
GPU_SAFE_MODE = True
GPU_MAX_TEMP_C = 80.0

ENABLE_WHISPER_CAPTIONS = False
WHISPER_MODEL_SIZE = "base"
WHISPER_KARAOKE = True
WHISPER_Y_PCT = 74
WHISPER_HIGHLIGHT_HEX = "#FFD84D"

ENABLE_SFX = False
SFX_VOLUME = 0.55

HYPERFRAMES_OVERLAY_MODE = sfx_and_overlays.OVERLAY_NONE
HYPERFRAMES_TELEMETRY_LABEL = ""
HYPERFRAMES_ACCENT_HEX = "#8B5CF6"
# ===========================================================================


def escape_ffmpeg_path(path):
    p = os.path.abspath(path).replace("\\", "/")
    return p.replace(":", "\\:")


def escape_drawtext(text):
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _wrap_caption(text, max_chars=24):
    text = (text or "").strip()
    if not text or "\n" in text or len(text) <= max_chars:
        return text
    words = text.split()
    lines, cur = [], ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if cur and len(cand) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return "\n".join(lines[:3])


def find_font(log_cb=None, font_name="", font_style="clean_sans", italic=False, bold=True):
    path = font_manager.resolve_caption_font(
        font_name=font_name,
        font_style=font_style,
        italic=italic,
        bold=bold,
        log_cb=log_cb,
    )
    return escape_ffmpeg_path(path)


def find_watermark_font():
    return escape_ffmpeg_path(font_manager.resolve_watermark_font())


def find_manual_lut(log_cb=None):
    log = log_cb or print
    if not os.path.isdir(LUTS_DIR):
        return None
    luts = glob.glob(os.path.join(LUTS_DIR, "*.cube"))
    if luts:
        log(f"[Color] Using manual LUT: {os.path.basename(luts[0])}")
        return luts[0].replace("\\", "/")
    return None


def _check_cancelled(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise RenderCancelled("Render stopped by user.")


def get_gpu_status():
    """Return (temp_c, power_w, limit_w) via nvidia-smi, or None if unavailable."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=temperature.gpu,power.draw,power.limit",
                "--format=csv,noheader,nounits",
            ],
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        first_line = out.splitlines()[0]
        t_s, p_s, l_s = [x.strip() for x in first_line.split(",")[:3]]
        return float(t_s), float(p_s), float(l_s)
    except Exception:
        return None


def _gpu_breather(log_cb=None, cancel_event=None):
    if not GPU_SAFE_MODE:
        return
    _check_cancelled(cancel_event)
    status = get_gpu_status()
    pause_sec = 0.20
    if status is not None and status[0] >= GPU_MAX_TEMP_C:
        pause_sec = 1.50
        if log_cb:
            log_cb(f"[GPU] Thermal guard ({status[0]:.0f}°C >= {GPU_MAX_TEMP_C:.0f}°C): pausing {pause_sec:.1f}s to cool...")
    end_t = time.monotonic() + pause_sec
    while time.monotonic() < end_t:
        _check_cancelled(cancel_event)
        time.sleep(min(0.10, max(0.01, end_t - time.monotonic())))


def run_cmd(cmd, cancel_event=None):
    _check_cancelled(cancel_event)
    with (
        tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as out_f,
        tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err_f,
    ):
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=out_f,
            stderr=err_f,
        )
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise RenderCancelled("Render stopped by user.")
            time.sleep(0.15)
        if cancel_event is not None and cancel_event.is_set():
            raise RenderCancelled("Render stopped by user.")
        out_f.seek(0)
        err_f.seek(0)
        stdout = out_f.read()
        stderr = err_f.read()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg error:\n{stderr}")
        return stdout


def run_binary_cmd(cmd, cancel_event=None):
    _check_cancelled(cancel_event)
    with (
        tempfile.TemporaryFile(mode="w+b") as out_f,
        tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err_f,
    ):
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=out_f,
            stderr=err_f,
        )
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise RenderCancelled("Render stopped by user.")
            time.sleep(0.15)
        if cancel_event is not None and cancel_event.is_set():
            raise RenderCancelled("Render stopped by user.")
        out_f.seek(0)
        err_f.seek(0)
        stdout = out_f.read()
        stderr = err_f.read()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg error:\n{stderr}")
        return stdout


def decode_frames_fast(video_path, fps_out=3.0, width=320, height=180, ss_sec=None, max_frames=None, cancel_event=None):
    vf = f"fps={fps_out:.4f},scale={width}:{height}:flags=fast_bilinear,format=rgb24"
    base_tail = ["-vf", vf]
    if max_frames is not None:
        base_tail += ["-frames:v", str(int(max_frames))]
    base_tail += ["-f", "rawvideo", "-"]

    for use_cuda in (True, False):
        cmd = ["ffmpeg", "-v", "error"]
        if use_cuda:
            cmd += ["-hwaccel", "cuda"]
        if ss_sec and ss_sec > 0:
            cmd += ["-ss", f"{ss_sec:.3f}"]
        cmd += ["-i", video_path] + base_tail
        try:
            raw = run_binary_cmd(cmd, cancel_event=cancel_event)
            frame_bytes = width * height * 3
            n_frames = len(raw) // frame_bytes
            if n_frames > 0:
                return np.frombuffer(raw[: n_frames * frame_bytes], dtype=np.uint8).reshape(n_frames, height, width, 3)
        except RenderCancelled:
            raise
        except Exception:
            if not use_cuda:
                return None
    return None


def get_clip_duration_fast(video_path):
    cap = cv2.VideoCapture(video_path)
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        return max(0.0, total_frames / fps)
    finally:
        cap.release()


def has_audio_stream(video_path, cancel_event=None):
    out = run_cmd([
        "ffprobe", "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=codec_type", "-of", "csv=p=0", video_path
    ], cancel_event=cancel_event)
    return bool(out.strip())


def get_video_duration(video_path, cancel_event=None):
    out = run_cmd([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", video_path
    ], cancel_event=cancel_event)
    return float(out.strip())


def sample_lab_stats(video_paths, samples_per_video=20, start_frac=0.0, cancel_event=None, step_cb=None):
    lab_pixels = []
    total_paths = max(1, len(video_paths))
    for p_idx, path in enumerate(video_paths):
        _check_cancelled(cancel_event)
        dur = get_clip_duration_fast(path)
        ss_sec = dur * start_frac if (dur > 0 and start_frac > 0) else None
        rem_dur = max(0.5, dur * (1.0 - start_frac)) if dur > 0 else 10.0
        fps_out = max(0.5, min(6.0, samples_per_video / rem_dur))
        frames = decode_frames_fast(
            path, fps_out=fps_out, width=160, height=160,
            ss_sec=ss_sec, max_frames=samples_per_video, cancel_event=cancel_event,
        )
        if frames is not None and len(frames) > 0:
            for f in frames:
                rgb = f.astype(np.float32) / 255.0
                lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
                lab_pixels.append(lab.reshape(-1, 3))
            if step_cb:
                step_cb((p_idx + 1) / total_paths, os.path.basename(path))
            continue

        cap = cv2.VideoCapture(path)
        try:
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if total <= 0:
                continue
            start_idx = int(total * start_frac)
            indices = np.linspace(start_idx, max(start_idx, total - 1), min(samples_per_video, max(1, total - start_idx)), dtype=int)
            n_idx = max(1, len(indices))
            for i_pos, idx in enumerate(indices):
                _check_cancelled(cancel_event)
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
                ret, frame = cap.read()
                if not ret:
                    continue
                small = cv2.resize(frame, (160, 160))
                rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
                lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
                lab_pixels.append(lab.reshape(-1, 3))
                if step_cb and (i_pos % 3 == 0 or i_pos == n_idx - 1):
                    frac = (p_idx + (i_pos + 1) / n_idx) / total_paths
                    step_cb(frac, os.path.basename(path))
        finally:
            cap.release()
    all_lab = np.vstack(lab_pixels)
    return np.mean(all_lab, axis=0), np.std(all_lab, axis=0)


def generate_reference_lut(ref_video, src_videos, out_cube_path, strength=0.65, log_cb=None, cancel_event=None, stage_cb=None, precomputed_src_stats=None):
    log = log_cb or print
    log("[Style] Checking lighting match between reference Reel and raw clips...")
    if stage_cb:
        stage_cb(0.10, f"Sampling reference lighting ({os.path.basename(ref_video)})...")
    ref_mean, ref_std = sample_lab_stats(
        [ref_video], samples_per_video=25, start_frac=0.25, cancel_event=cancel_event,
        step_cb=(lambda f, name: stage_cb(0.10 + 0.45 * f, f"Sampling reference lighting ({name})")) if stage_cb else None,
    )
    if precomputed_src_stats is not None:
        src_mean, src_std = precomputed_src_stats
    else:
        src_mean, src_std = sample_lab_stats(
            src_videos, samples_per_video=12, start_frac=0.0, cancel_event=cancel_event,
            step_cb=(lambda f, name: stage_cb(0.55 + 0.35 * f, f"Sampling clip lighting ({name})")) if stage_cb else None,
        )

    if abs(float(ref_mean[0]) - float(src_mean[0])) > 16.0:
        log(
            f"[Style] Lighting gap (Ref L={ref_mean[0]:.1f} vs Clips L={src_mean[0]:.1f}) -> "
            "matching full reference color palette with safe brightness clamp."
        )
    else:
        log("[Style] Lighting matches -> generating custom 3D reference LUT...")
    if stage_cb:
        stage_cb(0.96, "Writing custom 3D reference LUT...")
    _check_cancelled(cancel_event)
    size = 17
    vals = np.linspace(0.0, 1.0, size, dtype=np.float32)
    b_g, g_g, r_g = np.meshgrid(vals, vals, vals, indexing="ij")
    rgb_grid = np.stack([r_g, g_g, b_g], axis=-1).reshape(1, -1, 3)

    lab_grid = cv2.cvtColor(rgb_grid, cv2.COLOR_RGB2LAB)
    scale = np.clip(ref_std / (src_std + 1e-5), 0.70, 1.35)
    target_mean = ref_mean.copy()
    target_mean[0] = float(np.clip(ref_mean[0], src_mean[0] - 10.0, src_mean[0] + 10.0))
    lab_out = (lab_grid - src_mean) * scale + target_mean
    lab_out[..., 0] = np.clip(lab_out[..., 0], 0.0, 100.0)
    lab_out[..., 1] = np.clip(lab_out[..., 1], -127.0, 127.0)
    lab_out[..., 2] = np.clip(lab_out[..., 2], -127.0, 127.0)

    rgb_transferred = np.clip(cv2.cvtColor(lab_out, cv2.COLOR_LAB2RGB), 0.0, 1.0)
    rgb_final = ((1.0 - strength) * rgb_grid + strength * rgb_transferred).reshape(-1, 3)

    with open(out_cube_path, "w", encoding="utf-8") as f:
        f.write('TITLE "AutoReferenceStyle"\n')
        f.write(f"LUT_3D_SIZE {size}\n")
        f.write("DOMAIN_MIN 0.0 0.0 0.0\n")
        f.write("DOMAIN_MAX 1.0 1.0 1.0\n")
        for r, g, b in rgb_final:
            f.write(f"{r:.6f} {g:.6f} {b:.6f}\n")
    return out_cube_path.replace("\\", "/")


def analyze_reference_reel(ref_path, log_cb=None, cancel_event=None, stage_cb=None):
    log = log_cb or print
    _check_cancelled(cancel_event)
    log(f"[1/4] Detecting cuts in reference Reel: {os.path.basename(ref_path)}")
    if stage_cb:
        stage_cb(0.10, f"Detecting scene cuts in {os.path.basename(ref_path)}...")
    video = open_video(ref_path)
    scene_manager = SceneManager()
    scene_manager.add_detector(ContentDetector(threshold=CUT_SENSITIVITY))
    scene_manager.detect_scenes(video)
    _check_cancelled(cancel_event)
    scenes = scene_manager.get_scene_list()

    raw_shots = []
    for start_tc, end_tc in scenes:
        s, e = start_tc.seconds, end_tc.seconds
        if raw_shots and (e - s) < MIN_REF_SHOT_SEC:
            raw_shots[-1] = (raw_shots[-1][0], e)
        else:
            raw_shots.append((s, e))

    cap = cv2.VideoCapture(ref_path)
    shot_plan = []
    n_raw = max(1, len(raw_shots))
    try:
        for idx, (s, e) in enumerate(raw_shots):
            _check_cancelled(cancel_event)
            dur = e - s
            if dur < 0.3:
                continue
            mid = s + dur * 0.4
            cap.set(cv2.CAP_PROP_POS_MSEC, mid * 1000)
            r1, f1 = cap.read()
            cap.set(cv2.CAP_PROP_POS_MSEC, min(e - 0.05, mid + 0.25) * 1000)
            r2, f2 = cap.read()
            energy = 10.0
            if r1 and r2:
                g1 = cv2.cvtColor(cv2.resize(f1, (240, 135)), cv2.COLOR_BGR2GRAY)
                g2 = cv2.cvtColor(cv2.resize(f2, (240, 135)), cv2.COLOR_BGR2GRAY)
                energy = float(np.mean(cv2.absdiff(g1, g2)))
            shot_plan.append({"start": s, "duration": dur, "energy": energy})
            if stage_cb:
                stage_cb(0.55 + 0.35 * ((idx + 1) / n_raw), f"Measuring reference shot energy ({idx + 1}/{n_raw})")
    finally:
        cap.release()

    log(f"      -> Cloned {len(shot_plan)} exact cuts.")
    return shot_plan


def get_beat_intervals(audio_path, target_dur, log_cb=None, cancel_event=None, stage_cb=None):
    log = log_cb or print
    _check_cancelled(cancel_event)
    log(f"[1/4] Analyzing beats in: {os.path.basename(audio_path)}")
    if stage_cb:
        stage_cb(0.20, f"Analyzing audio beats in {os.path.basename(audio_path)}...")
    y, sr = librosa.load(audio_path, sr=22050, mono=True)
    _check_cancelled(cancel_event)
    total_audio_dur = librosa.get_duration(y=y, sr=sr)

    start_offset = 0.0
    if total_audio_dur > target_dur + 4:
        rms = librosa.feature.rms(y=y)[0]
        rms_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr)
        win_frames = int(target_dur / (rms_times[1] - rms_times[0]))
        if win_frames < len(rms):
            cumsum = np.cumsum(np.insert(rms, 0, 0))
            best_idx = int(np.argmax(cumsum[win_frames:] - cumsum[:-win_frames]))
            start_offset = float(rms_times[best_idx])

    y_slice = y[int(start_offset * sr):int((start_offset + target_dur) * sr)]
    _, beat_frames = librosa.beat.beat_track(y=y_slice, sr=sr)
    beat_times = librosa.frames_to_time(beat_frames, sr=sr)

    cuts = [0.0]
    for bt in beat_times:
        if bt - cuts[-1] >= MIN_CUT_SEC:
            cuts.append(float(bt))
        if cuts[-1] >= target_dur:
            break
    if cuts[-1] < target_dur - 0.8:
        cuts.append(min(target_dur, total_audio_dur - start_offset))

    shot_plan, cur = [], 0.0
    for i in range(len(cuts) - 1):
        dur = cuts[i + 1] - cuts[i]
        if dur > MAX_CUT_SEC:
            half = dur / 2.0
            shot_plan.append({"start": cur, "duration": half, "energy": 15.0})
            shot_plan.append({"start": cur + half, "duration": half, "energy": 15.0})
            cur += dur
        elif dur >= 0.5:
            shot_plan.append({"start": cur, "duration": dur, "energy": 15.0})
            cur += dur

    log(f"      -> Locked {len(shot_plan)} beat-synced cuts (starting at {start_offset:.1f}s)")
    if stage_cb:
        stage_cb(1.0, f"Locked {len(shot_plan)} beat-synced cuts")
    return start_offset, shot_plan


def score_video_action(video_path, sample_step_sec=1.5, cancel_event=None, sample_cb=None):
    cap = cv2.VideoCapture(video_path)
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps
        est_steps = max(1, int((max(0.0, duration - 3.0)) / sample_step_sec) + 1)

        candidates, t, step_idx = [], 0.5, 0
        while t + 2.5 < duration:
            _check_cancelled(cancel_event)
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            r1, f1 = cap.read()
            cap.set(cv2.CAP_PROP_POS_MSEC, (t + 0.35) * 1000)
            r2, f2 = cap.read()
            if not (r1 and r2):
                break
            g1 = cv2.cvtColor(cv2.resize(f1, (320, 180)), cv2.COLOR_BGR2GRAY)
            g2 = cv2.cvtColor(cv2.resize(f2, (320, 180)), cv2.COLOR_BGR2GRAY)
            motion = float(np.mean(cv2.absdiff(g1, g2)))
            candidates.append((motion, video_path, t, duration))
            step_idx += 1
            if sample_cb:
                sample_cb(min(1.0, step_idx / est_steps), step_idx, est_steps)
            t += sample_step_sec
        return candidates
    finally:
        cap.release()


def analyze_clip_single_pass(video_path, sample_step_sec=1.5, need_lab=False, cancel_event=None):
    """Single-pass GPU CUDA decode for both action scoring and LAB color stats."""
    _check_cancelled(cancel_event)
    fps_out = 3.0
    frames = decode_frames_fast(
        video_path, fps_out=fps_out, width=320, height=180, cancel_event=cancel_event
    )
    if frames is None or len(frames) < 2:
        cands = score_video_action(video_path, sample_step_sec=sample_step_sec, cancel_event=cancel_event)
        lab_arr = None
        if need_lab:
            cap = cv2.VideoCapture(video_path)
            try:
                total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                if total > 0:
                    indices = np.linspace(0, max(0, total - 1), min(12, total), dtype=int)
                    pix = []
                    for idx in indices:
                        _check_cancelled(cancel_event)
                        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
                        ret, frame = cap.read()
                        if not ret:
                            continue
                        small = cv2.resize(frame, (160, 160))
                        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
                        pix.append(cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).reshape(-1, 3))
                    if pix:
                        lab_arr = np.vstack(pix)
            finally:
                cap.release()
        return cands, lab_arr

    n_frames = len(frames)
    duration = get_clip_duration_fast(video_path) or (n_frames / fps_out)
    step_frames = max(1, int(round(sample_step_sec * fps_out)))
    start_idx = 1 if n_frames > 2 else 0
    max_t = max(0.0, duration - 2.5)
    candidates = []
    prev_idx = None
    prev_gray = None
    for i in range(start_idx, n_frames - 1, step_frames):
        _check_cancelled(cancel_event)
        t = i / fps_out
        if t >= max_t:
            break
        g1 = cv2.cvtColor(frames[i], cv2.COLOR_RGB2GRAY) if prev_idx != i else prev_gray
        g2 = cv2.cvtColor(frames[i + 1], cv2.COLOR_RGB2GRAY)
        motion = float(np.mean(cv2.absdiff(g1, g2)))
        candidates.append((motion, video_path, t, duration))
        prev_idx, prev_gray = i + 1, g2

    lab_arr = None
    if need_lab:
        idxs = np.linspace(0, n_frames - 1, min(12, n_frames), dtype=int)
        pix = []
        for idx in idxs:
            _check_cancelled(cancel_event)
            small = cv2.resize(frames[idx], (160, 160))
            rgb = small.astype(np.float32) / 255.0
            pix.append(cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).reshape(-1, 3))
        if pix:
            lab_arr = np.vstack(pix)
    return candidates, lab_arr


def analyze_clips_parallel(video_files, need_lab=False, log_cb=None, cancel_event=None, stage_cb=None):
    log = log_cb or print
    n_files = max(1, len(video_files))
    workers = 1 if GPU_SAFE_MODE else min(3, n_files)
    mode_tag = "Safe/Cool 1-stream" if GPU_SAFE_MODE else f"Max {workers}-stream"
    log(f"[2/4] GPU CUDA scanning {len(video_files)} raw clip(s) ({mode_tag})...")
    if stage_cb:
        stage_cb(0.05, f"Decoding {len(video_files)} clip(s) on GPU ({mode_tag})...")

    cands_map = {}
    lab_chunks = []
    done_count = 0
    lock = threading.Lock()

    def _run_one(vf):
        _check_cancelled(cancel_event)
        res = analyze_clip_single_pass(vf, need_lab=need_lab, cancel_event=cancel_event)
        _gpu_breather(log_cb=log, cancel_event=cancel_event)
        return vf, res

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(_run_one, vf) for vf in video_files]
        for fut in concurrent.futures.as_completed(futures):
            _check_cancelled(cancel_event)
            vf, (cands, lab_arr) = fut.result()
            with lock:
                done_count += 1
                cands_map[vf] = cands
                if lab_arr is not None:
                    lab_chunks.append(lab_arr)
                cur = done_count
            clip_name = os.path.basename(vf)
            log(f"      -> Scanned clip {cur}/{n_files}: {clip_name} ({len(cands)} action windows)")
            if stage_cb:
                stage_cb(0.05 + 0.95 * (cur / n_files), f"Scanned {cur}/{n_files}: {clip_name}")

    src_stats = None
    if need_lab and lab_chunks:
        all_lab = np.vstack(lab_chunks)
        src_stats = (np.mean(all_lab, axis=0), np.std(all_lab, axis=0))
    return cands_map, src_stats


def match_segments_to_plan(video_files, user_shots, log_cb=None, cancel_event=None, stage_cb=None, precomputed_cands=None):
    log = log_cb or print
    num_needed = len(user_shots)
    if precomputed_cands is None:
        log(f"[2/4] Scanning {len(video_files)} raw clip(s) to fill {num_needed} diverse riding shots...")
    else:
        log(f"[2/4] Matching best segments from {len(video_files)} scanned clip(s) to {num_needed} riding shots...")

    per_video_picks = []
    n_files = max(1, len(video_files))
    for f_idx, vf in enumerate(video_files):
        _check_cancelled(cancel_event)
        clip_name = os.path.basename(vf)
        if precomputed_cands is not None:
            cands = precomputed_cands.get(vf, [])
        else:
            log(f"      -> Scanning clip {f_idx + 1}/{n_files}: {clip_name}")
            cands = score_video_action(
                vf,
                cancel_event=cancel_event,
                sample_cb=(lambda sf, s_cur, s_tot: stage_cb(
                    (f_idx + sf) / n_files,
                    f"Scanning clip {f_idx + 1}/{n_files}: {clip_name} ({s_cur}/{s_tot} samples)"
                )) if stage_cb else None,
            )
        if not cands:
            continue
        dur = cands[0][3]
        buckets = max(2, min(num_needed, int(dur // 4)))
        bucket_size = dur / buckets
        for b in range(buckets):
            b_cands = [c for c in cands if b * bucket_size <= c[2] < (b + 1) * bucket_size]
            if b_cands:
                per_video_picks.append(max(b_cands, key=lambda x: x[0]))

    if not per_video_picks:
        raise ValueError("No valid segments found. Ensure raw clips are at least 3 seconds long.")

    by_file = {}
    for item in sorted(per_video_picks, key=lambda x: x[0], reverse=True):
        by_file.setdefault(item[1], []).append(item)

    chosen, file_keys, idx_ptr = [], list(by_file.keys()), 0
    while len(chosen) < num_needed:
        added = False
        for fk in file_keys:
            if idx_ptr < len(by_file[fk]) and len(chosen) < num_needed:
                chosen.append(by_file[fk][idx_ptr])
                added = True
        if not added:
            chosen.append(per_video_picks[len(chosen) % len(per_video_picks)])
        idx_ptr += 1

    chosen_sorted = sorted(chosen[:num_needed], key=lambda x: x[0], reverse=True)
    ref_order = sorted(range(num_needed), key=lambda i: user_shots[i]["energy"], reverse=True)

    paired = [None] * num_needed
    for rank, ref_idx in enumerate(ref_order):
        paired[ref_idx] = (chosen_sorted[rank], user_shots[ref_idx]["duration"])
    return paired


class _StageTracker:
    """Tracks weighted multi-stage progress and dynamic ETA."""

    def __init__(self, weights, progress_cb=None):
        self.weights = dict(weights)
        self.order = list(weights.keys())
        self.progress_cb = progress_cb
        self.start_t = time.monotonic()
        self.storyboard = None

    def set_weight(self, stage, value):
        if stage in self.weights:
            self.weights[stage] = max(0.1, float(value))

    def emit(self, stage, stage_frac, stage_label, detail):
        if not self.progress_cb:
            return
        f = max(0.0, min(1.0, float(stage_frac)))
        total_w = max(1e-5, sum(self.weights.values()))
        done_w = 0.0
        for key in self.order:
            if key == stage:
                done_w += self.weights[key] * f
                break
            done_w += self.weights[key]
        overall = max(0.0, min(1.0, done_w / total_w))
        elapsed = max(0.0, time.monotonic() - self.start_t)
        weight_rem = max(0.0, total_w - done_w)
        if overall < 0.08 or elapsed < 2.0:
            eta_rem = max(1.0, weight_rem)
        else:
            pace_rem = elapsed * (1.0 - overall) / max(0.05, overall)
            alpha = min(1.0, overall / 0.45)
            eta_rem = max(0.0, alpha * pace_rem + (1.0 - alpha) * weight_rem)
        self.progress_cb({
            "overall": overall,
            "stage_frac": f,
            "stage_label": stage_label,
            "detail": detail,
            "elapsed": elapsed,
            "eta_remaining": 0.0 if overall >= 0.999 else eta_rem,
            "eta_total": elapsed + (0.0 if overall >= 0.999 else eta_rem),
            "storyboard": self.storyboard,
        })


def render_reel(progress_cb=None, log_cb=None, cancel_event=None):
    log = log_cb or print
    video_files = [f for ext in ("*.mp4", "*.mov", "*.mkv") for f in glob.glob(os.path.join(CLIPS_DIR, ext))]
    ref_files = [f for ext in ("*.mp4", "*.mov", "*.mkv") for f in glob.glob(os.path.join(REFERENCE_DIR, ext))] if os.path.isdir(REFERENCE_DIR) else []
    music_files = [f for ext in ("*.mp3", "*.wav", "*.m4a") for f in glob.glob(os.path.join(MUSIC_DIR, ext))] if os.path.isdir(MUSIC_DIR) else []

    if not video_files:
        raise FileNotFoundError("Upload at least one raw riding video (or put one in clips/).")

    if os.path.exists(TEMP_DIR):
        shutil.rmtree(TEMP_DIR)
    os.makedirs(TEMP_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    total_clip_dur = sum(get_clip_duration_fast(vf) for vf in video_files)
    has_ref = bool(ref_files)
    est_shots = 7 if has_ref else max(4, int(TARGET_DURATION / 1.5))
    scan_factor = 0.28 if GPU_SAFE_MODE else 0.16
    render_factor = 1.6 if GPU_SAFE_MODE else 1.3
    has_hf = HYPERFRAMES_OVERLAY_MODE != sfx_and_overlays.OVERLAY_NONE
    tracker = _StageTracker(
        {
            "analyze": 2.0 if has_ref else 2.5,
            "ai": 10.0 if (has_ref and USE_AI_DIRECTOR) else 0.0,
            "scan": max(2.0, scan_factor * total_clip_dur),
            "lut": 1.2 if (has_ref and MATCH_REFERENCE_COLOR) else 0.0,
            "render": max(2.5, render_factor * est_shots),
            "overlay": (4.0 if has_hf else 0.0) + (3.0 if ENABLE_WHISPER_CAPTIONS else 0.0),
            "mux": 1.5,
        },
        progress_cb=progress_cb,
    )
    tracker.emit("analyze", 0.02, "Stage 1/4 · Initializing", f"Found {len(video_files)} clip(s) ({total_clip_dur:.1f}s total)")

    gpu_info = get_gpu_status()
    gpu_desc = f"{gpu_info[0]:.0f}°C | {gpu_info[1]:.0f}W/{gpu_info[2]:.0f}W" if gpu_info else "NVDEC/NVENC"
    log(
        f"[Settings] Vision AI requested: {'ON' if USE_AI_DIRECTOR else 'OFF'}; "
        f"Native IG Audio: {'ON' if EXPORT_FOR_IG_AUDIO else 'OFF'}; "
        f"Clip audio blend: {'ON' if KEEP_ENGINE_AUDIO else 'OFF'}; "
        f"Reference color match: {'ON' if MATCH_REFERENCE_COLOR else 'OFF'}; "
        f"GPU Mode: {'Safe/Cool (1-stream + thermal guard)' if GPU_SAFE_MODE else 'Max Speed'} ({gpu_desc})."
    )

    mux_started = False
    try:
        _check_cancelled(cancel_event)
        caption_font_name = ""
        caption_font_style = "clean_sans"
        caption_bold = True
        caption_italic = False
        caption_all_caps = False
        caption_color_hex = "#FFFFFF"
        caption_bg_hex = ""
        caption_box_style = "clean_shadow"
        caption_size = "medium"

        lut_path, audio_offset, music_path, ref_path = None, 0.0, None, None
        audio_source = None
        reference_audio_available = False
        storyboard_saved = None
        precomputed_cands = None
        precomputed_src_stats = None

        keep_intro_count = KEEP_REF_INTRO_SHOTS
        drop_text = HOOK_TEXT if ENABLE_HOOK_TEXT else ""
        drop_text_dur = HOOK_DURATION
        drop_text_y = "h*0.20-text_h/2"
        drop_text_x = "(w-text_w)/2"
        drop_text_align = "C"
        use_zoom = ENABLE_ZOOM_PUNCH
        use_flash = ENABLE_BEAT_FLASH
        use_ramp = ENABLE_SPEED_RAMP
        use_vignette = ENABLE_VIGNETTE

        if ref_files:
            ref_path = ref_files[0]
            log(f"\n=== AUTO-ADAPTIVE REFERENCE MODE: {os.path.basename(ref_path)} ===")
            shot_plan = analyze_reference_reel(
                ref_path,
                log_cb=log,
                cancel_event=cancel_event,
                stage_cb=lambda f, msg: tracker.emit("analyze", f * 0.85, "Stage 1/4 · Analyzing Reference", msg),
            )

            if has_audio_stream(ref_path, cancel_event=cancel_event):
                reference_audio_available = True
                audio_source = f"reference Reel audio ({os.path.basename(ref_path)})"
                needs_extracted_audio = (
                    len(shot_plan) <= 1
                    or KEEP_ENGINE_AUDIO
                    or MUSIC_VOLUME != 1.0
                    or ENABLE_SFX
                )
                if needs_extracted_audio and not EXPORT_FOR_IG_AUDIO:
                    tracker.emit("analyze", 0.90, "Stage 1/4 · Extracting Reference Audio", f"Extracting audio from {os.path.basename(ref_path)}")
                    ref_audio = os.path.join(TEMP_DIR, "ref_audio.m4a")
                    run_cmd(["ffmpeg", "-y", "-i", ref_path, "-vn", "-c:a", "aac", "-b:a", "192k", ref_audio], cancel_event=cancel_event)
                    music_path = ref_audio
                else:
                    music_path = ref_path
            elif music_files:
                music_path = music_files[0]
                audio_source = f"fallback music ({os.path.basename(music_path)})"
                log(f"[Audio] Reference Reel has no audio; using {audio_source}.")
            else:
                log("[Audio] Reference Reel has no audio track and no fallback music was found.")

            if len(shot_plan) <= 1 and music_path:
                ref_dur = get_video_duration(ref_path, cancel_event=cancel_event)
                log("      -> Single continuous shot detected; syncing to reference audio beats.")
                audio_offset, shot_plan = get_beat_intervals(
                    music_path, ref_dur, log_cb=log, cancel_event=cancel_event,
                    stage_cb=lambda f, msg: tracker.emit("analyze", 0.90 + 0.10 * f, "Stage 1/4 · Beat Syncing", msg),
                )
            tracker.emit("analyze", 1.0, "Stage 1/4 · Reference Ready", f"Cloned {len(shot_plan)} cuts")

            if USE_AI_DIRECTOR:
                tracker.emit("ai", 0.15, "Stage 1b · AI Director", f"Building storyboard & querying {VISION_MODEL}...")
                ai_plan = ai_director.plan_from_reference(
                    ref_path, shot_plan, STORYBOARD_OUT,
                    model_name=VISION_MODEL, custom_rules=AI_CUSTOM_RULES,
                    log_cb=log, cancel_event=cancel_event,
                )
                if os.path.exists(STORYBOARD_OUT):
                    storyboard_saved = STORYBOARD_OUT
                    tracker.storyboard = STORYBOARD_OUT
                if ai_plan:
                    keep_intro_count = ai_plan["keep_ref_intro_shots"]
                    drop_text = ai_plan["drop_text"].strip()
                    drop_text_dur = float(ai_plan["drop_text_duration"])
                    y_pct = max(8, min(85, int(ai_plan.get("drop_text_y_pct", 20))))
                    drop_text_y = f"h*{y_pct / 100.0:.3f}-text_h/2"
                    x_align = ai_plan.get("drop_text_x_align", "center")
                    if x_align == "left":
                        drop_text_x, drop_text_align = "w*0.08", "L"
                    elif x_align == "right":
                        drop_text_x, drop_text_align = "w*0.92-text_w", "R"
                    else:
                        drop_text_x, drop_text_align = "(w-text_w)/2", "C"
                    use_zoom = bool(ai_plan["enable_zoom_punch"])
                    use_flash = bool(ai_plan["enable_beat_flash"])
                    use_ramp = bool(ai_plan["enable_speed_ramp"])
                    use_vignette = bool(ai_plan["enable_vignette"])
                    caption_font_name = ai_plan.get("caption_font_name", "")
                    caption_font_style = ai_plan.get("caption_font_style", "clean_sans")
                    caption_bold = bool(ai_plan.get("caption_bold", True))
                    caption_italic = bool(ai_plan.get("caption_italic", False))
                    caption_all_caps = bool(ai_plan.get("caption_all_caps", False))
                    caption_color_hex = ai_plan.get("caption_color_hex", "#FFFFFF")
                    caption_bg_hex = ai_plan.get("caption_bg_hex", "")
                    caption_box_style = ai_plan.get("caption_box_style", "clean_shadow")
                    caption_size = ai_plan.get("caption_size", "medium")
                else:
                    log("[AI Director] No plan was returned; using the manual fallback settings.")
                tracker.emit("ai", 1.0, "Stage 1b · AI Director Complete", f"Keeping {keep_intro_count} intro shot(s)")
            else:
                log("[AI Director] Disabled; using the manual reference settings.")
        else:
            log("\n=== STANDARD BEAT-SYNC MODE ===")
            if not music_files:
                raise FileNotFoundError("Upload a Reference Reel OR a Music track.")
            music_path = music_files[0]
            audio_source = f"music track ({os.path.basename(music_path)})"
            audio_offset, shot_plan = get_beat_intervals(
                music_path, TARGET_DURATION, log_cb=log, cancel_event=cancel_event,
                stage_cb=lambda f, msg: tracker.emit("analyze", f, "Stage 1/4 · Beat Analysis", msg),
            )
            lut_path = find_manual_lut(log_cb=log)
            keep_intro_count = 0

        if not EXPORT_FOR_IG_AUDIO and not music_path:
            raise FileNotFoundError(
                "No soundtrack was found. Upload a music track or enable Raw Clip Audio Only mode."
            )

        precomputed_cands, precomputed_src_stats = analyze_clips_parallel(
            video_files,
            need_lab=bool(ref_files and MATCH_REFERENCE_COLOR),
            log_cb=log,
            cancel_event=cancel_event,
            stage_cb=lambda f, msg: tracker.emit("scan", f, "Stage 2/4 · GPU Scanning Clips", msg),
        )
        tracker.emit("scan", 1.0, "Stage 2/4 · Clip Scan Complete", f"Scanned {len(video_files)} clip(s) on GPU")

        if ref_files and MATCH_REFERENCE_COLOR:
            lut_path = generate_reference_lut(
                ref_path, video_files, os.path.join(TEMP_DIR, "ref_style.cube"), STYLE_STRENGTH,
                log_cb=log, cancel_event=cancel_event,
                stage_cb=lambda f, msg: tracker.emit("lut", f, "Stage 2b · Matching Color", msg),
                precomputed_src_stats=precomputed_src_stats,
            )
            tracker.emit("lut", 1.0, "Stage 2b · Color Check Complete", "Style ready")

        intro_shots = shot_plan[:keep_intro_count]
        user_shots = shot_plan[keep_intro_count:]
        total_shots = max(1, len(intro_shots) + len(user_shots))
        tracker.set_weight("render", max(2.5, (1.6 if GPU_SAFE_MODE else 1.3) * total_shots))

        if ref_files:
            log(
                f"[Edit] Keeping {len(intro_shots)} reference intro shot(s); "
                f"replacing {len(user_shots)} riding shot(s) with your clips."
            )
        paired_user_shots = match_segments_to_plan(
            video_files, user_shots,
            log_cb=log, cancel_event=cancel_event,
            precomputed_cands=precomputed_cands,
        )

        render_workers = 1 if GPU_SAFE_MODE else min(2, total_shots)
        log(f"[3/4] Rendering {len(intro_shots)} intro shot(s) + {len(paired_user_shots)} riding shot(s) on RTX 3080 Ti ({render_workers} worker(s))...")
        caption_font_path = find_font(
            log_cb=log,
            font_name=caption_font_name,
            font_style=caption_font_style,
            italic=caption_italic,
            bold=caption_bold,
        )
        watermark_font_path = find_watermark_font()

        formatted_drop_text = _wrap_caption(drop_text.upper() if caption_all_caps else drop_text)
        hf_handles_hook = (
            HYPERFRAMES_OVERLAY_MODE in (sfx_and_overlays.OVERLAY_KINETIC_HOOK, sfx_and_overlays.OVERLAY_COMBO)
            and sfx_and_overlays.is_hyperframes_available()
        )
        drop_text_file = None
        if formatted_drop_text and not hf_handles_hook:
            drop_text_file = os.path.join(TEMP_DIR, "drop_text.txt")
            with open(drop_text_file, "w", encoding="utf-8") as f:
                f.write(formatted_drop_text)
            drop_text_file = escape_ffmpeg_path(drop_text_file)

        watermark_file = None
        if WATERMARK_TEXT.strip():
            wm_path = os.path.join(TEMP_DIR, "watermark.txt")
            with open(wm_path, "w", encoding="utf-8") as f:
                f.write(WATERMARK_TEXT.strip())
            watermark_file = escape_ffmpeg_path(wm_path)

        def _to_ffmpeg_hex(raw_hex, default="0xFFFFFF"):
            h = (raw_hex or "").strip().lstrip("#")
            if len(h) == 6 and all(c in "0123456789abcdefABCDEF" for c in h):
                return f"0x{h.upper()}"
            return default

        size_map = {"small": 40, "medium": 48, "large": 58}
        cap_fg = _to_ffmpeg_hex(caption_color_hex, "0xFFFFFF")
        cap_size = size_map.get(caption_size, 48)
        if caption_box_style == "solid_pill":
            default_bg = "0xFFFFFF" if cap_fg in ("0x000000", "0x111111") else "0x000000"
            bg_hex = _to_ffmpeg_hex(caption_bg_hex, default_bg)
            cap_style_args = f"box=1:boxcolor={bg_hex}@0.88:boxborderw=14"
        elif caption_box_style == "soft_outline":
            cap_style_args = "borderw=2:bordercolor=black@0.75:shadowcolor=black@0.55:shadowx=2:shadowy=2"
        elif caption_box_style == "none":
            cap_style_args = "shadowcolor=black@0.25:shadowx=1:shadowy=1"
        else:
            cap_style_args = "borderw=0:shadowcolor=black@0.58:shadowx=2:shadowy=2"

        audio_stream_cache = {}
        audio_cache_lock = threading.Lock()

        def _clip_has_audio(path):
            with audio_cache_lock:
                if path in audio_stream_cache:
                    return audio_stream_cache[path]
            val = has_audio_stream(path, cancel_event=cancel_event)
            with audio_cache_lock:
                audio_stream_cache[path] = val
            return val

        def _run_ffmpeg_hw(in_prefix, in_args, out_args):
            try:
                run_cmd(["ffmpeg", "-y", "-hwaccel", "cuda"] + in_args + out_args, cancel_event=cancel_event)
            except RenderCancelled:
                raise
            except RuntimeError:
                run_cmd(["ffmpeg", "-y"] + in_args + out_args, cancel_event=cancel_event)

        render_tasks = []
        seg_idx = 0
        for shot in intro_shots:
            seg_out = os.path.join(TEMP_DIR, f"seg_{seg_idx:03d}.mp4")
            render_tasks.append({
                "kind": "intro",
                "seg_idx": seg_idx,
                "seg_out": seg_out,
                "start": shot["start"],
                "duration": shot["duration"],
            })
            seg_idx += 1

        drop_elapsed = 0.0
        for idx, ((_, vpath, start_t, clip_dur), target_seg_dur) in enumerate(paired_user_shots):
            seg_out = os.path.join(TEMP_DIR, f"seg_{seg_idx:03d}.mp4")
            render_tasks.append({
                "kind": "ride",
                "idx": idx,
                "seg_idx": seg_idx,
                "seg_out": seg_out,
                "vpath": vpath,
                "start_t": start_t,
                "clip_dur": clip_dur,
                "target_seg_dur": target_seg_dur,
                "drop_elapsed": drop_elapsed,
            })
            drop_elapsed += target_seg_dur
            seg_idx += 1

        render_lock = threading.Lock()
        completed_shots = 0

        def _render_one(task):
            nonlocal completed_shots
            _check_cancelled(cancel_event)
            s_idx = task["seg_idx"]
            seg_out = task["seg_out"]
            if task["kind"] == "intro":
                dur = task["duration"]
                log(f"      -> Rendering shot {s_idx + 1}/{total_shots}: reference intro ({dur:.2f}s)")
                in_args = [
                    "-ss", f"{task['start']:.3f}", "-t", f"{dur:.3f}", "-i", ref_path,
                ]
                out_args = [
                    "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
                    "-map", "0:v", "-map", "1:a",
                    "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=60",
                    "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
                    "-shortest", seg_out,
                ]
                _run_ffmpeg_hw(True, in_args, out_args)
                desc = f"Finished reference intro shot ({dur:.2f}s)"
            else:
                idx = task["idx"]
                vpath = task["vpath"]
                start_t = task["start_t"]
                clip_dur = task["clip_dur"]
                target_seg_dur = task["target_seg_dur"]
                d_elapsed = task["drop_elapsed"]
                clip_name = os.path.basename(vpath)
                log(f"      -> Rendering shot {s_idx + 1}/{total_shots}: {clip_name} @ {start_t:.1f}s ({target_seg_dur:.2f}s)")
                clip_has_audio = _clip_has_audio(vpath)

                speed = 1.0
                if use_ramp and idx > 0 and target_seg_dur >= 1.6:
                    speed = 0.82 if idx % 2 == 1 else 1.22

                src_dur = target_seg_dur * speed
                if start_t + src_dur > clip_dur:
                    speed = 1.0
                    src_dur = min(target_seg_dur, max(0.3, clip_dur - start_t))

                filters = [
                    "scale=1080:1920:force_original_aspect_ratio=increase",
                    "crop=1080:1920",
                ]
                if speed != 1.0:
                    filters.append(f"setpts=PTS/{speed:.3f}")
                filters.append("fps=60")

                is_hit = (idx == 0 and keep_intro_count > 0) or (idx > 0 and target_seg_dur <= 1.8)
                if use_zoom and is_hit:
                    filters.append(
                        "zoompan=z='if(lt(on\\,8)\\,1.12-0.015*on\\,1)':"
                        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=60"
                    )

                if lut_path:
                    filters.append(f"lut3d='{escape_ffmpeg_path(lut_path)}'")
                else:
                    filters.append("eq=contrast=1.10:saturation=1.18:brightness=0.02")

                if use_flash and is_hit:
                    filters.append("eq=brightness='if(lt(t\\,0.10)\\,0.20*(1-t/0.10)\\,0)':eval=frame")

                filters.append("unsharp=5:5:0.5")
                if use_vignette:
                    filters.append("vignette=PI/6")

                if drop_text_file and d_elapsed < drop_text_dur:
                    text_end = min(target_seg_dur, drop_text_dur - d_elapsed)
                    filters.append(
                        f"drawtext=fontfile='{caption_font_path}':textfile='{drop_text_file}':"
                        f"fontcolor={cap_fg}:fontsize={cap_size}:x={drop_text_x}:y={drop_text_y}:"
                        f"text_align={drop_text_align}:line_spacing=10:{cap_style_args}:"
                        f"enable='between(t\\,0\\,{text_end:.2f})'"
                    )

                if watermark_file:
                    filters.append(
                        f"drawtext=fontfile='{watermark_font_path}':textfile='{watermark_file}':"
                        "fontcolor=white@0.54:fontsize=26:x=(w-text_w)/2:y=h-350:"
                        "shadowcolor=black@0.40:shadowx=1:shadowy=1"
                    )

                in_args = ["-ss", f"{start_t:.3f}", "-t", f"{src_dur:.3f}", "-i", vpath]
                out_args = []
                if not clip_has_audio:
                    out_args += ["-f", "lavfi", "-t", f"{target_seg_dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
                out_args += ["-vf", ",".join(filters)]
                if clip_has_audio and speed != 1.0:
                    out_args += ["-af", f"atempo={speed:.3f}"]
                out_args += [
                    "-t", f"{target_seg_dur:.3f}",
                    "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
                    "-shortest", seg_out,
                ]
                _run_ffmpeg_hw(True, in_args, out_args)
                desc = f"Finished {clip_name} ({target_seg_dur:.2f}s)"

            _gpu_breather(log_cb=log, cancel_event=cancel_event)
            with render_lock:
                completed_shots += 1
                done_now = completed_shots
                tracker.emit(
                    "render",
                    done_now / total_shots,
                    f"Stage 3/4 · Shot {done_now}/{total_shots} Complete",
                    desc,
                )

        tracker.emit(
            "render",
            0.02,
            f"Stage 3/4 · Rendering {total_shots} Shot(s)",
            f"Decoding & encoding shots on GPU ({render_workers} worker(s))...",
        )
        with concurrent.futures.ThreadPoolExecutor(max_workers=render_workers) as ex:
            futures = [ex.submit(_render_one, t) for t in render_tasks]
            for fut in concurrent.futures.as_completed(futures):
                fut.result()

        concat_lines = [
            f"file '{os.path.abspath(t['seg_out']).replace(chr(92), '/')}'"
            for t in render_tasks
        ]

        concat_list_path = os.path.join(TEMP_DIR, "concat.txt")
        with open(concat_list_path, "w", encoding="utf-8") as f:
            f.write("\n".join(concat_lines))

        total_video_dur = sum(s["duration"] for s in shot_plan)
        fade_out_start = max(0.0, total_video_dur - 0.8)
        sfx_events = []
        if ENABLE_SFX and not EXPORT_FOR_IG_AUDIO and music_path:
            sfx_events = sfx_and_overlays.resolve_sfx_events(
                shot_plan,
                keep_intro_count=keep_intro_count,
                total_dur=total_video_dur,
            )
            if sfx_events:
                log(f"[SFX] Scheduled {len(sfx_events)} sound effect(s) (riser/impact/whoosh).")

        copy_reference_audio = (
            reference_audio_available
            and not EXPORT_FOR_IG_AUDIO
            and not KEEP_ENGINE_AUDIO
            and MUSIC_VOLUME == 1.0
            and audio_offset == 0.0
            and not sfx_events
        )

        hf_overlay_path = None
        if HYPERFRAMES_OVERLAY_MODE != sfx_and_overlays.OVERLAY_NONE:
            if sfx_and_overlays.is_hyperframes_available():
                tracker.emit("overlay", 0.15, "Stage 3b · HyperFrames Overlay", f"Rendering {HYPERFRAMES_OVERLAY_MODE}...")
                drop_start = sum(s["duration"] for s in intro_shots)
                ov_dur = min(total_video_dur, max(3.2, drop_start + max(2.5, drop_text_dur)))
                hf_hook = (drop_text.upper() if caption_all_caps else drop_text) or HOOK_TEXT
                y_val = 20
                if "h*" in drop_text_y:
                    try:
                        y_val = int(round(float(drop_text_y.split("h*")[1].split("-")[0]) * 100))
                    except ValueError:
                        y_val = 20
                try:
                    hf_overlay_path = sfx_and_overlays.render_hyperframes_overlay(
                        out_webm_path=os.path.join(TEMP_DIR, "hf_overlay.webm"),
                        mode=HYPERFRAMES_OVERLAY_MODE,
                        duration=ov_dur,
                        hook_text=hf_hook,
                        telemetry_label=HYPERFRAMES_TELEMETRY_LABEL,
                        watermark_text=WATERMARK_TEXT,
                        font_name=caption_font_name,
                        font_style=caption_font_style,
                        accent_hex=HYPERFRAMES_ACCENT_HEX,
                        text_hex=caption_color_hex,
                        y_pct=y_val,
                        start_delay=min(drop_start, max(0.0, ov_dur - 1.5)),
                        log_cb=log,
                        cancel_event=cancel_event,
                    )
                except RenderCancelled:
                    raise
                except Exception as exc:
                    log(f"[HyperFrames] Overlay skipped ({exc}).")
                    hf_overlay_path = None
            else:
                log("[HyperFrames] Node/Chrome/HyperFrames not available; skipping HTML overlay.")

        ass_path = None
        ass_fonts_dir = FONTS_DIR
        if ENABLE_WHISPER_CAPTIONS:
            tracker.emit("overlay", 0.55, "Stage 3b · Whisper Captions", f"Transcribing audio ({WHISPER_MODEL_SIZE})...")
            whisper_wav = os.path.join(TEMP_DIR, "whisper_src.wav")
            try:
                if EXPORT_FOR_IG_AUDIO or not music_path:
                    run_cmd(
                        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list_path, "-vn", "-ac", "1", "-ar", "16000", whisper_wav],
                        cancel_event=cancel_event,
                    )
                else:
                    run_cmd(
                        ["ffmpeg", "-y", "-ss", f"{audio_offset:.3f}", "-t", f"{total_video_dur:.3f}", "-i", music_path, "-vn", "-ac", "1", "-ar", "16000", whisper_wav],
                        cancel_event=cancel_event,
                    )
                res = whisper_captions.transcribe_words(
                    whisper_wav,
                    model_size=WHISPER_MODEL_SIZE,
                    cpu_only=GPU_SAFE_MODE,
                    log_cb=log,
                    cancel_event=cancel_event,
                )
                phrases = whisper_captions.group_words_to_phrases(res["words"])
                if phrases:
                    font_fam, ass_fonts_dir = whisper_captions.resolve_ass_font_family(
                        font_name=caption_font_name,
                        font_style=caption_font_style,
                    )
                    candidate_ass = os.path.join(TEMP_DIR, "whisper_captions.ass")
                    n_ev = whisper_captions.write_ass_subtitles(
                        phrases,
                        candidate_ass,
                        font_family=font_fam,
                        primary_hex=caption_color_hex,
                        highlight_hex=WHISPER_HIGHLIGHT_HEX,
                        bg_hex=caption_bg_hex,
                        box_style=caption_box_style,
                        y_pct=WHISPER_Y_PCT,
                        all_caps=caption_all_caps,
                        karaoke=WHISPER_KARAOKE,
                        max_duration=total_video_dur,
                    )
                    if n_ev > 0:
                        ass_path = candidate_ass
                        log(f"[Whisper] Burned {n_ev} timed caption event(s) in {font_fam}.")
                else:
                    log("[Whisper] No speech/lyrics detected; skipping subtitle burn.")
            except RenderCancelled:
                raise
            except Exception as exc:
                log(f"[Whisper] Captions skipped ({exc}).")
                ass_path = None
        if has_hf or ENABLE_WHISPER_CAPTIONS:
            tracker.emit("overlay", 1.0, "Stage 3b · Overlays Ready", "Overlays prepared")

        tracker.emit("mux", 0.25, "Stage 4/4 · Final Stitch & Audio Mux", "Muxing 1080x1920 segments and audio...")
        log("[4/4] Stitching final Reel and mixing audio...")
        if EXPORT_FOR_IG_AUDIO:
            if reference_audio_available:
                log("[Audio] WARNING: Raw clip audio only mode is ON; discarding reference Reel audio and keeping source clip audio only.")
            else:
                log("[Audio] Raw clip audio only mode: omitting music; using source clip audio only.")
        elif copy_reference_audio:
            log("[Audio] Copying the reference Reel audio stream unchanged; clip audio, volume processing, and fades are off.")
        elif KEEP_ENGINE_AUDIO:
            log(
                f"[Audio] Blending source clip audio ({ENGINE_VOLUME:.2f}) with "
                f"{audio_source} ({MUSIC_VOLUME:.2f})."
            )
        else:
            log(
                f"[Audio] Using {audio_source} ({MUSIC_VOLUME:.2f}) only; "
                "source clip audio is off."
            )

        needs_post_composite = bool(hf_overlay_path or ass_path)
        mux_target = os.path.join(TEMP_DIR, "stitched_pre_overlay.mp4") if needs_post_composite else OUTPUT_FILE

        if EXPORT_FOR_IG_AUDIO or not music_path:
            final_cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", concat_list_path,
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", mux_target
            ]
        elif copy_reference_audio:
            final_cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", concat_list_path,
                "-i", ref_path,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "copy",
                "-t", f"{total_video_dur:.3f}",
                "-movflags", "+faststart", mux_target
            ]
        else:
            sfx_inputs, sfx_filter, sfx_labels = ([], "", [])
            if sfx_events:
                sfx_inputs, sfx_filter, sfx_labels = sfx_and_overlays.build_sfx_mix(
                    sfx_events, total_dur=total_video_dur, sfx_volume=SFX_VOLUME
                )

            filter_parts = []
            if KEEP_ENGINE_AUDIO:
                filter_parts.append(f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={ENGINE_VOLUME}[eng]")
                filter_parts.append(f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={MUSIC_VOLUME},afade=t=out:st={fade_out_start:.2f}:d=0.8[mus]")
                base_mix_inputs = ["[eng]", "[mus]"]
            else:
                filter_parts.append(f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={MUSIC_VOLUME},afade=t=out:st={fade_out_start:.2f}:d=0.8[mus]")
                base_mix_inputs = ["[mus]"]

            if sfx_filter and sfx_labels:
                filter_parts.append(sfx_filter)
                all_a = base_mix_inputs + sfx_labels
                filter_parts.append(
                    f"{''.join(all_a)}amix=inputs={len(all_a)}:duration=first:dropout_transition=0:normalize=0[aout]"
                )
            elif len(base_mix_inputs) > 1:
                filter_parts.append(
                    f"{''.join(base_mix_inputs)}amix=inputs=2:duration=first:dropout_transition=0[aout]"
                )
            else:
                filter_parts[-1] = filter_parts[-1].replace("[mus]", "[aout]")

            audio_filter = ";".join(filter_parts)
            final_cmd = (
                [
                    "ffmpeg", "-y",
                    "-f", "concat", "-safe", "0", "-i", concat_list_path,
                    "-ss", f"{audio_offset:.3f}", "-t", f"{total_video_dur:.3f}", "-i", music_path,
                ]
                + sfx_inputs
                + [
                    "-filter_complex", audio_filter,
                    "-map", "0:v", "-map", "[aout]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", mux_target,
                ]
            )

        mux_started = True
        run_cmd(final_cmd, cancel_event=cancel_event)

        if needs_post_composite:
            tracker.emit("mux", 0.65, "Stage 4/4 · Compositing Overlays", "Burning HyperFrames / Whisper overlays on GPU...")
            comp_cmd = ["ffmpeg", "-y", "-i", mux_target]
            vf_tail = []
            if ass_path:
                esc_ass = escape_ffmpeg_path(ass_path)
                esc_fonts = escape_ffmpeg_path(ass_fonts_dir)
                vf_tail.append(f"ass='{esc_ass}':fontsdir='{esc_fonts}'")

            if hf_overlay_path:
                comp_cmd += ["-c:v", "libvpx-vp9", "-i", hf_overlay_path]
                fc = "[0:v][1:v]overlay=0:0:eof_action=pass:format=auto"
                if vf_tail:
                    fc += "," + ",".join(vf_tail)
                fc += "[vout]"
                comp_cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "0:a?"]
            else:
                comp_cmd += ["-vf", ",".join(vf_tail), "-map", "0:v", "-map", "0:a?"]

            comp_cmd += [
                "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19", "-pix_fmt", "yuv420p",
                "-c:a", "copy", "-movflags", "+faststart", OUTPUT_FILE,
            ]
            run_cmd(comp_cmd, cancel_event=cancel_event)
        tracker.emit("mux", 1.0, "Complete", f"Saved {os.path.basename(OUTPUT_FILE)}")
        log(f"\nDONE! Saved to: {os.path.abspath(OUTPUT_FILE)}")
        return storyboard_saved
    except RenderCancelled:
        if mux_started and os.path.exists(OUTPUT_FILE):
            try:
                os.remove(OUTPUT_FILE)
            except OSError:
                pass
        raise
    finally:
        if os.path.exists(TEMP_DIR):
            shutil.rmtree(TEMP_DIR, ignore_errors=True)


if __name__ == "__main__":
    render_reel()