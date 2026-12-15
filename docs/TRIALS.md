# TRIALS: test the versions of a video as Instagram trial reels

A **trial reel** is an Instagram reel that goes ONLY to people who do not follow the account. It is not on the profile grid and the
followers do not see it. After it runs, the creator can share it to the followers. So trial reels are an A/B test: post 2-5 versions of
one video as trials, compare their numbers, and share only the best one to the followers.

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

1. **Captions**: a NEW caption for each version (the same idea, other words; the call to action stays), at most 5 hashtags. No
   watermark of another app in any version.
2. **Times**: `ee trials schedule --count 3 --start "<the user's best time>"`. The rules (save the user's own choice as
   `trial_schedule` in config, and use it after that):
   - at least 3 hours between two trials; at most 2 trials a day from Editing Engine; the versions of one video over 1-2 days;
   - never more than 5 trial reels a day on one account, all sources together.
3. **Upload each file** to Zernio (POSTING.md, "A scheduled post", step 3).
4. **Create each post** with `create_post`: `content` = the caption, `mediaItems` = the uploaded video, `scheduledFor` = its time,
   `timezone`, and ONE platform entry: `platform: "instagram"`, `accountId` = `trial_account`, and
   `platformOptions: { trialParams: { graduationStrategy: "MANUAL" } }` (Zernio API v2, the connector's version). If Zernio refuses a
   field, its answer names the accepted fields and nothing is published: fix it and send again.
   - **Always "MANUAL"**, never "SS_PERFORMANCE" (that one shares a trial to the followers by itself: two versions of one video could
     both reach the followers).
5. Write each post's id, time and caption into `trials.json` (status "scheduled"). Tell the user: the posting times, that the computer
   can be off, and when the numbers are ready (24 h, final at 72 h).

**Errors** (the Instagram message is in the post's error text):
- "maximum number of trial reels" (code 9, subcode 2207078): the account's trial limit. Post nothing for 48 hours; move the next times.
- subcode 2207081, "does not support trial reels", or "does not meet the trial reel follower requirement": the account cannot post
  trials (not professional, not public, too few followers, or no trial access). Stop and tell the user what to check.
- 2207042: 100 posts in 24 hours (Instagram's API limit). Wait a day.
- A spam or action-block message: stop all posting on the account and tell the user.

## Read the numbers and name the winner

1. The user says "check my trials" (or your agent checks at 24 h and 72 h, if it can schedule a task: offer it). Read every post with
   `get_post_metrics` (`postId` = the ids in trials.json): views, skipRate, averageWatchTime, and also shares, saves, likes, comments.
   Write them into each version's `metrics` in trials.json, with `hours` since its posting time.
2. Numbers missing for a version (rare): ask the user to open it in the Instagram app -> View insights, and to tell you its views, skip
   rate and average watch time.
3. `ee trials judge "<delivery>/trials/trials.json" --json` (add `--log` at the final reading, 72 h). It judges the opening on the
   3-SECOND HOLD (100 - skip rate) and guards it with the AVERAGE WATCH TIME (a version that hooks more but is watched less does not
   win). Raw views never decide: they jump by chance.
   - **SURE WINNER**: share it.
   - **LEAN**: likely better, not proof (too few views or too early). Share it, and say it is a lean.
   - **NO DIFFERENCE**: share the user's favourite (version 1).
   Under 1,000 views per version, a test is never sure. That is normal for small accounts: say so plainly.
4. **Tell the user how to share the winner**: Instagram app -> open the trial reel -> View insights -> **Share to everyone**. Share
   ONE version only; the others stay trials (only non-followers saw them).
5. After several tests, `ee trials history` shows which kind of change wins most often for this creator. Tell the user when one kind
   keeps winning ("new titles won 4 of your 5 tests"): it is a rule for their next videos.

## Rules that never change
- The user sees and approves every version before it is posted.
- One change per version, visible in the first 2-3 seconds. Never an invisible change.
- Never the same file twice, never a failed trial posted again unchanged, never a video that is already on the grid posted as a trial.
- MANUAL only. One version shared to the followers, never two.
- Never sign up, sign in or pay for the user. Never use a VPN or another person's login.
