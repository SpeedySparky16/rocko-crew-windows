#!/usr/bin/env python3
"""Word timings with WhisperX (local, offline), plus caption lines built from them.

    "$MEDIA_PY" words.py MEDIA --out words.json [--language en] [--model large-v3-turbo] [--max-chars 32]

MEDIA is any video or audio file. Writes {"words": [{text, start, end, score}], "captions": [{start, end, text}]}.
Uses EditCrew/.venv-tools/bin/whisperx with the models already on this Mac (large-v3-turbo, English alignment);
HF_HUB_OFFLINE stops any download. Other languages need an alignment model that may not be here: ask first.
Words WhisperX could not align (often numbers) get times shared out between their neighbours ("score": null).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from vidlib import EC, FFMPEG, run, write_json

WHISPERX = Path(os.environ.get("WHISPERX", EC / ".venv-tools" / "bin" / "whisperx"))


def transcribe(media, language="en", model="large-v3-turbo"):
    if not WHISPERX.exists():
        sys.exit(f"WhisperX not found at {WHISPERX}")
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "speech.wav"
        run([FFMPEG, "-v", "error", "-nostdin", "-i", media, "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYANNOTE_METRICS_ENABLED="0")
        cmd = [str(WHISPERX), str(wav), "--model", model, "--compute_type", "int8", "--language", language,
               "--output_format", "json", "--output_dir", tmp, "--print_progress", "False"]
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        out = Path(tmp) / "speech.json"
        if r.returncode != 0 or not out.exists():
            sys.exit("WhisperX failed:\n" + (r.stderr or r.stdout)[-2000:])
        data = json.loads(out.read_text(encoding="utf-8"))
    words = []
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            words.append({"text": w.get("word", "").strip(), "start": w.get("start"), "end": w.get("end"),
                          "score": w.get("score")})
    fill_gaps(words)
    return words


def fill_gaps(words):
    """Give unaligned words times between their aligned neighbours, split evenly."""
    i = 0
    while i < len(words):
        if words[i]["start"] is not None and words[i]["end"] is not None:
            i += 1
            continue
        j = i
        while j < len(words) and (words[j]["start"] is None or words[j]["end"] is None):
            j += 1
        lo = words[i - 1]["end"] if i > 0 else (words[j]["start"] if j < len(words) else 0.0)
        hi = words[j]["start"] if j < len(words) else lo + 0.3 * (j - i)
        step = max(hi - lo, 0.0) / (j - i)
        for k in range(i, j):
            words[k]["start"] = round(lo + step * (k - i), 3)
            words[k]["end"] = round(lo + step * (k - i + 1), 3)
            words[k]["score"] = None
        i = j


def captions(words, max_chars=32, max_dur=3.0, gap=0.5):
    """Group words into short caption lines: break on sentence ends, pauses over `gap`, length and duration."""
    lines, cur = [], []

    def flush():
        if cur:
            lines.append({"start": cur[0]["start"], "end": cur[-1]["end"], "text": " ".join(w["text"] for w in cur)})
            cur.clear()

    for w in words:
        if cur:
            text_len = len(" ".join(x["text"] for x in cur)) + 1 + len(w["text"])
            if (w["start"] - cur[-1]["end"] > gap or text_len > max_chars or w["end"] - cur[0]["start"] > max_dur):
                flush()
        cur.append(w)
        if w["text"].endswith((".", "?", "!")):
            flush()
    flush()
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media")
    ap.add_argument("--out", required=True)
    ap.add_argument("--language", default="en")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--max-chars", type=int, default=32)
    a = ap.parse_args()
    words = transcribe(a.media, a.language, a.model)
    caps = captions(words, a.max_chars)
    write_json(a.out, {"source": str(Path(a.media).resolve()), "model": a.model, "language": a.language,
                       "text": " ".join(w["text"] for w in words), "words": words, "captions": caps})
    unaligned = sum(w["score"] is None for w in words)
    print(f"{len(words)} words ({unaligned} with shared-out times), {len(caps)} caption lines -> {a.out}")
    for c in caps:
        print(f"  {c['start']:7.3f}-{c['end']:7.3f}  {c['text']}")


if __name__ == "__main__":
    main()
