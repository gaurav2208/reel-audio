# Narration guide

Everything `narration.json` can do, and how to make a synthetic voice sound like a storyteller.

## Fields

Top level:

| Field | Meaning | Default |
| --- | --- | --- |
| `voice` | voice for every line unless a shot or line overrides it | `en-US-AndrewNeural`; `hi-IN-MadhurNeural` when the script is in Devanagari |
| `rate` | speaking speed, as a signed percentage string | `"+0%"` |
| `pitch` | pitch shift, as a signed Hz string | `"+0Hz"` |
| `fps` | cuts are snapped to this frame rate | 30 |
| `caption_words` | most words in one caption phrase | 5 |
| `shots` | the list of shots, in order | required |

Each shot needs a unique `id` and one of:

- `"text"`: one spoken line
- `"lines"`: several lines, each `{ "text", "say"?, "voice"?, "rate"?, "pitch"?, "gap"? }`, where `gap` is the
  pause before that line (0.3 s by default after the first)
- `"duration"` alone: a silent beat of that many seconds, for a moment the picture carries

Plus `lead` (silence before the words, default 0.5) and `tail` (silence after, default 0.8). A shot
may also set its own `voice`, `rate` and `pitch`.

## The storyteller setting

The reel this came from used `en-US-AndrewNeural` at `rate "-9%"`, `pitch "-3Hz"`. Slowing a voice a
little and dropping it slightly is what turns "reading aloud" into "telling". For a narrator stay
within about -15% to +5% and -8Hz to +4Hz; beyond that the voice starts to sound processed. A
character line that is meant to sound unnatural (a whisper, a ghost, a countdown) can go further:
the starter example slows its second voice to -18%.

Pacing lives in the pauses, not the speed:

- `tail` 0.6 to 0.8 after an ordinary line, 1.0 to 1.3 after a line that should land
- `lead` 0.8 to 0.9 on the shot after a shock or a scene change
- a long `tail` (3 to 5 s) on the last shot, so the ending can ring out under music
- `...` inside a sentence makes the voice hesitate; a full stop ends the thought

Each line is spoken on its own, so the voice gives every shot a fresh start. That suits short
punchy shots. A sentence split across two shots will not flow, so keep a sentence in one shot.

To set the pause between two sentences inside one shot, write them as two `lines` with no `voice`
and a `gap`: `"lines": [{ "text": "I unplugged it." }, { "text": "It still played.", "gap": 1.5 }]`.
The same voice speaks both, and the silence between them is exactly what you asked for. That gap is
also where a sound effect can be heard clearly.

## Choosing a voice

List what is available for a language or region:

```
python SK/scripts/voice.py --voices en-US
python SK/scripts/voice.py --voices hi
```

Voices tried with this toolkit:

| Voice | Notes |
| --- | --- |
| `en-US-AndrewNeural` | male, warm; the narrator of the original reel. The user's choice for English |
| `en-US-AvaNeural` | female; used as a second character, slowed to -18% for a whisper-like line |
| `en-US-AndrewMultilingualNeural`, `en-US-BrianMultilingualNeural`, `en-US-AvaMultilingualNeural` | American voices that can read Hindi. **Rejected for Hindi**: the user said Andrew sounds like a foreigner speaking Hindi |
| `hi-IN-MadhurNeural` | native Hindi, male. **The user's choice for Hindi**, but only when directed line by line (see Hindi below) |
| `hi-IN-SwaraNeural` | native Hindi, female; the only one. Not yet judged by the user |
| `ur-IN-SalmanNeural`, `mr-IN-ManoharNeural`, `gu-IN-NiranjanNeural`, `en-IN-PrabhatNeural` | Indian men from other languages who can be made to speak Hindi. Heard by the user in a comparison, not chosen |

Others that exist but were not tried here: `en-US-BrianNeural`, `en-US-ChristopherNeural`,
`en-US-EmmaNeural`, `en-US-JennyNeural`, `en-GB-OliverNeural`, `en-GB-HollieNeural`,
`en-IN-PrabhatNeural`, `en-IN-NeerjaNeural`. The names ending `MultilingualNeural` can read more
than one language. Voice names change over time, so list before assuming.

The list gives only name, gender and region, not age or character. For an older or heavier
character slow the voice (-10% to -18%) and lower it (-4Hz to -8Hz); for a younger one do the
opposite. When trying a new voice, build one short shot first and let the user hear it before
writing the whole script around it. If nobody is there to ask, choose by gender and region, shape it
with rate and pitch, and tell the user the voice was a guess and how to swap it (one field).

## Characters

Give each character a voice and keep it for the whole video:

```json
{ "id": "kitchen", "lines": [
    { "text": "She put down the cup." },
    { "text": "You're late.", "voice": "en-US-AvaNeural", "gap": 0.5 },
    { "text": "I know.", "gap": 0.4 } ] }
```

Lines without a `voice` fall back to the shot's, then the narrator's. To separate two characters
that share one voice, shift `pitch` by 4 to 8 Hz and `rate` by a few percent. Captions break between
speakers.

## Hindi and other languages

**Hindi narrator: `hi-IN-MadhurNeural`, directed line by line.** This is the user's choice, made
by ear from five Indian voices. The history matters, because the same voice failed first: read as
one long line at one speed, it sounded to them like "bas text padh raha hai" (only reading text).
The American multilingual voices were rejected outright ("koi angrez hindi bol raha hai": a
foreigner speaking Hindi). What they approved is Madhur with every line given its own speed, pitch
and pause, as an actor would:

