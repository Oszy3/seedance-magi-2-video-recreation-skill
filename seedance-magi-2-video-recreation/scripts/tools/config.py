"""Project settings (project.json in the project root). Every value has a safe default.

project.json example (see assets/project-template/project.example.json):
{
  "audit": {
    "max_audits": 1,            # audits per video (1 = one full audit; raise it only if your plan allows)
    "auditor_model": "opus",    # model for the main auditor
    "auditor_effort": "high",   # low | medium | high | xhigh | max
    "spot_model": "opus",       # model for an optional spot (targeted) audit
    "spot_effort": "high",
    "max_parallel": 1,          # videos audited at the same time (1-2 on a Pro plan)
    "offer_extra_below": 80     # if the last audit's fidelity is below this %, offer the user ONE more audit
  },
  "video": {
    "engine": "seedance-2.5",   # video engine the prompts are pasted into: "seedance-2.5" or "magi-2"
    "max_clip_seconds": 30      # longest clip your platform accepts; leave it out to use the engine's default
  },
  "user_language": "en"               # language Claude uses with the user: "en", "es" or any other; prompts are always English
}
"""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULTS = {
    "audit": {"max_audits": 1, "auditor_model": "opus", "auditor_effort": "high",
              "spot_model": "opus", "spot_effort": "high", "max_parallel": 1, "offer_extra_below": 80},
    "video": {"engine": "seedance-2.5"},
}
# Default longest clip per engine when project.json does not set video.max_clip_seconds.
# Seedance 2.5: up to 30 s on most platforms. MAGI-2 (Sand.ai, preview): fixed 10 s clips.
ENGINE_CLIP_SECONDS = {"seedance": 30, "magi": 10}
ENGINE_NAMES = {"seedance": "Seedance 2.5", "magi": "MAGI-2"}
DEFAULT_LANGUAGE = "en"


def load():
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    try:
        with open(os.path.join(ROOT, "project.json"), encoding="utf-8") as f:
            user = json.load(f)
    except (OSError, ValueError):
        user = {}
    for section, values in user.items():
        if isinstance(values, dict) and section in cfg:
            cfg[section].update(values)
    cfg["user_language"] = str(user.get("user_language") or DEFAULT_LANGUAGE).lower()
    return cfg


def language():
    """Language Claude uses with the user (project.json "user_language"); "en" by default."""
    return load()["user_language"]


def audit(key):
    return load()["audit"][key]


def engine():
    """Engine family from project.json video.engine: "seedance" (default) or "magi"."""
    e = str(load()["video"].get("engine") or "seedance-2.5").lower()
    return "magi" if "magi" in e else "seedance"


def engine_name():
    return ENGINE_NAMES[engine()]


def video(key):
    v = load()["video"]
    if key == "max_clip_seconds" and v.get(key) in (None, ""):
        return ENGINE_CLIP_SECONDS[engine()]
    if key == "engine":
        return v.get("engine") or "seedance-2.5"
    return v[key]
