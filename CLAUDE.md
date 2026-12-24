# Social OS — head rules

**Start card**
1. What: one system that researches, plans, writes, makes, posts and measures content for many social accounts (Instagram, YouTube, LinkedIn, X, Facebook, Threads).
2. Where we are: read STATUS below, then only the ONE branch file in `docs/status/` your task needs.
3. Private data (accounts, voices, drafts, numbers) lives in `private/` = repo `gaznil/social-os-private`. Never copy it into this public repo.
4. Every post waits for the user's approval before it goes out. No exceptions.
5. Zero spend: only free tiers (Composio free plan, Claude subscription). Anything that costs money is flagged, never used.

---

## 1. WHAT THIS IS
A content system run by Claude for the user's own accounts, several per platform. Flow:
research -> strategy -> create -> approve -> publish -> analyse -> back to strategy. Full flow: `SYSTEM.md`.
The user's screen is a Claude artifact dashboard (`dashboard/`). Claude Code is the engine.

## 2. STATUS (root only; details live in branch files)
**Tree. Read the root, then ONLY the branch your task needs. Never read `history.md` unless a branch file is missing something.**
```
CLAUDE.md (this file: where we are + rules)
└── docs/status/
    ├── dashboard.md   dashboard version, open items, how to edit it cheaply
    ├── research.md    cloud run, Apify, radar, reel-reading pipeline
    ├── accounts.md    accounts, Composio links, publishing, results
    ├── content.md     this week's calendar, scripts in progress (Vakkachan)
    ├── pipeline.md    agent pipeline (mix-and-match agents, critic loop, trial reels): plan + facts
    └── history.md     full old log 30 Oct - 29 Nov (leaf, rarely opened)
```
- **Where we are (29 Nov 2026):** all roadmap phases built; dashboard v39 live (Posting Hub + repost queue of 72 old reels for YouTube/Threads/X, `dashboard.md`); radar 96 links done; daily cloud run working; ig-ai-tools posting 1/day this week.
- **Next (10 Dec):** YouTube profile done (banner/about/keywords/playlists) + 48 old reels scheduled 11 Dec - 12 Jan, 6 pm IST (`accounts.md` > "YouTube repost plan"); user adds avatar + links by hand; then write the Thu-Sun scripts before their days (`content.md`); Vakkachan: script approved + voice lines made, user listens to the preview (`content.md`).
- **Agent pipeline (21 Dec):** plan v6 FINAL after a 5-round critic loop (`docs/plans/2026-12-20-agent-pipeline.md`, branch `pipeline.md`; decisions in `private/pipeline/2026-12-2*-review-r*.md`, owner tasks in `private/pipeline/plan-private.md`): safe posting (no post without the yes, no double post), measured checks + pairwise critic, 3 gates, <= 8 calls per reel, getting-started for strangers; **building now (24 Dec, owner chose the full build):** Phase 0 facts done, Phase 1 started in worktree `.worktrees/agent-pipeline`.
- **Updating status:** change the branch file it belongs to and this "Where we are / Next" pair. Never append a dated diary here again.

