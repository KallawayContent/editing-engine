# CHECKLIST: one video, step by step (with the commands)

`ee` = the Editing Engine command: `<engine folder>/ee` on a Mac, `<engine folder>\ee.cmd` on Windows (the folder is in
`skill/ENGINE_PATH.txt`). `ee <tool> --help` prints a tool's full help. PROJECT = a work folder for this video
(default: `<output_dir>/<our video name> (<date>)/work/`). Rules: `METHOD.md`, `SOUND.md`, `TITLES.md`.

## 0. Before anything
- [ ] `ee doctor --quick` passes (if not: run the setup again; it fixes what is missing).
- [ ] You know: the inspiration video(s), our raw video, a script if the user has one, the user's sound folder and music folder (ask once;
      write them as `sounds_dir` / `music_dir` in `.local/config.json`), and whether the user wants titles.
- [ ] A sound folder that is new or changed: `ee sortsounds "<folder>"` (one time).
- [ ] The first time with a user: the introduction and the mode (edit / feedback; feedback = FEEDBACK.md, not this checklist), the sound
      choice (edit mode), then the optional visual style offer (skill: "create my aesthetic"), then the comment-to-DM offer (POSTING.md;
      saved as `plug`). Every session starts with `ee trials inbox` (trial results first). A saved
      aesthetic (`aesthetic_file`, `aesthetic_assets_dir`) feeds every B-roll search (METHOD.md B9).

## 1. Analyse (one command, it runs in parallel)
- [ ] `ee analyze PROJECT INSPIRATION_1.mp4 [INSPIRATION_2.mp4 ...] --raw RAW.mp4 [--script SCRIPT.txt]`
      Out: `ref/` (r1, r2 ... = the inspiration videos; their breakdown, stems, words, picture events), `face/`, `edit/` (the cut of our video).
