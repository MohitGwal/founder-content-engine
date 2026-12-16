"""Typed outputs for every agent. The Claude API validates responses against these schemas."""

from typing import Literal

from pydantic import BaseModel, Field

Platform = Literal["instagram", "linkedin", "x"]


class ContentIdea(BaseModel):
    title: str = Field(description="Short internal title for the idea")
    pillar: str = Field(description="Which content pillar from the profile this belongs to")
    story: str = Field(description="The specific moment, story or insight the post is built on, with every concrete detail available")
    lesson: str = Field(description="The takeaway for business and life")
    source: str = Field(description="Where it came from: founder note, story backlog, or profile")
    why_it_will_engage: str = Field(description="Why this should perform, referring to what has worked for this founder before")


class IdeaList(BaseModel):
    ideas: list[ContentIdea]


class InstagramPost(BaseModel):
    hook_options: list[str] = Field(description="Exactly 3 alternative opening lines, each a different style")
    caption: str = Field(description="The full ready-to-post caption. Its first line is the strongest hook option")
    carousel_slides: list[str] = Field(description="5-8 short slide texts if this works as a carousel, otherwise an empty list")
    visual_suggestion: str = Field(description="What photo or visual to post with it")


class LinkedInPost(BaseModel):
    hook_options: list[str] = Field(description="Exactly 3 alternative opening lines, each a different style")
    post: str = Field(description="The full ready-to-post LinkedIn post. Its opening is the strongest hook option")


class XContent(BaseModel):
    tweets: list[str] = Field(description="Exactly 3 standalone tweets, each under 280 characters")
    thread: list[str] = Field(description="A 4-7 tweet thread; each tweet under 280 characters")


class ContentPack(BaseModel):
    instagram: InstagramPost
    linkedin: LinkedInPost
    x: XContent


class PlatformScore(BaseModel):
    platform: Platform
    hook: int = Field(description="1-10: would the first line stop someone scrolling?")
    voice_match: int = Field(description="1-10: would his followers believe he wrote it himself?")
    specificity: int = Field(description="1-10: concrete details and a real story, not generic advice")
    readability: int = Field(description="1-10: easy to read on a phone")
    platform_fit: int = Field(description="1-10: follows this platform's best practices")
    engagement_trigger: int = Field(description="1-10: naturally invites comments, saves or shares")
    invented_facts: list[str] = Field(description="Any facts, numbers, names or events not supported by the input or profile. Empty if none")
    fixes: list[str] = Field(description="Specific, actionable changes that would raise the score")

    @property
    def overall(self) -> float:
        parts = [self.hook, self.voice_match, self.specificity, self.readability, self.platform_fit, self.engagement_trigger]
        score = sum(parts) / len(parts)
        # Invented facts are a hard failure for a real founder's account.
        return round(min(score, 5.0) if self.invented_facts else score, 1)


class Critique(BaseModel):
    scores: list[PlatformScore]

    def for_platform(self, platform: str) -> PlatformScore | None:
        return next((s for s in self.scores if s.platform == platform), None)


class FactIssue(BaseModel):
    platform: Platform
    location: str = Field(description="Where the line is, e.g. 'caption', 'carousel slide 4', 'hook option 2', 'post', 'tweet 1', 'thread 3'")
    quote: str = Field(description="The exact unsupported text")
    reason: str = Field(description="What in it is not supported by the idea")
    severity: Literal["fabricated", "minor"] = Field(
        description="fabricated = a concrete event, person, object, gift, quote, number or claim about the business that didn't happen or isn't given; "
        "minor = a small embellishment of something that did happen"
    )


class FactCheck(BaseModel):
    issues: list[FactIssue] = Field(description="Every unsupported detail. Empty if everything is supported")


class VoiceProfile(BaseModel):
    summary: str
    post_structure: str
    signature_phrases: list[str]
    formatting_rules: list[str]
    do: list[str]
    dont: list[str]
    patterns_that_perform: list[str]
    patterns_that_underperform: list[str]
