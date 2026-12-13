# Branch: Content in progress (current state)

Parent: `CLAUDE.md`. Old detail: `history.md`.

## This week's calendar (ig-ai-tools, 19:00 daily, set 29 Nov)
- Sun 29: `p1129-sale-mrp` (script `d1129-sale-mrp`, keyword SALE -> Porotta DM automation still to set up; check Amazon app still has the Price History button).
- 30 Nov: user picked gguf-malware + skill-red-flags to shoot first. gguf Manglish v2 (40 s, hook 77.8, beats.py clean) given in chat; dashboard write was blocked by permissions, so script `d1129-gguf-malware` still shows the old version + `draft`: update + mark approved (chat) next session.
- gguf-malware: POSTED (user confirmed 6 Dec).
- 6 Dec: Excel reel rewritten on the user's angle (manual Excel + pricey courses, kind line) = script `d1206-excel-ask`, approved (chat), 33.7 s, hook 84.4. Uses FREE Claude chat (Excel add-in needs Pro). Porotta keyword EXCEL + 10 prompts still to make.
- Mon 30 `c1130-gguf-malware` (posted), Tue 1 `c1201-skill-red-flags`, Wed 2 `c1202-meta-ads`: scripts ready, need filming.
- Thu 3 `c1203-gmail-send-as`, Fri 4 `c1204-claude-excel`, Sat 5 `c1205-marketing-skills`, Sun 6 `c1206-github-alternatives`: status `draft`, **scripts not written yet, write each before its day.**

## Vakkachan reel (resume: "continue social os vakkachan script")
- **v4 (29 Nov): 45 s max.** User's lines unchanged; Vakkachan tightened to 2 ElevenLabs generations (~8 s + ~28 s), text in `scripts/d1129-vakkachan-clone` beats. User regenerates them in ElevenLabs, then edits in a Prompt Guy chat. Cut lines (Voice Isolator, name + permission tick, save line) go into the DM setup guide.
- **Script v3 APPROVED in chat 29 Nov** (`scripts/d1129-vakkachan-clone` v6, approvedBy chat). User's hook (v3d: "ippo inganathe videos aanu kathi kerunnath... Vakkachante voice vechu kure per page thudangi, nalla views" + B-roll of real Vakkachan-voice reels with view counts) -> Vakkachan cuts in (Johnnie Walker "vaaralla" line) -> user "simple, I'll tell you" -> Vakkachan takes over and teaches 3 clear steps (any character or own voice 1-2 min + Voice Isolator; open ElevenLabs > Voices > + > Instant Voice Clone > upload > name > tick permission > Save voice; Text to Speech > type > Generate; plan line = "Starter, offer now, first month $1" (pricing page checked 29 Nov, Black Friday, then $6/mo: RE-CHECK on post day, cut the line if gone); CTA adds "Vakkachan DMs the full setup guide") -> save line -> comment + follow CTA -> "onnaantharam clone" echo. Style source = ref reel r4 (`vakkachan\more\r4-words.json`): "daande", "da da ivide", calls himself Vakkachan, brags, ~2 words/s, ~0.7 s pauses.
- **Lines GENERATED 29 Nov** with the user's voice "Vakkachan" (id in `vakkachan\v3\gen.py`), eleven_v3 + tags, 2 takes each, checked by Scribe (`check.json`). Picks a1 t1, a2 t2, a3 t1, a4 t1, a5 t1, a6 t2 joined in `vakkachan\v3\PREVIEW-all-vakkachan-lines.mp3` (87 s). ElevenLabs 1,519 / 40,000 chars used.
- **Open:** his lines = ~80 s, so the reel runs ~90 s (planned 46). User listens first; if tone/speed is off, best fix = user acts the lines + ElevenLabs Voice Changer with this voice. Never swap in the real voice to fake the demo.
- Offer open: delete Claude's old voices "Vakkachan clone" + "Vakkachan clone v2" (needs user's yes).

## Script rules in force
- `private/knowledge/script-playbook.md` (Idea Value Matrix, 9 principles, text hooks) + `storytelling-formats.md` (18 formats). RULES.md rule 11 and "Reach design" (no spoken send-asks).
- Carousel design library waits for the user's reference carousels (`C:\Gaznil\social-os-media\carousel-library\from-gaznil\`).

- 13 Dec 2026: "AI for everyone" series topic bank (17 episodes, each with a real number) in `private/accounts/ig-ai-tools/series-ai-for-everyone.md`. Pick episodes from there.
- 13 Dec 2026: "Claude from Zero" beginner series (19 eps, order = Anthropic Claude 101) in `private/accounts/ig-ai-tools/series-claude-from-zero.md`.
- 13 Dec 2026: two-series strategy MAP (names, clusters, modules, cadence) in `private/accounts/ig-ai-tools/series-strategy.md` - read this first.
