# TRIALS: test the versions of a video as Instagram trial reels

A **trial reel** is an Instagram reel that goes ONLY to people who do not follow the account. It is not on the profile grid and the
followers do not see it. Instagram shows it to a small group of non-followers first; when they watch and engage, it shows it to more,
so a trial can reach thousands or more by itself. After it runs, the creator can share it to the followers. Two uses:
- **An A/B test of a new video**: post 2-5 versions as trials, compare their numbers, and share only the best one to the followers.
- **A second life for a posted video** that did well: re-edit it in a new way and post it as a trial, to people who never saw it
  ("Re-edit a posted video" below). Its followers saw the original, so it stays a trial.

Editing Engine makes the versions, checks them, posts them as trials on a schedule through a posting service, reads the numbers, and names
the winner. The creator approves the versions once and shares the winner with one tap. The tool: `ee trials` (new, schedule, judge,
history).

## When to offer it

| Moment | What to say (in your own words) |
|---|---|
| Round 1, the hooks are delivered | "Pick your favourite hook and I make the full video. Or, if you want to test them as Instagram trial reels: tell me your top 3 (your favourite first). I build the body once and make 3 full videos, one with each hook." |
| A full video is delivered (one hook) | "Do you want to test this video as Instagram trial reels? I make 2 more versions with a different opening, and post all 3 as trials. The best one is the one you share to your followers." |
| The user asks for it alone | "make trial reels of this video", "test hooks", "make variations of this hook": an Editing Engine project of an earlier video, or a finished video from anywhere (see "Versions from a finished video"). |
| Feedback mode, the brief is delivered | The brief's trial plan names the versions; their editor makes them (FEEDBACK.md "After the brief"). |
| The user brings a video they already posted ("re-edit my old video", "post this again", "repost this as a trial") | "Re-edit a posted video" below. |

Offer it once per video. "No" is fine: deliver the normal video.

## The versions (each one must look different in the first 2-3 seconds)

The test is fair only when the versions differ in ONE thing that a viewer sees at the start. The body (everything after the hook) is the
same in every version, built once.

1. **The user's top 3 hooks** (several inspiration videos): version 1 = their favourite. The body is built in the look of version 1's
   inspiration video (METHOD.md P3). Versions 2 and 3 = their hook + the same body, joined at the end of the hook.
2. **One hook only** (one inspiration video): make 2 more versions, ONE change each, in this order of preference:
   - **More real hooks** (the strongest difference): ask for 1-2 more inspiration videos of the SAME creator (links are fine), make
     their hooks by round 1, and use them.
   - **A new title**: a title of another family by TITLES.md (never the big reveal of the video). The biggest change we can make alone.
   - **A new first picture**: other hook B-roll from the user's YES picks (or a new `ee picks` search).
   - **A new first line**: ONLY when the creator said a usable line on camera (another take of the opening, or a stronger line from
     later in the video moved to the start). Never write new words for the creator.
3. **Never** make a version by an invisible change: speed (104 %), mirror, colour grade, a small zoom, noise, pitch, a new file name or
   metadata. A viewer does not see these, and Instagram's own matching sees through them. They make a test that tests nothing.
   (A repost trial may add a mirror ON TOP of its real changes: see below.)

**The join** (versions 2-3): the cut from their hook into the body must be clean: the voice level and the colour match across the cut,
the subtitles after the cut are in the body's look, and no sound or word is cut in half. Look at 1 s before and after the cut at full
size.

**Checks before the user sees them:** every version passes the normal checks (CHECKLIST.md: `ee qc`, `ee events pair` on its hook
against its inspiration video, `ee still`), plus the join. Then deliver into `<delivery>/trials/`: `1 <short name>.mp4`, `2 ...`,
`3 ...` + a README with the ONE change of each version. Then run `ee trials new "<delivery>" <the files> --change "hook: ..." ...`
(the text before ":" = the kind of change: hook, title, first picture, first line).

**The user watches every version and says "post them"** (or names a fix). Never post a version the user has not seen.

### Versions from a finished video (made in another editor)

