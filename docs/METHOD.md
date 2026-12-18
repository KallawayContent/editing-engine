# THE METHOD: how the editing engine edits a video in the style of inspiration videos

Read this before every edit. `skill/SKILL.md` is the short version; this file has the reasons.

## Words

- **The inspiration video(s)**: the videos the user gives as the style to copy. Say "the inspiration video", never "the reference" or "her video".
- **Our video**: the raw footage we edit. **The creator** = the person in our video. **The creator's line** = one spoken line of our video.
- **Device**: any editing choice you can see or hear: a picture card, a title, a definition box, a typed phrase, a handwritten word, a
  sound effect, a zoom, the way a thing comes in or leaves.
- **The look**: the fonts, colours, card shapes, entrances, exits, pace, music level and sound level of ONE inspiration video.

## Rule 0: every rule is required

No rule here, in `CHECKLIST.md`, `SOUND.md` or `TITLES.md` is skipped or shortened because it seems "close enough" or "too slow".
If a rule truly cannot be done (a tool fails, a source is blocked), tell the user BEFORE the build, or in the FIRST lines of the delivery
note. The delivery README ticks every rule: done (with its output file) or not done (why).

## The plan (two rounds)

| # | Step |
|---|---|
| P1 | **Group the inspiration videos by creator** (unless the user says otherwise). One creator = one style. 3-8 videos of one creator is best: more videos = a bigger device menu. One video works too. |
| P2 | **Round 1 = THE HOOKS.** One hook per inspiration video, copied CLOSELY: every frame of its hook (structure, devices, timing to the frame), with our words; sounds by `SOUND.md`. Deliver one file per hook, NO music, plus an empty `winner/` folder. The user drags the best hook into `winner/` (or names it), or names their TOP 3 to test as Instagram trial reels (`TRIALS.md`). Stop and wait. |
| P3 | **The look** = the picked hook's inspiration video ONLY. Every device of our body wears this look. (A body where each device kept its own inspiration video's look looked scattered.) |
| P4 | **The device menu** = every device of ALL the creator's inspiration videos, each with its JOB (what it does for the words: "labels each step of a list", "defines the key word", "shows a change from one state to another", "shows the thing that is named") and its measurements. Write it to the project as `MENU.md`. |
| P5 | **Round 2 = THE BODY, line by line.** For each of the creator's lines ask: "does this line fit this device?" It fits only when the line ALREADY does the device's job in the creator's own words. Never change, add or stretch the creator's words to make a device fit. Fits -> the device, in the look. No -> the next device of the menu. No device fits but the line has a job (a step, a new term, a number, a story moment, a contrast) -> BUILD A NEW DEVICE from the look's parts. The line has no job -> plain talk (the inspiration videos have plain talk too). |
| P6 | **The count**: close to the picked inspiration video's devices per minute (`ee events` counts them). A target, not a quota. Never put a device on a line with no job to reach the number. |
| P7 | **Sound**: see `SOUND.md` (our job rules decide where and what kind; the inspiration videos decide how many and how loud; a ceiling keeps every sound under the voice). |
| P8 | **The sound list of an inspiration video is measured**, not read from one tool: rea-video's list + `ee refsounds` (a sound at each picture event) + a scan of the effects stem. rea-video alone misses sounds, sometimes the loudest one. |
| P9 | **The delivery README** lists every device of our body: from the menu or NEW, the line it sits on, its job. The user can check each one. |
| P10 | **Titles**: only when the inspiration videos have an on-screen title that is not the spoken words. The words come from `TITLES.md`; the look is the inspiration video's title. Round 1: one title per hook. Round 2: 6-10 title options on the picked hook + an empty `title winner/` folder. |

**FORCED = A FAIL.** Examples of forcing: a definition box on a word the creator never defines; an "A -> B" change graphic on a line with
no change in the creator's words; a chart on a line that has no number.

## Analysis rules (do these on every inspiration video)

