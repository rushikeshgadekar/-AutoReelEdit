import math
import time
import cv2
import numpy as np
from typing import Literal
from pydantic import BaseModel, Field
import ollama

DEFAULT_VISION_MODEL = "qwen3-vl:8b"


class EditBlueprint(BaseModel):
    reel_type: Literal["meme_to_reveal", "pure_montage", "cinematic_cruise", "text_hook_edit"]
    keep_ref_intro_shots: int = Field(
        description="Count of leading meme/reaction/setup shots (NOT bike footage) to keep from reference; 0 if SHOT 1 is already riding."
    )
    intro_setup_text: str = Field(
        description="Caption on kept intro shot (SHOT 1), e.g. 'Skills She Want', or '' if none."
    )
    reveal_caption_text: str = Field(
        description="Exact caption on the riding/reveal shots AFTER intro (SHOT 2+), e.g. 'Skills i have'. Never copy SHOT 1 text here. '' if none."
    )
    drop_text_y_pct: int = Field(
        description="Vertical center of reveal_caption_text from the TOP of the frame as a percentage (8 to 85): e.g. 19 = near top/upper-fifth, 30 = upper-third, 50 = dead center, 75 = lower-third. Measure strictly vertically; do not confuse horizontal centering with 50."
    )
    drop_text_x_align: Literal["left", "center", "right"] = Field(
        description="Horizontal text alignment of reveal_caption_text in the reference frame."
    )
    drop_text_duration: float = Field(
        description="Seconds reveal_caption_text stays visible (1.5 to 15.0)."
    )
    caption_font_style: Literal[
        "clean_sans",
        "bold_sans",
        "serif_editorial",
        "condensed_impact",
        "handwritten_script",
        "futuristic_wide",
        "monospace",
    ] = Field(
        description="Typography category of reveal_caption_text."
    )
    caption_font_name: str = Field(
        description="Closest Google/standard font family (e.g. 'Poppins', 'Montserrat', 'Inter', 'Playfair Display', 'Bebas Neue', 'Caveat'), or ''."
    )
    caption_all_caps: bool = Field(
        description="True only if reveal_caption_text is ALL UPPERCASE."
    )
    caption_color_hex: str = Field(
        description="Exact 6-digit hex text fill color of reveal_caption_text (e.g. '#FFFFFF', '#FFD84D', '#FF4D4D', '#111111')."
    )
    caption_bg_hex: str = Field(
        description="If caption_box_style is 'solid_pill', the 6-digit hex color of the pill/box behind the text (e.g. '#FFFFFF', '#000000', '#FFD84D'); otherwise ''."
    )
    caption_box_style: Literal["clean_shadow", "soft_outline", "solid_pill", "none"] = Field(
        description="Backing style: 'clean_shadow' (crisp shadow, no thick border), 'soft_outline', 'solid_pill', or 'none'."
    )
    enable_zoom_punch: bool = Field(
        description="True for energetic/beat-drop edits; False for calm/smooth edits."
    )
    enable_beat_flash: bool = Field(
        description="True for punchy beat-drop energy; False for soft/chill edits."
    )
    enable_speed_ramp: bool = Field(
        description="True if pacing mixes slow-mo and fast cuts."
    )
    enable_vignette: bool = Field(
        description="True only for dark/moody edits; False for bright daylight clips."
    )
    reasoning: str = Field(
        description="Brief 8-12 word summary of structure and font."
    )


def list_installed_models():
    try:
        res = ollama.list()
        models = [m.model for m in getattr(res, "models", [])]
        return models or [DEFAULT_VISION_MODEL]
    except Exception:
        return [DEFAULT_VISION_MODEL]


class RenderCancelled(Exception):
    """Raised when a render is cancelled by the user."""


