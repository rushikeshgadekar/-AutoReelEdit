import os
import re
import glob
import urllib.request
import urllib.parse

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
FONTS_DIR = os.path.join(PROJECT_DIR, "assets", "fonts")
WINDOWS_FONTS_DIR = r"C:\Windows\Fonts"

# Style -> (preferred Google Fonts download candidates, local Windows/project fallback filenames)
STYLE_CATALOG = {
    "clean_sans": (
        ["Poppins", "Inter", "Plus Jakarta Sans", "DM Sans"],
        ["Poppins-SemiBold.ttf", "Inter-SemiBold.ttf", "Roboto-Regular.ttf", "segoeuib.ttf", "arialbd.ttf"],
    ),
    "bold_sans": (
        ["Montserrat", "Poppins", "Plus Jakarta Sans"],
        ["Montserrat-Bold.ttf", "Poppins-Bold.ttf", "segoeuib.ttf", "arialbd.ttf"],
    ),
    "serif_editorial": (
        ["Playfair Display", "Lora", "Cormorant Garamond"],
        ["PlayfairDisplay-SemiBold.ttf", "georgiab.ttf", "georgia.ttf", "timesbd.ttf"],
    ),
    "condensed_impact": (
        ["Bebas Neue", "Oswald", "Anton"],
        ["BebasNeue-Regular.ttf", "impact.ttf", "arialbd.ttf"],
    ),
    "handwritten_script": (
        ["Caveat", "Pacifico", "Satisfy"],
        ["Caveat-SemiBold.ttf", "segoeprb.ttf", "segoescb.ttf"],
    ),
    "futuristic_wide": (
        ["Orbitron", "Audiowide"],
        ["Ethnocentric-Regular.otf", "Orbitron.ttf", "arialbd.ttf"],
    ),
    "monospace": (
        ["JetBrains Mono", "Space Mono"],
        ["JetBrainsMono-SemiBold.ttf", "consolab.ttf", "consola.ttf"],
    ),
}

# Common proprietary/platform font names -> closest open Google Font equivalent
FONT_ALIASES = {
    "instagram sans": "Poppins",
    "instagram": "Poppins",
    "sf pro": "Inter",
    "san francisco": "Inter",
    "helvetica": "Inter",
    "helvetica neue": "Inter",
    "avenir": "Poppins",
    "proxima nova": "Montserrat",
    "gotham": "Montserrat",
    "futura": "Poppins",
    "times new roman": "Playfair Display",
    "didot": "Playfair Display",
    "bodoni": "Playfair Display",
    "garamond": "Lora",
    "komika": "Bebas Neue",
    "impact": "Anton",
}

WATERMARK_FALLBACKS = [
    "segoeuil.ttf",
    "segoeui.ttf",
    "calibril.ttf",
    "Roboto-Regular.ttf",
    "Inter-Regular.ttf",
    "arial.ttf",
]


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _is_valid_font_bytes(data):
    return len(data) > 4096 and (
        data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")
    )


def _list_local_fonts():
    files = []
    if os.path.isdir(FONTS_DIR):
        for pat in ("*.ttf", "*.otf"):
            files.extend(glob.glob(os.path.join(FONTS_DIR, pat)))
    if os.path.isdir(WINDOWS_FONTS_DIR):
        for pat in ("*.ttf", "*.otf"):
            files.extend(glob.glob(os.path.join(WINDOWS_FONTS_DIR, pat)))
    return files


def _find_local_by_name(family_name, italic=False, bold=True):
    target = _norm(family_name)
    if not target:
        return None
    candidates = []
    for path in _list_local_fonts():
        stem = _norm(os.path.splitext(os.path.basename(path))[0])
        if target in stem:
            score = 0
            if stem == target:
                score += 10
            if bold and any(k in stem for k in ("bold", "semibold", "bd", "600", "700")):
                score += 4
            if italic and any(k in stem for k in ("italic", "ital", "bi", "i")):
                score += 4
            if not italic and ("italic" in stem or stem.endswith("i")):
                score -= 3
            if os.path.dirname(os.path.abspath(path)) == os.path.abspath(FONTS_DIR):
                score += 2
            candidates.append((score, path))
    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]
    return None


def _safe_filename(family_name, weight, italic):
    clean = re.sub(r"[^A-Za-z0-9_-]+", "", family_name.replace(" ", ""))
    suffix = "Italic" if italic else ("SemiBold" if weight >= 600 else "Regular")
    return f"{clean}-{suffix}.ttf"


