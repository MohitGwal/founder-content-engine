"""Streamlit dashboard for the content engine.  Run:  streamlit run app.py"""

import hmac
import json
import os
import time

import streamlit as st

st.set_page_config(page_title="Founder Content Engine", page_icon="✍️", layout="wide")

# On Streamlit Cloud, keys live in the app's Secrets settings instead of a .env file.
try:
    for _key, _value in st.secrets.items():
        if isinstance(_value, str):
            os.environ.setdefault(_key, _value)
except Exception:  # no secrets file when running locally
    pass

from content_engine import agents, config, llm, pipeline, storage  # noqa: E402  (needs the env vars above)
from content_engine.profile import list_profiles, load_profile, save_generated_voice  # noqa: E402


def _password_gate() -> None:
    """If APP_PASSWORD is set, only people with the password can use the app (and the API quota)."""
    password = os.getenv("APP_PASSWORD")
    if not password or st.session_state.get("authenticated"):
        return
    st.title("✍️ Founder Content Engine")
    entered = st.text_input("Password", type="password")
    if entered:
        if hmac.compare_digest(entered, password):
            st.session_state["authenticated"] = True
            st.rerun()
        st.error("Incorrect password.")
    st.stop()


_password_gate()

PLATFORM_LABELS = {"instagram": "Instagram", "linkedin": "LinkedIn", "x": "X"}
EXAMPLE_NOTE = (
    "Back in Jalandhar this weekend with my son. Visited Unique Home again, Bibi ji asked about the "
    "Sarkar launch. Also did a 10K on Sunday morning, first proper run where the foot felt fine since Sydney. "
    "Thinking a lot about how recovery needs a plan, same as building a business."
)


# ---------- sidebar ----------
with st.sidebar:
    st.title("✍️ Content Engine")
    profiles = list_profiles()
    if not profiles:
        st.error("No profiles found in data/profiles/.")
        st.stop()
    profile_id = st.selectbox("Founder profile", profiles, format_func=lambda p: p.replace("_", " ").title())
    profile = load_profile(profile_id)

    st.caption(profile.data.get("headline", ""))
    for key, p in profile.data.get("platforms", {}).items():
        st.caption(f"**{PLATFORM_LABELS.get(key, key)}**: {p['followers']:,} followers · {p['activity']}")

    st.divider()
    if llm.api_key_configured():
        st.success(f"AI connected\n\n{llm.describe()}")
    else:
        st.error("No API key found. Copy `.env.example` to `.env` and add GEMINI_API_KEY (free) or ANTHROPIC_API_KEY.")
    u = llm.usage
    if u["calls"]:
        st.caption(f"This session: {u['calls']} API calls · {u['cache_read_tokens']:,} tokens from cache")


# ---------- helpers ----------
def run_with_status(label: str, make_ideas):
    """Runs strategist + per-story pipelines, streaming agent steps into a status box."""
    status = st.status(label, expanded=True)
    start = time.time()
    try:
        status.write("🧭 Strategist: choosing stories...")
        ideas = make_ideas()
        for i, idea in enumerate(ideas, 1):
            status.write(f"  {i}. **{idea.title}** · {idea.pillar}")
        status.write(f"✍️ Writer → 🔍 Critic → 🛠️ Editor running for {len(ideas)} stor{'y' if len(ideas) == 1 else 'ies'} in parallel...")
        results = pipeline.run_many(profile, ideas)
        for r in results:
            for line in r.log:
                status.write(f"`{r.idea.title}` · {line}")
    except llm.ContentEngineError as e:
        status.update(label="Failed", state="error")
        st.error(str(e))
        return None
    elapsed = time.time() - start
    status.update(label=f"Done in {elapsed:.0f}s", state="complete", expanded=False)
    return results, elapsed


def render_results(stories: list[dict], elapsed: float | None = None):
    if elapsed is not None:
        manual = config.MANUAL_MINUTES_PER_STORY * len(stories)
        c1, c2, c3 = st.columns(3)
        c1.metric("Posts ready", f"{len(stories) * 3}", help="stories × 3 platforms")
        c2.metric("Time taken", f"{elapsed / 60:.1f} min", f"-{manual - elapsed / 60:.0f} min vs by hand", delta_color="inverse")
        avg_first = _avg([s["scores"][p]["first_draft"] for s in stories for p in pipeline.PLATFORMS])
        avg_final = _avg([s["scores"][p]["final"] for s in stories for p in pipeline.PLATFORMS])
        c3.metric("Avg engagement score", f"{avg_final}/10", f"{avg_final - avg_first:+.1f} after critic loop")

    for story in stories:
        idea, content, scores = story["idea"], story["content"], story["scores"]
        st.subheader(idea["title"])
        st.caption(f"Pillar: {idea['pillar']} · Source: {idea['source']}")
        st.info(f"**Why it should engage:** {idea['why_it_will_engage']}")

        tabs = st.tabs([f"{PLATFORM_LABELS[p]}  ·  {scores[p]['final']}/10" for p in pipeline.PLATFORMS])
        with tabs[0]:
            ig = content["instagram"]
            _score_row(story, "instagram")
            st.code(ig["caption"], language=None, wrap_lines=True)
            if ig["carousel_slides"]:
                with st.expander(f"Carousel ({len(ig['carousel_slides'])} slides)"):
                    for i, s in enumerate(ig["carousel_slides"], 1):
                        st.markdown(f"**Slide {i}:** {s}")
            st.caption(f"📷 Visual: {ig['visual_suggestion']}")
            _hooks(ig["hook_options"])
        with tabs[1]:
            li = content["linkedin"]
            _score_row(story, "linkedin")
            st.code(li["post"], language=None, wrap_lines=True)
            _hooks(li["hook_options"])
        with tabs[2]:
            x = content["x"]
            _score_row(story, "x")
            st.markdown("**Standalone tweets**")
            for t in x["tweets"]:
                st.code(t, language=None, wrap_lines=True)
                st.caption(f"{len(t)}/280")
            st.markdown("**Thread**")
            st.code("\n\n".join(f"{i}/ {t}" for i, t in enumerate(x["thread"], 1)), language=None, wrap_lines=True)
        unverified = [f for c in story["critique"]["scores"] for f in c.get("invented_facts", [])]
        if unverified:
            st.error("⚠️ Unverified details. Remove or confirm before posting:\n\n" + "\n".join(f"- {f}" for f in unverified))
        if story.get("remaining_rule_issues"):
            st.warning("Check before posting: " + " ".join(story["remaining_rule_issues"]))
        st.divider()


