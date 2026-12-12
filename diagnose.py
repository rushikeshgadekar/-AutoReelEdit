import os, glob, subprocess, json
import cv2
import numpy as np
from scenedetect import open_video, SceneManager
from scenedetect.detectors import ContentDetector

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

def probe(path):
    cmd = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path]
    data = json.loads(subprocess.check_output(cmd, text=True))
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    dur = float(data["format"].get("duration", 0))
    return {
        "file": os.path.basename(path),
        "dur": round(dur, 2),
        "res": f"{v.get('width')}x{v.get('height')}",
        "fps": v.get("r_frame_rate"),
        "has_audio": bool(a),
    }

def analyze_style(path):
    cap = cv2.VideoCapture(path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    idxs = np.linspace(0, max(0, total - 2), min(25, max(1, total - 1)), dtype=int)
    brights, sats, motions = [], [], []
    for i in idxs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        r1, f1 = cap.read()
        r2, f2 = cap.read()
        if not r1: continue
        hsv = cv2.cvtColor(cv2.resize(f1, (240, 135)), cv2.COLOR_BGR2HSV)
        brights.append(float(np.mean(hsv[..., 2])))
        sats.append(float(np.mean(hsv[..., 1])))
        if r2:
            g1 = cv2.cvtColor(cv2.resize(f1, (240, 135)), cv2.COLOR_BGR2GRAY)
            g2 = cv2.cvtColor(cv2.resize(f2, (240, 135)), cv2.COLOR_BGR2GRAY)
            motions.append(float(np.mean(cv2.absdiff(g1, g2))))
    cap.release()
    return {
        "avg_brightness": round(np.mean(brights), 1) if brights else 0,
        "avg_saturation": round(np.mean(sats), 1) if sats else 0,
        "avg_motion": round(np.mean(motions), 2) if motions else 0,
        "peak_motion": round(np.max(motions), 2) if motions else 0,
    }

def test_cuts(path, thresholds=(27.0, 18.0, 12.0)):
    res = {}
    for th in thresholds:
        video = open_video(path)
        sm = SceneManager()
        sm.add_detector(ContentDetector(threshold=th))
        sm.detect_scenes(video)
        scenes = sm.get_scene_list()
        durs = [round(e.get_seconds() - s.get_seconds(), 2) for s, e in scenes]
        res[th] = (len(durs), durs[:15])
    return res

print("=== FOLDER STATUS ===")
for d in ("reference", "clips", "music", "luts", "output"):
    folder = os.path.join(PROJECT_DIR, d)
    files = sorted(glob.glob(os.path.join(folder, "*")), key=os.path.getmtime, reverse=True) if os.path.isdir(folder) else []
    print(f"{d}/ ({len(files)}): {[os.path.basename(f) for f in files[:5]]}")

refs = glob.glob(os.path.join(PROJECT_DIR, "reference", "*.*"))
if not refs:
    p = input("\nNo file in reference/ (you probably uploaded via UI). Paste or drag-drop the Reference Reel path here and press Enter: ").strip('"')
    if os.path.exists(p): refs = [p]

outs = sorted(glob.glob(os.path.join(PROJECT_DIR, "output", "*.mp4")), key=os.path.getmtime, reverse=True)

if refs:
    print("\n=== REFERENCE REEL ===")
    print("Meta:", probe(refs[0]))
    print("Style:", analyze_style(refs[0]))
    print("Cuts detected by threshold (count, first 15 shot durations in sec):")
    for th, val in test_cuts(refs[0]).items():
        print(f"  threshold={th}: {val[0]} shots -> {val[1]}")

if outs:
    print("\n=== LATEST OUTPUT REEL ===")
    print("Meta:", probe(outs[0]))
    print("Style:", analyze_style(outs[0]))
    print("Cuts detected (threshold=20):", test_cuts(outs[0], (20.0,))[20.0])
