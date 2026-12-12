import os
import re
import subprocess
import numpy as np
from faster_whisper import WhisperModel
import font_manager
from ai_director import RenderCancelled


_MODEL_CACHE = {}


def _check_cancelled(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise RenderCancelled("Transcription stopped by user.")


def _hex_to_ass_bgr(hex_str, alpha=0, default="00FFFFFF"):
    h = (hex_str or "").strip().lstrip("#")
    if len(h) != 6 or not all(c in "0123456789abcdefABCDEF" for c in h):
        return f"&H{default}"
    r, g, b = h[0:2], h[2:4], h[4:6]
    a = max(0, min(255, int(alpha)))
    return f"&H{a:02X}{b.upper()}{g.upper()}{r.upper()}"


def _ass_escape(text):
    return (text or "").replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _get_model(model_size="base", cpu_only=True, log_cb=None):
    log = log_cb or (lambda _m: None)
    size = (model_size or "base").strip()
    if not cpu_only:
        key_cuda = (size, "cuda", "float16")
        if key_cuda in _MODEL_CACHE:
            return _MODEL_CACHE[key_cuda]
        try:
            log(f"[Whisper] Loading faster-whisper '{size}' on CUDA...")
            model = WhisperModel(size, device="cuda", compute_type="float16")
            _MODEL_CACHE[key_cuda] = model
            return model
        except Exception as exc:
            log(f"[Whisper] CUDA unavailable ({exc}); falling back to CPU int8.")

    key_cpu = (size, "cpu", "int8")
    if key_cpu not in _MODEL_CACHE:
        log(f"[Whisper] Loading faster-whisper '{size}' on CPU (int8)...")
        _MODEL_CACHE[key_cpu] = WhisperModel(size, device="cpu", compute_type="int8")
    return _MODEL_CACHE[key_cpu]


def _load_audio_16k_float32(audio_path):
    """Decode any audio/video file to 16kHz mono float32 PCM via FFmpeg (avoids PyAV 19 incompat)."""
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", audio_path,
            "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    if not proc.stdout:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def transcribe_words(
    audio_path,
    model_size="base",
    cpu_only=True,
    language=None,
    log_cb=None,
    cancel_event=None,
):
    """Transcribe speech/lyrics with word-level timestamps via faster-whisper."""
    log = log_cb or (lambda _m: None)
    _check_cancelled(cancel_event)
    if not audio_path or not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio file not found for Whisper: {audio_path}")

    audio_arr = _load_audio_16k_float32(audio_path)
    if audio_arr.size == 0:
        return {"text": "", "language": "", "words": []}

    model = _get_model(model_size=model_size, cpu_only=cpu_only, log_cb=log)
    _check_cancelled(cancel_event)

    segments, info = model.transcribe(
        audio_arr,
        language=(language or None),
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 250},
    )

    words = []
    texts = []
    for seg in segments:
        _check_cancelled(cancel_event)
        seg_text = (seg.text or "").strip()
        if seg_text:
            texts.append(seg_text)
        if getattr(seg, "words", None):
            for w in seg.words:
                tok = (w.word or "").strip()
                if not tok:
                    continue
                ws = float(w.start)
                we = max(ws + 0.05, float(w.end))
                words.append({"word": tok, "start": ws, "end": we})
        elif seg_text:
            tokens = seg_text.split()
            dur = max(0.2, float(seg.end) - float(seg.start))
            step = dur / max(1, len(tokens))
            for i, tok in enumerate(tokens):
                ws = float(seg.start) + i * step
                words.append({"word": tok, "start": ws, "end": ws + step})

    detected_lang = getattr(info, "language", "") or ""
    full_text = " ".join(texts).strip()
    log(f"[Whisper] Transcribed {len(words)} word(s) ({detected_lang or 'auto'}).")
    return {"text": full_text, "language": detected_lang, "words": words}


def group_words_to_phrases(words, max_words=4, max_chars=24, max_gap_sec=0.55):
    """Group word timestamps into concise Reel-sized caption phrases."""
    phrases = []
    cur = []
    cur_chars = 0

    def _flush():
        nonlocal cur, cur_chars
        if not cur:
            return
        phrases.append({
            "words": cur,
            "start": cur[0]["start"],
            "end": cur[-1]["end"],
            "text": " ".join(w["word"] for w in cur),
        })
        cur = []
        cur_chars = 0

    for w in words or []:
        tok = w["word"]
        if cur:
            gap = w["start"] - cur[-1]["end"]
            ends_sentence = bool(re.search(r"[.!?]$", cur[-1]["word"]))
            if (
                len(cur) >= max_words
                or (cur_chars + 1 + len(tok)) > max_chars
                or gap > max_gap_sec
                or ends_sentence
            ):
                _flush()
        cur.append(w)
        cur_chars += (1 if cur_chars else 0) + len(tok)

    _flush()
    return phrases


