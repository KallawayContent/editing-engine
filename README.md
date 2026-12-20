# Editing Engine

**Edit your talking-head video in the style of the videos you love.** Give your AI agent (Claude Code or Codex) one or more
inspiration videos and your raw video. Editing Engine measures how the inspiration videos are edited, frame by frame (the hook, the titles,
the cards, the zooms, the B-roll, the sounds, the music), cuts your raw takes, and builds your video in that style.

Everything runs on your own computer. It is free: no paid API, no account, no upload of your footage.

## Install

**Needs Claude Code or Codex on your computer. The ChatGPT and Claude chat apps cannot install it.**

Paste this to your agent (Claude Code or Codex):

> Read https://github.com/KallawayContent/editing-engine/blob/main/AGENTS.md and follow it to install your editing engine on this computer.

Or paste the one install line yourself:

- **Mac** (Terminal): `curl -fsSL https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.sh | sh`
- **Windows** (PowerShell, Command Prompt or Git Bash):
  `powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.ps1 | iex"`

You need: a Mac with Apple Silicon (M1 or newer, macOS 14+) or a Windows 10/11 64-bit PC, about 12 GB of free disk, and Claude Code or
Codex. A Windows PC with an ARM processor (Snapdragon) works too, more slowly (Windows runs the x64 programs by emulation).
An Intel Mac and Linux are not supported. The install downloads about 5 GB, takes 10-30 minutes and needs no admin password.
**Codex users:** approve network access when Codex asks (Codex blocks it by default), or the downloads cannot run.
When it is done, start a new agent session.

## Use it

Talk to your agent:

- **"Edit my video."** The agent opens a folder with two folders inside: drag the videos whose editing style you like into
  **inspiration videos** (or paste TikTok / Instagram / YouTube links), and your footage into **my raw video**. Then say "done".
- Or all at once: "Edit my video `raw.mp4` in the style of these inspiration videos: `a.mp4`, `b.mp4`, `c.mp4`."
- "I picked hook 2." / "I put my picks in the YES folders." / "The sound effects are too loud."
- "Use my sound effects folder `D:\Sounds`." (Better than the starter sounds.)
- "Use the creator's sounds." The 45 sound effects the creator uses, set up for their jobs ([the list](docs/CREATOR_SOUNDS.md)).
  Optional: 42 need your own Epidemic Sound subscription; 3 are free. Without them, Editing Engine uses your sounds or the free starter pack.
- "Update Editing Engine." / "Check Editing Engine." (The agent also tells you, once a day, when a new version is ready.)

How an edit goes:

1. **Round 1, the hooks.** One hook for each inspiration video, copied closely with your words. You pick the best one.
   Pick by the edit and the B-roll. Don't worry about the words of the title yet: after you pick a hook, you get several title
   options to choose from.
2. **Round 2, the full video**, in the style of the hook you picked: every line that can use one of the inspiration videos' devices gets
   it (never forced), plus B-roll folders where YOU pick the clips, title options, and a version with and without music.
3. You give notes; the agent makes the next version.
4. **Optional: Instagram trial reels.** Pick your top 3 hooks instead of one (or say yes after the video is done): the agent makes a
   version with each hook, you watch them, and it posts them as trial reels (shown only to non-followers) through your own Zernio
   account. It reads the numbers and tells you which one to share to your followers ([docs/TRIALS.md](docs/TRIALS.md)).

You edit yourself, or you have an editor? Say "give me feedback": the agent compares your video with the videos you like, gives
feedback and recommends changes in a brief for your editor, with time codes and pictures ([docs/FEEDBACK.md](docs/FEEDBACK.md)). Say "do it for me" at any time and it
makes the edit.

Your visual style (optional): say "create my aesthetic" and the agent opens the free aesthetic builder that Kallaway built. You swipe
through pictures, it finds your aesthetic, and the B-roll searches use it.

B-roll when Pinterest blocks (optional): two free keys keep the B-roll searches going when Pinterest limits your connection.
`ee keys pixabay` (free stock videos) and `ee keys apify` (Pinterest searches through Apify's servers). The agent gives you the steps.
Apify cost: the engine uses the cheap actor `shahidirfan/Pinterest-Search-Scraper`, about $0.10 a search (one video = about 20-30
searches). The FREE plan ($5 of use a month) = about 50 searches. The STARTER plan ($19 a month, see apify.com/pricing) = about 190
searches, enough for about 6-10 videos a month. On a paid plan, set Billing -> Limits -> "maximum monthly usage" to the plan price.

Posting (optional): scheduled posts, trial reels and comment-to-DM go through your own Zernio account; the agent shows you how to
connect it ([docs/POSTING.md](docs/POSTING.md)).

Tips: 3-8 inspiration videos of ONE creator give the best result (more videos = more editing ideas). Film your raw video in good light.

## What is inside

| Part | What it does | Licence |
|---|---|---|
| `engine/cut` | words with exact times (whisper.cpp + a wav2vec 2.0 aligner), the best take of each line, a clean cut | MIT models |
| `engine/face` | the face on every frame (MediaPipe, YuNet) | Apache-2.0 / MIT |
| `engine/matte` | the person cut-out for things behind your head (SAM 2) | Apache-2.0 |
| `engine/qc` | measures the inspiration videos and our render the same way: picture events, text entrances, layout, safe zones, loudness | |
| `engine/sound` | sound jobs, levels under the voice, the mix; sorts your own sound folder (CLAP) | Apache-2.0 models |
| `engine/broll` | Pinterest clip-pick folders (logged out), B-roll ranking (SigLIP 2) | Apache-2.0 |
| `engine/analyze` | the inspiration-video breakdown + stems (rea-video) | Apache-2.0 |
| `engine/trials` | Instagram trial reels: the versions file, the posting times, the winner (`ee trials`) | |
| `templates/remotion` | the video project the agent builds in (Remotion) | see below |
| `assets/sounds` | starter sound effects | CC0 (public domain) |

**Remotion** renders the videos. It is free for individuals and for companies of up to 3 people; a bigger company needs a Remotion
company licence (remotion.dev/license). Fonts are not included: the agent uses fonts you have, or free Google Fonts.
Third-party details: `NOTICE.md`.

## Uninstall

Delete the Editing Engine folder (`~/editing-engine`, `%USERPROFILE%\editing-engine` or `C:\editing-engine`) and the skill link `editing-engine`
in `~/.claude/skills/` and `~/.agents/skills/` (an older install also made one in `~/.codex/skills/`). Nothing else was installed.

## Licence

The Editing Engine code is MIT licensed (`LICENSE`). The models and tools it downloads keep their own licences (`NOTICE.md`).
