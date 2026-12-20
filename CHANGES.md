# What's new

Newest first. Each version: what changed, in plain words for users. `ee update --check` shows the entries newer than this computer's.

## 2026.12.20.1
- One install line. Mac: `curl -fsSL https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.sh | sh`.
  Windows (works in PowerShell, Command Prompt and Git Bash):
  `powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.ps1 | iex"`.
- Windows PCs with an ARM processor (Snapdragon) now install: the engine uses the x64 Python and Node.js, which Windows runs by emulation.
- Windows user names with letters like "é": the engine now opens pictures, videos and AI models in such folders. A new install goes into
  `C:\editing-engine` for such a user.
- Git Bash on Windows (the shell of Claude Code on Windows): `ee` and `setup/setup.sh` now work there, and links with "&" stay whole.
- Codex: the skill is now linked into `~/.agents/skills` (where Codex looks now), and `ee doctor` checks the link for Claude Code and Codex.
- An Intel Mac, an old macOS or Linux: the setup now says in one sentence that the computer is not supported, before any download.
- `ee update`: keeps the run rights of the scripts on a Mac, removes files that the new version deleted, and replaces `ee.cmd` safely.

## 2026.12.18.1
- Better B-roll for general topics: each line is now marked as specific (it names one real thing), general (a kind of thing, like
  "plastic bottles") or an idea. A general line gets strong footage of its subject from YouTube too (documentaries, drone and B-roll
  channels), in your style words, plus searches for famous places and facts the agent finds by research. Pinterest stays one source
  among several. The agent no longer throws out videos it thinks are AI-made: you judge them. Downloads run several at a time.

## 2026.12.17.10
- More places for real footage: when a line names a real thing, the agent looks at its own YouTube channel, its press page, and posts
  on X and LinkedIn, with news coverage last. At the start of each video it asks you to search Instagram and TikTok and paste good reels,
  because it can't browse profiles without a login.

## 2026.12.17.9
- Smarter B-roll searches: for each line of your video, the agent now checks what the line is about. A line that names a real thing
  (a product, a company, a person, an event) gets real footage of that thing first, from its own official videos. A line about an idea or a
  feeling gets searches in your aesthetic, as before.

## 2026.12.17.8
- Clearer: "the hook" means the first 3-4 seconds of your video (the opening line), not the whole intro. That opening line gets the
  most B-roll searches, and the `winning B-roll` folder is sorted by line: "1 hook", then "2", "3" ...

## 2026.12.17.7
- More B-roll for your hook: the hook now gets about three times as many B-roll searches as a moment in the body, for its
  opening line, with real footage of the news or product next to the vibe searches.
- New: the winning B-roll check. When you finish picking, the agent puts every clip you picked into one `winning B-roll` folder, sorted
  by the hook line it goes with. Delete any clip that does not fit the vibe or the line; the agent never uses a clip you delete.

## 2026.12.17.5
- Fixed: with 10 or more inspiration videos, the sound scan skipped every video after the ninth. It now reads all of them.

## 2026.12.17.4
- When you show the agent an inspiration video in any way ("look at this", "take note of this style", a link), it now runs the full
  analysis on it first, before it answers or builds.

## 2026.12.17.3
- Better analysis of your inspiration videos: every analysis now runs the full method and ends with a table of what was done.
  The body of each inspiration video is now measured on every frame too (not only the hook), and each device gets its own measured
  sound, so your edit copies which cards and pictures come with a sound and how loud.

## 2026.12.17.2
- When the hooks are ready, the agent now tells you to pick a hook by its edit and B-roll, not by its title: the title's words
  come later, as several options to choose from after you pick a hook.

## 2026.12.17.1
- Cheaper Apify searches: the engine now uses the cheap Apify actor `shahidirfan/Pinterest-Search-Scraper` and asks for at most 100
  results a search, so a search costs about $0.10 (before: about $0.50, and the free $5 could run out in one day).
- What Apify costs you: the FREE plan ($5 of use a month) = about 50 searches; the STARTER plan ($19 a month, see apify.com/pricing) =
  about 190 searches, enough for about 6-10 videos a month. On a paid plan, set Billing -> Limits -> "maximum monthly usage" to the plan
  price, so Apify never charges more than the plan.

## 2026.12.16.2
- New: Pinterest can no longer stop your edit. When Pinterest limits your searches, the B-roll search goes on with Apify (Pinterest
  searches through Apify's servers) or Pixabay (free stock videos), and the agent tells you which one it used. A search that finds few
  videos is filled from Pixabay. You make the free keys once: `ee keys pixabay` and `ee keys apify` (the agent gives you the steps).
- New: `ee picks --videos-only` (no picture searches), for styles whose videos have almost no still pictures.

## 2026.12.16.1
- Fixed: your aesthetic now really guides your B-roll. Before, the agent was told to add your style's words to each B-roll search, and it
  could forget. Now the B-roll search does it by itself: when your style file is saved (say "create my aesthetic"), every search, for the
  opening and for the rest of the video, runs in your look ("dna helix" becomes "dna helix dark cinematic").
- New: a very specific subject (the exact company, product or person in a news story) is searched without the look, because good footage of
  it rarely exists in any style. And when a search in your look finds almost nothing, the engine also searches it without the look, so a
  folder never comes back empty.

## 2026.12.15.4
- New: the 24-hour check. After your trial reels go out, your computer checks their numbers 24 hours later by itself. You choose once:
  the engine posts the winner as a normal reel for you (only when one version clearly wins), or it tells you the results and you pick.
  It needs your Zernio API key once (`ee trials key` asks for it in a hidden box).
- New: comment-to-DM. The engine asks if you have something to plug (a free guide, a newsletter, a product, a link) and sets up the
  comment keyword, the DM and the call to action in the video for you. You test it before it goes on.
- Changed: the versions of one trial test now go out on the same day, 3 hours apart.

## 2026.12.15.3
- New: give a posted video a second life. Bring a video you already posted that did well: the engine re-edits it in a new way
  (a new opening, most of the picture new, ideas from what works in your niche now) and posts it as a trial reel to people who
  never saw it. It warns you when Instagram seems to treat the re-edit as a copy.
- Changed: trial reels are read at 24 hours, and the winner is shared before 48 hours. After 48 hours the engine posts the winner
  as a new normal reel, because a late share reaches few followers.

## 2026.12.15.2
- The new name: your editing engine (the folder `~/editing-engine`, the skill `editing-engine`).

## 2026.12.15
- An introduction when you start: what your editing engine can do for you.
- Two modes: "edit for me" (it makes the videos) or "give me feedback" (it compares your video with the videos you like and
  recommends changes for you or your editor, with time codes and pictures).
- Instagram trial reels: try 2-5 versions of a video with people who do not follow you, then share the best one.
- Scheduled posts and comment-to-DM through your own Zernio account.
- Your visual style: say "create my aesthetic" to open the free aesthetic builder; the B-roll searches then use your look.
- Your editing engine now tells you once a day when a new version is ready.
