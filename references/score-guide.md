# Score guide

How to write `score.py`: timing, placing sound, the sounds available, the levels that worked, how to
make a sound that is not in the kit, and how to check and fix a mix you cannot hear.

## Contents

1. Timing: finding the moment
2. Placing sound: the whole API
3. How the automatic dip behaves
4. Levels: what the numbers mean
5. Music beds
6. The kit: ambience, textures, hits
7. Built-in one-shots
8. Treating a voice: radio, phone
9. Building a new sound
10. Checking and fixing a mix
11. Reading the lamp score

## 1. Timing: finding the moment

Every time is in seconds from the start of the video. Never type a time by hand: derive it from the
narration, so the score still fits after a line is rewritten.

| Call | Gives |
| --- | --- |
| `s.start("id")`, `s.end("id")` | a shot's window (its cut points) |
| `s.voice_start("id")`, `s.voice_end("id")` | when its words begin and finish |
| `s.said("id", "lamp")` | when that word starts; `edge="end"` for when it finishes; `nth=1` for its second occurrence |
| `s.word("id", 8)` | the 9th word of the shot (0-based), for words that repeat; also takes `edge="end"` |
| `s.line("id", 1)` | `(start, end)` of the second spoken line of a shot written with `"lines"` |
| `s.words("id")` | every word of the shot as `{"text", "start", "end"}` |
| `s.duration`, `s.N` | length of the soundtrack in seconds, and in samples |
| `s.shots["id"]` | the shot's raw entry from the timeline |

`python SK/scripts/voice.py my-reel --words` prints every word with its index and time, which is the
quickest way to find a cue.

`out/timeline.json` is `{duration, fps, voice, shots}`. Each shot is `{id, index, text, start, end,
voiceStart, voiceEnd, cues}`; each cue (one caption phrase) is `{start, end, line, words}`; each word
is `{text, start, end}`. Three dots in the script become a single `…` character in the timeline and
captions; `s.said` ignores punctuation, so `s.said("count", "three")` still finds `Three…`.

A word's `end` is where the speech service says it ends, which is a touch before its sound has fully
died away. For a big hit meant to follow a word, add 0.05 to 0.1 s.

Name the important moments once at the top of the score (`cut = s.voice_end("road") + 0.25`) and use
the names. A film drawn in code should use the same moments for its picture cues.

## 2. Placing sound: the whole API

`s = Score(__file__, seed=1977)`. For a soundtrack with no narration at all, `Score(__file__,
duration=30.0)`.

| Call | Use |
| --- | --- |
| `s.bed(style, spans, level=0.4, seed=7)` | a built-in music bed |
| `s.music_bed(audio_or_path, spans, level=0.4, loop=True)` | your own music: an array or an audio file, looped to length |
| `s.layer(sig, spans, level=0.2, pan=0.0)` | a film-length sound that comes and goes, such as a recurring hum |
| `s.ambience(sig, at, level, fade_in=0.6, fade_out=0.6)` | a texture clip brought to a known level and faded at both ends |
| `s.add(sig, at, level=...)` | any clip at a time, level relative to the voice |
| `s.add(sig, at, gain=...)` | the same with a raw multiplier |
| `s.add(..., bus="music")` | the clip dips under the voice as deeply as a bed (use for music you place by hand) |
| `s.add(..., duck=False)`, `s.sfx(..., duck=False)` | the clip is not dipped under the voice at all |
| `s.sfx(name, at, gain=0.3, seed=42, pan=0.0)` | a built-in one-shot |
| `s.gate(start, end, floor=0.35, bus="all", fade=0.0)` | pull the backing down to `floor` (0 to 1) between two times |
| `s.voice_effect(start, end, fn, fade=0.03)` | treat the narration between two times (section 8) |
| `s.listen(label, start, end)` | ask the report how loud the backing is in a window (section 10) |
| `s.fresh_kit(seed)` | a kit with its own random stream (section 6) |
| `s.render(out="out/mix.wav", lufs=-14, true_peak=-1.5, music_duck=-8, fx_duck=-5, stems=False)` | mix and master |

`spans` is a list of `(start, end, fade_in, fade_out, level)`. Outside its spans a bed or layer is
silent. Overlapping spans add. `s.span(...)` returns one span as a gain curve and `s.env(points)` a
film-length envelope from `(seconds, level)` points; multiply and add them to shape anything a list
of spans cannot, then pass the resulting array as `spans`.

