# FEEDBACK: give feedback on the user's video and recommend changes

In feedback mode the user edits their own videos, or has an editor. You do not build the edit. You measure the user's video and the
inspiration videos with the same tools as an edit, and write an EDIT BRIEF: feedback on what their video does now, and a short list of
recommended changes, each with time codes, measured numbers and pictures, that an editor can follow without guessing. Then you can test
the versions as Instagram trial reels.

The user can say "can you just do it?" at any time: that is edit mode (SKILL.md). Say yes, and say what you need (their raw footage; with
only the finished video, you rebuild only the opening: TRIALS.md "Versions from a finished video").

## Inputs
- **Their video**: a draft or the finished cut (the inbox folder "my raw video", a file, or a link). It must not be posted yet if it
  goes into a trial test as version 1.
- **The inspiration videos**: the videos whose results they want. Their own links or files (3-8 of one creator is best), or, when
  Sandcastles is connected to their agent, the top outliers of their niche: offer it. Use only Sandcastles' search (free); never spend
  analysis credits without the user's yes. Download with `ee inbox get LINK ...`.

## Analyse both sides the same way
1. One command: `ee analyze PROJECT INSP1.mp4 [INSP2.mp4 ...] THEIRS.mp4`. Give their video LAST: it gets the same breakdown as an
   inspiration video (`ref/NAMES.txt` says which rN is theirs). No `--raw`: nothing is cut.
2. The hook window of every video, on EVERY frame (METHOD.md A2), theirs too: each device, its entrance and exit, place, size, sound.
   `ee events` (cuts and picture events), `ee ink` (how each text comes in), `ee refsounds` (a sound on each event). When B-roll is cut
   to the music, write the cut times next to the beat times of the music stem.
3. The facts of each video: the first spoken word (seconds), a title on frame 0 or not, the length, the number of cuts in the first
   3 s, music in the first 3 s or not.
4. Compare: for each device of the inspiration hooks, does their video have it, and at the same time and size?

## The brief: what goes in
- **Feedback first:** what their first 3 seconds do now, in plain facts (the first word at 1.4 s, no title, 1 cut), and what works
  already (keep it).
- **At most 5 recommended changes, ranked, the first 3 seconds first:**
  1. The changes with outside evidence: start on speech (cut the silence or breath before the first word); a title on frame 0 (by
     TITLES.md, never the big reveal); a length near the length of the niche's top videos.
  2. A device that 2 or more inspiration videos share in their hook (a pattern), before a device of only one video.
  3. Other devices of the inspiration hooks, only where their words already do that device's job (METHOD.md P5: never forced).
- **Each change, in words an editor can follow without our tools:**
  - WHAT: "Cut B-roll on the beat for the first 1.5 s: 4 clips, one per beat."
  - WHERE: the time codes in THEIR video ("0:00.0-0:01.5, under the line 'I quit my job'").
  - HOW: the measured numbers: the frames per clip, the beat times, the title size as a share of the frame height and its place, the
    font (its name, or the closest free Google Font), the kind of sound and when it hits, how each thing comes in and goes out.
  - THE REFERENCE: the inspiration video and its time codes, plus a still pair in `brief/stills/` (their frame next to the inspiration
    frame at the same moment).
- **Honest wording, said once:** "The top videos do X in their first seconds" is a lead, not proof that X made them go viral. The trial
  reels test it.
- **The trial plan:** version 1 = their video as it is (or with change 1, if they prefer). Versions 2 and 3 = ONE change each, visible
  in the first 2-3 seconds (TRIALS.md). Name the change of each version.
- **B-roll suggestions:** search words from THEIR line. When the user has a saved aesthetic (`aesthetic_file`), add the look words of
  their kept style, and name clips from their assets folder that fit.

## Deliver
`<output>/<their video> (<date>)/brief/`:
- `BRIEF.md`: the changes and the trial plan, in the plain style of SKILL.md "How to talk to the user". No tool names in it: the editor
  does not have our tools.
- `stills/`: the still pairs, named by change ("change 1 their 0.0 s - inspiration 0.0 s.png").
- `inspiration hooks/`: the first ~5 s of each inspiration video as a short clip (`ee parts parts INSP.mp4 PARTS.json "<folder>"`
  with `[{"name": "hook", "start": 0, "end": 5}]`), for the editor to watch.
In the chat: the changes in one short line each, and where the brief is.

## After the brief
1. Their editor makes the versions. The user drops them in (or gives the paths).
2. Check each version: `ee qc` (safe zones, text touching text, loudness), and that each version has ONLY its one change. Tell the user
   what you found, in one line per version.
3. The user watches every version and says "post them": TRIALS.md "Post them", "Read the numbers and name the winner".
4. After the test, the next brief starts from what won (`ee trials history`).
