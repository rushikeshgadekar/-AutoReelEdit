"""Fast offline smoke tests for AutoReel Studio modules."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app  # noqa: E402
import auto_reel  # noqa: E402
import media_downloader  # noqa: E402
import whisper_captions  # noqa: E402
import sfx_and_overlays  # noqa: E402


def test_url_validation():
    try:
        media_downloader._sanitize_url("ftp://example.com/v.mp4")
        raise AssertionError("Expected ValueError for non-http URL")
    except ValueError:
        pass
    assert media_downloader._sanitize_url(" https://example.com/reel ") == "https://example.com/reel"


def test_sfx_and_ass_generation():
    events = sfx_and_overlays.resolve_sfx_events(
        [{"duration": 1.5}, {"duration": 1.1}, {"duration": 1.4}],
        keep_intro_count=1,
        total_dur=4.0,
    )
    assert len(events) >= 2
    inp, flt, lbls = sfx_and_overlays.build_sfx_mix(events, 4.0, 0.55)
    assert inp and flt and lbls

    words = [
        {"word": "Full", "start": 0.2, "end": 0.5},
        {"word": "throttle", "start": 0.5, "end": 0.9},
    ]
    phrases = whisper_captions.group_words_to_phrases(words)
    assert len(phrases) == 1

    with tempfile.TemporaryDirectory() as td:
        ass_path = os.path.join(td, "test.ass")
        fam, _ = whisper_captions.resolve_ass_font_family("Poppins", "bold_sans")
        n_ev = whisper_captions.write_ass_subtitles(phrases, ass_path, font_family=fam)
        assert n_ev == 2 and os.path.exists(ass_path)


def test_gradio_wiring():
    assert len(app.demo.fns) >= 6
    assert sfx_and_overlays.OVERLAY_COMBO in sfx_and_overlays.OVERLAY_MODES
    assert callable(auto_reel.render_reel)


if __name__ == "__main__":
    test_url_validation()
    test_sfx_and_ass_generation()
    test_gradio_wiring()
    print("SMOKE_TESTS_OK")
