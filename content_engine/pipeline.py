"""Orchestrates the agents: idea -> draft -> critique -> (rewrite -> re-critique) -> final."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import agents, config, llm, rules
from .profile import FounderProfile
from .schemas import ContentIdea, ContentPack, Critique

PLATFORMS = ("instagram", "linkedin", "x")
StepCallback = Callable[[str], None]


@dataclass
class StoryResult:
    idea: ContentIdea
    final: ContentPack
    final_critique: Critique
    first_critique: Critique
    rule_issues: list[str]
    revisions: int
    seconds: float
    log: list[str] = field(default_factory=list)

    def score(self, platform: str, first: bool = False) -> float | None:
        s = (self.first_critique if first else self.final_critique).for_platform(platform)
        return s.overall if s else None

    def to_dict(self) -> dict:
        return {
            "idea": self.idea.model_dump(),
            "content": self.final.model_dump(),
            "scores": {p: {"first_draft": self.score(p, first=True), "final": self.score(p)} for p in PLATFORMS},
            "critique": self.final_critique.model_dump(),
            "remaining_rule_issues": self.rule_issues,
            "revisions": self.revisions,
            "seconds": round(self.seconds, 1),
            "log": self.log,
        }


def _needs_revision(critique: Critique, issues: list[str]) -> bool:
    if issues:
        return True
    return any(s.overall < config.QUALITY_THRESHOLD for s in critique.scores) or len(critique.scores) < len(PLATFORMS)


def run_story(profile: FounderProfile, idea: ContentIdea, on_step: StepCallback | None = None) -> StoryResult:
    start = time.time()
    log: list[str] = []

    def step(msg: str) -> None:
        line = f"[{idea.title}] {msg}"
        log.append(msg)
        if on_step:
            on_step(line)

    step("Writer: drafting Instagram, LinkedIn and X versions")
    pack = agents.writer(profile, idea)

    step("Critic + Fact-checker: reviewing drafts")
    critique, issues = _review(profile, idea, pack, step)
    first_critique = critique
    step("First draft scores: " + _score_line(critique) + (f" | {len(issues)} rule issue(s)" if issues else ""))

    revisions = 0
    while revisions < config.MAX_REVISIONS and _needs_revision(critique, issues):
        revisions += 1
        step(f"Editor: rewriting with the review findings (round {revisions})")
        pack = agents.editor(profile, idea, pack, critique, issues)
        step("Critic + Fact-checker: re-reviewing")
        critique, issues = _review(profile, idea, pack, step)
        step("Revised scores: " + _score_line(critique))

    step(f"Done in {time.time() - start:.0f}s")
    return StoryResult(idea, pack, critique, first_critique, issues, revisions, time.time() - start, log)


def _review(profile: FounderProfile, idea: ContentIdea, pack: ContentPack, step: StepCallback) -> tuple[Critique, list[str]]:
    """Critic and fact-checker run in parallel. Fact-check findings are merged into the critique's
    invented_facts, which caps that platform's score and sends them to the editor."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        critique_job = pool.submit(agents.critic, profile, idea, pack)
        facts_job = pool.submit(agents.fact_checker, profile, idea, pack)
        critique, facts = critique_job.result(), facts_job.result()

    fabricated = 0
    for issue in facts.issues:
        score = critique.for_platform(issue.platform)
        if not score:
            continue
        flag = f'{issue.location}: "{issue.quote}" ({issue.reason})'
        if issue.severity == "fabricated":
            fabricated += 1
            if flag not in score.invented_facts:
                score.invented_facts.append(flag)  # caps the score and must be fixed
        else:
            score.fixes.append(f"Tone down embellishment in {flag}")  # editor softens it, no penalty
    if facts.issues:
        step(f"Fact-checker: {fabricated} fabricated, {len(facts.issues) - fabricated} minor")
    return critique, rules.check(pack)


def run_many(profile: FounderProfile, ideas: list[ContentIdea], on_step: StepCallback | None = None) -> list[StoryResult]:
    """Runs each story's pipeline in parallel; results keep the ideas' order."""
    if not ideas:
        return []
    with ThreadPoolExecutor(max_workers=min(llm.max_parallel(), len(ideas))) as pool:
        return list(pool.map(lambda idea: run_story(profile, idea, on_step), ideas))


def _score_line(critique: Critique) -> str:
    return ", ".join(f"{s.platform} {s.overall}" for s in critique.scores)
