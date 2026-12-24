# Third-party skills

Copied unchanged into `.claude/skills/` (LinkedIn's shared `references/` and `lib/` into `.claude/references/` and
`.claude/lib/`). All MIT; licence copies in `third_party/`. Copied 30 Oct 2026.

| Pack | Source | Commit | Skills |
|---|---|---|---|
| Instagram | github.com/Jakeschincariol/instagram-agent-skill | d03c56bb598be770c60b201f94237e5d1a4268a6 | `ig-*` (13) |
| YouTube | github.com/Jakeschincariol/youtube-agent-skill | a2feb2104981a375ffd4f87ee04f4f5344ac43c6 | `yt-*` (11) |
| X | github.com/Jakeschincariol/x-agent-skill | 7822c29b4aedbd400b9339839d3f59f3652b1317 | `x-*` (11) |
| LinkedIn | github.com/sergebulaev/linkedin-skills | 8f8bc4b40a2d5419b2dcf898772b85712cfbdf41 | `linkedin-*` (12) |
| Trends | github.com/mvanhorn/last30days-skill (MIT, v3.31.0) | 7efc0ef764765ed9ceff5ce1204462b35b89d680 | `last30days` (demo `assets/` left out) |

To update a pack: clone the new version, compare its skills with these, copy over, update the commit here.

## Origin of `sos-select`
`.claude/skills/sos-select` is original work in this repo (MIT, see LICENSE). The idea (phrase captions, one
highlight, invented UI cards) follows the owner's private preset. The colours, fonts, timings and motion numbers
are new and were not measured from any creator's video. Fonts: Inter and JetBrains Mono, SIL Open Font License
1.1, not bundled.