def _score_row(story: dict, platform: str):
    s = story["scores"][platform]
    critique = next((c for c in story["critique"]["scores"] if c["platform"] == platform), None)
    cols = st.columns(7)
    cols[0].metric("Score", s["final"], None if s["first_draft"] is None else round(s["final"] - s["first_draft"], 1))
    if critique:
        for col, key in zip(cols[1:], ["hook", "voice_match", "specificity", "readability", "platform_fit", "engagement_trigger"]):
            col.metric(key.replace("_", " ").title(), critique[key])


def _hooks(options: list[str]):
    with st.expander("Alternative hooks"):
        for h in options:
            st.markdown(f"- {h}")


def _avg(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else 0.0


def _show_and_save(result, source: str, label: str):
    results, elapsed = result
    folder = storage.save_pack(profile.id, results, label, source)
    st.session_state["last"] = ([r.to_dict() for r in results], elapsed)
    st.toast(f"Saved to {folder.relative_to(config.ROOT)}")


# ---------- main ----------
st.title(f"Content for {profile.name}")
tab_story, tab_plan, tab_library, tab_voice = st.tabs(["📝 Story → Posts", "🗓️ Plan my week", "📚 Content library", "🎙️ Voice profile"])

with tab_story:
    st.markdown("Drop in a rough note, a voice-note transcript or a monthly recap. "
                "The agents find the stories, write them for all three platforms, and score and improve them.")
    note = st.text_area("Founder note", value=EXAMPLE_NOTE, height=160)
    max_posts = st.slider("Max stories to pull from the note", 1, 4, 2)
    if st.button("Generate posts", type="primary", disabled=not llm.api_key_configured() or not note.strip()):
        result = run_with_status("Agents at work", lambda: agents.strategist_from_input(profile, note, max_posts))
        if result:
            _show_and_save(result, "founder note", "from-note")
    if st.session_state.get("last"):
        render_results(*st.session_state["last"])

with tab_plan:
    st.markdown("No input needed. The strategist plans posts from the **story backlog** (stories mentioned but never told) "
                "and the **content pillars**, then the full pipeline writes them. The same run is available as "
                "`python run_pipeline.py` for a weekly schedule.")
    st.markdown("**Pillars:** " + " · ".join(profile.pillars))
    count = st.slider("Number of stories", 1, 6, 3)
    extra = st.text_input("Anything happening this week? (optional)", placeholder="e.g. Sarkar's new drop launches Friday")
    if st.button("Plan and write my week", type="primary", disabled=not llm.api_key_configured()):
        result = run_with_status("Planning the week", lambda: agents.strategist_plan(profile, count, extra))
        if result:
            _show_and_save(result, "content plan (pillars + story backlog)", "weekly-pack")
            st.success("Done. Results are shown in the Story → Posts tab and saved to the Content library.")

with tab_library:
    packs = storage.list_packs(profile.id)
    if not packs:
        st.info("No content generated yet.")
    else:
        chosen = st.selectbox("Saved packs", packs, format_func=lambda p: p.name)
        pack = storage.load_pack(chosen)
        st.caption(f"Created {pack['created']} · source: {pack['source']}")
        st.download_button("Download as Markdown", (chosen / "pack.md").read_text(encoding="utf-8"),
                           file_name=f"{chosen.name}.md")
        render_results(pack["stories"])

with tab_voice:
    st.markdown("Everything the agents know about the founder. To onboard someone new, add a folder to "
                "`data/profiles/` with their posts, and the voice analyst learns their style automatically.")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Voice rules (profile.json)**")
        st.json(profile.data.get("voice", {}), expanded=True)
    with c2:
        generated = config.PROFILES_DIR / profile.id / "voice_profile.generated.json"
        st.markdown("**Voice learnt from posts (AI analysis)**")
        if st.button("Analyse posts", disabled=not llm.api_key_configured()):
            with st.spinner("Voice analyst reading past posts..."):
                try:
                    vp = agents.voice_analyst(profile)
                    save_generated_voice(profile, vp.model_dump())
                except llm.ContentEngineError as e:
                    st.error(str(e))
        if generated.exists():
            st.json(json.loads(generated.read_text(encoding="utf-8")), expanded=True)
    with st.expander("Engagement insights"):
        st.markdown(profile.insights or "_No insights.md for this profile._")
    with st.expander(f"Past posts ({sum(len(v) for v in profile.posts.values())})"):
        for platform, posts in profile.posts.items():
            st.markdown(f"**{PLATFORM_LABELS.get(platform, platform)}**: {len(posts)} posts")
