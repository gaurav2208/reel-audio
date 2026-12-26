#!/usr/bin/env python3
"""Narration for a project.

    python voice.py <project>                   reads <project>/narration.json
    python voice.py <project> --words           also prints every word with its time
    python voice.py <project> --js timeline.js  also writes the timeline as a JS module
    python voice.py --voices hi                 lists voices whose locale starts with "hi"

Writes into <project>/out:
    voice.wav        every line laid out on the timeline (48 kHz stereo)
    captions.srt     short phrase captions
    timeline.json    shot windows and the time of every spoken word

Each line is synthesised on its own with edge-tts, so a shot is exactly as long
as its words plus the pauses you asked for, and every word has a known time.
Synthesised lines are cached in out/.tts_cache, so changing one line or one
pause does not re-request the others.
"""
import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

SR = 48000
STOPS = (".", ",", "!", "?", ";", ":", "\u2026", "\u0964")   # the last is the Devanagari full stop


async def _tts(text, voice, rate, pitch, mp3_path):
    import edge_tts

    try:
        com = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    except TypeError:                      # older edge-tts sends word boundaries by default
        com = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch)
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in com.stream():
            kind = chunk.get("type")
            if kind == "audio":
                f.write(chunk["data"])
            elif kind == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"text": chunk["text"], "start": round(start, 3),
                              "end": round(start + chunk["duration"] / 1e7, 3)})
    return words


