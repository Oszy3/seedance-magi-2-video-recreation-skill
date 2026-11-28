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
| `audit.offer_extra_below` | `80` | if the last audit's fidelity is below this %, Claude offers ONE more audit (only with your yes) |
| `video.engine` | `seedance-2.5` | `seedance-2.5` or `magi-2` (see `engines.md`) |
| `video.max_clip_seconds` | `30` (Seedance 2.5) / `10` (MAGI-2) | longest clip your platform accepts; leave it out to use the engine default |
| `user_language` | `en` | language Claude uses with you (`en`, `es` or any other); prompts are always English |

**At the start of a project, show the user these defaults and ask whether they want to change them** (number of audits, auditor model and effort, spot-audit model). Do not raise them on your own.

## Choosing

- **One audit (default).** After the audit, apply the confirmed findings and deliver, saying clearly which later changes were not re-audited. This catches most real errors.
- **A second audit when the first was poor.** If the last audit's fidelity (`tools/estado.py`) is below `audit.offer_extra_below` (default 80 %), apply the confirmed fixes and then **ask the user** whether to run ONE more audit; recommend a full audit when fidelity is under 60 % or the key action failed, otherwise a delta check of what was fixed. The status card prints the exact command (`CICLO_FORZAR=1` lets it exceed `max_audits`; in PowerShell set `$env:CICLO_FORZAR="1"` and `$env:CICLO_MODO="COMPLETA"` first). Offer it once per video: if it is still low afterwards, deliver with the open issues clearly listed and let the user decide. A **spot audit** is the cheaper alternative: it checks only the claims you list and can run on any model the user has (`spot_model`).
- **Model:** Opus gives the most reliable audits. If the user's plan does not include Opus or its limit runs out, set `auditor_model` to `sonnet`: audits become cheaper and less strict — say so in the delivery. The generator already runs on Sonnet.
- **Effort:** `high` is the recommended balance; `medium` saves usage; `xhigh`/`max` only for a hard video.
- **Clip length:** set `max_clip_seconds` to what your platform allows (some Seedance platforms cap clips at 10-15 s; the MAGI-2 preview makes 10 s clips). A longer original is trimmed to the limit, removing only what is dispensable, and the cut is declared. Never split a video into parts unless the user asks.

## Saving usage on a Pro plan

- One video at a time (`max_parallel: 1`); finish and deliver it before opening the next.
- Group tool calls that do not depend on each other into one response; subagents answer in ≤10 lines.
- Keep the generator under ~20 tool calls and the auditor within its budget (the brief states it: full 45 calls / 12 images, delta 25/8, spot 12/4).
- Read `reglas-compactas.md` once; search `reglas-vigentes.md` by rule ID instead of reading it whole.
- The Gemini witness and the heavy audio models are optional; skip them if they are not installed.
- If a usage limit is hit (HTTP 429), stop launching tasks (`py tools/ciclo.py cola fallo <id> 429`) and tell the user; only they decide when to resume (`cola reanudar`).
- On Max or Team plans you can raise `max_parallel` (e.g. 3-5) and `max_audits`, but more than ~5 Opus audits at once can exhaust a 5-hour window, and a single Claude Code session runs at most 20 subagents at a time.
