import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PROFILES_DIR = ROOT / "data" / "profiles"
OUTPUT_DIR = ROOT / "outputs"

MODEL = os.getenv("CONTENT_MODEL", "claude-opus-5-5")
# Effort controls how hard the model thinks. "medium" is fast enough for a live demo;
# set CONTENT_EFFORT=high in .env for the best writing quality.
EFFORT = os.getenv("CONTENT_EFFORT", "medium")

# A draft scoring below this (out of 10) on any platform goes back to the writer for a rewrite.
QUALITY_THRESHOLD = float(os.getenv("QUALITY_THRESHOLD", "8"))
MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", "2"))

# Estimate of how long a founder spends writing one story for three platforms by hand.
MANUAL_MINUTES_PER_STORY = 45