def decode(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ar", str(SR), "-ac", "2", "-"],
                       capture_output=True)
    if p.returncode != 0:
        sys.exit(f"ffmpeg could not read {path}: {p.stderr.decode(errors='replace').strip()}")
    return np.frombuffer(p.stdout, dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0


def trim(audio, floor=0.004):
    """Drop the silence around a line, and report how much led in."""
    level = np.max(np.abs(audio), axis=1)
    loud = np.nonzero(level > floor)[0]
    if len(loud) == 0:
        return audio, 0.0
    a = max(0, loud[0] - int(0.03 * SR))
    b = min(len(audio), loud[-1] + int(0.12 * SR))
    return audio[a:b], a / SR


def attach_punctuation(text, words):
    """edge-tts word boundaries drop punctuation. Put it back from the script."""
    tokens = text.replace("...", "\u2026").split()
    if len(tokens) != len(words):
        return words
    for tok, w in zip(tokens, words):
        w["text"] = tok
    return words


def synth_line(text, voice, rate, pitch, cache, use_cache=True):
    """One spoken line -> (trimmed audio, words timed from the start of that audio)."""
    key = hashlib.sha1(json.dumps([text, voice, rate, pitch], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
    mp3, meta = cache / f"{key}.mp3", cache / f"{key}.json"
    if use_cache and mp3.exists() and meta.exists() and mp3.stat().st_size > 512:
        words = json.loads(meta.read_text(encoding="utf-8"))
    else:
        cache.mkdir(parents=True, exist_ok=True)
        words, err = [], None
        for attempt in range(6):                         # the free service drops requests now and then
            try:
                words = asyncio.run(_tts(text, voice, rate, pitch, mp3))
                if words and mp3.stat().st_size > 512:
                    break
                err = "no audio came back"
            except Exception as e:                       # network hiccups are the usual cause
                err = f"{type(e).__name__}: {e}"
            time.sleep(2.0 * (attempt + 1))
        else:
            sys.exit(f"Text-to-speech failed for voice {voice!r} ({err}).\n"
                     "edge-tts needs an internet connection and a valid voice name; "
                     "list voices with:  python voice.py --voices en")
        meta.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    audio, lead_cut = trim(decode(mp3))
    words = attach_punctuation(text, [dict(w) for w in words])
    for w in words:
        w["start"] = max(0.0, w["start"] - lead_cut)
        w["end"] = max(0.0, w["end"] - lead_cut)
    return audio, words


def recorded_line(path, text):
    """A line you recorded yourself. Word times are spread by word length, so they are estimates."""
    audio, _ = trim(decode(path))
    tokens = text.replace("...", "\u2026").split()
    dur = len(audio) / SR
    weights = np.array([len(t) + 1 for t in tokens], dtype=float)
    edges = np.concatenate([[0], np.cumsum(weights)]) / max(weights.sum(), 1) * max(dur - 0.12, 0.05)
    words = [{"text": t, "start": float(edges[i]), "end": float(edges[i + 1])} for i, t in enumerate(tokens)]
    return audio, words


def phrases(words, max_words=5):
    """Group words into short caption phrases that break on punctuation."""
    out, buf = [], []
    for w in words:
        buf.append(w)
        stop = w["text"].rstrip().endswith(STOPS)
        if len(buf) >= max_words or (stop and len(buf) >= 2):
            out.append(buf)
            buf = []
    if buf:
        if out and len(buf) == 1:
            out[-1].extend(buf)
        else:
            out.append(buf)
    return out


def srt_time(sec):
    ms = max(0, int(round(sec * 1000)))
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"


def lines_of(shot):
    """A shot's spoken lines. "text" is shorthand for a single line."""
    if shot.get("lines"):
        return shot["lines"]
    if shot.get("text") or shot.get("audio"):
        return [{k: shot[k] for k in ("text", "say", "voice", "rate", "pitch", "audio") if k in shot}]
    return []


def default_voice(cfg):
    """Andrew for English; an Indian Hindi voice when the script is mostly Devanagari.

    The English "multilingual" voices can read Hindi, but the user rejected them:
    they sound like a foreigner speaking Hindi. They chose Madhur, directed line by
    line with its own rate, pitch and pause (references/narration.md).
    """
    text = " ".join(line.get("text", "") for shot in cfg["shots"] for line in lines_of(shot))
    deva = sum("\u0900" <= ch <= "\u097f" for ch in text)
    latin = sum(ch.isascii() and ch.isalpha() for ch in text)
    return "hi-IN-MadhurNeural" if deva > latin else "en-US-AndrewNeural"


def build(project, js=None, use_cache=True):
    project = Path(project).resolve()
    src = project / "narration.json"
    if not src.exists():
        sys.exit(f"{src} not found")
    cfg = json.loads(src.read_text(encoding="utf-8"))
    out = project / "out"
    out.mkdir(exist_ok=True)
    fps = cfg.get("fps", 30)
    base = {"voice": cfg.get("voice") or default_voice(cfg), "rate": cfg.get("rate", "+0%"), "pitch": cfg.get("pitch", "+0Hz")}
    if not cfg.get("voice") and any("voice" not in shot and any("voice" not in line for line in lines_of(shot))
                                    for shot in cfg["shots"]):
        print(f"no \"voice\" set for some lines; using {base['voice']}")
    max_words = cfg.get("caption_words", 5)

    ids = [s.get("id") for s in cfg["shots"]]
    if None in ids or len(set(ids)) != len(ids):
        sys.exit("every shot needs its own unique \"id\"")

    shots, clips, cursor = [], [], 0.0
    for i, shot in enumerate(cfg["shots"]):
        lines = lines_of(shot)
        start = cursor
        if not lines:                                   # a silent beat: picture only
            end = start + float(shot.get("duration", shot.get("lead", 0.5) + shot.get("tail", 0.8)))
            shots.append({"id": shot["id"], "index": i, "text": "", "start": round(start, 3), "end": round(end, 3),
                          "voiceStart": round(start, 3), "voiceEnd": round(start, 3), "cues": []})
            cursor = end
            print(f"{i + 1:2d} {shot['id']:<12s} silent        shot {start:6.2f} -> {end:6.2f}")
            continue

        v0 = start + float(shot.get("lead", 0.5))
        t, cues, texts = v0, [], []
        for k, line in enumerate(lines):
            text = line.get("text", "").strip()
            if not text:
                sys.exit(f"shot {shot['id']!r}: a line has no text")
            t += float(line.get("gap", 0.0 if k == 0 else 0.3))
            if line.get("audio"):
                audio, words = recorded_line(project / line["audio"], text)
            else:
                # "say" is what the voice reads when the written word is pronounced wrong;
                # captions keep "text" as long as both have the same number of words.
                audio, words = synth_line(line.get("say", text), line.get("voice", shot.get("voice", base["voice"])),
                                          line.get("rate", shot.get("rate", base["rate"])),
                                          line.get("pitch", shot.get("pitch", base["pitch"])),
                                          out / ".tts_cache", use_cache)
                if line.get("say"):
                    words = attach_punctuation(text, words)
            for w in words:
                w["start"], w["end"] = round(w["start"] + t, 3), round(w["end"] + t, 3)
            group = [{"start": p[0]["start"], "end": p[-1]["end"], "line": k, "words": p} for p in phrases(words, max_words)]
            # Hold each phrase until the next begins, so captions never blink off mid-line.
            for a, b in zip(group, group[1:]):
                a["end"] = b["start"]
            if cues and group:                          # between speakers, hold only a short while
                cues[-1]["end"] = round(min(group[0]["start"], cues[-1]["end"] + 0.35), 3)
            cues += group
            clips.append((t, audio))
            texts.append(text)
            t += len(audio) / SR
        v1 = t
        end = v1 + float(shot.get("tail", 0.8))
        cues[-1]["end"] = round(min(end, v1 + 0.35), 3)
        shots.append({"id": shot["id"], "index": i, "text": " ".join(texts),
                      "start": round(start, 3), "end": round(end, 3),
                      "voiceStart": round(v0, 3), "voiceEnd": round(v1, 3), "cues": cues})
        cursor = end
        print(f"{i + 1:2d} {shot['id']:<12s} voice {v1 - v0:5.2f}s  shot {start:6.2f} -> {end:6.2f}")

    # Snap every cut to a frame boundary so picture and sound agree exactly.
    for s in shots:
        s["start"] = round(round(s["start"] * fps) / fps, 4)
        s["end"] = round(round(s["end"] * fps) / fps, 4)
    duration = shots[-1]["end"]

    track = np.zeros((int(duration * SR) + SR, 2))
    for at, audio in clips:
        a = int(at * SR)
        track[a:a + len(audio)] += audio[: len(track) - a]
    track = np.clip(track, -1, 1)
    with wave.open(str(out / "voice.wav"), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((track * 32767).astype(np.int16).tobytes())

    with open(out / "captions.srt", "w", encoding="utf-8") as f:
        n = 1
        for s in shots:
            for c in s["cues"]:
                f.write(f"{n}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n")
                f.write(" ".join(w["text"] for w in c["words"]) + "\n\n")
                n += 1

    data = {"duration": duration, "fps": fps, "voice": base["voice"], "shots": shots}
    (out / "timeline.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    if js:
        js = Path(js) if Path(js).is_absolute() else project / js
        js.write_text("// Generated by voice.py. Do not edit by hand.\nexport default "
                      + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"total {duration:.2f}s -> {out / 'voice.wav'}")
    return data


def print_words(data):
    """Every spoken word with its start time, shot by shot: what a score cues from."""
    for s in data["shots"]:
        print(f"\n{s['id']}  shot {s['start']:.2f}-{s['end']:.2f}  voice {s['voiceStart']:.2f}-{s['voiceEnd']:.2f}")
        i = 0
        for c in s["cues"]:
            row = "  ".join(f"{i + j}:{w['text']}@{w['start']:.2f}" for j, w in enumerate(c["words"]))
            print(f"   line {c.get('line', 0)}  {row}")
            i += len(c["words"])


def list_voices(prefix):
    import edge_tts

    voices = asyncio.run(edge_tts.list_voices())
    rows = [v for v in voices if v["Locale"].lower().startswith(prefix.lower())]
    for v in sorted(rows, key=lambda v: (v["Locale"], v["ShortName"])):
        print(f"{v['ShortName']:<34s} {v['Gender']:<7s} {v['Locale']}")
    print(f"{len(rows)} voices" + ("" if rows else f" match {prefix!r}; try a locale such as en, en-IN, hi, es"))


def main():
    for stream in (sys.stdout, sys.stderr):              # Windows consoles choke on non-Latin text otherwise
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?", help="folder holding narration.json")
    ap.add_argument("--js", help="also write the timeline as an ES module at this path (relative to the project)")
    ap.add_argument("--no-cache", action="store_true", help="re-request every line from the speech service")
    ap.add_argument("--words", action="store_true", help="after building, print every word with its time")
    ap.add_argument("--voices", metavar="LOCALE", nargs="?", const="", help="list available voices and exit")
    args = ap.parse_args()
    if args.voices is not None:
        return list_voices(args.voices)
    if not args.project:
        ap.error("give the project folder")
    data = build(args.project, args.js, not args.no_cache)
    if args.words:
        print_words(data)


if __name__ == "__main__":
    main()
