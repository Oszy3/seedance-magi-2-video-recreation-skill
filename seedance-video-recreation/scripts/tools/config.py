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
  "video": {"max_clip_seconds": 30},  # longest clip your Seedance platform accepts
  "user_language": "en"               # language Claude uses with the user: "en", "es" or any other; prompts are always English
}
"""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULTS = {
    "audit": {"max_audits": 1, "auditor_model": "opus", "auditor_effort": "high",
              "spot_model": "opus", "spot_effort": "high", "max_parallel": 1, "offer_extra_below": 80},
    "video": {"max_clip_seconds": 30},
}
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


def video(key):
    return load()["video"][key]