`s.gate` with `bus="all"` lowers music and effects together. `bus="music"` or `bus="fx"` lowers one
and leaves the other, which is how to leave a heartbeat alone in a hush. Edges are instant unless
you give `fade` in seconds: instant is right for a shock, but under a held bed it is an audible step,
so use `fade=0.1` or more there.

Helpers, all `from reelaudio import ...`:

| Helper | Does |
| --- | --- |
| `fit(x, target_rms=1.0)` | scales a signal to a standard loudness |
| `env(n, points)` | piecewise-linear envelope over `n` samples from `(seconds, level)` points |
| `fades(x, fade_in=0.5, fade_out=0.5)` | linear fade at both ends |
| `filt(x, kind, freq, order=2)` | `"lowpass"`, `"highpass"`, or `"bandpass"` with `[lo, hi]`; higher `order` is a steeper cut |
| `tt(n)` | time axis in seconds for `n` samples |
| `stereo(mono, pan=0.0)` | mono to stereo, -1 left to 1 right |
| `note("F#3")` | note name to frequency in Hz, for melodies |
| `pad(chords, duration, bar=4.8, pulse=False)` | a chord pad (section 5) |
| `read_audio(path)` | any audio file as a stereo array |
| `telephone(x)`, `radio_voice(x)` | voice treatments (section 8) |
| `SR` | 48000 |

A clip is a NumPy array: mono `(n,)` or stereo `(n, 2)`. Multiply it by an envelope to shape it:

```python
r = K.rain(12.0)
s.add(fit(r) * env(len(r), [(0, 0), (0.8, 1), (10, 1), (12, 0)]), s.start("grief"), level=0.13)
```

## 3. How the automatic dip behaves

While the narrator speaks, music is lowered 8 dB and effects 5 dB. The dip is deliberately lazy so
the backing does not pump inside a sentence: it begins 0.25 to 0.45 s before a line starts and takes
about as long to release after the line ends, and it stays down across the short gaps between
words. Three things follow.

- A sound meant to be heard clearly between two lines needs at least half a second clear of speech
  on both sides. In a shorter gap it is still being held down. Lengthen the pause in
  `narration.json` (a `lead`, `tail` or `gap`) rather than raising the level.
- A hit placed exactly at the end of a word (`edge="end"`) is still dipped 5 dB. The levels in
  section 4 already allow for that. For one that must cut through untouched, pass `duck=False`.
- Music you build and place with `s.add` behaves like an effect (5 dB) unless you say
  `bus="music"`.

## 4. Levels: what the numbers mean

`level=1.0` means "as loud as the narrator". The voice is brought to one reference loudness when the
score loads (average about 0.10 of full scale, peaks about 0.5), so these numbers carry from project
to project whatever voice was used.

- **Sustained textures** (rain, murmur, air, hum, footsteps, swell): pass through `fit()` first, then
  `level` is their loudness as a fraction of the voice. Most sit between 0.05 and 0.3.
- **Hits and pulses** (thump, heartbeat, tinnitus): use them raw. Their peak is about 1, so `level`
  compares their peak to the voice's average. A thump at 5 peaks about as high as the voice's own
  peaks, which is as big as a hit should be.
- **Built-in one-shots** (`s.sfx`): take a raw `gain`. They peak at roughly 0.2 to 0.5 times the
  gain, so `gain=1.0` on a `sub_drop` is about as high as the voice's peaks and `gain=0.1` on a
  `click` is a faint tick.

Levels typed into the lamp reel's score, which the user approved by ear. "Under speech" means the
sound played while the narrator was talking, so it was heard 5 dB lower (8 dB for beds) than typed;
the same value in a silence is that much louder.

