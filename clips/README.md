# Clips

Turns one long, funny or exciting, viral video into two or three upright clips of a little over a minute, for TikTok and YouTube Shorts. The button on the user's page "Clip-Buzzer" starts a Claude session that follows this file from top to bottom. Claude is the cutter: `clip.py` finds, measures and renders, Claude watches and decides.

Nobody watches the run, so ask nothing. The user reads German. Write notes on the page in short, plain German.

## Rules that never bend

- Use only films that `clip.py find` lists and `clip.py fetch` gets. They are free to reuse (CC BY) and come from the makers' own server. Never download from YouTube, never use a creator's video without a licence or their written permission. A Short over one minute with a copyright claim is blocked by YouTube, and strikes cost the user the channel.
- Always keep the credit in the picture and in the caption. CC BY asks for the makers, the licence and a note that the film was edited.
- The audience is children. Leave out blood, death, weapons aimed at people, nudity and swearing, even when the film has them. If a film has no other good scenes, take the next one.
- Keep the original language and sound. No voice-over, no dubbing. Text on screen is in the film's language, English when nobody speaks.
- Invent no numbers, quotes or story. Views come from `find`.

## Setup

```bash
python3 -m venv --system-site-packages /tmp/clips-venv
/tmp/clips-venv/bin/pip -q install yt-dlp opencv-python-headless faster-whisper
```

Run everything below with `/tmp/clips-venv/bin/python clips/clip.py`, and keep films and results outside the repository, in one new folder per film.

## Steps

After each step, write to the document `state/run` of the page (`db_write`, op `merge`, with `ifVersion`): `step` (`search`, `fetch`, `scenes`, `cut`, `done` or `error`), `note` (one German sentence) and `updatedAt` (the real time from `date -u +%Y-%m-%dT%H:%M:%SZ`, never a guess: the page calls a run stuck when it is too old). If something fails for good, write `error` with a note that says what the user can do.

1. **search**: `find`. Read the `videos` collection of the page first and leave out films it already has. Take the most viewed film that is funny or exciting for children and has enough story for two or three parts. When none is left, take the one cut longest ago and tell a different story from it: other scenes, other hooks, a new document name (`<film>-b-<part>`).
2. **fetch**: `fetch "TITLE" DIR`. Use the plain film title. It prints where the film lands: `DIR/source.mp4`, or `.mkv` or `.mov`.
3. **scenes**: `look`, then `words` if anyone speaks. A 4K film takes a few minutes, so run it in the background. Look at every contact sheet and read the lists. For the scenes you want, make a finer sheet with two frames per second, and write down each gag: when it starts, when it lands, who reacts, and where in the picture (`x`).
4. **cut**: write one plan per part, render the parts at the same time in the background, check, fix, render again.
5. **done**: upload the files with `upload_asset`, at most two per call. Then write one document per part to `videos/<film>-<part>`: `run` (same for all parts), `film`, `why` (views, in German), `part` (number), `title`, `url` (from the upload), `caption`, `createdAt`. Last, set `state/run` to `done`.

The caption has a hook line, three to five hashtags, and the credit, for example:
`Film: Big Buck Bunny, (c) Blender Foundation, CC BY 3.0, peach.blender.org (edited)`

## How to cut

1. **Second 0 is the best moment.** Open with one to two seconds of the biggest gag of this part, stop just before it lands, then jump back to the start of the story. No logo, no titles, no slow opening shot.
2. **One small story per part**: someone wants something, it goes wrong, it gets worse, payoff. Cut everything that is not needed to follow it.
3. **Something changes every one to three seconds**: a cut, a punch-in, a pan, a text. Stay longer only while tension rises.
4. **Show the joke twice at most**: real speed, then slow motion or a freeze with a text. Never explain it.
5. **Land the sound on the frame** where the gag lands, with `hit` for the shake. One effect per gag, silence before the biggest one. If the film already has a strong sound there, add none.
6. **Text is rare and big**: two to five words, a reaction or a question, never a description of the picture. Off the face.
7. **Follow the face.** Upright shows only a third of the film. Set `x` for each clip from the contact sheet, and `[from, to]` to pan. When two characters matter, use a `zoom` below 1 or cut between them.
8. **End parts 1 and 2 on a question**: cut at the highest tension, with `PART 2 NEXT`. End the last part so that it runs into its own first frame.
9. Keep the film's own music running over punch-ins (split one stretch into clips that follow on from each other). Jump only where the picture jumps too.

## The plan

```json
{
  "source": "source.mp4",
  "part": "PART 1/3",
  "hook": "HE PICKED THE WRONG BUNNY",
  "credit": "Big Buck Bunny (c) Blender Foundation, CC BY 3.0",
  "clips": [
    {"from": 61.0, "to": 62.4, "x": 0.4, "zoom": [1, 1.3], "sfx": ["whoosh"]},
    {"from": 62.4, "to": 62.9, "speed": 0.4, "x": [0.4, 0.55], "hit": true, "sfx": ["bonk"], "text": "OUCH"},
    {"from": 62.9, "speed": 0, "hold": 0.9, "grey": true, "sfx": ["scratch"]}
  ]
}
```

| Field | Meaning |
|---|---|
| `from`, `to` | seconds in the film |
| `speed` | 1 is normal, 0.4 slow motion, 0 a freeze that lasts `hold` seconds |
| `x`, `y`, `zoom` | what the picture centres on, 0 to 1, and how close; a pair moves from the first to the second |
| `text`, `text_y` | big text, and its height (0.68 unless set); the same text on neighbouring clips stays up |
| `sfx` | `boing` `bonk` `boom` `ding` `drumroll` `fail` `impact` `pop` `riser` `scratch` `shimmer` `slidedown` `slideup` `whoosh`; `riser` and `drumroll` end where the clip starts |
| `hit`, `grey` | shake and flash; black and white |
| `volume` | loudness of the film in this clip, 1 unless set |
| `music` (whole plan) | `spannung`, only for films without music of their own |

A part lasts 61 to 90 seconds.

## Check before upload

Make a contact sheet of each finished part, one frame per second, and look at it. Every point must hold: the subject is in the picture and not cut off, texts are readable and off the faces, no part of a cut-away scene flashes up, the first frame makes you stop, the end makes you want the next part. Fix and render again until it does. `render` refuses a clip that starts or ends just beside a cut of the film, but it misses cuts between two similar shots, so look at the first and last picture of each clip yourself.
