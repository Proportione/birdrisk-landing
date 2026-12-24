#!/usr/bin/env python3
"""BirdRisk copy doctrine check: the site INFORMS, it never ADVISES.

BirdRisk shows the pilot what the risk is. It never tells them whether, when or
where to fly — that is the pilot-in-command's call. This is not a style
preference: it is the line between an information product and an advisory one,
with the legal and positioning consequences that follow.

This check exists because a previous verification pass reported "clean" while
two advisory phrases were live in production. The grep it used tested a word
list that did not contain the words actually at fault ("wait", "re-time",
"calmer window"). A guard that does not test what it claims to test is worse
than no guard, so this one reports what it scanned.

Advisory language is looked for in *visible text* only: <style> and <script>
are stripped first, so that CSS (`width: 50%`) and JS (`window.gtag`) cannot
trigger or mask a hit.

It also guards what the site promises (issue #9). Claims no published app
delivers are looked for in the whole file, structured data included, and the
front page has to lead to the new page and keep /privacy and /terms. The privacy claim and the
mailboxes that stopped being true are looked for the same way, so a
bare `mailto:` counts.

Usage:  python3 tools/check-doctrine.py [file.html ...]     (default: *.html)
Exit 0 = clean, 1 = violations found.
"""

import html
import json
import re
import sys
from pathlib import Path

# (pattern, why it violates the doctrine)
FORBIDDEN = [
    (r"\bavoid\b",                  "tells the pilot what not to do"),
    (r"\bre-?route\b",              "prescribes an action"),
    (r"\bre-?time\b",               "prescribes an action (delay by another name)"),
    # Only the advisory sense. "the data may be delayed" is a correct factual
    # statement about the feed, not advice, and must not trip the guard.
    (r"\bdelay(ing)?\s+(your|the)\s+\w+", "prescribes an action"),
    (r"\bwait\b",                   "prescribes an action"),
    (r"\bdo\s?n[o']t\s+fly\b",      "a go/no-go instruction"),
    (r"\bshould\s+(you|fly|wait)",  "advisory mood"),
    (r"\byou\s+should\b",           "advisory mood"),
    (r"\bwe\s+recommend\b",         "advisory mood"),
    (r"\brecommend(s|ed|ation)?\b", "advisory mood"),
    (r"\bconsider\b",               "advisory mood"),
    (r"\bbest\s+time\s+to\s+fly\b", "guides the decision"),
    (r"\b(calm|calmer|safer|better|quieter)\s+(window|time|hour|slot)\b",
                                    "guides the pilot toward re-timing"),
    (r"\bfind\s+the\s+\w+\s+window\b", "guides the pilot toward re-timing"),
]

# Features no published app has. Drop a line once the apps in both stores show it:
# "lower bound" comes back when they flag a missing hazard layer to the pilot.
NOT_IN_THE_APPS = [
    (r"\breceipts?\b",         "no app shows a receipt for a reading"),
    (r"\bsketch\s+an\s+area\b", "no app reads the risk inside a drawn area"),
    (r"\blower\s+bound\b",     "no app flags a reading as a lower bound"),
    (r"\b(dominant|single)\s+factor\b", "the apps list the main factors, they do not judge if one stands out"),
]

# Contact and privacy statements that are false for the published apps.
NOT_TRUE = [
    (r"(?:hello@birdrisk|info@proportione)\.com", "this mailbox does not receive mail from outside"),
    (r"\bstays\s+on\s+your\s+device", "the published apps send some positions to the server"),
]

JSON_LD = re.compile(
    r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
DROP = re.compile(r"<(style|script)\b.*?</\1>", re.S | re.I)


def visible_text(source: str) -> str:
    """Everything the reader actually sees — no CSS, no JS, no tags."""
    return TAG.sub(" ", DROP.sub(" ", source))


NEW_PAGE = "https://proportione.com/en/birdrisk/"
FRONT_PAGE = [
    (f'content="0; url={NEW_PAGE}"', "missing: the front page must lead to the new page"),
    (f'rel="canonical" href="{NEW_PAGE}"', "missing: canonical must be the new page"),
    (f'<a href="{NEW_PAGE}"', "missing: visible link for browsers that do not redirect"),
    ('<a href="/privacy"', "missing: the published apps rely on /privacy"),
    ('<a href="/terms"', "missing: the published apps rely on /terms"),
]


def check_promises(path: Path, source: str):
    """Claims about the apps: none they don't deliver, and where the front page leads."""
    seen = " ".join(html.unescape(visible_text(source)).split())
    hits, places = [], [seen, html.unescape(source)]
    for block in JSON_LD.findall(source):
        try:
            places.append(json.dumps(json.loads(block), ensure_ascii=False))
        except ValueError as error:
            hits.append(("JSON-LD", "structured data is not valid JSON", str(error)))
    for pattern, why in NOT_IN_THE_APPS + NOT_TRUE:
        for text in places:
            m = re.search(pattern, text, re.I)
            if m:
                context = text[max(0, m.start() - 70):m.end() + 70]
                hits.append((m.group(0), why, " ".join(context.split())))
                break
    if path.name == "index.html":
        # The front page only sends visitors to the new page. The published apps link to
        # /privacy and /terms, so both have to stay reachable from here.
        for needed, why in FRONT_PAGE:
            if needed not in source:
                hits.append((needed, why, ""))
    return hits


def check(path: Path):
    source = path.read_text(encoding="utf-8")
    text = visible_text(source)
    hits = check_promises(path, source)
    for pattern, why in FORBIDDEN:
        for m in re.finditer(pattern, text, re.I):
            start, end = max(0, m.start() - 70), m.end() + 70
            context = " ".join(text[start:end].split())
            hits.append((m.group(0), why, context))
    return hits


def main(argv):
    targets = [Path(a) for a in argv[1:]] or sorted(Path(".").glob("*.html"))
    targets = [p for p in targets if p.is_file()]
    if not targets:
        print("doctrine: no HTML files to scan", file=sys.stderr)
        return 1

    total = 0
    for path in targets:
        hits = check(path)
        total += len(hits)
        status = f"{len(hits)} violation(s)" if hits else "clean"
        print(f"  {path}: {status}")
        for phrase, why, context in hits:
            print(f"    ✗ {phrase!r} — {why}")
            print(f"      …{context}…")

    print(f"\ndoctrine: scanned {len(targets)} file(s), "
          f"{len(FORBIDDEN) + len(NOT_IN_THE_APPS) + len(NOT_TRUE)} patterns, {total} violation(s)")
    if total:
        print("\nThe site informs; it does not advise. Describe what the app "
              "SHOWS today, not what the pilot should DO.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