def _check_cancelled(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise RenderCancelled("Render stopped by user.")


def build_storyboard(ref_path, shot_plan, out_image_path, max_shots=12, cancel_event=None):
    cap = cv2.VideoCapture(ref_path)
    tiles = []
    tile_w, tile_h, header_h = 300, 534, 38

    try:
        for idx, shot in enumerate(shot_plan[:max_shots]):
            _check_cancelled(cancel_event)
            sample_t = shot["start"] + shot["duration"] * 0.45
            cap.set(cv2.CAP_PROP_POS_MSEC, sample_t * 1000)
            ret, frame = cap.read()
            if not ret:
                frame = np.zeros((tile_h, tile_w, 3), dtype=np.uint8)
            else:
                frame = cv2.resize(frame, (tile_w, tile_h), interpolation=cv2.INTER_AREA)

            # Subtle left-margin height ruler marks (20%, 50%, 80%) so Vision AI measures Y position accurately
            for pct in (20, 50, 80):
                ry = int(tile_h * pct / 100)
                cv2.line(frame, (0, ry), (14, ry), (0, 220, 220), 1)
                cv2.putText(frame, f"{pct}%", (16, ry + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 220, 220), 1)

            header = np.zeros((header_h, tile_w, 3), dtype=np.uint8)
            label = f"SHOT {idx + 1} ({shot['duration']:.1f}s)"
            cv2.putText(header, label, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (0, 255, 255), 2)
            tiles.append(np.vstack([header, frame]))
    finally:
        cap.release()

    cols = min(4, len(tiles))
    rows = math.ceil(len(tiles) / cols)
    blank = np.zeros_like(tiles[0])
    while len(tiles) < rows * cols:
        tiles.append(blank)

    grid = np.vstack([np.hstack(tiles[r * cols:(r + 1) * cols]) for r in range(rows)])
    cv2.imwrite(out_image_path, grid, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    return out_image_path


def plan_from_reference(
    ref_path,
    shot_plan,
    storyboard_path,
    model_name=DEFAULT_VISION_MODEL,
    custom_rules="",
    log_cb=None,
    cancel_event=None,
):
    log = log_cb or print
    _check_cancelled(cancel_event)
    log(f"[AI Director] Building storyboard & analyzing with local '{model_name}'...")
    build_storyboard(ref_path, shot_plan, storyboard_path, cancel_event=cancel_event)
    _check_cancelled(cancel_event)

    extra_block = f"\nCreator's Personal Style Rules (follow strictly):\n{custom_rules.strip()}\n" if custom_rules.strip() else ""

    prompt = (
        "You are an expert Instagram Reels video editor & typographer analyzing a storyboard of a Reference Reel.\n"
        "Each tile is labeled SHOT 1, SHOT 2, etc. in chronological order.\n"
        "The user wants to recreate this EXACT Reel format and typography using their own motorcycle riding clips.\n\n"
        "Rules:\n"
        "1. Structure: If the first 1 (or 2) shot(s) are a meme, movie clip, dance, reaction, or setup hook "
        "(NOT motorcycle/action footage), set keep_ref_intro_shots to that exact count so we keep the setup "
        "and cut to the user's bike clips on the reveal shot. If SHOT 1 is already motorcycle/driving/travel footage, set keep_ref_intro_shots = 0.\n"
        "2. Caption text & exact placement: Put any text on SHOT 1 (kept intro meme/setup) into `intro_setup_text`, and put ONLY the main caption shown on the reveal/riding shots (SHOT `keep_ref_intro_shots + 1` onward, ignoring small @handles/watermarks) into `reveal_caption_text`. Preserve its EXACT wording and capitalization (do NOT turn mixed-case text into all-caps). Use the cyan percentage ruler ticks (20%, 50%, 80%) on each tile's left edge to set `drop_text_y_pct` accurately (e.g. if the text sits near the 20% mark, set `drop_text_y_pct=19` or `20`, NOT 50). Set `drop_text_x_align` to match its horizontal alignment ('left', 'center', or 'right'). If the riding shots have no caption, set `reveal_caption_text = ''`.\n"
        "3. Caption timing: Sum the durations of consecutive reveal shots that show `reveal_caption_text` for `drop_text_duration`.\n"
        "4. Font & color matching: Inspect `reveal_caption_text`'s exact typography on the reveal shots: `caption_font_style`, closest Google Font or clean font family in `caption_font_name` (prefer clean modern fonts like 'Poppins', 'Montserrat', 'Inter', 'Playfair Display', 'Bebas Neue', 'Caveat' matching the visual strokes), `caption_all_caps`, exact `caption_color_hex` (e.g. '#FFFFFF'), optional `caption_bg_hex` if inside a box, and `caption_box_style` ('clean_shadow' when text is crisp with a soft drop shadow and no thick black border; 'soft_outline' only when a clear dark stroke outlines letters; 'solid_pill' when inside a box).\n"
        "5. Effects: Match zoom punch, beat flash, and speed ramp to the reference pacing. Follow Creator's Personal Style Rules strictly (and keep `enable_vignette=False` unless dark/moody).\n"
        f"{extra_block}"
        "Return ONLY valid JSON matching the schema."
    )

    try:
        plan = None
        last_err = None
        for attempt in range(2):
            _check_cancelled(cancel_event)
            try:
                response = ollama.chat(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt, "images": [storyboard_path]}],
                    format=EditBlueprint.model_json_schema(),
                    options={"temperature": 0, "num_ctx": 8192, "num_predict": 4096},
                    keep_alive="60s",
                )
                content = (response.message.content or "").strip()
                if not content:
                    raise ValueError("Vision model returned empty JSON content.")
                plan = EditBlueprint.model_validate_json(content)
                break
            except Exception as exc:
                last_err = exc
                if attempt == 0:
                    time.sleep(0.8)
        if plan is None:
            raise last_err or ValueError("Vision model returned no valid plan.")
        _check_cancelled(cancel_event)
        plan.keep_ref_intro_shots = max(0, min(plan.keep_ref_intro_shots, max(0, len(shot_plan) - 1)))
        plan.drop_text_y_pct = max(8, min(85, int(plan.drop_text_y_pct)))
        if plan.keep_ref_intro_shots >= 1 and plan.reveal_caption_text.strip().lower() == plan.intro_setup_text.strip().lower():
            plan.reveal_caption_text = ""
        if plan.reveal_caption_text.strip():
            plan.drop_text_duration = max(1.5, min(20.0, float(plan.drop_text_duration)))
        log(f"      -> Type: {plan.reel_type} | Keep Ref Intro Shots: {plan.keep_ref_intro_shots}")
        log(
            f"      -> Intro Text: '{plan.intro_setup_text}' | Reveal Caption: '{plan.reveal_caption_text}' "
            f"(y={plan.drop_text_y_pct}%, align={plan.drop_text_x_align}, {plan.drop_text_duration:.1f}s)"
        )
        log(
            f"      -> Font: {plan.caption_font_name or plan.caption_font_style} "
            f"({plan.caption_font_style}, {plan.caption_color_hex}, {plan.caption_box_style})"
        )
        log(f"      -> FX: zoom={plan.enable_zoom_punch}, flash={plan.enable_beat_flash}, ramp={plan.enable_speed_ramp}, vignette={plan.enable_vignette}")
        log(f"      -> AI Reasoning: {plan.reasoning}")
        out = plan.model_dump()
        out["drop_text"] = plan.reveal_caption_text
        out["caption_bold"] = True
        out["caption_italic"] = False
        out["caption_size"] = "medium"
        return out
    except RenderCancelled:
        raise
    except Exception as e:
        log(f"[AI Director] Failed (ensure Ollama is running & '{model_name}' is pulled): {e}")
        return None