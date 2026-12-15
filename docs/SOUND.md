# SOUND: where sound effects go, which kind, how many, how loud

## The flow (the default)

1. **OUR FLOW decides WHERE and WHAT KIND.** Each event of our video (a card comes in, a word appears, a big word lands, a move, typing,
   a counter, a full-screen B-roll, a build into the reveal) gets ONE job from `engine/sound/jobs.json` ("event_to_job"). The job rules
   below decide the kind. The FILE = one of that job's files (the user's sorted library first, else the starter pack), varied.
2. **THE INSPIRATION VIDEOS decide only HOW MANY and HOW LOUD**: sounds per 10 s (the hook and the body measured apart) and their median
   level under the voice. Measure them: `ee analyze` (stems), then `ee refsounds <project>` and `ee levels ref ...`.
   - Our flow gives MORE events than that density -> keep by priority: the frame-0 sound; big moments (a full-screen B-roll, a big word,
     the riser into the reveal); cards and pictures; text.
   - FEWER -> fine. Never put a sound on an event with no job.
3. **THE CEILING (every video)**: each sound's loudest 10 ms sits at least **7 dB under the voice** (`levels.SFX_LOUD10_DB`,
   `levels.sfx_rel()`; `ee mix` applies it). Sounds copied at the inspiration video's own level often play too loud on a phone speaker.
4. **The inspiration video's own sounds are extras**: copy one at its moment only when the user asks ("copy the inspiration video's
   sounds" = THE COPY WAY: the inspiration video decides each moment, the job and the level; the library decides the file).
5. **One take per sound.** Many sound files hold several takes (a shutter file with 4 clicks): cut ONE.
6. **Measure on the render**, never trust the plan: `ee qc` compares the mix with a no-sound render.

## The job rules

1. Text appears -> a gentle shutter (`text_appears`), one per word or line that gets a sound. Sparingly, and not on the hook words.
2. A picture or a card appears -> a click or a tap (`abrupt_change`). Not a whoosh.
3. A whoosh is for MOTION only (a slide, a zoom, a thing that travels or rises).
4. A slow slide -> a deep whoosh: starts 2 frames after the move, about 0.6 s, about 3 dB under the creator's loud syllables.
5. Text typed letter by letter -> a keyboard sound, cut to the typing time. Typed text on screen ALWAYS gets the typing sound.
6. Many pictures at once -> ONE click.
7. A full-screen B-roll -> the camera shutter (`big_appears`). The flash sound (`flash_cut`) only when the screen really flashes white,
   never in the hook.
8. Frame 0 -> one sound at most. Nothing for each thing that is simply there on frame 0.
9. Varied: never the same sound as either of the last two. Exception: two emphasised words of EQUAL weight back to back get the SAME sound.
10. No sound on subtitles, on what is already on screen at frame 0, or on exits.
11. Big words: never more than 2-3 sounds in a row (5-6 in a row = nothing stands out).
12. A riser PEAKS ON the word it builds to (as the creator says it), never after it. One riser into the reveal line; never two risers close together.
13. A flicker sound goes on-off at least twice, like the text, and stops when the word is fully back. A single click is a click, not a flicker.
14. A hit never sits on top of another sound and does not come right after it.
15. A counter's or a bar's sound stops when the number or the last bar visibly stops (an 80 ms fade).
16. A long animation gets a sound as long as the animation.
17. Hook emphasis clicks may be a little louder than body clicks (about +2 dB), still under the ceiling.
18. A long video: busier in the first ~10 s, fewer sounds in the slower teaching part.
19. No pops (they sound cheap in this style).

## The files

- **The starter pack** (`assets/sounds/`, public domain): basic sounds for every job, so the engine works out of the box.
- **The creator's sound pack** (optional, `docs/CREATOR_SOUNDS.md`): the 45 sounds the creator of Editing Engine uses, tested and set up
  for their jobs (42 from Epidemic Sound, a paid subscription; 3 free). The user downloads them with their own account; then
  `ee creatorsounds install "<folder>"` puts them FIRST in each job. A sound with `start_s`/`end_s` in `.local/sound_jobs.json`
  plays only that part (one take of a file with many takes): copy both into the sound in MIX.json. Read its `for` note: it says
  which event the creator uses it on (a money sound on a money moment).
- **The user's own library** (better than the starter pack): the user says "use my sound effects folder <path>"; run `ee sortsounds "<path>"` once. It hears
  every file with two CLAP audio models, sorts them into the jobs, and writes `.local/sound_jobs.json`. The user can reorder it, remove
  files, or give a favourite `"weight": 3` (used most). Listen to the first file of each job before the first edit.
- Never put a sound file in the repository unless its licence allows anyone to share it (CC0 / public domain). Sound sites' licences
  (Epidemic Sound, Artlist, most stock sites) let you use a sound in your own videos, not share the file.

## Music

- The inspiration video's music level under the voice is measured on its stems (`ee levels bed <stems> T0 T1`). A quiet bed is easy to miss:
  listen to the music stem.
- The song: the user's music folder (config "music_dir"), ranked by `ee music <music stem> T0 T1 <folder> out.json` (CLAP, closest first).
- Always deliver a version with music AND one without. Hooks in round 1 have no music.
- Loudness like the inspiration videos (about -14 LUFS); `ee mix` does it.