A finished MP4 already has its own opening. The body stays as it is; only the hook is rebuilt:
- Ask for the raw take of the opening (the creator's first lines, as filmed). Without it, the only possible changes are a new title
  over the existing opening and a new first picture.
- Find the end of the hook: the first cut after the opening lines. Rebuild 2-3 hooks there (by an inspiration video, or by the
  changes above) and join each to the finished body (the join rules above).
- An old title or subtitles burned into the finished video: find them (`ee ocr`) and cover or avoid them in the new hook.

## Re-edit a posted video (a repost trial)

A video that did well on the account can reach new people again as a trial: the trial goes only to non-followers, who never saw it,
so the followers are not shown the same video twice and the grid gets no copy. But Instagram compares every new trial with what the
account posted before. A copy or a near copy gets a notice in the app ("looks like something you shared before") and stops at about
0-50 views. Instagram's head said in October 2026 that the same reel posted as a trial again and again "is not okay". Changing only
the caption, the music, the text, a filter, the speed, a mirror or a small zoom is not enough: creators who did only that were flagged.
So a repost trial is a REAL re-edit: a new opening AND most of the picture new.

**Inputs** (ask in this order):
1. **An Editing Engine project of the video**: the raw takes and the plan are there. The best case.
2. **Made somewhere else**: ask for the RAW footage (every take of every line, the B-roll) and the link of the posted video. Edit it
   from the raw files as a new project, never from a download of the posted reel.
3. **Only the finished file**: say plainly that only the opening can change, so the risk of a flag is high. Offer it, never promise it.
4. **The best of all, offer it once**: the creator films the same script again (another place, another framing, the same words). Then
   it is a new video, and every rule below is easy.
Also ask how old the posted video is: a video still getting views is too new. Creators wait 3 weeks to 2 months (time alone does not
make a copy new).

**What to make better** (the user sees this plan before you edit):
1. The posted video's numbers, if they can give them (Instagram app -> the reel -> View insights: views, skip rate, average watch time,
   where viewers leave): a high skip rate = rebuild the hook; viewers leave in the middle = cut or rebuild that part.
