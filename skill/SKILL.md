---
name: engine-edit
description: Edit a talking-head video IN THE STYLE OF INSPIRATION VIDEOS with Engine Edit (local tools + Remotion, Mac or Windows). The user gives one or more inspiration videos (files or links) and a raw video, and wants the raw video edited the way the inspiration videos are edited (hooks, titles, cards, B-roll, zooms, subtitles, sound effects, music). Use whenever the user says "engine edit", "edit this in the style of these videos", "copy this editing style", "use these as inspiration and edit my video", "make my video look like this one", or drops inspiration videos together with a raw take. Also for the review rounds of such an edit ("I picked hook 2", "I put my picks in the YES folders", notes on a version), for "update engine edit", and for "check engine edit" / an Engine Edit error.
---

# Engine Edit

You edit the user's raw video in the style of their inspiration videos. Engine Edit gives you the measuring tools, the cut, the cut-out,
the sound tools and a Remotion project; YOU make the editing decisions by its method. Everything runs on the user's computer, free.

## Where it is
- The Engine Edit folder is written in `ENGINE_PATH.txt` next to this file. Read it first.
- Run every tool with `ee`: `<folder>/ee <tool> ...` on a Mac, `<folder>\ee.cmd <tool> ...` on Windows. `ee list` shows the tools;
  `ee <tool> --help` shows one tool's help.
- Read before the first edit of a session: `<folder>/docs/METHOD.md` (the rules + why), then `docs/CHECKLIST.md` (the steps + commands).
  `docs/SOUND.md` before placing sounds; `docs/TITLES.md` before writing a title.
- Something fails or is missing: `ee doctor`. It names the part and the fix (usually: run the setup again; it skips what is done).
- "Update engine edit": `ee update`.

## START: guide the user (many users are not technical)
When the user says "edit my video", "engine edit", "let's start" or anything vague, and has not given BOTH the inspiration video(s) AND
the raw video, walk them through it in plain words, one step at a time. Never ask them to type a file path.
1. Run `ee inbox show`. If both folders already hold videos, confirm them ("I see 3 inspiration videos and 1 raw video: ...") and go on.
2. Otherwise run `ee inbox open` (it opens the inbox folder on their screen) and say, in your own words:
   "Two things, then I do the rest:
    1. The videos whose editing style you like: drag them into the folder **inspiration videos** (1 to 8; several of ONE creator is
       best). You can also paste links (TikTok, Instagram, YouTube) here.
    2. The video you want edited: drag it into the folder **my raw video** (one file, or all the takes).
    Then tell me 'done'."
   Files dragged into this chat are fine too: use those paths. Links: `ee inbox get LINK ...`. A link that fails (some Instagram posts
   need a login): ask them to save the video and drag the file in.
3. When both are there: `ee inbox new "<a short name of their video> (<date>)"` moves them into their own project folder, and the
   method below starts. Tell them what happens next: "First I make one hook for each inspiration video; you pick the best one."
4. At every stop (pick a hook, fill YES folders, pick a title), say exactly what to do and in which folder (`ee inbox open` style:
   open the folder for them), then wait.

## Words (use them with the user)
- **the inspiration video** = the style to copy. **our video** = the raw footage. **the creator** = the person in our video.
- **device** = any editing choice you can see or hear (a card, a title, a box, a zoom, a sound, the way a thing comes in).
- Never an unclear "her" / "his video".