def _fmt_ass_time(sec):
    t = max(0.0, float(sec))
    cs = int(round(t * 100))
    hrs, rem = divmod(cs, 360000)
    mins, rem = divmod(rem, 6000)
    secs, centis = divmod(rem, 100)
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"


def resolve_ass_font_family(font_name="", font_style="bold_sans"):
    """Ensure a matching font exists in assets/fonts and return its ASS family name."""
    path = font_manager.resolve_caption_font(
        font_name=font_name,
        font_style=font_style,
        bold=True,
        italic=False,
    )
    stem = os.path.splitext(os.path.basename(path))[0]
    clean = re.sub(r"[-_](Bold|SemiBold|Regular|Italic|Medium|bd|b)$", "", stem, flags=re.IGNORECASE)
    return (font_name or "").strip() or clean or "Arial", os.path.dirname(os.path.abspath(path))


def write_ass_subtitles(
    phrases,
    out_ass_path,
    font_family="Poppins",
    primary_hex="#FFFFFF",
    highlight_hex="#FFD84D",
    bg_hex="#000000",
    box_style="soft_outline",
    y_pct=74,
    font_size=62,
    all_caps=True,
    karaoke=True,
    max_duration=None,
):
    """Write a 1080x1920 ASS subtitle file with active-word highlight styling."""
    y_clamped = max(12, min(88, int(y_pct)))
    if y_clamped < 35:
        alignment = 8  # top-center
        margin_v = int(1920 * (y_clamped / 100.0))
    else:
        alignment = 2  # bottom-center
        margin_v = int(1920 * ((100 - y_clamped) / 100.0))

    primary_ass = _hex_to_ass_bgr(primary_hex, alpha=0, default="00FFFFFF")
    hi_ass = _hex_to_ass_bgr(highlight_hex, alpha=0, default="004DD8FF")
    outline_ass = "&H00000000"
    if box_style == "solid_pill":
        border_style = 3
        back_ass = _hex_to_ass_bgr(bg_hex or "#000000", alpha=45, default="2D000000")
        outline_w = 12
        shadow_d = 0
    else:
        border_style = 1
        back_ass = "&H80000000"
        outline_w = 4
        shadow_d = 2

    header = "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: ReelCap,{font_family},{int(font_size)},{primary_ass},{hi_ass},{outline_ass},{back_ass},"
        f"0,0,0,0,100,100,0,0,{border_style},{outline_w},{shadow_d},{alignment},72,72,{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])

    events = []
    for ph in phrases or []:
        p_words = ph["words"]
        if not p_words:
            continue
        if max_duration is not None and ph["start"] >= max_duration:
            continue

        if not karaoke or len(p_words) == 1:
            start_s = ph["start"]
            end_s = ph["end"]
            if max_duration is not None:
                end_s = min(end_s, max_duration)
            if end_s - start_s < 0.05:
                continue
            txt = " ".join(w["word"] for w in p_words)
            if all_caps:
                txt = txt.upper()
            events.append(
                f"Dialogue: 0,{_fmt_ass_time(start_s)},{_fmt_ass_time(end_s)},ReelCap,,0,0,0,,{_ass_escape(txt)}"
            )
            continue

        for idx, active_w in enumerate(p_words):
            w_start = active_w["start"]
            w_end = p_words[idx + 1]["start"] if idx + 1 < len(p_words) else active_w["end"]
            w_end = max(w_start + 0.05, w_end)
            if max_duration is not None:
                if w_start >= max_duration:
                    break
                w_end = min(w_end, max_duration)
            if w_end - w_start < 0.04:
                continue

            parts = []
            for j, w in enumerate(p_words):
                tok = w["word"].upper() if all_caps else w["word"]
                esc = _ass_escape(tok)
                if j == idx:
                    parts.append(f"{{\\c{hi_ass}\\fscx108\\fscy108}}{esc}{{\\c{primary_ass}\\fscx100\\fscy100}}")
                else:
                    parts.append(esc)
            events.append(
                f"Dialogue: 0,{_fmt_ass_time(w_start)},{_fmt_ass_time(w_end)},ReelCap,,0,0,0,,{' '.join(parts)}"
            )

    os.makedirs(os.path.dirname(os.path.abspath(out_ass_path)), exist_ok=True)
    with open(out_ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n" + "\n".join(events) + "\n")
    return len(events)