2. What works in their niche NOW: when Sandcastles is connected to their agent, search the top outliers of their niche (search only,
   free; never analysis credits without the user's yes) and pick 1-3 as inspiration videos, the way round 1 uses them. Else ask the user
   for inspiration videos.
3. Write 2-3 changes, each with its reason ("your skip rate was 55 %: a new hook in the style of <video>, which got 2M views").

**The re-edit rules** (every one, for every repost trial):
- **A new first 3 seconds in picture AND words**: a new hook look (by the inspiration video), a new first shot, and a new first line
  when the creator said a usable one on camera (another take of the opening, or a stronger line from later moved to the start). Never
  write new words for the creator.
- **Most of the picture new**: other takes of the lines, new B-roll for every B-roll moment (`ee picks`, the user's aesthetic), a new
  framing of the talking head (another crop or zoom plan), a new order of parts where the script allows it. Reuse as little of the
  posted video's frames as you can: aim for under half.
- **A new title, a new subtitle look, a new caption and a new cover.**
- A mirror of the footage (never of the text) may be added ON TOP of these changes, when the user wants it. Never alone.
- One repost trial per posted video at a time. At most one repost trial a day, and most of the account's trials stay new videos.

**Checks, approval, posting**: the normal checks (CHECKLIST.md), then watch the posted video and the re-edit side by side and confirm
that the first 3 seconds and most of the picture are different. The user watches and says "post it". Then
`ee trials new "<delivery>" "<re-edit>.mp4" --change "repost: <the changes>" --posted "<link of the posted video>"`, and post it as a
trial ("Post them" below, one file). Always MANUAL, and never share a repost trial to the followers: they saw the original.

**After 24 hours**: read its numbers and run `ee trials judge`. **LIKELY FLAGGED** (under 50 views) = Instagram treated it as a copy:
never post that edit again, ask the user to open it in the app (the notice confirms it), and make the next re-edit change more. We post
through a service, so the user never sees that notice unless they open the trial.

## Connect Instagram (once per user)

What the account needs:
- An Instagram **professional account** (Creator or Business), **public**. Trial reels by a posting service do not work on a personal
  account.
- Enough followers: Instagram's Help Center says 200 for a professional account (some tools still say 1,000). Not every account that
  has enough gets trial reels.
- The account can appear in recommendations (Instagram app: Settings > Account Status). An account that loses that also loses trial
  reels.
- No tool can check this before the first post: Instagram refuses a trial with a clear message when the account cannot post one.

The posting service: **Zernio**. Connect it once by `POSTING.md` ("Connect"): the user's own Zernio account, the Instagram
account connected by the person who uses it, the Zernio connector in your agent, and `trial_account` saved in config.

## Post them

0. **The winner choice (ask once, the first time; save it as `trial_winner` in config):** say, in your own words:
   > "24 hours after the last version goes out, I check the numbers for you. Then I can either:
   > 1. **Post the winner for you** as a normal reel, but only when one version clearly beats the others. When none does, I just
   >    tell you the results.
   > 2. **Tell you the results**, and you pick which one to post, or none.
   > Which do you want?"
   - **Post it for me** = `{"mode": "auto", "bar": "clear"}`. If the user wants it to post more often, `"bar": "likely"` (a clear
     winner or a likely one). If they name a minimum ("only above 5,000 views"), add `"min_views": 5000`.
   - **Tell me** = `{"mode": "ask"}`.
   - For both, the check needs the user's **Zernio API key** on this computer: run `ee trials key`. It opens a hidden box where they
     paste it (Zernio: Settings > API keys > Create API key), so the key never goes into the chat. It tests the key and keeps it in
     `.local/zernio_key`. Without a key, the check only reminds the user at 24 hours.
1. **Captions**: a NEW caption for each version (the same idea, other words; the call to action stays), at most 5 hashtags. No
   watermark of another app in any version. In "auto" mode, also write each version's **final caption** (its caption as a normal
   reel, other words than its trial caption: Zernio refuses the same text twice in 24 hours). The user approves both. Save them as
   `caption` and `final_caption` in trials.json.
2. **Times**: `ee trials schedule --count 3 --start "<the user's best time, about midday>"`. All the versions of one test go out on
   the SAME day, 3 hours apart (12:00, 15:00, 18:00), so that the check 24 hours after the last one sees them all. The rules (save the
   user's own choice as `trial_schedule` in config, and use it after that):
   - at least 3 hours between two trials; at most 3 trials a day from Editing Engine (one test);
   - never more than 5 trial reels a day on one account, all sources together.
3. **Upload each file** to Zernio (POSTING.md, "A scheduled post", step 3).
4. **Create each post** with `create_post`: `content` = the caption, `mediaItems` = the uploaded video, `scheduledFor` = its time,
   `timezone`, and ONE platform entry: `platform: "instagram"`, `accountId` = `trial_account`, and
   `platformOptions: { trialParams: { graduationStrategy: "MANUAL" } }` (Zernio API v2, the connector's version). If Zernio refuses a
   field, its answer names the accepted fields and nothing is published: fix it and send again.
   - **Always "MANUAL"**, never "SS_PERFORMANCE" (that one shares a trial to the followers by itself: two versions of one video could
     both reach the followers).
5. Write each post's id, time and caption into `trials.json` (status "scheduled").
6. **Set the 24-hour check**: `ee trials watch "<delivery>/trials/trials.json"`. It sets a one-time job on this computer at the last
   posting time + 24 hours. Tell the user: the posting times; that Zernio posts them even when the computer is off; and that the
   check runs at <time> on this computer (asleep = it runs when the computer wakes; turned off = it runs the next time they open
   their editing engine).

**Errors** (the Instagram message is in the post's error text):
- "maximum number of trial reels" (code 9, subcode 2207078): the account's trial limit. Post nothing for 48 hours; move the next times.
- subcode 2207081, "does not support trial reels", or "does not meet the trial reel follower requirement": the account cannot post
  trials (not professional, not public, too few followers, or no trial access). Stop and tell the user what to check.
- 2207042: 100 posts in 24 hours (Instagram's API limit). Wait a day.
- A spam or action-block message: stop all posting on the account and tell the user.

## The 24-hour check (automatic)

At its time, the job runs `ee trials check`: it reads each version's views, skip rate and average watch time from Zernio, judges
them (the judge below), and then:
- **"auto" + a winner that passes the bar** (a clear winner; or a likely one with `"bar": "likely"`; and `min_views`): it posts that
  version NOW as a normal reel through Zernio (the same file, its approved final caption) and shows a notice: "version 2 won. I
  posted it as a normal reel." It never posts a winner twice.
- **Anything else** ("ask" mode, no clear winner, no final caption): a notice, "your trial results are ready", and the result waits.
- Numbers not in yet (Zernio reads them about every 90 minutes): it tries again in 3 hours, up to 3 times.
- A repost trial: a notice with its reading (LIKELY FLAGGED or not). It never posts a repost trial to the followers.

**At the start of every session, run `ee trials inbox`.** Tell the user about each waiting result FIRST ("Your trial results of
<video> are in: version 2 won with a 61 % hold against 52 %. Do you want me to post it as a normal reel, post another, or none?").
On their pick, post that version as a normal reel (POSTING.md "A scheduled post", now or at a time they choose, with a final caption
they approve), or within 48 hours they can tap "Share to everyone" themselves. A "LATE" line = the computer was off at the check's
time: run `ee trials check` on that file now. Then `ee trials inbox --clear`.

## Read the numbers by hand and name the winner

1. The user says "check my trials" (or the 24-hour check could not run). Read every post with
   `get_post_metrics` (`postId` = the ids in trials.json): views, skipRate, averageWatchTime, and also shares, saves, likes, comments.
   Write them into each version's `metrics` in trials.json, with `hours` since its posting time.
2. Numbers missing for a version (rare): ask the user to open it in the Instagram app -> View insights, and to tell you its views, skip
   rate and average watch time.
3. `ee trials judge "<delivery>/trials/trials.json" --json` (add `--log` at the final reading). It judges the opening on the
   3-SECOND HOLD (100 - skip rate) and guards it with the AVERAGE WATCH TIME (a version that hooks more but is watched less does not
   win). Raw views never decide: they jump by chance.
   - **SURE WINNER**: share it.
   - **LEAN**: likely better, not proof (too few views or too early). Share it, and say it is a lean.
   - **NO DIFFERENCE**: share the user's favourite (version 1).
   Under 300 views per version, a test is never sure. Most trials get a few hundred views; that is normal: say so plainly.
4. **Share the winner before 48 hours.** Creators report the same thing again and again: a trial shared to the followers in its first
   1-2 days gets a second push (one went from 20,000 to 90,000 views), and one shared after 4 days or more gets almost nothing. The
   judge prints "HOW TO SHARE":
   - **Read by 48 h**: Instagram app -> open the trial reel -> View insights -> **Share to everyone**. It keeps its views and comments.
     The API cannot do this step: the user taps it.
   - **Later than 48 h**, or its views have almost stopped: post the same file again as a NEW normal reel (POSTING.md, a scheduled
     post, no trial setting, a new caption). The trial and the new reel do not count as copies of each other (reported by creators).
   Share ONE version only; the others stay trials (only non-followers saw them). A trial that is not shared is not wasted: it stays up
   and keeps its views and followers.
5. After several tests, `ee trials history` shows which kind of change wins most often for this creator. Tell the user when one kind
   keeps winning ("new titles won 4 of your 5 tests"): it is a rule for their next videos.

## Rules that never change
- The user sees and approves every version before it is posted.
- One change per version, visible in the first 2-3 seconds. Never an invisible change.
- Never the same file twice as a trial, never a failed or flagged trial posted again unchanged. A posted video comes back as a trial
  only as a real re-edit ("Re-edit a posted video"), and a repost trial is never shared to the followers.
- MANUAL only. One version shared to the followers, never two. The automatic post of a winner happens only in "auto" mode, which
  the user chose, with a final caption the user approved.
- Never sign up, sign in or pay for the user. Never use a VPN or another person's login.
