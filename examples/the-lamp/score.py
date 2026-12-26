"""Soundtrack for "The Lamp", the 99-second story reel this toolkit was built for.

A worked example of a full score. Things worth copying:
  - two music beds that trade places (a dark drone for the real world and the
    dread, a warm pad for the dream), instead of one bed from start to finish
  - one recurring sound that carries the story's idea (the lamp's hum)
  - a different ambience for each place: road air, cafe murmur, rain
  - hits and risers placed on the exact word that earns them
  - near-silence right after the biggest hit, so it lands

Run:  python <skill>/scripts/mix.py <this folder>
"""
import numpy as np

from reelaudio import Score, SR, env, filt, fit, tt

s = Score(__file__)
K, S, N, DUR = s.kit, s.shots, s.N, s.duration
word = s.word

# Cue points. Naming them once keeps sound and picture on the same moments.
cut = S["sidewalk"]["voiceEnd"] + 0.25          # the knockout
her0 = S["her"]["start"]
wrongB = word("wrong", 8) + 0.3                 # "...I noticed the lamp."
tInv = word("wrong", 15)                        # "Inverted."
door = S["leaves"]["start"] + 4.95
tHouse, tMy, tNone = word("epiphany", 4) - 0.12, word("epiphany", 8), word("epiphany", 16) - 0.15
red0, tHeard, tPain = S["red"]["start"], word("red", 10), word("red", 16)
flash = tPain + 0.5                             # waking up
awake0, awakeCut = S["awake"]["start"], word("awake", 8) - 0.1
grief0, edge0, five0 = S["grief"]["start"], S["edge"]["start"], S["five"]["start"]
tAnd = word("five", 5) - 0.15
tDark = S["five"]["voiceEnd"] + 2.0

# --- music beds: (start, end, fade in, fade out, level) -------------------------
s.bed("docu_drone", [
    (0, cut, 1.2, 0.02, 0.55), (S["wrong"]["start"], wrongB, 1.0, 0.3, 0.45),
    (wrongB, door, 0.3, 0.3, 0.7), (door, red0, 0.3, 0.2, 0.75),
    (red0, flash, 0.2, 0.05, 1.1), (awakeCut - 0.5, grief0, 1.5, 0.5, 0.45),
    (grief0, five0, 0.6, 1.2, 0.8), (tAnd, tDark + 0.4, 0.6, 1.6, 0.8),
], level=0.36, seed=11)
s.bed("minimal_pad", [
    (her0 + 0.2, S["wrong"]["start"] + 0.8, 1.6, 1.6, 0.9), (edge0 + 1.5, five0, 2.5, 0.3, 0.35),
    (five0 - 0.3, tAnd + 0.1, 0.5, 0.12, 1.0),
], level=0.42, seed=5)

# --- the lamp: a mains hum that is always a little too loud ---------------------
g_hum = (s.span(0, S["hook"]["end"], 0.8, 0.25, 0.5) + s.span(wrongB - 0.2, S["days"]["start"], 0.5, 0.2, 0.9)
         + s.span(S["days"]["start"], door, 0.2, 0.2, 0.55) + s.span(door, red0, 0.3, 0.1, 0.55)
         + s.span(red0, flash, 0.1, 0.03, 1.0) * s.env([(0, 1), (red0, 1), (flash, 1.7), (DUR, 1)])
         + s.span(tDark, DUR, 1.0, 0.25, 0.6))
s.layer(fit(K.hum(DUR), 1.0), g_hum, level=0.2)

# --- shot 1: hook -----------------------------------------------------------------
s.sfx("sub_drop", 0.05, gain=0.5, seed=3)
s.sfx("riser", S["hook"]["end"] - 1.6, gain=0.22, seed=4)

# --- shot 2: the road --------------------------------------------------------------
d2 = cut - S["sidewalk"]["start"]
air = fit(K.air(d2), 1.0) * env(int(d2 * SR), [(0, 0), (0.5, 1), (d2, 1)])
s.add(air, S["sidewalk"]["start"], level=0.07)
s.add(fit(K.footsteps(d2 - 0.9), 1.0), S["sidewalk"]["start"], level=0.13)
s.add(fit(K.truck(d2 - 0.2), 1.0), S["sidewalk"]["start"] + 0.2, level=0.3)
s.add(K.thump(46, 1.2, 0.3, 0.9), cut - 0.03, level=5.5)
s.sfx("sub_drop", cut - 0.02, gain=0.9, seed=9)
ring1 = K.tinnitus(her0 + 1.6 - cut)
s.add(ring1 * env(len(ring1), [(0, 0), (0.05, 1), (her0 - cut, 0.7), (her0 + 1.6 - cut, 0)]), cut, level=0.11)

# --- shots 3-5: the dream ----------------------------------------------------------
s.sfx("chime", her0 + 0.5, gain=0.3, seed=5)
cafe = K.murmur(S["her"]["end"] - her0)
s.add(fit(cafe, 1.0) * env(len(cafe), [(0, 0), (1.2, 1), (len(cafe) / SR - 0.4, 1), (len(cafe) / SR, 0)]), her0, level=0.06)
w0, w1 = S["wedding"]["start"], S["wedding"]["end"]
clap = fit(K.applause(w1 - w0), 1.0)
s.add(clap * env(len(clap), [(0, 0), (0.25, 1), (w1 - w0 - 0.5, 0.8), (w1 - w0, 0)]), w0, level=0.085)
s.sfx("whoosh", w0 - 0.2, gain=0.3, seed=6)
s.sfx("chime", w0 + 0.1, gain=0.34, seed=8)
s.sfx("whoosh", S["family"]["start"] - 0.2, gain=0.26, seed=7)
s.sfx("chime", S["family"]["start"] + 0.15, gain=0.24, seed=12)