- [ ] Read each `ref/rea/rN/VIDEO.md` (rea-video's breakdown) and `ref/events_rN.json` (every picture event, frame by frame).
- [ ] `ee refsounds PROJECT` = a sound at each picture event; plus scan the effects stem for sounds on text events (METHOD.md P8).
- [ ] The hook window of each inspiration video, EVERY frame (METHOD.md A2): extract frames at the file's real rate, look at them at full
      size, write the device list of the hook (what appears, on which frame, where, how it enters and leaves, its sound).
- [ ] Text entrances: `ee ink trace ref/rN.mp4 --at T`. Layout: `ee layoutdiff` (after the first render). Moves: positions per frame.
- [ ] THE HOLD of every device (METHOD A11): its box per frame from the entrance to the exit (growth, drift), its content (scroll, count,
      label events), and how long it stays. Write a HOLD line next to each device's entrance; the longest appearance of each device.
- [ ] Music: the music stem's level under the voice (`ee levels bed ref/rea/rN/stems T0 T1`) and the closest song in the user's music
      folder (`ee music ref/rea/rN/stems/music.wav T0 T1 - PROJECT/music_rN.json`).
- [ ] Write `MENU.md` (every device of every inspiration video + its JOB + its measurements) and, when titles apply, the title's look.

## 2. The cut of our video
- [ ] Check `edit/cut/checks.json` (no cut inside a word, no long pause, every edge on a frame). Fix with `CUT_ARGS` and run `ee cut` again.
- [ ] Listen to the start: the video starts on the creator's first sound (never an inhale).
- [ ] Faces of the cut: `ee faces edit/cut/rough_cut.mp4 PROJECT/face/cut_faces.json`.

## 3. Round 1: THE HOOKS (one per inspiration video)
- [ ] `ee newproject PROJECT --video PROJECT/edit/cut/rough_cut.mp4` (a Remotion project; the cut is public/v/cut.mp4).
- [ ] For each inspiration video: a plan (`public/plan_hookN.json`) and the devices it needs (src/devices/), copied CLOSELY from its hook:
      the same frames, places, sizes, entrances; our words. Zooms: `ee zoom --faces ... --find-cuts --pattern ... --out ...`.
      A device behind the head: `ee matte` for the cut-out WebM (check the matte on every frame that uses it).
- [ ] Sounds (SOUND.md): one job per event, the density + level of the inspiration hook, under the ceiling. Write MIX.json, run `ee mix`.
- [ ] Render: `ee render PROJECT/remotion hookN --plan public/plan_hookN.json --frames 0-<hook end> --mixes <mix dir>` (NO music on hooks).
- [ ] CHECK each hook against its inspiration video BEFORE the user sees it:
      `ee events pair ref/rN.mp4 renders/hookN_nomusic.mp4 --to <hook end + 1 s>` (every MISSING / LATE / EARLY / EXTRA fixed or named),
      `ee ink pair ...`, `ee layoutdiff ...`, `ee qc renders/hookN_nomusic.mp4`. Look at the first 6 s side by side at full size.
- [ ] Deliver: `<output>/<video> (<date>)/hooks/` (one file per hook) + an EMPTY `winner/` folder + a short README. STOP: the user picks
      ONE hook, or their TOP 3 (favourite first) to test as Instagram trial reels (TRIALS.md). Ask it that way.

## 4. Round 2: THE FULL VIDEO (from the picked hook)
- [ ] The look = the picked hook's inspiration video (METHOD.md P3).
- [ ] Line by line (P5): does the line fit a menu device? Build it in the look, or a NEW device from the look's parts, or plain talk.
- [ ] The count close to the inspiration video's devices per minute (P6); never forced.
- [ ] Hook B-roll: `ee picks --root "<delivery>/Clip picks" "<video>" "hook|TERM" "hook|TERM" ...` (3-5 vibe searches from OUR words).
- [ ] Body B-roll moments: parts with 3 options of different kinds (a built card, a real page or clip, a Pinterest clip), each with a YES.
- [ ] Titles (when the inspiration video has one): 6-10 options on the picked hook in `titles/` + an empty `title winner/` (TITLES.md).
- [ ] Music: the closest song from the user's folder, at the measured bed level. Mix: `ee mix` (two mixes: with and without music).
- [ ] Render the full video, then QC: `ee qc` (safe zones, text on text, faces covered, sounds, loudness), `ee events pair` on the hook,
      `ee still ref/rN.mp4 renders/full.mp4 --zone <graphics zone>` (FAIL = ours stands still much longer than the inspiration video).
- [ ] Deliver: the full video with music + without music, `Clip picks/`, `parts/` (`ee parts`), `titles/` + `title winner/`, README.md
      (every rule ticked; every body device: menu or NEW, its line, its job). `ee older "<delivery>"` moves older versions away.
- [ ] End the message with the B-roll offer (METHOD.md B7). The user picked ONE hook: offer trial reels once (TRIALS.md).

## 5. After the user's picks
- [ ] Hook versions from the user's YES picks only (the hook's look; the title from `title winner/`).
- [ ] Their notes become the next version (v2, v3 ...). A note that is a rule for every video ("our sounds are too loud") goes into
      `.local/notes.md` and is applied to every later video of this user.

## 6. Trial reels (when the user picked their top 3, or said yes to the offer; TRIALS.md has every rule)
- [ ] The versions: top 3 hooks + ONE body built once (the look of hook 1), or one hook + 2 versions with ONE visible change each.
- [ ] Every version: `ee qc`, `ee events pair` on its hook, `ee still`, and the join at full size (1 s before and after the cut).
- [ ] Deliver into `<delivery>/trials/` (`1 <name>.mp4`, `2 ...`, `3 ...` + a README with each version's ONE change), then
      `ee trials new "<delivery>" <files> --change "hook: ..." --change "title: ..." ...`. STOP: the user watches every version.
- [ ] On "post them": Zernio connected (once; TRIALS.md), the winner choice asked once (`trial_winner`; `ee trials key`), a new
      caption per version (+ a final caption each in "auto" mode), the plug question when a `plug` is saved,
      `ee trials schedule --count N --start "<about midday>"` (one day), upload + `create_post` with
      `platformOptions: { trialParams: { graduationStrategy: "MANUAL" } }`; the post ids + times into `trials.json`; then
      `ee trials watch "<delivery>/trials/trials.json"` (the 24-hour check).
- [ ] Feedback mode: the same trial steps for the versions their editor made (FEEDBACK.md); `ee qc` on each first.
- [ ] The 24-hour check runs by itself (TRIALS.md "The 24-hour check"). Its result waits in `ee trials inbox`: tell the user first
      at the next session; post their pick as a normal reel, or they tap "Share to everyone" within 48 h. `--log` it.