| Kind of line | `rate` | `pitch` | `gap` before it |
| --- | --- | --- | --- |
| setting the scene | `-9%` | `-2Hz` | first line |
| a quiet, heavy line ("मैं अकेला था...") | `-14%` | `-4Hz` | 0.55 |
| the turn ("और तभी...") | `-5%` | `-1Hz` | 0.5 |
| a question, or words someone says | `+0%` | `+1Hz` | 0.75 |
| the last, low line ("कोई जवाब नहीं आया।") | `-15%` | `-5Hz` | 1.05 |

So for Hindi:

- write short `lines`, never one long `text`, and give each a `rate`, `pitch` and `gap` in the
  spirit of the table; `examples/hindi/narration.json` is the exact sample the user chose
- write spoken Hindi, not written Hindi: the words people use aloud ("मैं बोला", not "मैंने कहा कि")
- for a woman's voice use `hi-IN-SwaraNeural`, the only native Hindi one, directed the same way;
  the user has not judged it, so say so

```json
{ "id": "raat", "lines": [
    { "text": "उस रात, बारिश रुक ही नहीं रही थी।", "rate": "-9%", "pitch": "-2Hz" },
    { "text": "मैं अकेला था...", "rate": "-14%", "pitch": "-4Hz", "gap": 0.55 },
    { "text": "और तभी, दरवाज़े पर किसी ने दस्तक दी।", "rate": "-5%", "pitch": "-1Hz", "gap": 0.5 },
    { "text": "मैं बोला, कौन है?", "rate": "+0%", "pitch": "+1Hz", "gap": 0.75 } ] }
```

Other Indian voices can speak Hindi if the line is given to them in a script they read. Keep the
Devanagari in `text` (captions use it) and put the respelling in `say`, with the same number of
words:

| Voice | Give it | Notes |
| --- | --- | --- |
| `ur-IN-SalmanNeural` (m), `ur-IN-GulNeural` (f) | the line in Urdu script | spoken Urdu and Hindi are the same everyday language; "मैंने" is two words in Urdu, so reword to keep the counts equal |
| `mr-IN-ManoharNeural` (m), `mr-IN-AarohiNeural` (f) | Devanagari as it is, no `say` | reads Hindi with a Marathi accent |
| `gu-IN-NiranjanNeural` (m), `gu-IN-DhwaniNeural` (f) | Gujarati script: add 0x180 to each Devanagari code point, and turn `।` into `.` | Gujarati accent |
| `en-IN-PrabhatNeural` (m) | Roman letters spelled for an English reader ("rukk hee naheen") | Indian English voice; pronunciation is hit and miss |

The user heard the four men in a comparison and preferred Madhur, so these are a fallback, not a
recommendation. The `en-IN`, `ur-IN` and `gu-IN` voices return no audio at all for Devanagari.

If no free voice is good enough, use a recorded or externally generated voice: each line takes an
`audio` file (see "A recorded voice" below), and the music, effects and captions work the same.

The speech service drops requests now and then ("closed the connection before sending any audio").
`voice.py` retries six times; if it still fails, wait a minute and run it again: finished lines are
cached, so only the missing one is requested.

Write the text in the language's own script (Devanagari for Hindi). Word timings and captions work
the same; the Devanagari full stop is understood. When burning captions, pass a font that has the
script: `--font "Nirmala UI"` on Windows.

Roman-script Hinglish read by a Hindi or English voice has not been tried here. If the user wants
it, build one line and let them judge the pronunciation before going further.

## A recorded voice

To use the user's own recording, or audio from another speech tool, for a line:

```json
{ "id": "hook", "audio": "recordings/hook.wav", "text": "The words that are spoken, for the captions." }
```

The file's silence is trimmed and it is placed like any other line. Its word times are estimated by
spreading the words across the clip by length, so captions stay close but `s.said(...)` cues on such
a line are approximate. Check them against the audio, or cue from `s.voice_start` and
`s.voice_end` instead.

## When a word is said wrong

The voice reads what is written. Fixes, in order of preference:

- spell numbers, times and abbreviations out, in the script itself: "two seventeen" for 2:17,
  "nineteen eighty four", "doctor". Captions then show the words. A written "2:17" is one token on
  the page and two or three spoken words, so `say` cannot bridge it
- add `"say"` beside `"text"` with the word respelled the way it sounds. The voice reads `say`, the
  captions show `text`. Keep the same number of words in both:
  `{ "text": "Dr. Nguyen called.", "say": "Doctor Win called." }`
- add or remove a comma to move a pause

Three dots in the script appear as a single `…` in captions and in the timeline.

Word-level cues rely on the script and the spoken words matching one-to-one. Odd punctuation
standing alone (a dash with spaces round it, a lone ellipsis) can throw that off; when it does, the
captions still appear but lose their punctuation. Attach such marks to a word.

## Changing things later

Synthesised lines are cached in `out/.tts_cache`, keyed by text, voice, rate and pitch. Changing a
pause re-requests nothing. Changing one line re-requests that line only, and every later shot moves
by the difference, which is why a score should take its times from the timeline and never from
typed numbers. `--no-cache` forces every line to be requested again.
