"""The public repo must not name the owner's accounts, paths or keys (D14).
Patterns are built from parts so this file does not match itself."""
import re, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORDS = re.compile("|".join([
    "vakka" + "chan", "skill" + "merce", "gz" + "nl", "gaz" + "ni", "prompt" + "-guy",
    "ig-ai" + "-", "yt-ai" + "-", "re" + "f4", "poro" + "tta",
    "mala" + "yalam", r"\bml" + r"en\b", r"\bin" + r"dia\b", "kol" + "kata"]), re.I)
CASED = re.compile(r"\bI" + r"ST\b")             # the owner's time zone short name (case-sensitive)
ALLOW_MARK = "leak" + "-ok"                       # a line ending in a `# leak-ok: <why>` comment is skipped
ROUTINE = re.compile("tr" + r"ig_[A-Za-z0-9]{10,}")   # cloud routine ids, checked in every file
PATHS = re.compile(r"(?<![A-Za-z])[A-Z]:[\\/]|Users[\\/]|api" + r"_key=")
VENDORED = ("ig-", "yt-", "x-", "linkedin-", "last30days")   # third-party packs: owner words only
SKIP_DIRS = {".git", "private", "node_modules", "__pycache__", ".playwright-mcp"}
ALLOW = [  # exact lines that may name the owner's public GitHub login
    re.compile(r"gaz" + r"nil/(?:duckline|social-os)\b"),      # with or without github.com/ (old plans: the old name)
    re.compile(r"\"name\":\s*\"Gaz" + r"nil\""),
    re.compile(r"Copyright \(c\) 2026 Gaz" + r"nil"),
]


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    files = out.stdout.splitlines() if out.returncode == 0 else [
        str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file()]
    return [f for f in files if not SKIP_DIRS & set(Path(f).parts)]


def vendored(rel):
    parts = Path(rel).parts
    if len(parts) > 2 and parts[0] == ".claude" and parts[1] == "skills":
        return parts[2].startswith(VENDORED)
    return parts[:2] in ((".claude", "lib"), (".claude", "references"))


def hits(rel, text):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if ALLOW_MARK + ":" in line:
            continue
        clean = line
        for a in ALLOW:
            clean = a.sub("", clean)
        if WORDS.search(clean) or CASED.search(clean) or ROUTINE.search(clean) or (not vendored(rel) and PATHS.search(clean)):
            out.append(f"{rel}:{n}: {line.strip()[:120]}")
    return out


class PublicLeaks(unittest.TestCase):
    def test_patterns_catch_known_leaks(self):
        self.assertTrue(hits("a.md", "C:" + "\\Data\\x"))
        self.assertTrue(hits("a.md", "ig-ai" + "-tools"))
        for word in ("Mala" + "yalam captions", "the ml" + "en text", "In" + "dia date", "Asia/Kol" + "kata",
                     "6 pm I" + "ST"):
            self.assertTrue(hits("a.md", word), word)
        for rel in ("a.md", ".claude/skills/ig-reel/x.md"):
            self.assertTrue(hits(rel, "id tr" + "ig_" + "01AbCdEfGh"), rel)
        self.assertFalse(hits("a.md", "trigger words and tr" + "ig_short"))
        self.assertFalse(hits("a.md", "the list is mlenient, indiana, Istanbul"))
        self.assertFalse(hits("a.py", "OFFSET = 5.5  # " + "leak" + "-ok: owner default, see docstring"))
        self.assertFalse(hits("a.md", "see https://example.com and github.com/gaz" + "nil/duckline"))
        self.assertTrue(hits("a.md", "github.com/gaz" + "nil/other"))
        self.assertFalse(hits(".claude/skills/ig-reel/x.md", "API_KEY=" + "x in Us" + "ers/"))

    def test_no_leaks_in_tracked_files(self):
        found = []
        for rel in tracked():
            p = ROOT / rel
            try:
                data = p.read_bytes()
            except OSError:
                continue
            if b"\0" in data[:4096]:
                continue                       # binary (icons, images)
            found += hits(rel, data.decode("utf-8", "replace"))
        self.assertEqual(found, [], "\n" + "\n".join(found[:60]))


if __name__ == "__main__":
    unittest.main()
