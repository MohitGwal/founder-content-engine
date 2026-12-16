"""The content team. Each agent is one focused Claude call with a typed output.

  Strategist  -> picks what to post (from a founder note, or from pillars + story backlog)
  Writer      -> drafts Instagram, LinkedIn and X versions in the founder's voice
  Critic      -> scores each draft against an engagement rubric
  Fact-checker -> flags any detail not in the founder's input (every caption, slide, hook and tweet)
  Editor      -> rewrites weak drafts using the critic's and fact-checker's findings
  Voice analyst -> learns a voice profile from past posts (for onboarding new people)
"""

import json

from .llm import structured_call, system_blocks
from .profile import FounderProfile
from .schemas import ContentIdea, ContentPack, Critique, FactCheck, IdeaList, VoiceProfile

# Shared by every agent and placed before the founder context, so the whole prefix is cached.
TEAM_INSTRUCTIONS = """You are part of an AI content team that ghostwrites social media content for the founder described below. Everything you write will be posted under the founder's own name, so it must sound exactly like them: their structure, rhythm, spelling, values and humour, as shown in the profile and past posts.

## Non-negotiable rules
- Never invent facts. A post may only describe what happened using details from THIS story's input. No made-up numbers, names, places, quotes, dialogue, dates or events. If a detail would help but isn't given, write around it or reflect on it instead.
- Past posts are for learning the founder's voice ONLY. Never reuse events or details from them as if they happened this time (e.g. who was met, what was given or said, what was seen). Stable background facts from the profile (ventures, years of involvement, marathons completed) may be mentioned.
- Follow the profile's voice rules (spelling, emoji use, hashtag rules, phrases to avoid) on every platform.
- No hype, no hard selling, no generic motivational cliches. A real moment first, the lesson second.

## What drives engagement for this founder (from their own data)
- The first line decides everything. Their best post opened with a surprise ("I won the Sydney Marathon today. Well, not quite.") and got 5x the likes of a soft-opening post on the same race.
- Honest stories that admit a flaw, then land one clear lesson, outperform polished announcements.
- Monthly recaps underperform: one story per post beats a list of highlights.
- They rarely ask their audience anything. A natural closing question (not "What do you think?") invites real comments.

## Platform playbook
INSTAGRAM
- Only the first ~125 characters show before "more": the first line must be the hook.
- 150-350 words, short paragraphs, many one-line paragraphs for rhythm.
- Follow the profile's hashtag rules (#wmk on personal or reflective posts; no hashtag walls).
- Carousel slides (when the story suits one): slide 1 is the hook, one idea per slide, last slide is the lesson or a question. Max ~25 words per slide.

LINKEDIN
- Only the first ~210 characters show before "see more": open with the lesson or a tension, not with background.
- 150-300 words. Frame the personal story around a leadership or business lesson.
- End with a specific question for the reader. 0-3 hashtags, usually none. Never #wmk.

X
- Standalone tweets: one sharp, quotable idea each, under 280 characters, no hashtags, no emojis. Opinionated and plain-spoken, like the founder's past tweets.
- Thread: tweet 1 must work on its own as a hook; each tweet under 280 characters; build the story; the last tweet lands the lesson.
"""


def _system(profile: FounderProfile) -> list[dict]:
    return system_blocks(TEAM_INSTRUCTIONS, profile.context())


def strategist_from_input(profile: FounderProfile, founder_input: str, max_ideas: int) -> list[ContentIdea]:
    prompt = f"""ROLE: Content strategist.

The founder has shared the note below (it may be a rough thought, a voice-note transcript, an event summary or a monthly recap).

Turn it into post ideas:
- If it contains one story, return exactly 1 idea.
- If it contains several distinct stories (e.g. a recap), split them into separate ideas, one story each, and return the {max_ideas} with the most engagement potential (fewer if there aren't that many).
- Keep every concrete detail from the note in each idea's story. Do not add details that aren't there.
- Map each idea to one of the profile's content pillars.

FOUNDER NOTE:
\"\"\"
{founder_input}
\"\"\""""
    ideas = structured_call(_system(profile), prompt, IdeaList).ideas
    return ideas[:max_ideas]


def strategist_plan(profile: FounderProfile, count: int, extra_context: str = "") -> list[ContentIdea]:
    prompt = f"""ROLE: Content strategist.

Plan the founder's next {count} posts. Draw from:
1. The story backlog: stories they've mentioned or promised but never told as their own post (look in the insights and in past posts, e.g. "I'll share more about..."). These are the strongest source because they're real.
2. Stories inside past recaps that deserve their own post.
3. Their content pillars, spread across different pillars so the feed stays varied.

Every idea must be built on real material from the profile or posts, never on invented events. Prefer angles that fit the patterns that perform best for this founder.
{f'''
ADDITIONAL CONTEXT FROM THE FOUNDER:
"""
{extra_context}
"""''' if extra_context.strip() else ""}"""
    return structured_call(_system(profile), prompt, IdeaList).ideas[:count]