| Sound | Value | When |
| --- | --- | --- |
| `docu_drone` bed | `level=0.36`, span levels 0.45 to 1.1 | mostly under speech |
| `minimal_pad` bed | `level=0.42`, span levels 0.35 to 1.0 | mostly under speech |
| `hum` layer | `level=0.2`, span levels 0.5 to 1.0 | under speech, and alone at the very end |
| `air` | 0.05 to 0.07 | under speech |
| `murmur` | cafe 0.06, crowd on waking 0.2, voices in the climax 0.17 | under speech |
| `applause` | 0.085 | under speech |
| `rain` | grief 0.13, as an empty room 0.05 | under speech |
| `footsteps` | 0.07 to 0.13 | under speech |
| `truck` | 0.3 | under speech, peaking in the gap after it |
| `swell` | 0.21 | under speech, peaking in the gap after it |
| `heartbeat` | climax 0.9 rising in, after waking 1.5 fading out | under speech |
| `tinnitus` | 0.11 to 0.12 | in a silence |
| `thump` | slow beats 1.5, door 2.2, realisation 2.4 | on or between words |
| `thump` | knockout 5.5, waking 5.0 | in a gap, a quarter to half a second after the last word |
| `sub_drop` | 0.5 to 0.9 | with the hits |
| `riser` | 0.2 to 0.3 | under speech |
| `chime` | 0.24 to 0.34 | at the start of a shot, before the words |
| `whoosh` | 0.26 to 0.3, and 0.8 once, into the climax | at cuts |
| `glitch` | 0.17 to 0.4 | under speech |
| `click` | clock ticks 0.11 under speech; a latch or light switch 0.5 in a silence |
| `stamp` | 0.16 | under speech |

Start from these. Move in small steps: halving a level is a clear change, a quarter is subtle.

## 5. Music beds

Built-in beds, by name:

| Bed | Character | Proven? |
| --- | --- | --- |
| `docu_drone` | low, dark, still; open fifths around D | used throughout the lamp reel |
| `minimal_pad` | warm, gentle, a little wistful | used in the lamp reel |
| `editorial_pulse`, `bento_warm` | brighter, with a soft plucked pulse | not used in the reel |
| `cyber_grid`, `finance_drive` | darker pulse, more drive | not used in the reel |

The pulsed four suit explainers and upbeat pieces. They have not been judged by the user's ear, so
say so when you use one.

For a different mood, write the harmony yourself with `pad()`, which uses the same soft voice:

```python
from reelaudio import pad
dark = pad([["D2", "A2", "D3", "A3"], ["C2", "G2", "D3", "G3"]], DUR)       # this is docu_drone's harmony
warm = pad([["C3", "G3", "B3", "D4"], ["A2", "E3", "A3", "C4"]], DUR)       # and minimal_pad's
s.music_bed(warm, [(0, DUR, 1.5, 2.0, 1.0)], level=0.42)
```

Low open fifths read as dark, mid-register sevenths and ninths as warm, a semitone between two
notes as uneasy. Two slow chords are enough; `bar=` sets how long each lasts (default 4.8 s) and
`pulse=True` adds the plucked motion.

What `pad()` returns: a stereo array of pure sine tones, each bar swelling in and out, low-passed at
2.2 kHz. The right channel is detuned a quarter of a percent against the left, which gives the slow
shimmer; summed to mono, that becomes a gentle beating. Chords below about 150 Hz carry little on a
phone speaker, so if you band-pass a pad (to make it sound like a radio, say) keep its notes in the
middle register.

`s.music_bed` sets the level from the parts of the array that are sounding, so gaps of silence in a
track do not make it louder. The user's own track works the same way:
`s.music_bed("music/track.mp3", spans, level=0.4)`. It is looped to length and dipped under the voice
like any bed, and its licence is the user's business to confirm.

Beds change at story turns. Overlap the out-going and in-coming spans by a second or so for a
cross-fade, or end one with a 0.02 s fade for a hard cut on a shock.

## 6. The kit: ambience, textures, hits

`K = s.kit`. Durations are in seconds.

| Call | What it is | Good for |
| --- | --- | --- |
| `K.air(dur)` | faint broadband hiss | outdoors, any "real place" |
| `K.hum(dur, mains=60)` | electrical hum with a buzzing edge | a lamp, a fridge, a server room, unease |
| `K.murmur(dur)` | a room of indistinct voices | cafe, crowd, hospital corridor |
| `K.applause(dur)` | a small crowd clapping | celebration |
| `K.rain(dur)` | steady rain with slow gusts | sadness; very low, an empty room |
| `K.footsteps(dur, step=0.555)` | steps on a hard floor | walking; smaller `step` is a hurry |
| `K.truck(dur)` | a heavy vehicle bearing down, loudest at its end | approaching danger |
| `K.swell(dur, lo=200, hi=6000, power=3.0)` | rising noise and a climbing tone | building to a peak at its end |
| `K.heartbeat(dur, bpm0, bpm1)` | lub-dub, rate sliding from `bpm0` to `bpm1` | fear rising (70 to 170) or settling |
| `K.tinnitus(dur)` | high ringing | after a blow, a shock, a silence |
| `K.thump(freq=52, dur=0.7, decay=0.16, drop=0.5)` | a low hit | impact (40 to 50 Hz, long decay), door (70), footfall (90, short) |
| `K.noise(dur, kind, freq, order=2)` | filtered white noise | raw material, see section 9 |

