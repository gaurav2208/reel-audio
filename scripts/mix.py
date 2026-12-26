#!/usr/bin/env python3
"""Build a project's soundtrack.

    python mix.py <project>              runs <project>/score.py
    python mix.py <project>/score.py     the same
    python mix.py <project> --bed minimal_pad [--level 0.42]
                                         no score.py needed: one music bed under
                                         the whole narration, ducked while it speaks

The project folder must already hold out/voice.wav and out/timeline.json from
voice.py. The result is <project>/out/mix.wav plus out/mix_report.json.
"""
import argparse
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", help="project folder, or the path of its score.py")
    ap.add_argument("--bed", help="skip score.py and lay this built-in bed under everything")
    ap.add_argument("--level", type=float, default=0.42, help="bed level relative to the voice (with --bed)")
    args = ap.parse_args()

    target = Path(args.project).resolve()
    score = target if target.is_file() else target / "score.py"
    if args.bed or not score.exists():
        from reelaudio import Score
        bed = args.bed or "minimal_pad"
        if not args.bed:
            print(f"no score.py in {target}; using one '{bed}' bed under the narration")
        s = Score(score.parent)
        s.bed(bed, [(0, s.duration, 1.5, 2.5, 1.0)], level=args.level)
        s.render()
        return
    sys.argv = [str(score)]
    runpy.run_path(str(score), run_name="__main__")


if __name__ == "__main__":
    main()
