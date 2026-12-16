"""Deterministic checks that don't need an AI: hard platform limits and the founder's voice rules."""

import re

from .schemas import ContentPack

X_LIMIT = 280
INSTAGRAM_HOOK_CHARS = 125

# Common American spellings to catch (the founder writes British English).
AMERICAN_SPELLINGS = {
    "organization": "organisation", "realize": "realise", "recognize": "recognise", "prioritize": "prioritise",
    "behavior": "behaviour", "color": "colour", "favorite": "favourite", "traveling": "travelling",
    "center": "centre", "optimize": "optimise", "analyze": "analyse",
}
HYPE_WORDS = ["game-changer", "game changer", "revolutionary", "crushing it", "unleash", "skyrocket", "10x your"]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def check(pack: ContentPack) -> list[str]:
    issues: list[str] = []

    for i, tweet in enumerate(pack.x.tweets, 1):
        if len(tweet) > X_LIMIT:
            issues.append(f"X tweet {i} is {len(tweet)} characters (limit {X_LIMIT}).")
    for i, tweet in enumerate(pack.x.thread, 1):
        if len(tweet) > X_LIMIT:
            issues.append(f"X thread tweet {i} is {len(tweet)} characters (limit {X_LIMIT}).")
    if any("#" in t for t in pack.x.tweets + pack.x.thread):
        issues.append("X content contains hashtags; the founder's X style uses none.")

    if "#wmk" in pack.linkedin.post.lower():
        issues.append("LinkedIn post contains #wmk; it belongs on Instagram only.")

    first_line = pack.instagram.caption.strip().split("\n", 1)[0]
    if len(first_line) > INSTAGRAM_HOOK_CHARS:
        issues.append(f"Instagram first line is {len(first_line)} characters, so the hook is cut off before 'more' (~{INSTAGRAM_HOOK_CHARS}).")

    for name, text in [("Instagram", pack.instagram.caption), ("LinkedIn", pack.linkedin.post)]:
        if len(EMOJI.findall(text)) > 1:
            issues.append(f"{name} post uses several emojis; the founder uses at most one.")

    all_text = " ".join([pack.instagram.caption, pack.linkedin.post, *pack.x.tweets, *pack.x.thread])
    lower = all_text.lower()
    for us, uk in AMERICAN_SPELLINGS.items():
        if re.search(rf"\b{us}", lower):
            issues.append(f"American spelling '{us}' found; use '{uk}'.")
    for word in HYPE_WORDS:
        if word in lower:
            issues.append(f"Hype phrase '{word}' found; the founder avoids hype.")

    return issues