| # | Rule | Why |
|---|---|---|
| A1 | Run `ee analyze` first (rea-video breakdown + stems + words + faces + picture events). Then measure what it does not: fonts, frame-level entrances, layouts, the grade. Check its claims that change the edit. | rea-video gives a good start; it misses music beds and sounds. |
| A2 | **The hook gets the deepest pass: EVERY frame** of the whole hook (to the first body beat), at the file's real frame rate. Never every 2nd or 3rd frame. | Pictures that cut in on frame 7 were missed by a pass that read every 3rd frame. |
| A3 | A move is measured as a CURVE (position or size on every frame), never as an average speed. | An average hid a 40 % zoom that happened mostly in the first second. |
| A4 | Every element gets an entrance and an exit strip at the full frame rate (from the frame before it shows until it leaves the screen). | Entrances (a rise + fade, a flicker) are invisible on a 2-frames-a-second strip. |
| A5 | **Our render is measured with the same tools** and compared with the inspiration video before the user sees it (`ee events pair`, `ee ink pair`, `ee layoutdiff`). | A zoom that was too small and too even passed by eye. |
| A6 | Read the frame rate from the file. Never assume it. | "2997/125" is 23.976 fps, not 29.97: every time label was 25 % off. |
| A7 | Look at FULL SIZE: a 2-4x zoom crop of every hook element and a "surface" line (flat / texture / grain / gradient / outline / glow). | Scratched title letters and paper grain were invisible on small strips. |
| A8 | Layout by numbers: every element's box against anchors (frame edges, the face, a split line), in the inspiration video AND in our render (`ee layoutdiff`). | "At the bottom of the top half" hid a 20 px gap. |
| A9 | Face framing by numbers (`ee faces`): the face top, chin and size in each inspiration shot; our framing matches those numbers. | The creator sat far lower in the frame than the inspiration creator. |
| A10 | Keep OUR footage's shape. A device built around footage of another aspect copies its ROLE, not its crop. | A 9:16 take cropped into a 16:9 interview band was far too zoomed in. |
| A11 | **The hold: measure every device from its entrance to its exit, and copy that too.** While a card is on screen, measure its box on every frame (growth, drift), its content (a scroll, a count, labels that sharpen) and how long it stays. Our card copies the hold. No appearance lasts much longer than the inspiration video's longest appearance of that device; a longer line gets the inspiration video's own change (a punch-in at the end of a beat, the next card) or a device where the line has a job. Check the whole render with `ee still REF OURS --zone <graphics zone>`. | A first edit copied every entrance and then froze: its cards stood on the same pixels for 4-10 s while the inspiration video's cards grew 0.15 % a frame until they left (62 % still vs 8 %). |
| A12 | **The full method, every time.** Any "analyse / study this video" runs EVERY analysis rule here. So does ANY mention of an inspiration video ("look at this inspiration video", "take note of this style", "use this as inspiration", a dropped or linked reference): analyse it first, before any answer or build. It runs also for a quick look or for more videos for the device menu. Each analysis ends with a table: one row per rule, done / not done + why. A rule not done is named before the analysis is used. | A short "analyse them like before" instruction gave a partial analysis twice: the body was sampled twice a second and the sounds were left out. |
| A13 | **The body too, on every frame.** Each body device type is measured on EVERY frame at least once, from its entrance to its exit (the entrance curve, the hold, the exit). Write the frame windows you measured. | Body devices measured from samples taken twice a second had rough entrances and no hold. |
| A14 | **Each device's own sound.** Every device (hook and body) gets its MEASURED sound: yes or no, the frame, how loud it is vs the voice, its job. From the sound scan of the picture events + the effects stem, never a guess ("likely sound moments"). | The sound scans ran apart from the device list, so the device menu could not say which device carries a sound. |

## Edit rules

| # | Rule |
|---|---|
| E1 | **Hooks first.** The user sees only the hooks in round 1. The full video comes after the pick, in that hook's style. |
| E2 | **Motion with a reason.** Never add motion to a whole class of things by habit (every subtitle rises). Motion at a point where it helps (a key word, a reveal, the hook, a payoff) is fine. Name the reason of each added move. |
| E3 | **Colour: grade only a distinct look, and only slightly.** Grade the B-roll only when all the inspiration creator's B-roll shares one distinct grade; else no grade. Each picture keeps its own brightness. |
| E4 | **One camera is fine**: punch-ins make the "second angle". A shot the raw footage cannot make (a wide shot from a close-up) is skipped. |
| E5 | **Motion graphics = their style + our words.** Make a style sheet of their graphics (line weights, colours, fonts, how each element builds, the sound). Our graphic shows what OUR creator says, every label from our transcript, no invented words. A graphic only where the inspiration video uses one for that kind of moment. The inspiration video has none -> we add none. |
| E6 | Never show the same fact twice (a title with the number AND a graphic with the number). |
| E7 | A graphic's sound stops when the graphic visibly stops (a counter, a bar). Every visible animation that carries the moment gets an audible sound as long as the animation. |

## B-roll rules