The same narration and the same score always render the same file. But every noise-based sound draws
from one random stream in the order the score calls them, so changing the length of one sound (or a
pause in the narration that changes it) alters the texture of every noise-based sound after it:
a burst of static can come out noticeably louder or softer. When a sound's exact character matters,
give it its own stream: `Kx = s.fresh_kit(7)` and build it from `Kx`.

Two tricks from the lamp score worth reusing:

- **Heard through water, then clearly.** Low-pass a texture, then cross-fade to the open version:
  `muffled = filt(x, "lowpass", 420, 4) * 2.4`, `opening = np.clip((tt(len(x)) - 1.0) / 2.0, 0, 1)`,
  then `muffled * (1 - opening) + x * opening`. A character coming round.
- **A clock.** `s.sfx("click", t, gain=0.11, pan=0.25)` every 0.25 s, alternating `pan` between
  0.25 and -0.25. Time passing, obsession.

## 7. Built-in one-shots

`s.sfx(name, at, gain)`. `pan` is -1 (left) to 1 (right).

| Name | Sound | Length |
| --- | --- | --- |
| `sub_drop` | deep falling boom: the standard "something just happened" | 0.58 s |
| `riser` | short upward sweep into a moment; place it 0.9 to 1.7 s before | 0.85 s |
| `whoosh` | air rushing past: a transition between scenes | 0.36 s |
| `chime` | soft bell: warmth, a new chapter, a memory | 0.65 s |
| `glitch` | digital stutter: reality breaking | 0.14 s |
| `stamp` | thud with a snap: a fact landing | 0.26 s |
| `click`, `data_tick`, `pop`, `keystroke` | small ticks | under 0.12 s |
| `shutter`, `paper_flip`, `marker`, `radar_ping` | camera, page, pen, sonar | 0.12 to 0.52 s |

`seed` changes the noise inside `whoosh`, `riser`, `sub_drop`, `stamp`, `keystroke`, `marker`,
`paper_flip` and `shutter`, so repeats do not sound stamped out. It does nothing for `click`,
`data_tick`, `pop`, `chime`, `radar_ping` and `glitch`, which are fixed tones. (The lamp score passes
seeds to its clicks; they are harmless and unused.)

## 8. Treating a voice: radio, phone

To make one speaker sound as if they come through a device, treat that stretch of the narration
before the mix:

```python
from reelaudio import radio_voice, telephone
s.voice_effect(*s.line("count", 0), radio_voice)        # first line of the shot "count"
s.voice_effect(s.said("call", "Hello"), s.voice_end("call"), telephone)
```

`telephone` keeps 300 to 3400 Hz; `radio_voice` keeps 350 to 3000 Hz and overdrives it slightly.
Both hold the line at its original loudness. Any function that takes and returns an array works as
`fn`. `out/voice.wav` on disk stays dry; the treatment exists only in the mix. Nobody has heard these
two presets, so name them to the user as something to listen for.

## 9. Building a new sound

Most everyday sounds are noise or a tone, shaped by three decisions:

1. **Which frequencies** say what it is made of: low-pass under 300 Hz is weight and distance,
   200 to 1500 Hz is bodies and rooms, above 2000 Hz is air, water, friction.
2. **What envelope** says how it is made: a fast decay is something struck, a slow rise is something
   approaching, steady is a place.
3. **What slow wobble** keeps it alive: multiply by a gain that drifts at 0.05 to 0.3 Hz.

```python
import numpy as np
from reelaudio import SR, tt

def wind(K, dur):
    n = int(dur * SR)
    gust = 0.6 + 0.4 * np.sin(2 * np.pi * 0.13 * tt(n)) * np.sin(2 * np.pi * 0.05 * tt(n) + 1)
    return K.noise(dur, "bandpass", [180, 900]) * gust

def knock(K, times=3, gap=0.22):
    out = np.zeros(int((times * gap + 0.3) * SR))
    for i in range(times):
        h = K.thump(95, 0.2, 0.035, 0.2)
        out[int(i * gap * SR):int(i * gap * SR) + len(h)] += h
    return out

s.ambience(wind(K, 10.0), s.start("hill"), level=0.1)
s.add(knock(K), s.said("door", "knock"), level=1.5)
```

