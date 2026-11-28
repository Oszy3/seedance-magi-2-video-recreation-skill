# Large batches across several sessions

For batches of dozens of videos the main agent can act as an **orchestrator**: it does not write prompts; it splits the work, gathers the user's questions, keeps the catalog, the handover file and the commits. This needs a plan with generous usage limits; on a Pro plan work one video at a time instead (`usage-and-plans.md`).

## An organization that worked

- **Sessions of 3 videos, 3 sessions at a time.** Each session runs the full cycle for its videos and reports to the orchestrator, not to the user. A batch decisions file (`evidencia/<batch>-decisiones.md`) holds the user's fixed answers; each video has a `solicitud.md` with the user's literal words.
- **Questions without stopping:** sessions decide with the recommended option, declare it, leave it as a pending item (`pendientes.py agregar`) and list it in their report; the orchestrator shows them to the user in batches, each with its recommendation.
- **Heavy steps one at a time:** `extract_evidence.py` and `preparar.py` use a lot of memory; run them through a shared turn: `py tools/turno.py -- py tools/preparar.py <id>`.
- **Only the orchestrator** edits `traspaso-sesion.md`, `reglas-vigentes.md`, the catalog and makes commits. Sessions do record mistakes (`errores.py add`).
- **Fidelity** (as computed by `tools/panel_estado.py`) = supported claims / evaluated claims of the **last** report, computed before fixing. A low number does not mean the error is still in the prompt; to know the real fidelity of the current text, audit it again.

## Real limits found

- **At most 20 subagents at once** per session: queue the rest and launch as others finish.
- **The desktop app may refuse to create sessions in a turn started by another session** (only in a turn with a user message). Workaround: when the user writes, pre-open the next sessions "on hold" (they do nothing until they receive a "START" message; messages do work in automatic turns).
- **Closing the app kills background agents**; afterwards wake each session with a message and check the queue (`ciclo.py cola estado`, stale locks in `evidencia/.turno-*.lock`).
- **The queue caps prompts ready but not delivered**: mark finished work with `cola entregar` or sessions block.
- **A 429 (usage limit) stops the queue** and only the user authorizes `cola reanudar`.
- **A session's permission classifier may refuse** an extra audit even if the user authorized it elsewhere. Do not work around it: run it from the orchestrator or tell the user.
- **Shared scratchpad:** parallel auditors overwrite each other's scripts if they use the same names. Ask in every brief for script names containing the video id, and for every Gemini query to use `--salida` inside `auditor/`.

## Verifying many videos

- A **DELTA** verification is cheap but looks at no more than 3 windows per video; the rest stays `NO_AUDITADA` and inherits earlier evidence. If the goal is the true fidelity, say so: changes outside the scope need a separate check (frames or a spot audit).
- `CICLO_MODO=COMPLETA` forces a full audit in an iteration > 1.
- A spot (PUNTUAL) audit without phase A creates no `encargo-<n>a.txt`; if a hook requires it, create a marker file saying it is a spot audit.
- If an auditor proposes something that contradicts a **user order** (e.g. "the dialogue is sung"), do not apply it; tell the next auditor to evaluate it as a user order.

## Process mistakes not to repeat

- Marking a question as applied without reading the user's real answer.
- Half-done fixes: after removing a cut, words like "shot 1", "until the cut" or plural "cameras" stayed. After each fix, `grep` the removed concept across the whole file, notes and `hechos-fijos.txt` included.
- If a fix changes a confirmed sentence in `hechos-fijos.txt`, add the alternative (` || `) with the reason instead of dodging the lint.
