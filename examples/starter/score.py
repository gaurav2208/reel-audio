"""Starter score. Copy this folder, rewrite narration.json, then reshape this file.

Build order:
    python <skill>/scripts/voice.py <this folder>     narration, captions, timeline
    python <skill>/scripts/mix.py   <this folder>     this score -> out/mix.wav
"""
from reelaudio import SR, Score, env, fit

s = Score(__file__)
K, DUR = s.kit, s.duration

# Cue points: name the moments the sound should land on.
whisper = s.said("whisper", "Don't")          # the second voice starts
beat0, beat1 = s.start("beat"), s.end("beat")
reveal = s.said("door", "open", edge="end")   # just after the last word, so the hit never covers it

# Music: one dark bed, a little louder once the whisper arrives.
# Each span is (start, end, fade in, fade out, level).
s.bed("docu_drone", [(0, whisper, 1.2, 0.4, 0.6), (whisper, DUR, 0.4, 2.0, 0.9)], level=0.36, seed=11)

# Place: a quiet house at night is a fridge hum, not silence.
s.layer(fit(K.hum(DUR), 1.0), [(0, reveal, 0.8, 0.1, 1.0)], level=0.1)

# Events, each on the word that earns it.
s.sfx("sub_drop", 0.05, gain=0.5, seed=3)                 # opening hit under the first words
s.sfx("riser", whisper - 0.9, gain=0.25, seed=4)          # lift into the whisper
hb = K.heartbeat(reveal - whisper, 72, 118)               # pulse quickens until the reveal
s.add(hb * env(len(hb), [(0, 0.3), (len(hb) / SR, 1.0)]), whisper, level=0.8)
s.add(K.thump(44, 1.4, 0.4, 1.0), reveal, level=3.0)      # the reveal
s.sfx("sub_drop", reveal, gain=0.7, seed=9)

# Silence as punctuation: pull the music down in the wordless beat so the heartbeat is alone.
s.gate(beat0 + 0.1, beat1, 0.12, bus="music", fade=0.15)

# The beat has no speech, so the per-shot report says nothing about it. Ask.
s.listen("heartbeat in the hush", beat0 + 0.3, beat1 - 0.2)

s.render()
