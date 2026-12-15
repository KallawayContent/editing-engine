# POSTING: scheduled posts, trial reels and comment-to-DM through Zernio

Editing Engine does not post by itself. When the user wants any of these, connect them to **Zernio** (zernio.com) once, and show them how:
- **scheduled posting** of a finished video (Instagram, TikTok, YouTube and more) at a time they choose;
- **trial reels** (docs/TRIALS.md): versions of a video shown only to non-followers, to find the best one;
- **comment-to-DM**: someone comments a keyword ("guide") and gets a DM with the link.

Zernio uses each platform's official API, posts at the scheduled time (the computer can be off), and reads the numbers back. Its free
plan covers 2 social accounts and a monthly amount of DM automation (prices change: tell the user to check zernio.com/pricing).
Never use a tool that logs in with the user's password or cookies to post or to send DMs: accounts get suspended for that.

## Connect (once per user)

1. The user makes a Zernio account at zernio.com THEMSELVES. Never sign up for the user. Never type their password or payment details.
2. In Zernio, the user connects each social account (they sign in to the platform themselves). For Instagram, use Instagram login.
   **The person who normally uses the account connects it, from the place where the account is normally used. No VPN.** If someone
   else runs the account (a manager in another country), the user sends that person Zernio's invite link for the account (the
   account's row on Zernio's connections page has a link button), and that person connects it.
3. Add the Zernio connector to your agent: follow Zernio's page for agents (zernio.com/agents). It has the steps for Claude, ChatGPT /
   Codex and other agents. The user approves the access themselves.
4. Check: `list_accounts`. Save the account ids in `<folder>/.local/config.json`: `trial_account` (the Instagram account for trials)
   and `post_accounts` (every account the user posts to).

If a Zernio write answers `402 workspace_billing_required`: tell the user that Zernio asks them to set up billing for the workspace and
that this is their choice. Never enter payment details.

## A scheduled post (a normal post, not a trial)

1. The user has watched the final video and says when to post it (or asks you to pick: then suggest a time and wait for their yes).
2. A caption for each platform (the call to action of each platform's version; at most 5 hashtags on Instagram).
3. Upload the file: `create_media_upload` (filename, contentType video/mp4, size) -> upload the bytes to the returned URL with an HTTP
   PUT -> `complete_media_upload`. If your agent cannot upload a local file: `create_media_upload_link`, give the user the link, and
   read `get_media_upload_link` until it is done.
4. `create_post`: `content`, `mediaItems`, `scheduledFor` + `timezone`, and one entry in `platforms` per account (a platform's own
   options go in that entry's `platformOptions`: Zernio API v2). Tell the user the
   time of each post. Never post at once ("publish now") unless the user says so.

## Comment-to-DM

1. Ask: the keyword, the post (or every new post), the DM text and the link, and whether to reply publicly under the comment ("Check
   your DMs!"). Instagram only sends a DM to someone who comments, so the video must ask for the comment ("Comment GUIDE and I'll send
   it to you").
2. Set it up with the Zernio connector: `search_operations` with "comment automation", then `call_operation` with the operation it
   names. Or show the user where to make it in Zernio's dashboard. Write the DM in the user's own voice; `{{first_name}}` puts in the
   commenter's first name.
3. Make it OFF (paused) first. Tell the user to test it: comment the keyword from another account, check the DM arrives, then turn it
   on.
4. **One DM tool per keyword.** If the user already uses another comment-to-DM tool (ManyChat, LinkDM ...) on the same keyword or the
   same post, each commenter gets two DMs: turn one off first.

## Rules
- The user watches and approves every video before it is posted, and every DM text before it goes on.
- Never sign up, sign in or pay for the user. Never use a VPN or another person's login.
- Never post the same file twice on one account.
