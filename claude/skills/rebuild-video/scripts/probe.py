#!/usr/bin/env python3
"""Probe a video: size, exact frame rate (NTSC fractions named), duration, frame count, audio.

    "$MEDIA_PY" probe.py SOURCE [--json out.json]
"""
import argparse
import json

from vidlib import probe, tc, write_json


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--json", help="also write the result here")
    a = ap.parse_args()
    info = probe(a.source)
    if a.json:
        write_json(a.json, info)
    v, au = info["video"], info["audio"]
    print(f"file      {info['file']}")
    print(f"container {info['container']}  duration {info['duration']:.3f} s ({tc(info['duration'])})")
    if v:
        size = f"{v['width']}x{v['height']}"
        if (v["display_width"], v["display_height"]) != (v["width"], v["height"]):
            size += f" (shown {v['display_width']}x{v['display_height']}, rotation {v['rotation']}, SAR {v['sar']})"
        print(f"video     {v['codec']} {v['pix_fmt']} {size}")
        print(f"fps       {v['fps_name']}" + ("  VARIABLE frame rate: avg " + str(v["avg_fps"]) if v["vfr"] else ""))
        print(f"frames    {v['frames']}  (frames/fps = {v['frames_duration']:.4f} s, start {v['start_time']:.4f} s)"
              if v["frames_duration"] else f"frames    {v['frames']}")
    else:
        print("video     none")
    print(f"audio     {au['codec']} {au['sample_rate']} Hz {au['channels']} ch, {au['duration']:.3f} s, start {au['start_time']:.4f} s"
          if au else "audio     none")
    if not a.json:
        print(json.dumps(info))


if __name__ == "__main__":
    main()
