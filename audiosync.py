"""Sync and mic mixing.

Mapping for a video clip V and another file O:   t_O = t_V * (1 + drift) + offset
"""
import fnmatch, subprocess
import numpy as np

RATE = 100          # envelope samples per second


def pcm(ffmpeg, path, track, sr, start=0.0, dur=None, channel=None):
    """Mono float32 samples. channel: None (all channels averaged), 'left', 'right' or an index."""
    idx = {"left": 0, "right": 1}.get(channel, channel)
    mono = ["-ac", "1"] if idx is None else ["-af", f"pan=mono|c0=c{int(idx)}"]
    cmd = [ffmpeg, "-v", "error", "-nostdin", "-ss", f"{max(0, start):.4f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.4f}"]
    cmd += ["-i", path, "-map", f"0:a:{track}", "-vn", *mono, "-ar", str(sr), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"could not read audio from {path}: {r.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def envelope(ffmpeg, path, track, cache=None):
    if cache is not None and cache.exists():
        return np.load(cache)
    x = pcm(ffmpeg, path, track, 8000)
    x = np.diff(x, prepend=x[:1] if len(x) else 0)       # drop rumble and wind weight
    hop = 8000 // RATE
    x = x[: len(x) // hop * hop].reshape(-1, hop)
    e = np.log(np.sqrt((x ** 2).mean(axis=1)) + 1e-4)
    # remove slow level changes so that speech rhythm, not loudness, is matched
    k = min(len(e), RATE * 3)
    if k > 1:
        e = e - np.convolve(e, np.ones(k) / k, mode="same")
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, e)
    return e


def _xcorr(x, y):
    """score[lag] = normalised correlation of x[t] with y[t+lag] over their overlap."""
    n = 1 << (len(x) + len(y)).bit_length()
    f = lambda a: np.fft.rfft(a, n)
    c = np.fft.irfft(np.conj(f(x)) * f(y), n)
    ex = np.fft.irfft(np.conj(f(x ** 2)) * f(np.ones(len(y))), n)
    ey = np.fft.irfft(np.conj(f(np.ones(len(x)))) * f(y ** 2), n)
    lags = np.arange(n)
    lags[lags > n // 2] -= n
    overlap = np.minimum(len(x), len(y) - lags) - np.maximum(0, -lags)
    score = c / np.sqrt(np.maximum(ex, 1e-9) * np.maximum(ey, 1e-9))
    return lags, overlap, score


def match(x, y, min_overlap_s=20.0):
    """Best alignment of envelope y against x. Returns dict, or None when they cannot be compared."""
    short = min(len(x), len(y))
    need = min(max(int(min_overlap_s * RATE), short // 10), int(short * 0.8))
    if short < RATE * 4:
        return None
    lags, overlap, score = _xcorr(x, y)
    # favour long overlaps: a brief coincidence must not beat a real match
    weighted = np.where(overlap >= need, score * np.sqrt(np.clip(overlap / (RATE * 60), 0, 1) * 0.5 + 0.5), -np.inf)
    k = int(np.argmax(weighted))
    if not np.isfinite(weighted[k]):
        return None
    guard = weighted.copy()
    guard[np.abs(lags - lags[k]) < 2 * RATE] = -np.inf
    second = float(np.max(guard))
    lag, ov = int(lags[k]), int(overlap[k])

    # local checks along the overlap: they confirm the match and measure clock drift
    start = max(0, -lag)
    win = min(RATE * 60, max(RATE * 4, ov // 3))
    pts = []
    yp = np.pad(y, RATE)                               # lets a window sit right at either end of y
    for a in np.linspace(start, start + ov - win, num=max(2, min(12, ov // win))).astype(int):
        seg = x[a: a + win]
        lo = a + lag                                   # in yp this is RATE samples early
        if lo < 0 or lo + win + 2 * RATE > len(yp) or len(seg) < win:
            continue
        l2, o2, s2 = _xcorr(seg, yp[lo: lo + win + 2 * RATE])
        ok = (l2 >= 0) & (l2 <= 2 * RATE) & (o2 >= win)
        if not ok.any():
            continue
        i = int(np.argmax(np.where(ok, s2, -np.inf)))
        frac = 0.0
        a0, a1, a2 = s2[i - 1], s2[i], s2[(i + 1) % len(s2)]
        if abs(a0 - 2 * a1 + a2) > 1e-12:
            frac = float(np.clip(0.5 * (a0 - a2) / (a0 - 2 * a1 + a2), -0.5, 0.5))
        pts.append(((a + win / 2) / RATE, (lo - RATE + l2[i] + frac - a) / RATE, float(s2[i])))
    offset, drift, agree = lag / RATE, 0.0, 0.0
    if pts:
        t, o, s = (np.array(v) for v in zip(*pts))
        good = np.abs(o - np.median(o)) < 0.12
        agree = float(good.mean())
        if good.any():
            offset = float(np.average(o[good], weights=np.maximum(s[good], 0.01)))
        if good.sum() >= 4 and np.ptp(t[good]) > 600:
            drift, offset = (float(v) for v in np.polyfit(t[good], o[good], 1, w=np.maximum(s[good], 0.01)))
            if abs(drift) > 3e-4:                          # beyond any real recorder: ignore the fit
                drift, offset = 0.0, float(np.median(o[good]))
    margin = float(weighted[k] / max(second, 1e-6))
    peak = float(score[k])
    good_match = (peak >= 0.20 and margin >= 1.35 and agree >= 0.6) or (peak >= 0.12 and margin >= 1.8 and agree >= 0.8)
    return {"offset": round(offset, 3), "drift": round(drift, 8), "score": round(peak, 3), "margin": round(margin, 2),
            "agree": round(agree, 2), "overlap_s": round(ov / RATE, 1), "good": bool(good_match)}


def matches(pattern_list, cid):
    return any(fnmatch.fnmatch(cid, p) for p in pattern_list)


class Mics:
    """The microphones of a job, and their automatic mix for any stretch of any video clip."""

    def __init__(self, ffmpeg, media, project, levels):
        self.ffmpeg, self.media, self.synced = ffmpeg, media, project.get("synced", {})
        self.mics = project.get("mics", {})
        self.levels = levels            # cache: "mic|clip" -> speech level (rms)

    def sources(self, video, mic):
        """Files of this mic that can be heard against `video`, as (clip, offset, drift)."""
        spec = self.mics[mic]
        out = []
        for cid, m in self.media.items():
            if not m["audio"] or not matches(spec["clips"], cid):
                continue
            if cid == video:
                out.append((cid, 0.0, 0.0))
            elif cid in self.synced.get(video, {}):
                s = self.synced[video][cid]
                out.append((cid, s["offset"], s["drift"]))
        return out

    def names_for(self, video, only=None):
        if not self.mics:
            return []
        names = [n for n in self.mics if (not only or n in only) and self.sources(video, n)]
        if only:
            return names
        # lavs first; shotgun next; camera audio is the last resort
        for roles in (("wireless", "lav"), ("shotgun", "boom", "recorder"), ("camera",)):
            tier = [n for n in names if self.mics[n].get("role", "wireless") in roles]
            if tier:
                return tier
        return names

    def level(self, mic, cid):
        key = f"{mic}|{cid}"
        if key not in self.levels:
            spec = self.mics[mic]
            x = pcm(self.ffmpeg, self.media[cid]["path"], spec.get("track", 0), 8000, channel=spec.get("channel"))
            hop = 400
            r = np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1)) if len(x) >= hop else np.array([0.0])
            self.levels[key] = float(np.percentile(r, 92))
        return self.levels[key]

    def read(self, video, mic, start, dur, sr):
        """This mic aligned to video time [start, start+dur]. Returns (samples, covered share)."""
        spec = self.mics[mic]
        n = int(round(dur * sr))
        out = np.zeros(n, np.float32)
        have = np.zeros(n, bool)
        for cid, off, drift in self.sources(video, mic):
            t0 = start * (1 + drift) + off
            a, b = max(t0, 0.0), min(t0 + dur, self.media[cid]["duration"])
            if b - a <= 0.01:
                continue
            x = pcm(self.ffmpeg, self.media[cid]["path"], spec.get("track", 0), sr, a, b - a, spec.get("channel"))
            i = int(round((a - t0) * sr))
            x = x[: n - i]
            lvl = self.level(mic, cid)
            gain = float(np.clip(0.1 / max(lvl, 1e-5), 0.25, 16)) * 10 ** (spec.get("gain_db", 0) / 20)
            fresh = ~have[i: i + len(x)]
            out[i: i + len(x)][fresh] = x[fresh] * gain
            have[i: i + len(x)] = True
        return out, float(have.mean()) if n else 0.0

    def mix(self, video, start, dur, sr, only=None):
        """Gain-sharing automix: whoever is talking is up, the others tuck down, so bleed stays low.
        Returns (mix, info). info: mics used, coverage, and per-50 ms index of the loudest mic."""
        names = self.names_for(video, only)
        n = int(round(dur * sr))
        if not names:
            m = self.media[video]
            if not m["audio"]:
                return np.zeros(n, np.float32), {"mics": [], "coverage": 0.0, "active": None}
            x = pcm(self.ffmpeg, m["path"], 0, sr, start, dur)[:n]
            return np.pad(x, (0, n - len(x))).astype(np.float32), {"mics": ["camera track 0"], "coverage": 1.0, "active": None}
        tracks, cover = [], []
        for name in names:
            x, c = self.read(video, name, start, dur, sr)
            tracks.append(x)
            cover.append(c)
        X = np.stack(tracks)
        hop = max(1, sr // 20)
        frames = int(np.ceil(n / hop))
        P = np.pad(X, ((0, 0), (0, frames * hop - n))).reshape(len(names), frames, hop)
        power = (P ** 2).mean(axis=2) + 1e-9
        k = np.ones(5) / 5
        smooth = np.stack([np.convolve(np.pad(p, 2, mode="edge"), k, mode="valid")[:frames] for p in power])
        sharp = smooth ** 2
        w = sharp / sharp.sum(axis=0)
        w = np.sqrt(w)
        t = (np.arange(frames) + 0.5) * hop
        W = np.stack([np.interp(np.arange(n), t, wi) for wi in w])
        y = (X * W).sum(axis=0)
        peak = float(np.max(np.abs(y))) if n else 0.0
        if peak > 0.97:
            y *= 0.97 / peak
        loud = np.argmax(smooth, axis=0)
        loud[smooth.max(axis=0) < 0.015 ** 2] = -1
        return y.astype(np.float32), {"mics": names, "coverage": max(cover), "active": loud}
