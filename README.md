# Founder Content Engine

An AI content team that turns a founder's rough notes into ready-to-post content for **Instagram, LinkedIn and X**, written in the founder's own voice. It was built for Jag Chima (co-founder, IPLIX Media).

**Goal:** cut the time spent creating posts (about 45 min per story by hand, under 1 min with the tool) and raise engagement by applying what has worked on the founder's own accounts.

## How it works

```
Founder note / voice-note transcript / monthly recap   (or nothing: "plan my week")
        │
        ▼
 Strategist ── splits it into stories, or plans posts from the story backlog and content pillars
        │
        ▼
 Writer ────── drafts Instagram (caption + carousel), LinkedIn and X (tweets + thread), 3 hook options each
        │
        ▼
 Critic  ┐     scores 6 dimensions out of 10: hook, voice match, specificity, readability, platform fit, engagement
 Fact-   ├──── (run in parallel) flags any detail not in the founder's note
 checker ┘     + rule checks in code: X 280-char limit, #wmk on Instagram only, British spelling, no hype
        │
        ▼
 Editor ────── rewrites anything scoring below 8 or containing a made-up detail, then the review runs again
        │
        ▼
 Ready-to-post content pack, with before/after scores, saved as Markdown + JSON
```

Every agent shares one cached briefing: the founder's profile, content pillars, voice rules, engagement insights and past posts with their likes (`data/profiles/<id>/`).

## Key design decisions

- **No made-up facts.** The founder's past posts teach the voice only. A dedicated fact-checker blocks any event, person or detail that isn't in the note, because one false detail on a real founder's account would destroy trust.
- **Built from his own data.** Hook rules, post structure and the "one story per post" rule come from analysing which of Jag's posts performed best and worst (see `data/profiles/jag_chima/insights.md`).
- **Co-pilot, not autopilot.** The founder reviews and approves; the tool does the time-consuming 90%.
- **Multi-profile.** Add a folder in `data/profiles/` with someone's posts, and the voice analyst learns their style. It works for other founders or IPLIX's creators.
- **Swappable AI provider.** It runs on Google Gemini (free tier) or Claude with one setting. On Gemini it finds the models that are responding and falls back automatically when one is overloaded.
- **Automation-ready.** `run_pipeline.py` does a full run with no UI, so it can be scheduled weekly with cron.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # add GEMINI_API_KEY (free: https://aistudio.google.com/apikey)
streamlit run app.py          # dashboard
python run_pipeline.py --count 3                      # automated weekly pack
python run_pipeline.py --note "Ran 10K this morning..."  # note → posts
```

## Deploy (Streamlit Community Cloud)

1. Push this repo to GitHub (`.env` is git-ignored and never uploaded).
2. At share.streamlit.io: **Create app** → pick the repo, branch `main`, file `app.py`. Under Advanced settings, choose Python 3.12.
3. In **Secrets**, add:
   ```toml
   GEMINI_API_KEY = "your-key"
   ```
   Optional: add `APP_PASSWORD = "..."` to require a password before anyone can use the app.

## What I'd build next

- **Real engagement feedback loop:** pull actual likes and comments after posting, and retrain the critic's scoring on what really performed.
- **Auto-scheduling and publishing** through the Instagram Graph API, LinkedIn API and X API, after approval.
- **Telegram or WhatsApp bot:** the founder sends a voice note, and approved posts come back to his phone.
- **Carousel image rendering** in the brand's style, and a news or trend agent for timely industry posts.
- **Multi-founder SaaS** for IPLIX's talent and clients (personal branding at scale).