def writer(profile: FounderProfile, idea: ContentIdea) -> ContentPack:
    prompt = f"""ROLE: Ghostwriter.

Write this idea for all three platforms in the founder's voice. Each platform gets its own native version, not the same text copied.

For Instagram and LinkedIn, write 3 hook options in different styles (e.g. surprise/twist, bold lesson, vivid moment), then use the strongest one to open the post.

Use only the details in this idea. Where the story is thin, add depth through the founder's reflection and lesson, not through new events.

IDEA:
{idea.model_dump_json(indent=2)}"""
    return structured_call(_system(profile), prompt, ContentPack)


def critic(profile: FounderProfile, idea: ContentIdea, pack: ContentPack) -> Critique:
    prompt = f"""ROLE: Engagement critic. You did not write these drafts; judge them strictly.

STEP 1 - FACT CHECK (most important). Go through every draft sentence that describes something happening: an action, event, person, object, quote, number or reaction. Check it against the IDEA below. Anything not stated in the idea's story or lesson, and not a stable background fact in the profile, goes in invented_facts, quoted exactly. Details copied from the founder's PAST posts count as invented unless the idea repeats them. Be thorough: a false detail on a real founder's account is the worst possible failure.

STEP 2 - SCORE each platform (instagram, linkedin, x) from 1 to 10 on every rubric dimension. Be strict and calibrated:
- 9-10: as strong as the founder's best-performing posts; ready to post unchanged. Rare.
- 7-8: solid, but a specific improvement would clearly lift it.
- 5-6 or below: generic, off-voice, weak hook, typos, or breaks platform rules.
Check voice against the past posts: British spelling, no hype, rarely emojis, the hashtag rules, their story-then-lesson structure. Penalise generic lines that could have been written by anyone.

STEP 3 - FIXES: specific enough for an editor to apply directly (quote the line to change and say what to change it to).

IDEA THE DRAFTS ARE BASED ON:
{idea.model_dump_json(indent=2)}

DRAFTS:
{pack.model_dump_json(indent=2)}"""
    return structured_call(_system(profile), prompt, Critique)


def fact_checker(profile: FounderProfile, idea: ContentIdea, pack: ContentPack) -> FactCheck:
    prompt = f"""ROLE: Fact-checker. Your only job is accuracy; ignore style and quality.

These drafts will be posted under a real founder's name. Check EVERY piece of text: the Instagram caption, every carousel slide, every hook option, the LinkedIn post, every tweet and every thread tweet.

Flag any text that states something happened, or gives a detail (a person, action, object, gift, quote, dialogue, number, place, reaction or feeling attributed to someone else) that is NOT in the IDEA below.

Allowed (do NOT flag at all):
- Details stated in the idea's story or lesson.
- The founder's own reflections, opinions, feelings, values, lessons and general statements (e.g. "I'll take these moments over any report", "it always grounds me"). These are his voice, not factual claims.
- Stable background facts from the profile (e.g. ventures, years supporting Unique Home, number of marathons).

Severity:
- fabricated: a concrete event, person, object, gift, quote/dialogue, number, place, or claim about how his businesses operate that is not given. Details that appear in his PAST posts but not in this idea are fabricated: past events must not be presented as happening this time.
- minor: a small embellishment of something that did happen (e.g. describing a scene's atmosphere or adding an implied action).

When unsure whether a line is a reflection or a factual claim, treat it as a reflection and don't flag it.

IDEA:
{idea.model_dump_json(indent=2)}

DRAFTS:
{pack.model_dump_json(indent=2)}"""
    return structured_call(_system(profile), prompt, FactCheck)


def editor(profile: FounderProfile, idea: ContentIdea, pack: ContentPack, critique: Critique, rule_issues: list[str]) -> ContentPack:
    issues = "\n".join(f"- {i}" for i in rule_issues) or "- none"
    prompt = f"""ROLE: Editor.

Improve these drafts using the critic's feedback and the automated checks. First delete or rewrite every line containing an invented fact (replace it with reflection, not a different invented detail). Then apply every fix, and keep whatever already works. Return the complete improved content for all three platforms.

IDEA:
{idea.model_dump_json(indent=2)}

CURRENT DRAFTS:
{pack.model_dump_json(indent=2)}

CRITIC FEEDBACK:
{critique.model_dump_json(indent=2)}

AUTOMATED CHECK FAILURES:
{issues}"""
    return structured_call(_system(profile), prompt, ContentPack)


def voice_analyst(profile: FounderProfile) -> VoiceProfile:
    prompt = """ROLE: Voice analyst.

Study the past posts and their engagement numbers. Describe how this person writes precisely enough that a ghostwriter could imitate them, and which patterns perform best and worst. Base every point on evidence in the posts."""
    return structured_call(_system(profile), prompt, VoiceProfile)


def dump(model) -> str:
    return json.dumps(model.model_dump(), ensure_ascii=False, indent=2)
