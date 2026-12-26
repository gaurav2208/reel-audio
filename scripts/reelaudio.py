"""reelaudio: build a narration-led soundtrack in code.

A Score loads the narration that voice.py produced (out/voice.wav and
out/timeline.json), lets you place music beds, ambience and effects against
shot and word timings, then masters the result to out/mix.wav.

Levels are in "voice units": level=1.0 is as loud as the narrator. The voice is
brought to one reference level on load, so a level that worked in one project
means the same thing in the next, whichever voice was used.

    from reelaudio import Score, fit
    s = Score(__file__)                       # the project is the score's folder
    s.bed("minimal_pad", [(0, s.duration, 1.5, 2.0, 1.0)], level=0.42)
    s.sfx("sub_drop", s.said("hook", "lamp"), gain=0.6)
    s.render()

Run a score with:  python <skill>/scripts/mix.py <project>
(a score imports this module, which mix.py puts on the path).
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

from synth_audio import synth_bgm, synth_sfx, write_wav_stereo

SR = 48000
# Loudness of the narrator in the film this toolkit came from. Every voice is
# scaled to it so that documented levels carry over between projects.
REF_VOICE_RMS = 0.1018

BEDS = ("docu_drone", "minimal_pad", "editorial_pulse", "cyber_grid", "bento_warm", "finance_drive")
SFX = ("whoosh", "pop", "click", "keystroke", "marker", "riser", "sub_drop", "chime",
       "radar_ping", "paper_flip", "data_tick", "glitch", "shutter", "stamp")


# ---------------------------------------------------------------------------
# Signal helpers
def tt(n):
    """Time axis in seconds for n samples."""
    return np.arange(n) / SR


def stereo(mono, pan=0.0):
    """Mono to stereo, pan from -1 (left) to 1 (right)."""
    return np.stack([mono * np.sqrt(0.5 * (1 - pan)), mono * np.sqrt(0.5 * (1 + pan))], axis=-1) * np.sqrt(2)


def filt(x, kind, freq, order=2):
    """Butterworth filter. kind: 'lowpass', 'highpass' or 'bandpass' ([lo, hi])."""
    return sosfilt(butter(order, freq, kind, fs=SR, output="sos"), x, axis=0)


def fit(x, target_rms=1.0):
    """Scale a signal to a given RMS, so its level is set only by where it is added."""
    r = np.sqrt(np.mean(x ** 2)) + 1e-9
    return x * (target_rms / r)


def env(n, points):
    """Piecewise-linear envelope over n samples from (seconds, level) points."""
    return np.interp(tt(n), [p[0] for p in points], [p[1] for p in points])


def fades(x, fade_in=0.5, fade_out=0.5):
    """Linear fade in and out over a clip of any length."""
    n = len(x)
    d = n / SR
    fi, fo = min(fade_in, d / 2), min(fade_out, d / 2)
    g = env(n, [(0, 0), (fi, 1), (d - fo, 1), (d, 0)]) if d > 0 else np.ones(n)
    return x * (g[:, None] if x.ndim == 2 else g)


def note(name):
    """'A3', 'F#2', 'Bb4' to frequency in Hz."""
    m = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d)", name.strip())
    if not m:
        raise ValueError(f"not a note name: {name!r}")
    semis = {"c": -9, "d": -7, "e": -5, "f": -4, "g": -2, "a": 0, "b": 2}[m.group(1).lower()]
    semis += {"#": 1, "b": -1, "": 0}[m.group(2)] + 12 * (int(m.group(3)) - 4)
    return 440.0 * 2 ** (semis / 12)


def pad(chords, duration, bar=4.8, pulse=False):
    """A slow chord pad in the same voice as the built-in beds.

    chords: list of bars, each a list of note names or frequencies, e.g.
    [["D2", "A2", "D3", "A3"], ["C2", "G2", "D3", "G3"]]. The bars repeat.
    pulse adds a soft plucked arpeggio, for something with more motion.
    """
    chords = [[note(f) if isinstance(f, str) else float(f) for f in bar_] for bar_ in chords]
    total = max(1, int(duration * SR))
    bar_n = int(bar * SR)
    bars = int(np.ceil(total / bar_n)) + 1
    out = np.zeros((bars * bar_n, 2))
    t = tt(bar_n)
    a, d, r = int(0.45 * SR), int(0.4 * SR), int(0.55 * SR)
    shape = np.concatenate([np.linspace(0, 1, a, endpoint=False), np.linspace(1, 0.78, d, endpoint=False),
                            np.full(max(0, bar_n - a - d - r), 0.78), np.linspace(0.78, 0, r)])[:bar_n]
    shape = np.pad(shape, (0, bar_n - len(shape)))
    for i in range(bars):
        chord = chords[i % len(chords)]
        left, right = np.zeros(bar_n), np.zeros(bar_n)
        for k, f in enumerate(chord):
            detune = 1.0025 if k % 2 == 0 else 0.9975
            left += np.sin(2 * np.pi * f * t) * (0.28 / len(chord))
            right += np.sin(2 * np.pi * f * detune * t + 0.35) * (0.28 / len(chord))
        if pulse:
            step = bar / 8.0
            for k in range(8):
                a0 = int(k * step * SR)
                n = min(int(step * 0.85 * SR), bar_n - a0)
                if n <= 0:
                    continue
                pt = tt(n)
                pluck = np.sin(2 * np.pi * chord[k % len(chord)] * 2 * pt) * np.exp(-pt * 9.5) * 0.085
                left[a0:a0 + n] += pluck * (1.0 if k % 2 == 0 else 0.6)
                right[a0:a0 + n] += pluck * (0.6 if k % 2 == 0 else 1.0)
        out[i * bar_n:(i + 1) * bar_n] = np.stack([left * shape, right * shape], axis=-1)
    return filt(out[:total], "lowpass", 2200) * 0.45


def _same_level(dry, wet):
    return wet * (np.sqrt(np.mean(dry ** 2)) / (np.sqrt(np.mean(wet ** 2)) + 1e-9))


def telephone(x):
    """A voice down a phone line: only the middle of the spectrum survives."""
    return _same_level(x, filt(filt(x, "highpass", 300, 4), "lowpass", 3400, 4))


def radio_voice(x, drive=2.5):
    """A voice from a small old speaker: narrow band, a little overdriven."""
    y = filt(filt(x, "highpass", 350, 4), "lowpass", 3000, 4)
    return _same_level(x, np.tanh(y / (np.abs(y).max() + 1e-9) * drive))


def _active_rms(x):
    """Loudness of the parts of a signal that are actually sounding."""
    level = np.abs(x).max(axis=-1) if x.ndim == 2 else np.abs(x)
    on = level > 0.02 * (level.max() + 1e-12)
    return float(np.sqrt(np.mean(x[on] ** 2))) if on.any() else 1.0


def read_audio(path):
    """Any audio file to a (samples, 2) float array at 48 kHz."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ar", str(SR), "-ac", "2", "-"],
                       capture_output=True)
    if p.returncode != 0:
        raise SystemExit(f"ffmpeg could not read {path}: {p.stderr.decode(errors='replace').strip()}")
    return np.frombuffer(p.stdout, dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0


def duck_envelope(voice, n, duck_db=-8.0):
    """Gain curve that dips whatever it is applied to while the narrator speaks.

    Works in 10 ms blocks. The dip is held across the gaps between words, so
    the backing does not pump up and down inside a sentence.
    """
    hop = SR // 100
    nb = n // hop
    level = np.abs(voice).max(axis=1)[: nb * hop].reshape(nb, hop).max(axis=1)
    present = (level > 0.02).astype(float)
    hold = 25
    padded = np.pad(present, (hold, hold))
    present = np.lib.stride_tricks.sliding_window_view(padded, 2 * hold + 1).max(axis=1)
    kernel = np.hanning(41)
    present = np.convolve(present, kernel / kernel.sum(), mode="same")
    curve = np.interp(np.arange(n), np.arange(nb) * hop + hop / 2, present)
    return (10 ** (duck_db / 20 * curve))[:, None]


# ---------------------------------------------------------------------------
# Instruments. All noise comes from one seeded generator, so a score renders
# the same way every time.
class Kit:
    def __init__(self, rng):
        self.rng = rng

    def noise(self, dur, kind=None, freq=None, order=2):
        """White noise, optionally filtered. The raw material for most textures."""
        x = self.rng.standard_normal(int(dur * SR))
        return filt(x, kind, freq, order) if kind else x

    def air(self, dur):
        """Open air or room tone: the faint hiss that says 'outside' or 'a real place'."""
        return self.noise(dur, "bandpass", [200, 3000])

    def hum(self, dur, mains=60):
        """Electrical hum with a buzzing edge. mains=50 for a 50 Hz country."""
        t = tt(int(dur * SR))
        x = sum(a * np.sin(2 * np.pi * mains * k * t + k)
                for k, a in [(1, 0.5), (2, 1.0), (3, 0.32), (4, 0.4), (6, 0.16), (8, 0.08)])
        buzz = filt(np.sign(np.sin(2 * np.pi * 2 * mains * t)) * 0.2, "bandpass", [1800, 5200])
        trem = 0.82 + 0.18 * np.sin(2 * np.pi * 0.23 * t) * np.sin(2 * np.pi * 0.071 * t + 1)
        return (x + buzz) * trem

    def tinnitus(self, dur):
        """High ringing in the ears, for the moment after a blow or a shock."""
        n = int(dur * SR)
        t = tt(n)
        x = np.sin(2 * np.pi * 3950 * t) + 0.5 * np.sin(2 * np.pi * 5320 * t + 1) + 0.25 * np.sin(2 * np.pi * 7400 * t)
        return x * np.minimum(1, t / 0.03)

    def thump(self, freq=52, dur=0.7, decay=0.16, drop=0.5):
        """A low hit. Lower freq and longer decay for a body blow; higher and shorter for a door."""
        n = int(dur * SR)
        t = tt(n)
        f = freq * (1 + drop * np.exp(-t / 0.03))
        body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / decay)
        snap = self.noise(dur, "lowpass", 420) * np.exp(-t / 0.035) * 0.6
        return np.tanh((body + snap) * 1.6)

    def heartbeat(self, dur, bpm0, bpm1):
        """Lub-dub heartbeat whose rate moves from bpm0 to bpm1."""
        n = int(dur * SR)
        out = np.zeros(n + SR)
        t = 0.0
        while t < dur:
            k = t / dur
            period = 60.0 / (bpm0 + (bpm1 - bpm0) * k)
            for off, g, f in [(0.0, 1.0, 50), (0.27 * period, 0.7, 62)]:
                h = self.thump(f, 0.4, 0.085, 0.3) * g
                a = int((t + off) * SR)
                out[a:a + len(h)] += h[: len(out) - a]
            t += period
        return out[:n]

    def footsteps(self, dur, step=0.555):
        """Footsteps on a hard surface, one every `step` seconds."""
        n = int(dur * SR)
        out = np.zeros(n + SR)
        i, t = 0, 0.12
        while t < dur:
            h = self.noise(0.16, "bandpass", [140, 1500]) * np.exp(-tt(int(0.16 * SR)) / 0.028)
            h = h + 0.8 * self.thump(88, 0.16, 0.03, 0.2)[: len(h)]
            a = int(t * SR)
            out[a:a + len(h)] += h * (0.8 + 0.2 * (i % 2))
            t += step
            i += 1
        return out[:n]

    def truck(self, dur):
        """A heavy vehicle bearing down: quiet at first, loudest at the very end."""
        n = int(dur * SR)
        t = tt(n)
        k = t / dur
        rumble = self.noise(dur, "lowpass", 140, 4) * 6
        f = 44 + 26 * k ** 2
        engine = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.5 * np.sin(4 * np.pi * np.cumsum(f) / SR + 0.4)
        chug = 0.75 + 0.25 * np.sin(2 * np.pi * np.cumsum(f / 4) / SR)
        hiss = self.noise(dur, "bandpass", [500, 2600]) * 0.5 * k ** 3
        return (rumble * 0.6 + engine * chug + hiss) * (0.05 + 0.95 * k ** 2.6)

    def murmur(self, dur):
        """A room full of people talking, with no words you can make out."""
        n = int(dur * SR)
        x = self.noise(dur, "bandpass", [240, 1500])
        slow = filt(self.rng.standard_normal(n), "lowpass", 3.5)
        slow = np.clip(slow / (np.abs(slow).max() + 1e-9) * 2.2 + 0.5, 0.05, 1.6)
        form = 1 + 0.5 * np.sin(2 * np.pi * 0.9 * tt(n) + self.rng.uniform(0, 6))
        return x * slow * form

    def applause(self, dur):
        """Clapping from a small crowd."""
        hiss = self.noise(dur, "bandpass", [900, 6000])
        return hiss * (0.6 + 0.4 * np.abs(filt(self.rng.standard_normal(int(dur * SR)), "lowpass", 14)))

    def rain(self, dur):
        """Steady rain with slow gusts. Very quiet, it also works as an empty room."""
        hi = self.noise(dur, "bandpass", [1800, 9000])
        lo = self.noise(dur, "lowpass", 300) * 2.5
        n = len(hi)
        gust = 0.85 + 0.15 * np.sin(2 * np.pi * 0.11 * tt(n)) * np.sin(2 * np.pi * 0.037 * tt(n) + 2)
        return (hi + lo) * gust

    def swell(self, dur, lo=200, hi=6000, power=3.0):
        """Rising noise and a climbing tone. Builds dread towards a peak at its end."""
        n = int(dur * SR)
        t = tt(n)
        k = t / dur
        f = lo * (hi / lo) ** (k ** 1.4)
        tone = np.sin(2 * np.pi * np.cumsum(f * 0.25) / SR) + 0.6 * np.sin(2 * np.pi * np.cumsum(f * 0.251 * 1.5) / SR)
        air = self.noise(dur, "bandpass", [400, 7000])
        return (tone * 0.5 + air * (0.3 + 0.7 * k)) * k ** power


