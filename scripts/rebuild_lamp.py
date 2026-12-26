#!/usr/bin/env python3
"""Rebuild the soundtrack of the lamp reel, the one this toolkit was made from,
and check it against the original.

    python rebuild_lamp.py                 rebuild and compare
    python rebuild_lamp.py lamp_mix.wav    also keep the rebuilt soundtrack

The voice is not generated again. The online speech service never says a line
exactly the same way twice, so the reel's own narration is kept, losslessly, in
examples/the-lamp/original/ together with its word timings and the final mix.
This script lays the music and effects back under that narration by running
examples/the-lamp/score.py, then compares the result with the original mix
sample by sample.

It doubles as the toolkit's own test: after any change to reelaudio.py or
synth_audio.py the answer must still be IDENTICAL on the machine that made the
reel. On another machine, different versions of NumPy, SciPy or ffmpeg can
change the last digits; the script then says how large the difference is.
"""
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LAMP = HERE.parent / "examples" / "the-lamp"
ORIGINAL = LAMP / "original"


def decode(flac, wav):
    """FLAC is lossless: this gives back exactly the samples that were stored."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(flac), "-c:a", "pcm_s16le", str(wav)], check=True)


def samples(path):
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, w.getnchannels())


def main():
    keep = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
    for name in ("voice.flac", "mix.flac", "timeline.json"):
        if not (ORIGINAL / name).exists():
            sys.exit(f"missing {ORIGINAL / name}")
    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg is not on PATH")

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "the-lamp"
        (project / "out").mkdir(parents=True)
        shutil.copy(LAMP / "score.py", project / "score.py")
        shutil.copy(LAMP / "narration.json", project / "narration.json")
        shutil.copy(ORIGINAL / "timeline.json", project / "out" / "timeline.json")
        decode(ORIGINAL / "voice.flac", project / "out" / "voice.wav")
        decode(ORIGINAL / "mix.flac", Path(tmp) / "original_mix.wav")

        run = subprocess.run([sys.executable, str(HERE / "mix.py"), str(project)], capture_output=True, text=True)
        if run.returncode != 0:
            sys.exit(run.stdout + run.stderr + "\nthe mix did not build")
        loudness = [line for line in run.stdout.splitlines() if line.startswith("loudness")]
        print(loudness[-1] if loudness else "(no loudness line in the mixer's report)")

        new, old = samples(project / "out" / "mix.wav"), samples(Path(tmp) / "original_mix.wav")
        if keep:
            shutil.copy(project / "out" / "mix.wav", keep)
            print(f"wrote {keep}")

    seconds = len(old) / 48000
    if new.shape == old.shape and np.array_equal(new, old):
        print(f"IDENTICAL: all {old.size:,} samples ({seconds:.2f} s) match the original reel")
        return
    if new.shape != old.shape:
        print(f"DIFFERENT LENGTH: rebuilt {len(new) / 48000:.3f} s, original {seconds:.3f} s")
        sys.exit(1)
    diff = new.astype(np.float64) - old.astype(np.float64)
    level = 20 * np.log10(max(np.sqrt(np.mean(diff ** 2)), 1e-9) / np.sqrt(np.mean(old.astype(np.float64) ** 2)))
    print(f"NOT IDENTICAL: {np.count_nonzero(diff):,} of {old.size:,} samples differ, "
          f"largest by {int(np.abs(diff).max())} of 32767; the difference is {level:.0f} dB below the mix")
    print("Below about -60 dB this cannot be heard and comes from different library versions. "
          "Anything louder means the toolkit's sound has changed.")
    sys.exit(1)


if __name__ == "__main__":
    main()
