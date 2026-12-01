"""Check a slides JSON against the issue text before anything is rendered or posted.

Usage:  python validate.py slides.json issue.txt
Exit 0 and prints "OK" when it passes. Exit 1 and prints one problem per line when it fails.
Feed the problems back to the model once to fix. If it fails again, skip the post and alert Mike.
"""
import json
import re
import sys
import unicodedata

# Mike lines the model may use word for word. Mike can add to this list. Never add lines Mike didn't say.
APPROVED_MIKE_LINES = [
    "20 years of golf and I still shoot around 90.",
    "My most-used word on the course starts with F, and it isn't fore.",
    "Feels like I use up all my best shots there.",
    "I'm still figuring out my driver.",
    "I mostly play new balls. Depends how many I lost that day.",
    "The 3 wood is the club I'd throw in a lake.",
    "Tiger is the GOAT of the GOATs.",
    "He's a champion. He wouldn't play if he wasn't ready from every perspective.",
]

BANNED_WORDS = [
    "game-changer", "game changer", "elevate", "unlock", "unleash", "level up", "delve", "seamless",
    "robust", "curated", "journey", "landscape", "next-level", "must-have", "epic", "insane",
    "buckle up", "let's dive in", "dive in", "without further ado", "here's the thing", "bottom line",
    "at the end of the day", "free newsletter", "studies show", "we all know",
]

LIMITS = {  # max characters per field so text never overflows the template
    "hook.label": 22, "hook.setup": 95, "hook.big": 7, "hook.big_suffix": 12, "hook.mike_line": 70, "hook.teaser": 60,
    "story.label": 26, "story.headline": 70, "story.bullet": 115, "story.mike_line": 120,
    "quote.label": 26, "quote.headline": 45, "quote.quote": 110, "quote.context": 170, "quote.mike_line": 110,
    "deals.headline": 45, "deal.badge": 20, "deal.name": 34, "deal.detail": 60, "deal.price": 8, "deal.was_price": 8,
    "deals.mike_line": 90, "number.big": 6, "number.line": 70, "number.context": 150, "number.source": 40,
    "caption": 900,
}


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "")
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("**", "")
    return re.sub(r"\s+", " ", t).strip().lower()


def strip_quotes(t: str) -> str:
    return norm(t).strip('"').strip()


def numbers_in(t: str) -> list[str]:
    # prices, percents, plain numbers (with commas removed)
    return [n.replace(",", "") for n in re.findall(r"\$?\d[\d,]*(?:\.\d+)?%?", t or "")]


def main(slides_path: str, issue_path: str) -> int:
    d = json.load(open(slides_path, encoding="utf-8"))
    issue = open(issue_path, encoding="utf-8").read()
    issue_n = norm(issue)
    issue_nums = set(n.lstrip("$").rstrip("%") for n in numbers_in(issue.replace(",", "")))
    approved = [strip_quotes(x) for x in APPROVED_MIKE_LINES]
    problems = []

    def field(name, value):
        if value is None:
            return
        lim = LIMITS.get(name)
        if lim and len(value) > lim:
            problems.append(f"{name} is {len(value)} characters, max {lim}: {value!r}")
        if "—" in value or "–" in value:
            problems.append(f"{name} has an em or en dash: {value!r}")
        low = norm(value)
        for w in BANNED_WORDS:
            if re.search(r"\b" + re.escape(w) + r"\b", low):
                problems.append(f"{name} uses a banned phrase '{w}': {value!r}")
        if name != "caption" and any(ch for ch in value if unicodedata.category(ch) == "So"):
            problems.append(f"{name} has an emoji: {value!r}")
        if not name.endswith("mike_line") and name not in ("caption",):
            for n in numbers_in(value):
                bare = n.lstrip("$").rstrip("%")
                if bare not in issue_nums:
                    problems.append(f"{name} has the number {n} which is not in the issue: {value!r}")

    def mike(name, value):
        if not value:
            return
        v = strip_quotes(value)
        if v not in approved and v not in issue_n:
            problems.append(f"{name} is not an approved Mike line and isn't word for word in the issue: {value!r}")

    h, st, q, dl, nb = d["hook"], d["story"], d["quote"], d["deals"], d["number"]
    for k in ("label", "setup", "big", "big_suffix", "mike_line", "teaser"):
        field(f"hook.{k}", h.get(k))
    mike("hook.mike_line", h.get("mike_line"))
    for k in ("label", "headline", "mike_line"):
        field(f"story.{k}", st.get(k))
    if len(st.get("bullets", [])) != 3:
        problems.append("story.bullets must have exactly 3 items")
    for b in st.get("bullets", []):
        field("story.bullet", b)
    mike("story.mike_line", st.get("mike_line"))
    for k in ("label", "headline", "quote", "context", "mike_line"):
        field(f"quote.{k}", q.get(k))
    if strip_quotes(q.get("quote", "")) not in issue_n:
        problems.append(f"quote.quote is not word for word in the issue: {q.get('quote')!r}")
    mike("quote.mike_line", q.get("mike_line"))
    field("deals.headline", dl.get("headline"))
    if not 1 <= len(dl.get("items", [])) <= 2:
        problems.append("deals.items must have 1 or 2 deals")
    for it in dl.get("items", []):
        for k in ("badge", "name", "detail", "price", "was_price"):
            field(f"deal.{k}", it.get(k))
    field("deals.mike_line", dl.get("mike_line"))
    mike("deals.mike_line", dl.get("mike_line"))
    for k in ("big", "line", "context", "source"):
        field(f"number.{k}", nb.get(k))
    field("caption", d.get("caption"))

    ig = d.get("hashtags_instagram", [])
    if len(ig) > 5:
        problems.append(f"hashtags_instagram has {len(ig)} tags, Instagram allows 5")
    if any(not t.startswith("#") or " " in t for t in ig + d.get("hashtags_facebook", [])):
        problems.append("every hashtag must start with # and have no spaces")
    all_text = json.dumps(d, ensure_ascii=False)
    if all_text.count("!") > 1:
        problems.append("more than one exclamation point in the post")

    if problems:
        print("\n".join(problems))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