A melody is sine tones at `note("A4")` frequencies with a short attack and decay on each note.

A new sound has not been heard by anyone. Keep it quieter than you think, check it with `s.listen`,
and tell the user which sounds are new so they know what to listen for.

## 10. Checking and fixing a mix

You cannot hear the mix, so measure it. Two reports print after every render.

**Voice over backing, per shot.** Covers only the moments when the narrator is speaking. The
speech-band figure is the guide: 10 dB or more is comfortable, 6 to 10 is tight, under 6 the voice is
being covered.

**Backing level in a window.** The per-shot report says nothing about silences, so it cannot tell you
whether a sound placed in a gap can be heard, or whether a "quiet" tick is actually the loudest thing
in the room. Ask about every such moment:

```python
s.listen("song returns", back - 0.9, back)
s.listen("the missing count", tick, tick + 0.6)
```

Each is reported in decibels relative to the narrator (0 = as loud as the voice), with music and
effects separately. For scale, the same measurement on the approved lamp reel:

| Moment in the lamp reel | Backing re voice |
| --- | --- |
| ordinary shots, under speech | -14 to -20 dB |
| one quiet ambience on its own (cafe murmur, rain) | -22 to -29 dB |
| the climax, its last second | -7 dB |
| the two big hits | +6 to +8 dB |
| the near-silence after the knockout | -21 dB |
| the very end, hum only | -19 dB |

So something measuring -35 dB or lower is effectively absent, and something meant as a hit but
measuring -15 is not one. Compare a cue's window with the window just before it: a sound that is
meant to arrive should be several decibels above what was there.

Fixes:

- **A shot is `LOW` or `tight`.** Something in the voice's own band is too loud. The usual culprits
  are sustained mid-range textures: murmur, applause, swell, rain, truck. Low thumps and high clicks
  rarely hide words. Lower the suspect by a third to a half and mix again; `render(stems=True)`
  shows which bus (music or effects) carries the energy.
- **A hit covers a word.** Move it to the end of the word plus 0.05 to 0.1 s, or 0.1 s before the word.
- **A sound in a gap measures too low.** It is probably still inside the dip (section 3). Give it
  more room in `narration.json`, or `duck=False`, before reaching for the level.
- **The music breathes up and down between sentences.** That is the dip releasing in long pauses.
  Use a gentler dip, `s.render(music_duck=-5)`, or a lower bed level overall.
- **It feels empty.** Add a place (an ambience at 0.05 to 0.1) before raising the music.
- **Peak in the first printed line is above 1.0.** The limiter is working hard; lower the biggest hit.
- **Loudness is not exactly -14.** Within half a unit is normal. The mixer corrects larger misses
  itself and says so.

## 11. Reading the lamp score

`examples/the-lamp/score.py` is a full 99-second score. Its shape:

1. Cue points named at the top, all derived from the narration.
2. Two beds whose spans never fully overlap: drone for reality, pad for the dream.
3. The lamp's hum as a `layer`: under the opening line, again from the moment the lamp is noticed
   through to the climax where it is loudest, and alone at the very end.
4. Then shot by shot: a place sound, and one or two events on words.
5. The climax stacks a swell, a quickening heartbeat, filtered voices and glitches, all rising to a
   single hit, then the gate holds near-silence under ringing ears.
6. The ending is the quietest part: rain at 0.05 and one click as the light goes out.

Its report shows every shot at 13 dB or more in the speech band, the climax being the lowest. That
spread, quiet most of the time with one loud passage, is what made it work.

It reads shot times as `S["id"]["voiceEnd"]` where `S = s.shots`; `s.voice_end("id")` is the same
thing. It is kept exactly as it was written for the film, because the toolkit is checked by
rebuilding that film's mix and comparing it sample for sample: `python SK/scripts/rebuild_lamp.py`.
The film's own narration is kept in `examples/the-lamp/original/` for that purpose, since running
`voice.py` on the lamp script would give a new, slightly different reading.
