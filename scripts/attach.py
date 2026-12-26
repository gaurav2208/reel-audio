#!/usr/bin/env python3
"""Put a project's soundtrack, and optionally its captions, onto a video.

    python attach.py <video> <project> <out.mp4>
    python attach.py <video> <project> <out.mp4> --captions

Without --captions the picture is copied untouched and only the sound is
replaced, which is fast and lossless. With --captions the phrases from
out/timeline.json are burned in, the word being spoken in gold, which means the
picture is re-encoded.

The output is as long as the video. If the soundtrack is longer it is cut at
the end of the picture, and if it is shorter the rest is silent; either way the
script says so.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"cannot read {path}: {p.stderr.strip()}")
    info = json.loads(p.stdout)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    return video, float(info["format"]["duration"])


def ass_time(sec):
    cs = max(0, int(round(sec * 100)))
    return f"{cs // 360000}:{cs % 360000 // 6000:02d}:{cs % 6000 // 100:02d}.{cs % 100:02d}"


def ass_colour(hex_rgb):
    h = hex_rgb.lstrip("#")
    return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def clean(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def build_ass(timeline, width, height, font, size, y, colour, highlight):
    portrait = height > width
    size = size or round(62 * width / 1080) if portrait else size or round(54 * height / 1080)
    y = y if y is not None else (0.74 if portrait else 0.90)
    margin_v = round(height * (1 - y))
    margin_h = round(width * 0.06)
    outline = max(2, round(size * 0.075))
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},{ass_colour(colour)[:-1].replace('&H', '&H00')},&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{outline},1,2,{margin_h},{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    on, off = "{\\c" + ass_colour(highlight) + "}", "{\\c" + ass_colour(colour) + "}"
    events = []
    for shot in timeline["shots"]:
        for cue in shot["cues"]:
            words = cue["words"]
            for i, w in enumerate(words):
                a = cue["start"] if i == 0 else w["start"]
                b = words[i + 1]["start"] if i + 1 < len(words) else cue["end"]
                if b <= a:
                    continue
                text = " ".join((on + clean(x["text"]) + off) if j == i else clean(x["text"]) for j, x in enumerate(words))
                events.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Cap,,0,0,0,,{text}")
    return head + "\n".join(events) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("project", help="project folder holding out/mix.wav and out/timeline.json")
    ap.add_argument("out")
    ap.add_argument("--audio", help="use this audio file instead of <project>/out/mix.wav")
    ap.add_argument("--captions", action="store_true", help="burn in captions (re-encodes the picture)")
    ap.add_argument("--font", default="Arial", help="caption font, e.g. Arial, 'Segoe UI', 'Nirmala UI' for Hindi")
    ap.add_argument("--size", type=int, help="caption size in pixels (default scales with the video)")
    ap.add_argument("--y", type=float, help="where the captions' bottom edge sits, 0 = top, 1 = bottom")
    ap.add_argument("--colour", default="#FFFFFF", help="caption colour")
    ap.add_argument("--highlight", default="#FFC85C", help="colour of the word being spoken")
    ap.add_argument("--crf", type=int, default=18, help="picture quality when re-encoding (lower is better)")
    args = ap.parse_args()

    video, project, out = Path(args.video).resolve(), Path(args.project).resolve(), Path(args.out).resolve()
    audio = Path(args.audio).resolve() if args.audio else project / "out" / "mix.wav"
    for p in (video, audio):
        if not p.exists():
            sys.exit(f"{p} not found")
    if out == video:
        sys.exit("the output would overwrite the input video; choose another name")
    stream, vdur = probe(video)
    if stream is None:
        sys.exit(f"{video} has no picture")
    _, adur = probe(audio)
    if adur > vdur + 0.25:
        print(f"WARNING: soundtrack is {adur:.2f}s but the video is {vdur:.2f}s; the last {adur - vdur:.2f}s of sound is cut.")
    elif vdur > adur + 0.25:
        print(f"note: video is {vdur:.2f}s, soundtrack {adur:.2f}s; the last {vdur - adur:.2f}s is silent.")

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0"]
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        if args.captions:
            tl = project / "out" / "timeline.json"
            if not tl.exists():
                sys.exit(f"{tl} not found; captions need the timeline from voice.py")
            ass = build_ass(json.loads(tl.read_text(encoding="utf-8")), stream["width"], stream["height"],
                            args.font, args.size, args.y, args.colour, args.highlight)
            (Path(tmp) / "captions.ass").write_text(ass, encoding="utf-8")
            # The file is named relative to ffmpeg's working folder: a drive colon would break the filter syntax.
            cmd += ["-vf", "ass=captions.ass", "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf), "-pix_fmt", "yuv420p"]
        else:
            cmd += ["-c:v", "copy"]
        cmd += ["-af", "apad", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{vdur:.3f}", "-movflags", "+faststart", str(out)]
        p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, errors="replace")
    if p.returncode != 0:
        sys.exit(f"ffmpeg failed:\n{p.stderr.strip()}")
    print(f"wrote {out}  {vdur:.2f}s  {'with captions' if args.captions else 'picture copied, sound replaced'}")


if __name__ == "__main__":
    main()