# --- shot 6: the lamp is wrong ------------------------------------------------------
s.sfx("sub_drop", wrongB - 0.02, gain=0.75, seed=14)
s.sfx("riser", tInv - 1.7, gain=0.3, seed=15)
s.sfx("glitch", tInv + 0.05, gain=0.4, seed=16)

# --- shot 7: three days: a clock, and three heavy beats ------------------------------
d0, d1 = S["days"]["start"], S["days"]["end"]
tick_t, i = d0 + 0.1, 0
while tick_t < d1 - 0.1:
    s.sfx("click", tick_t, gain=0.11, seed=20 + i % 2, pan=0.25 if i % 2 else -0.25)
    tick_t += 0.25
    i += 1
for k in range(3):
    s.add(K.thump(58, 0.9, 0.22, 0.6), d0 + k * (d1 - d0) / 3, level=1.5)
    s.sfx("stamp", d0 + k * (d1 - d0) / 3 + 0.02, gain=0.16, seed=30 + k)

# --- shot 8: they leave --------------------------------------------------------------
s.add(fit(K.footsteps(3.6, 0.42), 1.0), S["leaves"]["start"] + 0.4, level=0.07)
s.add(K.thump(70, 0.9, 0.18, 0.5), door, level=2.2)
s.sfx("click", door + 0.02, gain=0.5, seed=41)

# --- shot 9: none of it is real --------------------------------------------------------
s.sfx("riser", tHouse - 0.2, gain=0.2, seed=50)
for k, tg in enumerate(np.linspace(tMy, tNone - 0.5, 4)):
    s.sfx("glitch", float(tg), gain=0.17, seed=51 + k, pan=(-0.5, 0.5)[k % 2])
s.sfx("sub_drop", tNone - 0.12, gain=0.55, seed=55)
s.add(K.thump(44, 1.6, 0.45, 1.0), tNone - 0.12, level=2.4)

# --- shot 10: red: everything rises to one hit -------------------------------------------
s.add(fit(K.swell(flash - red0), 1.0), red0, level=0.21)
hb = K.heartbeat(flash - red0 - 0.2, 84, 172)
s.add(hb * env(len(hb), [(0, 0.3), (flash - red0 - 0.2, 1)]), red0 + 0.2, level=0.9)
vo = filt(K.murmur(flash - tHeard + 0.6), "bandpass", [500, 3200])
s.add(fit(vo, 1.0) * env(len(vo), [(0, 0), (0.9, 1), (len(vo) / SR, 1.5)]), tHeard - 0.6, level=0.17)
for k in range(5):
    s.sfx("glitch", tHeard + 0.1 + k * (flash - tHeard) / 5, gain=0.2, seed=60 + k, pan=(-0.6, 0.6)[k % 2])
s.sfx("whoosh", flash - 0.35, gain=0.8, seed=66)
s.add(K.thump(40, 1.4, 0.4, 1.2), flash, level=5.0)

# --- shot 11: awake: ringing ears, a crowd heard through water, then clearly ----------------
ring2 = K.tinnitus(awakeCut + 1.5 - flash)
s.add(ring2 * env(len(ring2), [(0, 0), (0.04, 1), (awake0 - flash + 0.6, 0.8), (len(ring2) / SR, 0)]), flash, level=0.12)
crowd = K.murmur(S["awake"]["end"] - awake0 + 0.5)
nC = len(crowd)
muffled = filt(crowd, "lowpass", 420, 4) * 2.4
opening = np.clip((tt(nC) - 1.0) / 2.0, 0, 1)
s.add(fit(muffled * (1 - opening) + crowd * opening, 1.0) * env(nC, [(0, 0), (0.6, 1), (nC / SR - 0.6, 1), (nC / SR, 0)]),
      awake0, level=0.2)
hb2 = K.heartbeat(awakeCut + 1.5 - awake0, 124, 82)
s.add(hb2 * env(len(hb2), [(0, 1), (len(hb2) / SR, 0)]), awake0 + 0.1, level=1.5)
s.add(fit(K.air(S["awake"]["end"] - awake0), 1.0), awake0, level=0.05)

# --- shots 12-14: after ----------------------------------------------------------------------
r = K.rain(five0 - grief0 + 0.5)
s.add(fit(r, 1.0) * env(len(r), [(0, 0), (0.8, 1), (edge0 - grief0, 1), (edge0 - grief0 + 1.5, 0.45),
                                 (len(r) / SR - 0.5, 0.4), (len(r) / SR, 0)]), grief0, level=0.13)
s.sfx("chime", five0 - 0.1, gain=0.3, seed=70)
s.sfx("sub_drop", tAnd, gain=0.6, seed=71)
room = K.rain(tDark - tAnd)
s.add(fit(room, 1.0) * env(len(room), [(0, 0), (0.6, 1), (len(room) / SR - 1.2, 1), (len(room) / SR, 0)]), tAnd, level=0.05)
s.sfx("click", tDark + 0.05, gain=0.5, seed=80)

# Hard silence the instant after the knockout, held until the ringing takes over.
s.gate(cut + 0.9, her0, 0.35)

s.render()
