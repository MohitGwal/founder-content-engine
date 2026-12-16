"""Automated content run. No UI needed, so it can be scheduled (cron, GitHub Actions, etc.).

Examples:
  python run_pipeline.py                         # plan and write 3 posts from Jag's pillars and story backlog
  python run_pipeline.py --count 5
  python run_pipeline.py --note "Ran 10K in Delhi this morning..."   # turn a founder note into posts
  python run_pipeline.py --note-file notes/week48.txt
  python run_pipeline.py --profile someone_else  # any folder in data/profiles/

Weekly schedule (every Monday 8am), via `crontab -e`:
  0 8 * * 1 cd /path/to/Iplix && .venv/bin/python run_pipeline.py --count 5
"""

import argparse
import sys
import time
from pathlib import Path

from content_engine import agents, config, llm, pipeline, storage
from content_engine.profile import list_profiles, load_profile


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a ready-to-post content pack.")
    parser.add_argument("--profile", default="jag_chima", choices=list_profiles())
    parser.add_argument("--count", type=int, default=3, help="number of stories to write (1-6)")
    parser.add_argument("--note", help="a founder note to turn into posts")
    parser.add_argument("--note-file", type=Path, help="read the founder note from a file")
    args = parser.parse_args()

    if not llm.api_key_configured():
        print("No API key found. Copy .env.example to .env and add GEMINI_API_KEY (free) or ANTHROPIC_API_KEY.", file=sys.stderr)
        return 1

    note = args.note_file.read_text(encoding="utf-8") if args.note_file else args.note
    count = max(1, min(args.count, 6))
    profile = load_profile(args.profile)
    start = time.time()

    try:
        if note:
            print(f"Strategist: finding stories in the note for {profile.name}...")
            ideas = agents.strategist_from_input(profile, note, count)
            source, label = "founder note", "from-note"
        else:
            print(f"Strategist: planning {count} posts for {profile.name} from pillars and story backlog...")
            ideas = agents.strategist_plan(profile, count)
            source, label = "content plan (pillars + story backlog)", "weekly-pack"

        for i, idea in enumerate(ideas, 1):
            print(f"  {i}. {idea.title} [{idea.pillar}]")

        results = pipeline.run_many(profile, ideas, on_step=print)
    except llm.ContentEngineError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    folder = storage.save_pack(profile.id, results, label, source)
    minutes = (time.time() - start) / 60
    manual = config.MANUAL_MINUTES_PER_STORY * len(results)

    print("\nSummary")
    for r in results:
        scores = ", ".join(f"{p} {r.score(p, first=True)} -> {r.score(p)}" for p in pipeline.PLATFORMS)
        print(f"  - {r.idea.title}: {scores}")
    print(f"\n{len(results)} stories x 3 platforms in {minutes:.1f} min (vs ~{manual} min by hand)")
    print(f"{llm.describe()}: {llm.usage['calls']} calls, {llm.usage['cache_read_tokens']:,} tokens served from cache")
    print(f"Saved to {folder / 'pack.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
