"""Loads a founder's profile folder and turns it into the context every agent shares.

Each person lives in data/profiles/<id>/ with:
  profile.json      bio, ventures, audience, pillars, voice rules
  posts/*.json      their past posts with engagement numbers
  insights.md       (optional) what performs and what doesn't
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import config


@dataclass
class FounderProfile:
    id: str
    data: dict
    posts: dict[str, list[dict]] = field(default_factory=dict)
    insights: str = ""

    @property
    def name(self) -> str:
        return self.data.get("name", self.id)

    @property
    def pillars(self) -> list[str]:
        return [p["name"] for p in self.data.get("content_pillars", [])]

    def context(self) -> str:
        """The full founder briefing. It is identical for every agent call, so it is prompt-cached."""
        parts = [
            f"# Founder profile: {self.name}",
            json.dumps(self.data, ensure_ascii=False, indent=2),
        ]
        if self.insights:
            parts += ["# Engagement insights", self.insights]
        parts.append("# Past posts (the reference for voice; sorted by engagement, highest first)")
        for platform, posts in self.posts.items():
            parts.append(f"## {platform}")
            for post in _sorted_by_engagement(posts):
                parts.append(f"### {post.get('topic', post.get('id'))} | {_engagement_label(post)}\n{post['text']}")
        return "\n\n".join(parts)


def list_profiles() -> list[str]:
    if not config.PROFILES_DIR.exists():
        return []
    return sorted(p.name for p in config.PROFILES_DIR.iterdir() if (p / "profile.json").exists())


def load_profile(profile_id: str) -> FounderProfile:
    folder = config.PROFILES_DIR / profile_id
    data = json.loads((folder / "profile.json").read_text(encoding="utf-8"))
    posts = {}
    posts_dir = folder / "posts"
    if posts_dir.exists():
        for path in sorted(posts_dir.glob("*.json")):
            posts[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    insights_path = folder / "insights.md"
    insights = insights_path.read_text(encoding="utf-8") if insights_path.exists() else ""
    return FounderProfile(id=profile_id, data=data, posts=posts, insights=insights)


def save_generated_voice(profile: FounderProfile, voice: dict) -> Path:
    path = config.PROFILES_DIR / profile.id / "voice_profile.generated.json"
    path.write_text(json.dumps(voice, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _sorted_by_engagement(posts: list[dict]) -> list[dict]:
    return sorted(posts, key=lambda p: p.get("likes") or p.get("reactions") or 0, reverse=True)


def _engagement_label(post: dict) -> str:
    if "likes" in post:
        return f"{post['likes']} likes"
    if "reactions" in post:
        return f"{post['reactions']} reactions, {post.get('comments', 0)} comments"
    return "engagement unknown"
