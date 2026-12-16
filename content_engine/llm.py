"""Single entry point for LLM calls, with two interchangeable providers:

  gemini     Google Gemini (free tier available)  - needs GEMINI_API_KEY
  anthropic  Claude                               - needs ANTHROPIC_API_KEY

Every agent calls structured_call() and gets back a validated Pydantic object, whichever
provider is behind it. Provider choice: LLM_PROVIDER in .env, or auto-detected from the key present.
"""

import os
import re
import threading
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from . import config

T = TypeVar("T", bound=BaseModel)


class ContentEngineError(RuntimeError):
    """An error that is safe to show to the user as-is."""


_lock = threading.Lock()
usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0}


# ---------- provider selection ----------
def provider() -> str:
    chosen = os.getenv("LLM_PROVIDER", "").strip().lower()
    if chosen in ("gemini", "anthropic"):
        return chosen
    if _gemini_key():
        return "gemini"
    return "anthropic"


def _gemini_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def api_key_configured() -> bool:
    if provider() == "gemini":
        return bool(_gemini_key())
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


def describe() -> str:
    if provider() == "gemini":
        return f"Gemini · {os.getenv('GEMINI_MODEL') or _gemini_model_cache or 'newest Flash (auto)'}"
    return f"Claude · {config.MODEL} · effort {config.EFFORT}"


def max_parallel() -> int:
    # The Gemini free tier allows only a few requests per minute, so run fewer stories at once.
    default = 2 if provider() == "gemini" else 4
    return int(os.getenv("MAX_PARALLEL", default))


def system_blocks(instructions: str, founder_context: str) -> list[dict]:
    """Shared instructions + founder context. Identical for every agent, so providers can cache it."""
    return [
        {"type": "text", "text": instructions},
        {"type": "text", "text": founder_context, "cache_control": {"type": "ephemeral"}},
    ]


def structured_call(system: list[dict], prompt: str, schema: type[T], max_tokens: int = 16000) -> T:
    if provider() == "gemini":
        return _gemini_call(system, prompt, schema)
    return _anthropic_call(system, prompt, schema, max_tokens)


def _record(input_tokens, output_tokens, cached) -> None:
    with _lock:
        usage["calls"] += 1
        usage["input_tokens"] += input_tokens or 0
        usage["output_tokens"] += output_tokens or 0
        usage["cache_read_tokens"] += cached or 0


# ---------- Gemini ----------
_gemini_client = None
_gemini_model_cache: str | None = None  # the last model that answered successfully
_SKIP = ("image", "tts", "audio", "live", "lite", "embedding", "exp", "computer", "robotics", "nano")


_gemini_candidates_cache: list[str] | None = None
# Overloaded (503), slow (504), rate-limited (429) or server errors: worth trying another model.
_FALLBACK_CODES = {429, 500, 502, 503, 504}


def _gemini():
    global _gemini_client
    if _gemini_client is None:
        from google import genai
        from google.genai import types

        # Keep SDK retries short: if a model is overloaded we switch model instead of waiting.
        retry = types.HttpRetryOptions(attempts=2, initial_delay=2, max_delay=8, http_status_codes=[500, 503])
        _gemini_client = genai.Client(
            api_key=_gemini_key(),
            http_options=types.HttpOptions(retry_options=retry, timeout=120_000),
        )
    return _gemini_client


def _version(name: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", name.split("-flash")[0])]


def _ping(model: str) -> float | None:
    """Seconds a tiny request takes on this model, or None if it's busy/unavailable."""
    import time

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=_gemini_key(), http_options=types.HttpOptions(timeout=20_000))
    start = time.time()
    try:
        client.models.generate_content(model=model, contents="Reply with OK")
        return time.time() - start
    except Exception:
        return None


def _gemini_candidates() -> list[str]:
    """Models to try, best first. On first use, every stable Flash model is pinged in parallel
    and responsive ones are tried first (fastest first); busy ones stay as later fallbacks.
    Lite models are a last resort."""
    global _gemini_candidates_cache
    with _lock:
        if _gemini_candidates_cache is None:
            from concurrent.futures import ThreadPoolExecutor

            try:
                names = [
                    m.name.removeprefix("models/")
                    for m in _gemini().models.list()
                    if "generateContent" in (m.supported_actions or [])
                ]
            except Exception as e:
                raise _gemini_error(e) from e
            usable = [n for n in names if "preview" not in n and "latest" not in n]
            flash = sorted((n for n in usable if "flash" in n and not any(s in n for s in _SKIP)), key=_version, reverse=True)[:5]
            lite = sorted((n for n in usable if "flash-lite" in n and not any(s in n for s in _SKIP if s != "lite")), key=_version, reverse=True)[:2]

            with ThreadPoolExecutor(max_workers=8) as pool:
                timings = dict(zip(flash, pool.map(_ping, flash)))
            responsive = sorted((m for m in flash if timings[m] is not None), key=lambda m: timings[m])
            busy = [m for m in flash if timings[m] is None]
            # Busy models can take minutes to fail, so fast lite models are tried before them.
            _gemini_candidates_cache = responsive + lite + busy
            print(f"[llm] Gemini models: responsive={responsive} busy={busy} last-resort={lite}")
        ordered = [os.getenv("GEMINI_MODEL"), _gemini_model_cache, *_gemini_candidates_cache]
    return list(dict.fromkeys(m for m in ordered if m))


