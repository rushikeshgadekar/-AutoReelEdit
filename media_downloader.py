import glob
import os
import re
import yt_dlp
from ai_director import RenderCancelled


def _sanitize_url(url):
    u = (url or "").strip()
    if not u or not re.match(r"^https?://", u, re.IGNORECASE):
        raise ValueError("Enter a valid http:// or https:// video or audio URL.")
    return u


def download_media(url, dest_dir, kind="video", log_cb=None, cancel_event=None):
    """Download a reference video or audio track via yt-dlp into dest_dir."""
    log = log_cb or (lambda _msg: None)
    clean_url = _sanitize_url(url)
    os.makedirs(dest_dir, exist_ok=True)

    last_pct = {"val": -10}

    def _hook(d):
        if cancel_event is not None and cancel_event.is_set():
            raise RenderCancelled("Download stopped by user.")
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            if total > 0:
                pct = int(done * 100 / total)
                if pct >= last_pct["val"] + 25:
                    last_pct["val"] = pct
                    log(f"[yt-dlp] Downloading {kind}: {pct}%")

    ydl_opts = {
        "outtmpl": os.path.join(dest_dir, "%(title).50s_%(id)s.%(ext)s"),
        "restrictfilenames": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [_hook],
    }

    if kind == "audio":
        ydl_opts.update({
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "m4a",
                    "preferredquality": "192",
                }
            ],
        })
    else:
        ydl_opts.update({
            "format": (
                "bv*[vcodec^=avc1][height<=1920]+ba[acodec^=mp4a]/"
                "bv*[ext=mp4][height<=1920]+ba[ext=m4a]/"
                "b[ext=mp4]/b"
            ),
            "merge_output_format": "mp4",
        })

    log(f"[yt-dlp] Fetching {kind} from URL...")
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(clean_url, download=True)
        if cancel_event is not None and cancel_event.is_set():
            raise RenderCancelled("Download stopped by user.")
        prepared = ydl.prepare_filename(info)

    base = os.path.splitext(prepared)[0]
    preferred_exts = (".m4a", ".mp3", ".wav", ".opus") if kind == "audio" else (".mp4", ".mov", ".mkv", ".webm")
    for ext in preferred_exts:
        cand = base + ext
        if os.path.exists(cand):
            log(f"[yt-dlp] Ready: {os.path.basename(cand)}")
            return cand

    if os.path.exists(prepared):
        log(f"[yt-dlp] Ready: {os.path.basename(prepared)}")
        return prepared

    matches = sorted(
        [p for p in glob.glob(os.path.join(dest_dir, "*")) if os.path.isfile(p)],
        key=os.path.getmtime,
        reverse=True,
    )
    if not matches:
        raise RuntimeError("yt-dlp finished without producing a media file.")
    log(f"[yt-dlp] Ready: {os.path.basename(matches[0])}")
    return matches[0]
