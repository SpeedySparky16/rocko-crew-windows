#!/usr/bin/env python3
"""Rocko's own social-data reader: free, read-only, public data only. No logins, no cookies, no browser access,
no accounts, no posting. (Built after reviewing Agent-Reach, which copies browser logins; we do not.)
  .venv-tools/bin/python social_reach.py channels
  .venv-tools/bin/python social_reach.py suggest "elk wellington"            what people type into YouTube search
  .venv-tools/bin/python social_reach.py youtube-search "query" [--n 12]     views and views vs channel median (topic_search.py)
  .venv-tools/bin/python social_reach.py youtube-channel <url or @handle> [--n 20]   recent videos, median, best performers
  .venv-tools/bin/python social_reach.py youtube-video <url> [--comments 20]   facts plus top comments (text only)
  .venv-tools/bin/python social_reach.py hn "query" [--n 10]                 Hacker News stories, points and comments (tech topics)
  .venv-tools/bin/python social_reach.py reddit "query" [--sub name]         tries Reddit's public feed; reports if blocked
Add --json for machine output. Nothing is downloaded except small text responses; nothing is written unless --out."""
import argparse, json, statistics, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (compatible; ResearchBot/1.0)"
CHANNELS = [
    ("youtube", "search, channel recent videos, video facts, top comments, search suggestions", "works, no login"),
    ("hackernews", "tech stories and discussion counts (tech topics)", "works, no login"),
    ("reddit", "posts and comments", "usually blocked without a login: use web search with site:reddit.com instead"),
    ("instagram / facebook / tiktok / x", "public pages", "need a login: NOT available here. Use web search or ask the owner"),
]


def http_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def ydl(flat=True, comments=0):
    try:
        from yt_dlp import YoutubeDL
    except ImportError:
        sys.exit("yt_dlp not found: run with " + str(ROOT / ".venv-tools/bin/python"))
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": flat, "writesubtitles": False,
            "writeautomaticsub": False, "writethumbnail": False, "socket_timeout": 20, "retries": 1}
    if comments:
        opts.update({"getcomments": True, "extractor_args": {"youtube": {"max_comments": [str(comments), "all", "0", "0"], "comment_sort": ["top"]}}})
    return YoutubeDL(opts)


def say(data, as_json, text_fn, out=None):
    if out:
        Path(out).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=1, ensure_ascii=False) if as_json else text_fn(data))


def cmd_suggest(a):
    url = "https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q=" + urllib.parse.quote(a.query)
    data = http_json(url)
    base = {"query": a.query, "suggestions": data[1]}
    for letter in ("how", "best", "vs", "for"):             # a few extra phrasings: what else people search around the topic
        time.sleep(0.4)
        try:
            base.setdefault("more", {})[letter] = http_json("https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q=" + urllib.parse.quote(f"{a.query} {letter}"))[1]
        except Exception:
            pass
    say(base, a.json, lambda d: "\n".join([f"{d['query']}:"] + [f"  {s}" for s in d["suggestions"]] + [f"{k}: " + "; ".join(v) for k, v in d.get("more", {}).items()]), a.out)


def cmd_youtube_search(a):
    r = subprocess.run([sys.executable, str(ROOT / "topic_search.py"), a.query, "--n", str(a.n)] + (["--out", a.out] if a.out else []), capture_output=True, text=True)
    print(r.stdout or r.stderr)


def video_row(e):
    return {"title": e.get("title"), "url": e.get("url") or f"https://www.youtube.com/watch?v={e.get('id')}", "views": e.get("view_count"),
            "duration_s": e.get("duration"), "uploaded": e.get("upload_date")}


def cmd_youtube_channel(a):
    url = a.target if a.target.startswith("http") else "https://www.youtube.com/" + a.target.lstrip("/")
    with ydl() as y:
        info = y.extract_info(url.rstrip("/") + "/videos", download=False, process=True) or {}
    rows = [video_row(e) for e in info.get("entries", [])[: a.n] if e and e.get("id")]
    views = [r["views"] for r in rows if r["views"]]
    med = statistics.median(views) if len(views) >= 5 else None
    for r in rows:
        r["vs_median"] = round(r["views"] / med, 1) if med and r["views"] else None
    data = {"channel": info.get("channel") or info.get("title"), "url": url, "subscribers": info.get("channel_follower_count"),
            "median_views": med, "videos": sorted(rows, key=lambda r: r["vs_median"] or 0, reverse=True)}
    say(data, a.json, lambda d: f"{d['channel']}  subs {d['subscribers']}  median views {d['median_views']}\n" + "\n".join(
        f"{v['vs_median'] or '-':>5}x {v['views'] or '-':>9} {v['uploaded'] or ''} {v['title'][:70]}\n{'':18}{v['url']}" for v in d["videos"]), a.out)


