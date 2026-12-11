#!/usr/bin/env python3
"""Metadata-only YouTube search for ec-topic-coach.
  .venv-tools/bin/python topic_search.py "query" [--n 15] [--channel-videos 12] [--out file.json]
Lists the top results with views, then each channel's recent videos to score views against that channel's median
(outlier = 2.5x or more). Never downloads media, subtitles or thumbnails; never uses cookies; never runs commands."""
import argparse, json, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / ".venv-tools" / "lib"))
try:
    from yt_dlp import YoutubeDL
except ImportError:
    sys.exit("yt_dlp not found: run with " + str(ROOT / ".venv-tools/bin/python"))

BASE = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": True, "cookiesfrombrowser": None,
        "writesubtitles": False, "writeautomaticsub": False, "writethumbnail": False, "socket_timeout": 20, "retries": 1}


def entries(url, count):
    with YoutubeDL({**BASE, "playlistend": count}) as y:
        info = y.extract_info(url, download=False) or {}
    return [e for e in info.get("entries", []) if e and e.get("id")]


def row(e):
    return {"title": e.get("title"), "channel": e.get("channel") or e.get("uploader"), "channel_url": e.get("channel_url") or e.get("uploader_url"),
            "url": e.get("url") or f"https://www.youtube.com/watch?v={e['id']}", "views": e.get("view_count"),
            "duration_s": e.get("duration"), "uploaded": e.get("upload_date")}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("query")
    a.add_argument("--n", type=int, default=15)
    a.add_argument("--channel-videos", type=int, default=12)
    a.add_argument("--out")
    a = a.parse_args()
    rows = [row(e) for e in entries(f"ytsearch{a.n}:{a.query}", a.n)]
    for r in rows:                                        # flat results sometimes lack views or channel: read that one video's page data
        if r["views"] is None or not r["channel_url"]:
            try:
                with YoutubeDL({**BASE, "extract_flat": False}) as y:
                    full = y.extract_info(r["url"], download=False) or {}
                r.update({k: v for k, v in row({**full, "id": full.get("id", "x"), "url": r["url"]}).items() if v})
            except Exception:
                pass
    medians = {}
    for r in rows:
        cu = r["channel_url"]
        if cu and cu not in medians:
            try:
                views = [v["views"] for v in map(row, entries(cu.rstrip("/") + "/videos", a.channel_videos)) if v["views"]]
                medians[cu] = statistics.median(views) if len(views) >= 5 else None
            except Exception as err:                      # a channel that will not list is simply unscored
                medians[cu] = None
        m = medians.get(cu)
        r["channel_median_views"] = m
        r["vs_channel"] = round(r["views"] / m, 1) if m and r["views"] else None
    rows.sort(key=lambda r: (r["vs_channel"] or 0), reverse=True)
    out = json.dumps({"query": a.query, "results": rows}, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(out + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['vs_channel'] or '-':>5}x  {r['views'] or '-':>9}  {r['uploaded'] or '':8}  {(r['channel'] or '')[:24]:24}  {(r['title'] or '')[:70]}\n{'':30}{r['url']}")


main()