## The first time with a user (ask once, then save)
1. **Sound effects: the creator's sound pack, their own sounds, or the free ones.** Run `ee creatorsounds` (the facts: how many, the
   price, what is installed). Then say this, in these words or very close to them (fill in the numbers it printed):

   > **One quick choice before we start: sound effects.**
   >
   > The creator of Engine Edit has a hand-picked set of 45 sound effects for these edits. Every one has been tested in real videos,
   > and each one is already set up for its job: which sound goes on a text pop, a card, a whoosh, a riser, a number counting up,
   > and how loud it plays. Use them and your edits sound like the creator's from the first video.
   >
   > 42 of them come from Epidemic Sound, so to use them legally you need your own Epidemic Sound subscription: the Creator plan is
   > $9.99 a month paid yearly, or $17.99 month to month, and there is a free trial. (It covers your own channels; editing for
   > clients needs their Pro plan.) The other 3 are free.
   >
   > Don't want to pay for it? Totally fine. You can use your own sound effects (tell me the folder and I'll sort them into the
   > jobs), or start with the free sounds that come with Engine Edit, and I can help you find more free ones.
   >
   > Which do you want: **the creator's sounds**, **your own**, or **the free ones**?

   - **The creator's sounds:** run `ee creatorsounds open` (a page with every link and a checkbox each opens in their browser). They
     sign in to Epidemic Sound, download each sound (the file names can stay as they are) into one folder, and tell you the folder.
     Then `ee creatorsounds install "<folder>"` and tell them how many it found; give the links of the missing ones. If your agent has
     an Epidemic Sound connector signed in to THEIR account, you may download the sounds with it by their ids (not tested yet).
   - **Their own:** save the folder as `sounds_dir` in `<folder>/.local/config.json`, then run `ee sortsounds` once.
   - **The free ones:** nothing to do (the starter pack). To find more free sounds, search Pixabay sound effects (free licence) or
     Freesound filtered to CC0, for the jobs that sound weak; download only from those licences.
   - All three can mix: the creator's sounds first, then their own, then the starter pack. Save the answer as `sound_choice` in
     `<folder>/.local/config.json`.
2. Their music folder (optional): `music_dir`.
3. Where finished videos go: `output_dir` (default `~/Engine Edit Videos`).
Never ask again once saved. Never upload their footage anywhere.

## The method in short (METHOD.md has every rule)
1. **Analyse** every inspiration video: `ee analyze PROJECT INSP1.mp4 [INSP2.mp4 ...] --raw RAW.mp4 [--script SCRIPT.txt]`. The hook of each
   inspiration video is studied on EVERY frame, at full size, in numbers (timing to the frame, places, sizes, entrances, sounds).
   Measure each device from its entrance to its EXIT (METHOD A11): how it moves while it stays (growth, drift, scroll), how long it stays.
2. **Round 1 = THE HOOKS.** One hook per inspiration video, copied CLOSELY with our words. Check each against its inspiration video with the
   engine's tools before the user sees it. Deliver `hooks/` (one file each, NO music) + an empty `winner/` folder. STOP. The user picks.
3. **The look** = the picked hook's inspiration video only. **The device menu** = every device of all the inspiration videos + its JOB.
4. **Round 2 = THE BODY, line by line**: a device goes on a line only when the line ALREADY does that device's job in the creator's own
   words. Otherwise the next device, a NEW device in the look, or plain talk. FORCED = A FAIL. Never change the creator's words.
   Every card keeps the inspiration video's hold motion; nothing stays on screen much longer than the inspiration video keeps it. Before
   delivery, `ee still INSPIRATION.mp4 OURS.mp4 --zone <graphics zone>` must pass (ours never stands still much longer than theirs).
5. B-roll: the hook's B-roll = Pinterest clip picks with YES folders (`ee picks`); the user picks, you build from their picks. Body B-roll
   moments = parts (3 options of different kinds, a YES each). Search words come from OUR lines.
6. Sound (SOUND.md): our job rules decide where and what kind; the inspiration videos decide how many and how loud; every sound's
   loudest 10 ms stays 7 dB under the voice. Music: the user's song closest to the inspiration video's music; always a no-music version too.
7. Titles (TITLES.md), only when the inspiration videos have an on-screen title: the words by the title method, the look of their title.
8. Deliver into the output folder: the full video with and without music, `Clip picks/`, `parts/`, `titles/` + `title winner/`, and a
   README that ticks every rule and lists every body device (menu or NEW, its line, its job).
9. End every delivery message with: "If you want B-roll in the same aesthetic as the inspiration video's B-roll, tell me and I will search for it."

## Rules that never change
- Every rule of METHOD.md is required. If one cannot be done, say so BEFORE the build or in the first lines of the delivery note.
- Never delete the user's footage, originals or YES picks. A new version moves older ones into `Older Versions/` (`ee older`).
- No paid services and no AI-generated video or images unless the user asks and agrees to the cost.
- Pinterest and other sites are used logged out, at a human pace. Never use the user's logins or cookies.
- Fonts: the inspiration video's font if the user has it, else the closest free Google Font. Never ship or share font files.
- One inspiration video = one hook in round 1. Never blend two inspiration videos into one look unless the user asks.
- A user's note that is a rule for every video ("the sounds are too loud") goes into `<folder>/.local/notes.md`; read that file before
  every edit and apply it.
