#!/usr/bin/env python3
"""Find hard cuts with frame numbers and list the shots.

    "$MEDIA_PY" cuts.py SOURCE --json cuts.json [--threshold 27] [--ratio 2.5] [--min-shot 6] [--add 120,300] [--drop 77]

A cut is the first frame of a new shot. Score = mean HSV change between neighbouring frames (0-255); a cut needs the
score over --threshold AND --ratio times the local median, so pans and fast motion are not cut. Dissolves and fades are
not found: look at the contact sheet and add them with --add (frame numbers). Writes the scores to the JSON too.
"""
import argparse
from fractions import Fraction

from vidlib import CUT_W, analysis_size, content_score, find_cuts, fps_of, probe, read_frames, shots_from_cuts, tc, \
    to_hsv, write_json


def scores_for(path, info):
    size = analysis_size(info, CUT_W)
    scores, prev = [], None
    for f in read_frames(path, size):
        hsv = to_hsv(f)
        scores.append(0.0 if prev is None else content_score(prev, hsv))
        prev = hsv
    return scores


def detect(source, threshold=27.0, ratio=2.5, min_shot=6, add=(), drop=()):
    info = probe(source)
    fps = fps_of(info)
    scores = scores_for(source, info)
    cuts = find_cuts(scores, threshold, ratio, min_shot)
    cuts = sorted((set(cuts) | set(add)) - set(drop))
    frames = len(scores)
    return {
        "source": info["file"], "fps": info["video"]["fps"], "fps_name": info["video"]["fps_name"],
        "frames": frames, "duration": round(float(Fraction(frames) / fps), 6),
        "params": {"threshold": threshold, "ratio": ratio, "min_shot": min_shot, "added": sorted(add), "dropped": sorted(drop)},
        "cuts": [{"frame": c, "time": round(float(Fraction(c) / fps), 6), "score": round(scores[c], 2)} for c in cuts if c < frames],
        "shots": shots_from_cuts(cuts, frames, fps),
        "scores": [round(s, 2) for s in scores],
    }


def ints(text):
    return [int(x) for x in text.split(",") if x.strip()] if text else []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--json", required=True, help="output cuts.json")
    ap.add_argument("--threshold", type=float, default=27.0)
    ap.add_argument("--ratio", type=float, default=2.5)
    ap.add_argument("--min-shot", type=int, default=6, help="frames; of two cuts closer than this the stronger stays")
    ap.add_argument("--add", default="", help="extra cut frames, comma separated")
    ap.add_argument("--drop", default="", help="cut frames to remove, comma separated")
    a = ap.parse_args()
    res = detect(a.source, a.threshold, a.ratio, a.min_shot, ints(a.add), ints(a.drop))
    write_json(a.json, res)
    print(f"{res['frames']} frames at {res['fps_name']}, {len(res['cuts'])} cuts, {len(res['shots'])} shots -> {a.json}")
    print("shot  frames          time                       length")
    for s in res["shots"]:
        print(f"{s['index']:>4}  {s['start_frame']:>6}-{s['end_frame']:<6}  {tc(s['start'])} - {tc(s['end'])}  {s['duration']:7.3f} s")
    for c in res["cuts"]:
        print(f"cut at frame {c['frame']} ({c['time']:.3f} s), score {c['score']}")


if __name__ == "__main__":
    main()