def _gemini_call(system: list[dict], prompt: str, schema: type[T]) -> T:
    global _gemini_model_cache
    from google.genai import errors, types

    cfg = types.GenerateContentConfig(
        system_instruction="\n\n".join(b["text"] for b in system),
        response_mime_type="application/json",
        response_schema=schema,
    )
    last_error: Exception | None = None
    for model in _gemini_candidates():
        try:
            response = _gemini().models.generate_content(model=model, contents=prompt, config=cfg)
            _gemini_model_cache = model  # stick with a model that works
            break
        except errors.APIError as e:
            if e.code not in _FALLBACK_CODES and e.code != 404:
                raise _gemini_error(e) from e
            print(f"[llm] {model} unavailable ({e.code}); trying the next model")
            last_error = e  # busy, rate-limited or retired: try the next model
        except Exception as e:  # timeouts and network errors
            print(f"[llm] {model} failed ({type(e).__name__}); trying the next model")
            last_error = e
    else:
        global _gemini_candidates_cache
        with _lock:
            _gemini_candidates_cache = None  # re-check which models respond on the next attempt
            _gemini_model_cache = None
        raise ContentEngineError(
            "All Gemini models are busy or rate-limited right now. Wait a minute and try again."
        ) from last_error

    meta = response.usage_metadata
    if meta:
        _record(meta.prompt_token_count, meta.candidates_token_count, meta.cached_content_token_count)

    if isinstance(response.parsed, schema):
        return response.parsed
    try:
        return schema.model_validate_json(response.text or "")
    except ValidationError as e:
        reason = response.candidates[0].finish_reason if response.candidates else "unknown"
        raise ContentEngineError(f"Gemini returned an unexpected format (finish reason: {reason}). Please try again.") from e


def _gemini_error(e: Exception) -> ContentEngineError:
    from google.genai import errors

    if isinstance(e, errors.ClientError):
        msg = (e.message or "").lower()
        if e.code in (401, 403) or "api key" in msg:
            return ContentEngineError("The Gemini API key is missing or invalid. Check GEMINI_API_KEY in .env.")
        if e.code == 404:
            return ContentEngineError(f"Gemini model not found. Remove GEMINI_MODEL from .env to auto-select one. ({e.message})")
        if e.code == 429:
            return ContentEngineError("Gemini free-tier limit reached. Wait a minute and try again, or generate fewer stories at once.")
        return ContentEngineError(f"Gemini rejected the request: {e.message}")
    if isinstance(e, errors.ServerError):
        return ContentEngineError("Gemini is temporarily unavailable. Try again shortly.")
    return ContentEngineError(f"Couldn't reach Gemini: {e}")


# ---------- Anthropic (Claude) ----------
_anthropic_client = None


def _anthropic_call(system: list[dict], prompt: str, schema: type[T], max_tokens: int) -> T:
    import anthropic

    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.Anthropic(max_retries=3)
    try:
        response = _anthropic_client.beta.messages.parse(
            model=config.MODEL,
            max_tokens=max_tokens,
            # If a safety classifier declines, the API retries on a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": config.EFFORT},
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
        )
    except anthropic.AuthenticationError as e:
        raise ContentEngineError("The Anthropic API key is missing or invalid. Check ANTHROPIC_API_KEY in .env.") from e
    except anthropic.PermissionDeniedError as e:
        raise ContentEngineError(f"The API key doesn't have access to {config.MODEL}.") from e
    except anthropic.RateLimitError as e:
        raise ContentEngineError("Rate limit reached. Wait a minute and try again.") from e
    except anthropic.BadRequestError as e:
        raise ContentEngineError(f"The API rejected the request: {e.message}") from e
    except anthropic.APIStatusError as e:
        raise ContentEngineError(f"Anthropic API error ({e.status_code}). Try again shortly.") from e
    except anthropic.APIConnectionError as e:
        raise ContentEngineError("Couldn't reach the Anthropic API. Check your internet connection.") from e

    u = response.usage
    _record(u.input_tokens, u.output_tokens, getattr(u, "cache_read_input_tokens", 0))

    if response.stop_reason == "refusal":
        raise ContentEngineError("The model declined this request. Try rephrasing the input.")
    if response.stop_reason == "max_tokens":
        raise ContentEngineError("The response was cut off before it finished. Try a shorter input.")
    if response.parsed_output is None:
        raise ContentEngineError("The model returned an unexpected format. Please try again.")
    return response.parsed_output
