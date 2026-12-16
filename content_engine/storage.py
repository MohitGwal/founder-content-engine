"""Saves generated content as JSON (for the app) and Markdown (ready to copy and share)."""

import json
from datetime import datetime
from pathlib import Path

from . import config
from .pipeline import PLATFORMS, StoryResult

PLATFORM_NAMES = {"instagram": "Instagram", "linkedin": "LinkedIn", "x": "X"}


def save_pack(profile_id: str, results: list[StoryResult], label: str, source: str) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    folder = config.OUTPUT_DIR / profile_id / f"{stamp}_{label}"
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "profile": profile_id,
        "created": datetime.now().isoformat(timespec="seconds"),
        "source": source,
        "stories": [r.to_dict() for r in results],
    }
    (folder / "pack.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "pack.md").write_text(to_markdown(payload), encoding="utf-8")
    return folder


def list_packs(profile_id: str) -> list[Path]:
    base = config.OUTPUT_DIR / profile_id
    if not base.exists():
        return []
    return sorted((p for p in base.iterdir() if (p / "pack.json").exists()), reverse=True)


def load_pack(folder: Path) -> dict:
    return json.loads((folder / "pack.json").read_text(encoding="utf-8"))


def to_markdown(payload: dict) -> str:
    lines = [f"# Content pack: {payload['profile']}", f"Generated {payload['created']} from: {payload['source']}", ""]
    for n, story in enumerate(payload["stories"], 1):
        idea, content, scores = story["idea"], story["content"], story["scores"]
        lines += [f"## {n}. {idea['title']}", f"*Pillar: {idea['pillar']}*  ", f"*Why it should engage: {idea['why_it_will_engage']}*", ""]
        lines.append("Scores (first draft → final): " + ", ".join(
            f"{PLATFORM_NAMES[p]} {scores[p]['first_draft']} → {scores[p]['final']}" for p in PLATFORMS))
        lines += ["", "### Instagram", content["instagram"]["caption"], ""]
        if content["instagram"]["carousel_slides"]:
            lines.append("**Carousel slides**")
            lines += [f"{i}. {s}" for i, s in enumerate(content["instagram"]["carousel_slides"], 1)]
            lines.append("")
        lines += [f"**Visual:** {content['instagram']['visual_suggestion']}", "", "### LinkedIn", content["linkedin"]["post"], "", "### X: tweets"]
        lines += [f"- {t}" for t in content["x"]["tweets"]]
        lines += ["", "### X: thread"]
        lines += [f"{i}/ {t}" for i, t in enumerate(content["x"]["thread"], 1)]
        lines += ["", "---", ""]
    return "\n".join(lines)