# ---------------------------------------------------------------------------
class Bus:
    def __init__(self, n):
        self.n = n
        self.x = np.zeros((n, 2))

    def add(self, sig, at, gain=1.0):
        if sig.ndim == 1:
            sig = stereo(sig)
        a = int(round(at * SR))
        if a < 0:
            sig, a = sig[-a:], 0
        b = min(self.n, a + len(sig))
        if b > a:
            self.x[a:b] += sig[: b - a] * gain


class Score:
    """One project's soundtrack. See the module docstring for the shape of a score."""

    def __init__(self, project=".", seed=1977, duration=None, normalize_voice=True):
        project = Path(project).resolve()
        self.dir = project.parent if project.is_file() else project
        self.out = self.dir / "out"
        tl = self.out / "timeline.json"
        if tl.exists():
            self.timeline = json.loads(tl.read_text(encoding="utf-8"))
            self.duration = float(self.timeline["duration"])
        elif duration:
            self.timeline = {"duration": float(duration), "shots": []}
            self.duration = float(duration)
        else:
            raise SystemExit(f"{tl} not found. Run voice.py on the project first, "
                             "or pass Score(..., duration=seconds) for a soundtrack with no narration.")
        self.shots = {s["id"]: s for s in self.timeline["shots"]}
        self.N = int(round(self.duration * SR))
        self.rng = np.random.default_rng(seed)
        self.kit = Kit(self.rng)
        self.music, self.fx, self.front = Bus(self.N), Bus(self.N), Bus(self.N)
        self._gates, self._front_used, self._listen = [], False, []

        self.v = np.zeros((self.N, 2))
        self.VR = REF_VOICE_RMS
        voice = self.out / "voice.wav"
        if voice.exists():
            raw = read_audio(voice)
            self.v[: min(self.N, len(raw))] = raw[: self.N]
            active = np.abs(self.v).max(axis=1) > 0.02
            if active.any():
                self.VR = float(np.sqrt(np.mean(self.v[active] ** 2)))
                # Leave a voice that is already within half a decibel alone.
                if normalize_voice and abs(20 * np.log10(self.VR / REF_VOICE_RMS)) > 0.5:
                    self.v *= REF_VOICE_RMS / self.VR
                    self.VR = REF_VOICE_RMS

    # -- timing -------------------------------------------------------------
    def _shot(self, shot_id):
        if shot_id not in self.shots:
            raise KeyError(f"no shot {shot_id!r}; shots are: {', '.join(self.shots)}")
        return self.shots[shot_id]

    def start(self, shot_id):
        return self._shot(shot_id)["start"]

    def end(self, shot_id):
        return self._shot(shot_id)["end"]

    def voice_start(self, shot_id):
        return self._shot(shot_id)["voiceStart"]

    def voice_end(self, shot_id):
        return self._shot(shot_id)["voiceEnd"]

    def words(self, shot_id):
        return [w for c in self._shot(shot_id)["cues"] for w in c["words"]]

    def line(self, shot_id, k=0):
        """(start, end) of the k-th spoken line of a shot, for shots written with "lines"."""
        cues = [c for c in self._shot(shot_id)["cues"] if c.get("line", 0) == k]
        if not cues:
            raise KeyError(f"shot {shot_id!r} has no line {k}")
        return cues[0]["words"][0]["start"], cues[-1]["words"][-1]["end"]

    def word(self, shot_id, i, edge="start"):
        """Time of the i-th word of a shot (0-based)."""
        words = self.words(shot_id)
        return words[min(i, len(words) - 1)][edge]

    def said(self, shot_id, text, nth=0, edge="start"):
        """Time at which a word is spoken: s.said('hook', 'lamp'). nth picks a repeat."""
        def bare(x):
            return re.sub(r"[^\w']+", "", x.lower(), flags=re.UNICODE)

        words = self.words(shot_id)
        hits = [w for w in words if bare(w["text"]) == bare(text)] or [w for w in words if bare(text) in bare(w["text"])]
        if nth >= len(hits):
            listing = " ".join(f"{i}:{w['text']}" for i, w in enumerate(words))
            raise KeyError(f"{text!r} (occurrence {nth}) is not said in shot {shot_id!r}. Words: {listing}")
        return hits[nth][edge]

    # -- gain curves --------------------------------------------------------
    def span(self, start, end, fade_in=0.4, fade_out=0.4, level=1.0):
        """Full-length gain curve that is `level` between start and end, zero elsewhere."""
        g = np.zeros(self.N)
        a, b = max(0, int(start * SR)), min(self.N, int(end * SR))
        if b <= a:
            return g
        seg = np.ones(b - a) * level
        fi, fo = min(int(fade_in * SR), (b - a) // 2), min(int(fade_out * SR), (b - a) // 2)
        if fi:
            seg[:fi] *= np.linspace(0, 1, fi) ** 1.5
        if fo:
            seg[-fo:] *= np.linspace(1, 0, fo) ** 1.5
        g[a:b] = seg
        return g

    def curve(self, spans):
        """Sum of spans: [(start, end, fade_in, fade_out, level), ...]. An array passes through."""
        if spans is None:
            return self.span(0, self.duration, 1.5, 2.0, 1.0)
        if isinstance(spans, np.ndarray):
            return spans
        return sum(self.span(*sp) for sp in spans)

    def env(self, points):
        """Full-length envelope from (seconds, level) points."""
        return env(self.N, points)

    def fresh_kit(self, seed):
        """A kit with its own random stream, for a sound that must not change when other cues move."""
        return Kit(np.random.default_rng(seed))

    def voice_effect(self, start, end, fn, fade=0.03):
        """Treat the narration between two times, e.g. s.voice_effect(*s.line("call", 1), telephone)."""
        a, b = max(0, int(start * SR)), min(self.N, int(end * SR))
        if b <= a:
            return
        w = fades(np.ones(b - a), fade, fade)[:, None]
        self.v[a:b] = self.v[a:b] * (1 - w) + fn(self.v[a:b].copy()) * w

    def _full(self, x):
        out = np.zeros((self.N,) + x.shape[1:])
        out[: min(self.N, len(x))] = x[: self.N]
        return out

    # -- placing sound ------------------------------------------------------
    def bed(self, style, spans=None, level=0.4, seed=7):
        """A built-in music bed (see BEDS), playing wherever `spans` says and silent elsewhere."""
        if style not in BEDS:
            raise ValueError(f"unknown bed {style!r}; choose from {', '.join(BEDS)}")
        audio = self._full(fit(synth_bgm(style, self.duration, seed=seed), 1.0))
        self.music.x += audio * self.curve(spans)[:, None] * self.VR * level

    def music_bed(self, audio, spans=None, level=0.4, loop=True):
        """Your own music as a bed: an array (from pad(), say) or a path to an audio file."""
        if isinstance(audio, (str, Path)):
            audio = read_audio(audio)
        if audio.ndim == 1:
            audio = stereo(audio)
        if loop and 0 < len(audio) < self.N:
            audio = np.tile(audio, (int(np.ceil(self.N / len(audio))), 1))
        # Level is judged on the parts that sound, so silent stretches in the track do not inflate it.
        self.music.x += self._full(audio / _active_rms(audio)) * self.curve(spans)[:, None] * self.VR * level

    def layer(self, sig, spans=None, level=0.2, pan=0.0):
        """A film-length sound that comes and goes on a gain curve, such as a hum that returns."""
        sig = self._full(sig)
        if sig.ndim == 1:
            sig = stereo(sig, pan)
        self.fx.x += sig * self.curve(spans)[:, None] * self.VR * level

    def add(self, sig, at, level=None, gain=None, bus="fx", duck=True):
        """Place a clip at a time. level is relative to the narrator; gain is a raw multiplier.

        bus="music" makes the clip dip under the voice as deeply as a bed does.
        duck=False keeps it at full level even while the narrator speaks.
        """
        if (level is None) == (gain is None):
            raise ValueError("pass exactly one of level= (relative to the voice) or gain= (raw)")
        if not duck:
            self._front_used = True
        target = self.front if not duck else (self.music if bus == "music" else self.fx)
        target.add(sig, at, self.VR * level if gain is None else gain)

    def ambience(self, sig, at, level, fade_in=0.6, fade_out=0.6):
        """A texture (rain, murmur, air) brought to a known level, faded at both ends."""
        self.add(fades(fit(sig, 1.0), fade_in, fade_out), at, level=level)

    def sfx(self, name, at, gain=0.3, seed=42, pan=0.0, duck=True):
        """A built-in one-shot (see SFX). These are already near the right level, so gain is raw."""
        if name not in SFX:
            raise ValueError(f"unknown sfx {name!r}; choose from {', '.join(SFX)}")
        if not duck:
            self._front_used = True
        (self.fx if duck else self.front).add(synth_sfx(name, seed, pan=pan), at, gain)

    def gate(self, start, end, floor=0.35, bus="all", fade=0.0):
        """Pull the backing down between two times: silence as punctuation.

        bus="all" lowers music and effects together; "music" or "fx" lowers only that one,
        which is how to leave a heartbeat alone in a hush. fade (seconds) ramps both edges;
        the default 0 is an instant drop, right for a shock and audible as a step under a held bed.
        """
        if bus not in ("all", "music", "fx"):
            raise ValueError('bus must be "all", "music" or "fx"')
        self._gates.append((int(start * SR), int(end * SR), floor, bus, fade))

    def listen(self, label, start, end):
        """Ask the report how loud the backing is between two times.

        The per-shot figures only cover moments of speech. Use this for anything that has
        to be heard in a gap: a sound returning, a tick in a silence, a quiet ending.
        """
        self._listen.append((label, float(start), float(end)))

    def _gate_curve(self, bus):
        g = None
        for a, b, floor, which, fade in self._gates:
            a, b = max(0, a), min(self.N, b)
            if which != bus or b <= a:
                continue
            one = np.ones(self.N)
            one[a:b] = floor
            f = min(int(fade * SR), (b - a) // 2)
            if f:
                one[a:a + f] = np.linspace(1, floor, f)
                one[b - f:b] = np.linspace(floor, 1, f)
            g = one if g is None else np.minimum(g, one)
        return g

    # -- output -------------------------------------------------------------
    def render(self, out="out/mix.wav", lufs=-14.0, true_peak=-1.5, music_duck=-8.0, fx_duck=-5.0, stems=False):
        """Duck the backing under the voice, sum, soft-limit and master to `lufs`."""
        N, v = self.N, self.v
        music = self.music.x * duck_envelope(v, N, music_duck)
        fx = self.fx.x * duck_envelope(v, N, fx_duck)
        front = self.front.x
        g_music, g_fx, g_all = self._gate_curve("music"), self._gate_curve("fx"), self._gate_curve("all")
        if g_music is not None:
            music = music * g_music[:, None]
        if g_fx is not None:
            fx, front = fx * g_fx[:, None], front * g_fx[:, None]
        gate = np.ones(N) if g_all is None else g_all
        backing = (music + fx) * gate[:, None]
        if self._front_used:
            backing = backing + front * gate[:, None]
            fx = fx + front
        mix = v + backing
        tail = int(0.12 * SR)
        mix[-tail:] *= np.linspace(1, 0, tail)[:, None]
        peak = np.abs(mix).max()
        print(f"voice rms {self.VR:.3f}  music rms {np.sqrt(np.mean(music ** 2)):.3f}  "
              f"fx rms {np.sqrt(np.mean(fx ** 2)):.3f}  peak {peak:.2f}")
        mix = np.tanh(mix / max(1.0, peak / 0.95) * 1.05) * 0.92

        out = Path(out) if Path(out).is_absolute() else self.dir / out
        out.parent.mkdir(parents=True, exist_ok=True)
        pre = out.with_name(out.stem + "_pre.wav")
        write_wav_stereo(str(pre), mix)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(pre),
                        "-af", f"loudnorm=I={lufs}:TP={true_peak}:LRA=11",
                        "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out)], check=True)
        pre.unlink()
        if stems:
            d = out.parent / "stems"
            d.mkdir(exist_ok=True)
            for name, x in (("voice", v), ("music", music * gate[:, None]), ("fx", fx * gate[:, None])):
                write_wav_stereo(str(d / f"{name}.wav"), x)
        rows = self._margins(v, backing)
        heard = self._heard(music * gate[:, None], fx * gate[:, None])
        loud = _loudness(out)
        # One pass of loudnorm lands short or sparse mixes a decibel or two low.
        # When it misses, close the gap with plain gain under a peak limiter.
        if loud["lufs"] is not None and abs(loud["lufs"] - lufs) > 0.5:
            fix = out.with_name(out.stem + "_fix.wav")
            limit = 10 ** ((true_peak - 0.3) / 20)        # a little under the ceiling: the limiter works on samples, not true peaks
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-af",
                            f"volume={lufs - loud['lufs']:.2f}dB,alimiter=limit={limit:.3f}:level=false:attack=5:release=50:latency=1",
                            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(fix)], check=True)
            fix.replace(out)
            print(f"\nloudness was {loud['lufs']} LUFS after the first pass; corrected towards {lufs}")
            loud = _loudness(out)
        print(f"\nloudness {loud['lufs']} LUFS   range {loud['lra']} LU   peak {loud['peak_dbfs']} dBFS")
        report = {"duration": self.duration, "loudness": loud, "shots": rows, "listen": heard}
        (out.parent / "mix_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(f"wrote {out}  {self.duration:.2f}s")
        return report

    def _heard(self, music, fx):
        """Loudness of the backing in each window registered with listen(), relative to the voice."""
        def db(x):
            return 20 * np.log10(max(float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0, 1e-9) / self.VR)

        out = []
        if self._listen:
            print("\nbacking level in the windows you asked about, in dB relative to the voice (0 = as loud as the "
                  "narrator).\nIn the reference film: ordinary shots -14 to -20, one quiet ambience alone -22 to -29, "
                  "the climax -7, big hits +6 to +8:")
        for label, t0, t1 in self._listen:
            a, b = max(0, int(t0 * SR)), min(self.N, int(t1 * SR))
            total, m, f = db(music[a:b] + fx[a:b]), db(music[a:b]), db(fx[a:b])
            word = ("loud" if total > -12 else "normal backing level" if total > -25
                    else "faint" if total > -35 else "near silent")
            out.append({"label": label, "start": t0, "end": t1, "db_re_voice": round(total, 1),
                        "music_db": round(m, 1), "fx_db": round(f, 1)})
            print(f"  {label:<26s} {t0:7.2f} - {t1:7.2f}   {total:6.1f} dB  (music {m:6.1f}, effects {f:6.1f})   {word}")
        return out

    def _margins(self, v, backing):
        """Say how clearly the narrator sits above everything else, shot by shot.

        Two figures per shot: across all frequencies, and in the band where
        speech lives (300-3400 Hz). The second decides whether words are heard:
        a deep thump or rumble lowers the first without hiding a single word.
        """
        def rms(x):
            return float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0

        speech = butter(2, [300, 3400], "bandpass", fs=SR, output="sos")
        mv, mb = v.mean(axis=1), backing.mean(axis=1)
        bv, bb = sosfilt(speech, mv), sosfilt(speech, mb)
        speaking = np.abs(v).max(axis=1) > 0.02
        rows = []
        if self.shots:
            print("\nvoice over backing while speaking (speech band: 10 dB or more is comfortable, under 6 dB the voice is fighting):")
        for s in self.timeline["shots"]:
            a, b = int(s["start"] * SR), min(self.N, int(s["end"] * SR))
            m = speaking[a:b]
            if m.sum() < 0.2 * SR:
                rows.append({"id": s["id"], "start": s["start"], "end": s["end"], "margin_db": None, "speech_band_db": None})
                print(f"  {s['id']:<14s} {s['start']:7.2f} - {s['end']:7.2f}   no speech")
                continue
            full = 20 * np.log10(rms(v[a:b][m]) / max(rms(backing[a:b][m]), 1e-9))
            band = 20 * np.log10(rms(bv[a:b][m]) / max(rms(bb[a:b][m]), 1e-9))
            flag = "  LOW" if band < 6 else ("  tight" if band < 10 else "")
            rows.append({"id": s["id"], "start": s["start"], "end": s["end"],
                         "margin_db": round(float(full), 1), "speech_band_db": round(float(band), 1)})
            print(f"  {s['id']:<14s} {s['start']:7.2f} - {s['end']:7.2f}   {full:5.1f} dB   speech band {band:5.1f} dB{flag}")
        return rows


def _loudness(path):
    """Integrated loudness, loudness range and peak of a finished file."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace")
    loud = {}
    for key, pat in (("lufs", r"I:\s+(-?[\d.]+) LUFS"), ("lra", r"LRA:\s+(-?[\d.]+) LU"), ("peak_dbfs", r"Peak:\s+(-?[\d.]+) dBFS")):
        hits = re.findall(pat, p.stderr)
        loud[key] = float(hits[-1]) if hits else None
    return loud