## 3. WHERE THINGS LIVE
- This folder: `C:\Projects\social-os` = github.com/gaznil/social-os (PUBLIC).
- `private\` = github.com/gaznil/social-os-private (PRIVATE), its own git repo, ignored by this one.
- Platform rules + which skills to use: `platforms/<platform>/README.md`.
- Pipeline stages: `engine/<stage>/README.md` (research, strategy, create, publish, analytics).
- Dashboard: `dashboard/` (artifact page source; its live data sits in the artifact database, not in git).
- Skill choices and rejected options with reasons: `SKILLS.md`. Licences of vendored skills: `THIRD_PARTY.md`.

## 4. RULES
- **Build mode (user, 31 Oct):** build every planned part end to end without waiting; the user uses it later and says what to improve. Never pause the build for their approvals or tests.
- **Approval gate:** nothing is published until the user approves that exact post (dashboard "Approve" or a yes in chat).
- **Chat = done (user, 29 Nov):** ANYTHING the user discussed, confirmed or worked on with Claude in chat (scripts, posts, ideas, picks, calendar moves, settings) counts as decided. Claude makes the matching dashboard change itself (e.g. `approved`, `approvedBy: "chat"`) and NEVER asks the user to go do it in the dashboard. Posting still needs the usual yes in chat for that post.
- **Public repo hygiene:** no account names, handles, voices, drafts, numbers, IDs or secrets in this repo. They go in `private/`.
  Secrets go nowhere in git: platform logins live in Composio, keys in git-ignored `.env` files only.
- **Voice files:** the vendored skills look for `~/.claude/<platform>/voice.md`. Use the active account's
  `private/accounts/<account-id>/voice.md` instead, every time.
- **One niche per account.** Never post the same content to two accounts on the same platform (spam rules = bans).
- **Never automate** likes, follows, mass comments or cold DMs. Instagram replies/DMs after a comment = Porotta, not this system.
- **Posting only through official APIs** (via Composio; user's yes 10 Dec 2026: YouTube may use the official YouTube Data API directly with `tools/sos/yt_upload.py`, secrets in `C:\Users\gazni\.social-os\`, outside the repo). No browser automation, no password sharing, no scraping behind logins.
- **Rulebook:** `RULES.md` = one rule per task; it beats any outside skill (audit: `docs/skill-audit.md`).
- **Own plugin:** `.claude-plugin/plugin.json` lists every `sos-*` skill (no copies; paths into `.claude/skills/`). A new
  `sos-*` skill must be added there; `tests/test_plugin.py` fails otherwise. Inside this repo the skills load as project
  skills, so the plugin is NOT installed here (installing = a Claude settings change = needs the user's yes).
- **Skills first:** every `sos-*` skill starts with a skills rule and names the skill for each step; load them before the work,
  and use any other installed skill that fits better (then add it to `SKILLS.md`). Before writing or building, load the skill named in the platform/stage README. If a better one appears, compare
  by opening both (not by stars) and record the result in `SKILLS.md`.
- **Session start:** in a work session, run the `sos-inbox` skill first (it reads `LESSONS.md`). In a **discuss** chat (the user says "discuss", or only asks questions / wants advice), skip it; read `LESSONS.md` only if the topic touches content or publishing. Run it later in that chat only if the talk turns into doing work.
- **Cost rules (29 Nov 2026, measured from all past chats):** every message re-reads the whole chat, so keep context small.
  (1) Big files (`dashboard/index.html` ~300 KB, `history.md`, transcripts): Grep first, then Read only the needed range; never read the same content twice (e.g. the downloaded live artifact copy).
  (2) Images: shrink to ≤ 1000 px wide before Reading; prefer one contact sheet over many frames.
  (3) Known Composio/Apify tool slugs and fields are in `docs/DATA.md` and the branch files: call directly, request only the fields needed.
  (4) Model: fetch / read / summarise = Haiku or Sonnet agents; normal building = Sonnet; Opus only for judgment-heavy design or strategy.
  (5) Long chats: at each finished version / batch, save the branch file and offer a new chat (global checkpoint rule).
- **Learn from every mistake:** any user correction, failed step or wasted spend -> `sos-learn` in the same turn: lesson in
  `LESSONS.md` + fix the skill that caused it + commit. The system improves itself; the user never repeats a correction.
- **Finding a system/skill to copy:** web search AND the GitHub connector (`search_repositories`, by stars); open the top 2-3, copy the best of each.
- **Save as you go:** after every real step update the right branch file in `docs/status/` (plus "Where we are / Next" above if it changed), commit and push both repos.
- **Covers (30 Nov 2026):** every account owns one cover family; a family claimed by one account is never used by another. Read `C:\Projects\prompt-guy\knowledge\cover-families.md` before any cover (@gznl.ai = family v3, his ref IMG_0045 style).
- **Porotta automations (30 Nov 2026):** every comment-to-DM automation keeps the FOLLOW GATE ON, never off (his rule). Recipe: C:/Projects/prompt-guy/knowledge/dm-guide-blog-recipe.md step 8.

## 5. GOTCHAS
- X (Twitter) API has no free tier for new developers (pay per use, checked 30 Oct 2026). X posts go out by "copy + open X"
  unless a free route is proven.
- YouTube: Google lifted the "API uploads stay private" rule for unaudited projects (issue tracker, 13 Oct 2026). Re-check if uploads lock.
- Instagram API: max 100 API posts per account per 24 h; account must be Creator or Business; media must be a clean public URL
  or a Composio-staged file.
- LinkedIn: one personal profile per human; extra accounts must be company pages.
- Claude cloud scheduled tasks: at most once an hour; each run uses normal subscription usage.
- Agent Reach command is `C:\Users\gazni\.local\bin\agent-reach.exe` (that folder is not on PATH). Use only its no-login
  channels (youtube, reddit, github, web); never `agent-reach login` for Instagram/X/Facebook/LinkedIn.

## 6. QUEUE
The current plan in `docs/plans/` is the queue. Do not duplicate it here.

- 5 Dec 2026 finds: creator skill packs (motion-design pynk, Sam John UI bible, TOON cartoon guide, humanscope, story-reel-animator, Kallaway hooks). Notes: C:\Projects\finds\creator-skills.md