| # | Rule |
|---|---|
| B1 | **Sources, in this order**: the user's own library; the REAL thing the line names (the official page, post or video); graphics built in Remotion (a headline, a post, a number, a chart card); Pinterest (logged out); a YouTube moment; stock sites last. |
| B2 | No AI-made video for B-roll unless the user asks for it (it costs money and looks generated). |
| B3 | A mix, not one kind: built graphics AND real B-roll in the same video. |
| B4 | No repeated source in one video (one site, page or brand only once). Prefer a well-known name over a random tool. |
| B5 | **The hook's B-roll = clip picks**: after the hook pick, 3-5 Pinterest searches in the hook's vibe (`ee picks`), about 25 videos + 35 pictures each, a `YES` folder each. The user drags what they like into `YES`; the hook versions are built from their YES picks only, after the winning B-roll check (B11). |
| B6 | **Body B-roll = parts**: each B-roll moment gets 3 options of DIFFERENT kinds (a built card, a real page or clip, a Pinterest clip), each with its own `YES` folder. |
| B7 | **Search words come from OUR line** (its words and its idea), 2-3 words ("content creator aesthetic"). The inspiration video's B-roll subjects or look are copied only when the user asks for it. After every delivery, offer it in one line: "If you want B-roll in the same aesthetic as the inspiration video's B-roll, tell me and I will search for it." |
| B8 | One steady shot per B-roll moment (no clip that cuts inside itself). No clip with burned-in text unless the text is the point. |
| B9 | **The user's own aesthetic** (the free Style Build Out, skill: "create my aesthetic"; config `aesthetic_file` + `aesthetic_assets_dir`): when it is saved, read the style file before the B-roll searches. Its assets folder is the user's own library (B1, the first source). Each search = the subject of OUR line (B7) + the user's top kept style; `ee picks` does it by itself from config `aesthetic_file` (`--styles 2` = the top 2 styles). A very specific subject (the exact company, product, person or event of a news story) = "plain:TERM"; a styled search under 8 videos is searched again plain into the same folder. Without a saved aesthetic, B7 alone. |
| B10 | **The hook gets the most B-roll.** THE HOOK = the first 3-4 seconds (the opening line), not the whole intro. It decides whether people keep watching, so it gets about 3x the searches of any other line: its own search folders (folder 1, the creator's clip of the hook first for context), chosen by B12 and B13. A line that names several things gets one folder per thing. Never cap the hook to save time: speed comes from running searches and downloads at the same time. | A first hook round had 4 searches for its opening line; the user found 2 usable clips and the hooks had almost nothing to choose from. |
| B11 | **The winning B-roll check, before the hooks are built.** When the YES folders are done, link EVERY picked clip into ONE folder `winning B-roll/`, one sub-folder per line of the video it goes in ("1 hook - <the hook's first words>", "2 - <the next line's first words>"; a line that names several things gets a sub-folder per thing), each file named by what it shows (look at it). Tell the user: "Here is all the B-roll you picked, sorted by the line it goes with. Delete any clip that is outside the vibe or does not fit what is said in that line. I will never use a clip you delete." Build the hooks only from what is left, and never render any video with a deleted clip. | Clips picked one by one, folder by folder, did not always fit together or fit their line, and one weak clip showed up in many hooks. |
| B12 | **Real footage or vibe: decided line by line, from the line's words.** A line that NAMES a specific real thing (a product, a company, a person, an event, a place, a study) gets REAL footage of that thing first, from these sources in this order: (1) the company's or the person's own YouTube channel (official films, keynotes, ads, recaps); (2) its press or newsroom page (many companies offer B-roll downloads for the press); (3) its Instagram and TikTok: the USER searches these and pastes the links or drops the files in a folder (browsing a profile without logging in is blocked; never use the user's login), so remind the user at the START of each new video to look there; (4) the posts of the company and its executives on X and LinkedIn (found by web search, downloaded without a login; a post that will not download goes on a list for the user); (5) news coverage LAST (it is rarely shot well and often carries a channel badge). Check each source's date against the event: no footage from an older event. A line that is an IDEA, a feeling or a general activity ("my morning routine", "how I stay focused", a metaphor) gets vibe searches in the user's aesthetic. No mode to choose: a lifestyle video gets mostly vibe, a news or tech video mostly real footage. | A news video's hook got only mood searches ("stage lights, dark cinematic"); the clips looked unrelated to the story, and the user picked only real footage of the event. |
| B13 | **Three kinds of line, three kinds of B-roll.** Before any search, mark each line: (1) SPECIFIC = it names one real thing the viewer must recognise (a company, a product, a person, a place, an event): real footage of THAT thing, by B12; it is often less stylized, because stock footage cannot stand in for it. (2) GENERAL = it talks about a KIND of thing ("plastic bottles", "money", "a busy morning"): any strong footage of the subject works. Search it on YouTube too, not only Pinterest (documentaries, drone channels, B-roll and stock-reel channels, official organisations), with the user's style words when they have an aesthetic ("landfill" + their style). Add RESEARCH-LED searches: use your own knowledge and a web search to find the famous named places, events and facts behind the subject (the biggest landfills by name, a famous trash river), footage the user would not know to search for. (3) IDEA / FEELING = the most stylized: vibe searches in the user's aesthetic (Pinterest). Pinterest is ONE source among several: good for close-ups and a steady look, weak for big-scale shots and for anything named. Never drop a video because it "looks AI-made": the user judges it. In a long YouTube video, take a few shots from each of MANY videos. Download several videos at the same time. Never cap the hook's searches to save time (B10). | A general-topic hook (plastic bottles) got four Pinterest searches only; the user deleted all four folders: "we're too focused on Pinterest". The strong shots (landfills, ocean garbage, drone shots) were on YouTube. An agent dropped YouTube results as AI-made, and the user did not trust that call. |

## Delivery

- A new folder per video in the output folder (`.local/config.json` "output_dir"): `<our video> (<date>)/`.
- Round 1: `hooks/` (one file per hook, no music) + an empty `winner/`.
- Round 2: the full video WITH and WITHOUT music, `Clip picks/` (the hook's searches, a YES each), `titles/` + an empty `title winner/`
  (when P10 applies), `parts/` (each body moment, a YES each), and `README.md` (the rule ticks + the device list of P9).
- A new version moves the old one into `Older Versions/` (`ee older`). Never delete the user's footage, originals or YES picks.