def cmd_youtube_video(a):
    with ydl(flat=False, comments=a.comments) as y:
        i = y.extract_info(a.url, download=False) or {}
    com = [{"author": c.get("author"), "likes": c.get("like_count"), "text": (c.get("text") or "")[:400]} for c in (i.get("comments") or [])[: a.comments]]
    data = {"title": i.get("title"), "channel": i.get("channel"), "views": i.get("view_count"), "likes": i.get("like_count"),
            "comment_count": i.get("comment_count"), "duration_s": i.get("duration"), "uploaded": i.get("upload_date"),
            "chapters": [c.get("title") for c in i.get("chapters") or []], "tags": (i.get("tags") or [])[:15], "description_start": (i.get("description") or "")[:500],
            "top_comments": com}
    say(data, a.json, lambda d: "\n".join(f"{k}: {v}" for k, v in d.items() if k != "top_comments") + "\ntop comments:\n" + "\n".join(f"  ({c['likes']}) {c['text'][:160]}" for c in d["top_comments"]), a.out)


def cmd_hn(a):
    d = http_json("https://hn.algolia.com/api/v1/search?tags=story&hitsPerPage=%d&query=%s" % (a.n, urllib.parse.quote(a.query)))
    rows = [{"title": h.get("title"), "points": h.get("points"), "comments": h.get("num_comments"), "date": (h.get("created_at") or "")[:10],
             "url": h.get("url"), "discussion": f"https://news.ycombinator.com/item?id={h.get('objectID')}"} for h in d.get("hits", [])]
    say({"query": a.query, "stories": rows}, a.json, lambda d: "\n".join(f"{r['points'] or 0:>5} pts {r['comments'] or 0:>4} cmts {r['date']} {r['title'][:70]}\n{'':24}{r['discussion']}" for r in d["stories"]), a.out)


def cmd_reddit(a):
    base = f"https://www.reddit.com/r/{a.sub}/search.json?restrict_sr=1&" if a.sub else "https://www.reddit.com/search.json?"
    try:
        d = http_json(base + "limit=%d&sort=top&t=year&q=%s" % (a.n, urllib.parse.quote(a.query)))
    except Exception as err:
        say({"blocked": str(err)}, a.json, lambda d: "Reddit blocked the public request (" + d["blocked"] + ").\nUse web search with site:reddit.com; do not work around the block.", a.out)
        return
    rows = [{"title": c["data"]["title"], "sub": c["data"]["subreddit"], "score": c["data"]["score"], "comments": c["data"]["num_comments"],
             "url": "https://www.reddit.com" + c["data"]["permalink"]} for c in d["data"]["children"]]
    say({"query": a.query, "posts": rows}, a.json, lambda d: "\n".join(f"{r['score']:>6} {r['comments']:>4} r/{r['sub']} {r['title'][:70]}\n{'':14}{r['url']}" for r in d["posts"]), a.out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    def add(name, fn, *args):
        s = sub.add_parser(name)
        for arg in args:
            s.add_argument(arg[0], **arg[1])
        s.add_argument("--json", action="store_true")
        s.add_argument("--out")
        s.set_defaults(fn=fn)
    add("channels", lambda a: print("\n".join(f"{n:34} {w}\n{'':34} -> {s}" for n, w, s in CHANNELS)))
    add("suggest", cmd_suggest, ("query", {}))
    add("youtube-search", cmd_youtube_search, ("query", {}), ("--n", {"type": int, "default": 12}))
    add("youtube-channel", cmd_youtube_channel, ("target", {}), ("--n", {"type": int, "default": 20}))
    add("youtube-video", cmd_youtube_video, ("url", {}), ("--comments", {"type": int, "default": 20}))
    add("hn", cmd_hn, ("query", {}), ("--n", {"type": int, "default": 10}))
    add("reddit", cmd_reddit, ("query", {}), ("--sub", {"default": None}), ("--n", {"type": int, "default": 10}))
    a = p.parse_args()
    try:
        a.fn(a)
    except Exception as err:
        sys.exit(f"{a.cmd} failed: {str(err).splitlines()[0][:200]}")


main()
