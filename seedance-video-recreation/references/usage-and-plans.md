# Audits, models and usage limits

Everything that costs usage is configurable in `project.json`. The defaults are chosen for a **Claude Pro** plan, which has tighter usage limits than Max or Team plans.

## Defaults (recommended starting point)

| Setting | Default | What it means |
|---|---|---|
| `audit.max_audits` | `1` | one full audit per video |
| `audit.auditor_model` | `opus` | main auditor model |
| `audit.auditor_effort` | `high` | reasoning effort passed in every `Agent` call |
| `audit.spot_model` | `opus` | optional spot audit (a few critical claims) |
| `audit.spot_effort` | `high` | |
| `audit.max_parallel` | `1` | videos audited at the same time |
| `video.max_clip_seconds` | `30` | longest clip your Seedance platform accepts |

**At the start of a project, show the user these defaults and ask whether they want to change them** (number of audits, auditor model and effort, spot-audit model). Do not raise them on your own.

## Choosing

- **One audit (default).** After the audit, apply the confirmed findings and deliver, saying clearly which later changes were not re-audited. This catches most real errors.
- **A second audit or a spot audit** only if the user wants it, e.g. when the first audit found a blocker in a key action, or the fidelity of the last report is low. The spot audit checks only the claims you list (cheap) and can run on any model the user has.
- **Model:** Opus gives the most reliable audits. If the user's plan does not include Opus or its limit runs out, set `auditor_model` to `sonnet`: audits become cheaper and less strict — say so in the delivery. The generator already runs on Sonnet.
- **Effort:** `high` is the recommended balance; `medium` saves usage; `xhigh`/`max` only for a hard video.
- **Clip length:** set `max_clip_seconds` to what your platform allows (some Seedance platforms cap clips at 10-15 s). A longer original is trimmed to the limit, removing only what is dispensable, and the cut is declared. Never split a video into parts unless the user asks.

## Saving usage on a Pro plan

- One video at a time (`max_parallel: 1`); finish and deliver it before opening the next.
- Group tool calls that do not depend on each other into one response; subagents answer in ≤10 lines.
- Keep the generator under ~20 tool calls and the auditor within its budget (the brief states it: full 45 calls / 12 images, delta 25/8, spot 12/4).
- Read `reglas-compactas.md` once; search `reglas-vigentes.md` by rule ID instead of reading it whole.
- The Gemini witness and the heavy audio models are optional; skip them if they are not installed.
- If a usage limit is hit (HTTP 429), stop launching tasks (`py tools/ciclo.py cola fallo <id> 429`) and tell the user; only they decide when to resume (`cola reanudar`).
- On Max or Team plans you can raise `max_parallel` (e.g. 3-5) and `max_audits`, but more than ~5 Opus audits at once can exhaust a 5-hour window, and a single Claude Code session runs at most 20 subagents at a time.