def download_google_font(family_name, weight=600, italic=False, log_cb=None):
    """Download a TTF font from Google Fonts CSS2 API into assets/fonts/."""
    log = log_cb or print
    os.makedirs(FONTS_DIR, exist_ok=True)
    clean_family = (family_name or "").strip()
    if not clean_family:
        return None

    out_path = os.path.join(FONTS_DIR, _safe_filename(clean_family, weight, italic))
    if os.path.exists(out_path) and os.path.getsize(out_path) > 4096:
        return out_path

    # Check if already downloaded under another filename
    existing = _find_local_by_name(clean_family, italic=italic, bold=(weight >= 600))
    if existing and os.path.dirname(os.path.abspath(existing)) == os.path.abspath(FONTS_DIR):
        return existing

    variants = []
    if italic:
        variants.extend([f"{clean_family}:ital,wght@1,{weight}", f"{clean_family}:ital,wght@1,400"])
    variants.extend([f"{clean_family}:wght@{weight}", f"{clean_family}:wght@700", clean_family])

    headers = {"User-Agent": "curl/7.64.1"}
    for spec in variants:
        try:
            css_url = "https://fonts.googleapis.com/css2?family=" + urllib.parse.quote(spec)
            req = urllib.request.Request(css_url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                css = resp.read().decode("utf-8", errors="ignore")
            font_urls = re.findall(r"url\((https://[^)]+\.(?:ttf|otf))\)", css)
            if not font_urls:
                continue
            font_req = urllib.request.Request(font_urls[0], headers=headers)
            with urllib.request.urlopen(font_req, timeout=12) as fresp:
                data = fresp.read()
            if not _is_valid_font_bytes(data):
                continue
            ext = ".otf" if font_urls[0].lower().endswith(".otf") else ".ttf"
            final_path = os.path.splitext(out_path)[0] + ext
            with open(final_path, "wb") as f:
                f.write(data)
            log(f"[Font] Downloaded '{clean_family}' -> {os.path.basename(final_path)}")
            return final_path
        except Exception:
            continue
    return None


def resolve_caption_font(
    font_name="",
    font_style="clean_sans",
    italic=False,
    bold=True,
    log_cb=None,
):
    """Resolve a caption font matching the reference Reel, downloading to assets/fonts if needed."""
    log = log_cb or print
    style_key = font_style if font_style in STYLE_CATALOG else "clean_sans"
    weight = 600 if bold else 400

    # 1. Try exact/aliased font_name locally or via Google Fonts download
    raw_name = (font_name or "").strip()
    mapped_name = FONT_ALIASES.get(raw_name.lower(), raw_name)
    if mapped_name:
        local = _find_local_by_name(mapped_name, italic=italic, bold=bold)
        if local:
            log(f"[Font] Matched reference font '{mapped_name}': {os.path.basename(local)}")
            return local
        dl = download_google_font(mapped_name, weight=weight, italic=italic, log_cb=log)
        if dl:
            return dl

    # 2. Try style catalog Google Fonts download, then local fallback fonts
    dl_candidates, fallback_files = STYLE_CATALOG[style_key]
    for cand in dl_candidates:
        local = _find_local_by_name(cand, italic=italic, bold=bold)
        if local:
            log(f"[Font] Using {style_key} font: {os.path.basename(local)}")
            return local
    for cand in dl_candidates:
        dl = download_google_font(cand, weight=weight, italic=italic, log_cb=log)
        if dl:
            return dl

    for fname in fallback_files:
        for base in (FONTS_DIR, WINDOWS_FONTS_DIR):
            p = os.path.join(base, fname)
            if os.path.exists(p):
                log(f"[Font] Using local fallback ({style_key}): {os.path.basename(p)}")
                return p

    return os.path.join(WINDOWS_FONTS_DIR, "arialbd.ttf")


def resolve_watermark_font():
    """Choose a clean, thin/regular sans-serif font for minimalistic watermarks."""
    for fname in WATERMARK_FALLBACKS:
        for base in (FONTS_DIR, WINDOWS_FONTS_DIR):
            p = os.path.join(base, fname)
            if os.path.exists(p):
                return p
    return os.path.join(WINDOWS_FONTS_DIR, "arial.ttf")
