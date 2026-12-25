# Three ways to post
Duckline can hand you a finished reel to post yourself, or post it for you after your yes. You choose the way, and you
can change it at any time.

**What is tested:** Composio, 25 Dec 2026: a video went from a computer to Instagram as a hidden container, and nothing was
published. A real post that way, and everything with Postiz, has not been tested yet. Do the test that publishes nothing
first.

| | By hand (`manual`, the default) | Composio (`composio`) | Postiz (`postiz`) |
|---|---|---|---|
| Cost | nothing | nothing on the free plan: 100,000 calls a month (checked 24 Dec 2026) | from $29 a month after a 7-day free trial, no free plan (checked 25 Dec 2026 on postiz.com/pricing). The trial may ask for a card: look at what it charges, and when, before you start it. The software is free if you run it yourself, but that needs a server and your own Meta app |
| You do | post it in the app: Duckline gives you the video, the caption and the steps | one yes | one yes |
| Cover | you pick it in the app | only a cover with a public https address. A cover file on your computer: you set it in the app after the post | not possible: you set it in the app after the post |
| AI label | you switch it on in the app | set for you | set for you |
| Results (views, saves) | read through Composio, if it is connected | read through Composio | still read through Composio. Without it: no numbers |
| What it posts | anything | Instagram and more | through Duckline: Instagram reels only |

Your yes works the same way everywhere: Duckline shows the exact post, you say yes, and only that post goes out. If the
connection breaks while it is posting, Duckline looks it up first and asks you before it tries again, so nothing goes out
twice.

**A post that hangs in Postiz.** Sometimes a post can stay waiting there. If it still waits after 15 minutes, or you
want to stop it: open the calendar in Postiz and delete the post yourself, then tell Claude. Saying "cancel" to Duckline
stops the job, but it cannot take back a post Postiz already has; Duckline then reminds you to look there.

## The key
Composio and Postiz each need a key for uploads from your computer. A key is like a password: never type it in the chat
and never put it in a file. On Windows:
1. Press the Windows key, type `environment variables`, open "Edit environment variables for your account".
2. Press New.
3. Name: `COMPOSIO_API_KEY` or `POSTIZ_API_KEY`. Value: the key. Press OK, then OK.
4. Reopen the app you use Claude in.

On macOS and Linux: `export` it in your shell profile.

Then say "Duckline, check the posting keys". Claude runs `python -m tools.sos.uploaders check`: it says for each option
if a key is set, if it works, and which Instagram channels Postiz has. It never shows a key.

## Composio
You need an Instagram Creator or Business account.
1. Sign in at composio.dev, open Settings, then Project Settings, and look for the "API Keys" section. Make a key and
   copy it.
2. Save it as `COMPOSIO_API_KEY` (see "The key").
3. Say "Duckline, connect Instagram to my Composio key" and open the link Claude gives you. This is needed even if
   Instagram is already connected through Composio in Claude: that connection can be in another project, and a key only
   works with files and connections of its own project (otherwise error 403 "belongs to another project"). Keep the
   connection in Claude too: Claude publishes and reads the numbers with it. Both must be the same Instagram account.
4. Claude looks the connection up (`python -m tools.sos.uploaders check`), asks you which account it is, and writes it
   into your config file (`composio_connections`). An account without one there does not post.

For Claude, step 3: `POST https://backend.composio.dev/api/v3.1/auth_configs` (toolkit `instagram`, type
`use_composio_managed_auth`), then `POST .../connected_accounts/link` with its `auth_config_id` and a `user_id`. Ask the
owner first; the `redirect_url` is only valid for about 10 minutes.

**Test, publishes nothing.** Say: "Duckline, test the Composio upload with <path to any short MP4>, do not publish".
Claude writes a test caption and runs `python -m tools.sos.uploaders composio-container <mp4> --account <id>
--caption-file <txt>`: it uploads the file, makes a hidden container (Instagram's name for a post that is prepared but
not published) and waits until Instagram says it is finished. Then it stops. The container is never published, nobody
can see it, and it expires after about 24 hours.

## Postiz
You need an Instagram Creator or Business account.
1. Sign up at postiz.com and pick a plan (Standard is the smallest; keys work from Standard on). Write down the day the
   trial ends.
2. In the Calendar, on the left, press "Add Channel", pick Instagram and follow its steps.
3. Open Settings, then "Developers", and look for your API key. Copy it.
4. Save it as `POSTIZ_API_KEY` (see "The key").
5. Your own server only: also save `POSTIZ_URL` = `https://<your server>/api/public/v1`.
6. Say "Duckline, check the posting keys" and tell Claude which channel belongs to which account. It
   writes that into your config file (`postiz_channels`). A reel then goes only to the channel of its own account; an
   account without a channel there does not post.

**Test, publishes nothing.** Say: "Duckline, make a Postiz draft with <path to any short MP4>". Claude writes a test
caption and runs `python -m tools.sos.uploaders postiz <mp4> --channel <id> --caption-file <txt> --draft`. A draft stays
inside Postiz. Open it there and look at three things: the video plays, the empty lines in the caption are there, and
characters like & look normal. Then delete the draft.

## The first real post
1. Say "Duckline, post with composio" or "Duckline, post with postiz" ("by hand" brings you back). It holds for every reel
   from then on. A reel that is already packaged gets a new release message, which names the new way.
2. Make a reel as usual. The release message shows the video, the caption and how it goes out. Say yes only if all of
   it is right.
3. Look at the post on Instagram. Set the cover in the app if Duckline asks you to.

A real post goes out only this way. The Postiz command refuses to publish anything that has no job with your yes, and
anything that changed after it. A reel that already went out, or may have, keeps the way it started with.
