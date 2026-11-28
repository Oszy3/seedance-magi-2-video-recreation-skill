---
name: seedance-magi-2-video-recreation
description: "Complete workflow to recreate short viral videos (TikTok, Reels, Shorts) with Seedance 2.5 (Higgsfield, Dreamina, CapCut, BytePlus…) or MAGI-2 (Sand.ai, open weights, ComfyUI…) starring the user's own model or character: extract evidence from the original video (frames, transcript, camera, audio, optional Gemini witness), write the prompt in English with rules proven over 20+ batches, lint it, audit it blind with an Opus agent, fix it and deliver it with a risk table. Includes the Python tools, the generator and auditor agents, a library of 600+ real mistakes, configurable audits for Claude Pro and larger plans, and how to run large batches across sessions. Use it whenever someone wants to recreate, copy, remake or replicate a video with Seedance, MAGI-2 or a similar AI video engine using their model or reference character, prepare a batch of videos, audit or fix a recreation prompt, measure a prompt's fidelity to the original, or set this project up in a new folder, even if they don't name the skill."
---

# Video recreation with Seedance 2.5 and MAGI-2

This skill is the accumulated experience of a project that recreated hundreds of short videos, each one "exactly as the original", replacing only the lead with the user's **own model** (a character defined by reference images). Every rule here exists because a video came out wrong without it.

The core idea: **the prompt describes the video that is observed, not the one you think you saw.** The video engine fills any gap with its most likely option, and that is usually the wrong one (wrong hand, reversed direction, exaggerated laugh, a cut that does not exist). So everything is measured, what is seen is kept apart from what is assumed, and an independent auditor checks the prompt against the video.

It works with **Seedance 2.5 on any platform and with MAGI-2** (Sand.ai): one English prompt, same method. The original project used Seedance on Higgsfield, so most rules say "Seedance": read it as **the video engine**. Ask the user which engine and platform they use, save it in `project.json` → `video.engine` (`"seedance-2.5"` or `"magi-2"`) and read `references/engines.md` for what changes (MAGI-2: 10 s clips by default, one start image instead of `@Image N` / `@character` references). Platform-specific details (reference syntax, content filters, maximum clip length) are marked as such.

## Responsible use

Follow `references/usage-policy.md` (also `USAGE_POLICY.md` at the repo root; summary): the lead model is an adult who consented to the use of their likeness; no real people without consent and no impersonation; no sexualized content; nobody who is or looks under 18 in any suggestive context (minors can appear normally; the limit is only for adult or suggestive themes); platform content filters are respected — if a generation is flagged, tell the user and offer to change the content or drop the video, never reword it to slip past the filter (R148). Decline requests that break this.

## Before starting: set up the project

The skill needs a project folder with the tools. If the current folder has no `tools/ciclo.py`, **ask the user first** where to set the project up: in the current folder (only if it is empty or clearly meant for this) or in a new folder they name. Never copy files into a folder that holds other work without their yes. Then set it up (`references/install-guide.md`):

1. Copy `scripts/tools/`, `scripts/tests/` and the contents of `assets/project-template/` to the project root.
2. Copy `references/reglas-vigentes.md`, `reglas-compactas.md`, `procedimiento-completo.md`, `lista-comprobacion.md` and `referencia-historica.md` to the root (tools and agents look for them there; the Spanish file names are required by the tools).
3. Copy `agents/*.md` to `.claude/agents/` (generator, main auditor, spot auditor).
4. Create `model.json` from `model.example.json` with the user's model (`references/model-guide.md`; with MAGI-2, `character_handle` stays empty and `reference_images` names the start image). **Ask the user about their model** if they have not said: name, apparent age, how their platform refers to the character or reference images, hair color, whether they want a fixed body sentence.
5. Create `project.json` from `project.example.json`. **Ask the video engine** (Seedance 2.5 or MAGI-2 → `video.engine`; see `references/engines.md`), **the working language** (English, Spanish or other → `user_language`) and **show the user the defaults and ask whether to change them**: one full audit per video with Opus at high effort, optional spot audit with Opus, one video at a time, clips up to 30 s (`references/usage-and-plans.md`).
6. Dependencies: Python 3.10+ and `ffmpeg`; optional extras in `scripts/tools/requirements-*.txt`. The Gemini witness reads its key only from the environment variable `GEMINI_API_KEY`; never write a key into a file.

On Windows use `py` instead of `python3` and set `$env:PYTHONUTF8="1"`.

## Working language

At setup, **ask which language the user wants to work in** — English, Spanish (español) or any other — and save it in `project.json` as `user_language` (`"en"`, `"es"`…). From then on everything Claude says and writes for the user is in that language: the summary and questions before the first prompt, the scene sheet's user layer, status cards (`tools/estado.py` prints English or Spanish labels by itself), delivery notes (`entrega.md`), risk tables with plan B, editor notes and explanations. **Only the prompt itself is always in English**, because Seedance follows English best.

The Python tools print their messages in English; translate them for the user when the working language is another one. Some file names and report tokens stay in Spanish because the tools parse them (`VEREDICTO`, `APROBADO`, `RESPALDADA`, `PUNTOS PARA EL USUARIO`…); keep them exactly as they are. Glossary: `evidencia` evidence · `solicitud.md` the user's literal request · `hechos-fijos.txt` confirmed facts · `entrega.md` delivery notes · `encargo` audit brief · `informe` audit report · `RESPALDADA` supported · `CONTRADICHA` contradicted · `INSUFICIENTE` insufficient evidence · `NO_AUDITADA` not audited · `APROBADO/RECHAZADO` approved/rejected.

## Placeholders in the rules

| Placeholder | Meaning (from `model.json`) |
|---|---|
| `{MODELO}` / `@{modelo}` | the lead's name and their saved character, if the platform has one |
| `{EDAD}` | apparent age, always written the same way ("a young woman of about {EDAD}") |
| `{FORMULA_CORPORAL}` | optional fixed body sentence |
| `{UÑAS}` | optional fixed nails/rings sentence |
| `{PELO_MODELO}` | her hair color in the references (never written in the prompt; other women get different colors) |

## The cycle for each video

`prepare → scene sheet → generate → lint → blind reader → audit → fix → deliver`

Each step in detail: `assets/project-template/CLAUDE.md` (it becomes the project's CLAUDE.md) and `references/procedimiento-completo.md`. Summary:

1. **Prepare.** `extract_evidence.py <video> <id>` writes contact sheets, frames, the full transcript, pitch and camera motion to `evidencia/<id>/`. `preparar.py <id>` measures people, builds the movement score, 1.5-second window sheets, enhanced audio and the optional **Gemini witness** (the story, the joke, who says each line, cuts and slow motion). Gemini is a witness, not a measurement: times, sides and hands are measured.
2. **Key action and fixed facts.** Before the first draft, build a frame strip of the key action with `fotogramas.py` and write once its cause, its shape and everyone's reaction. Sentences the original confirms go to `evidencia/<id>/hechos-fijos.txt`; the lint warns if they disappear.
3. **Short summary to the user** (6-8 lines, in their language, no numbers) with 2-3 questions about what cannot be measured. What the user hears or asks for **overrides** any tool.
4. **Scene sheet** (`ficha.py plantilla|validar|usuario <id>`): technical layer with every critical measurement done two ways; a plain-language layer for the user. The prompt is written from the sheet.
5. **Generate** `prompts/<id>.md` with the `prompt-generator` agent (or yourself), applying `reglas-compactas.md` from the first draft. Videos up to `video.max_clip_seconds` are kept whole; longer ones are trimmed to the limit removing only what is dispensable, and the cut is declared.
6. **Lint** `ciclo.py snapshot <id>`: saves the version and runs deterministic checks. No audit without a clean lint.
7. **Blind reader** (`lector.py brief|comparar`): an agent that sees only the prompt describes the scene; if its camera, count, cause or first frame differ from the sheet, the prompt is ambiguous.
8. **Audit** with `prompt-auditor`, model and effort from `project.json` (default `opus`, `high`; pass `effort` in every `Agent` call). `ciclo.py brief <id> <n>` writes the brief: phase A blind (watch the video without the prompt) and phase B (compare). By default there is **one** full audit per video; more only if the user chose it. A **spot audit** (Opus recommended, any model: `audit.spot_model`) re-checks a few critical claims after fixes: run `CICLO_MODO=PUNTUAL py tools/ciclo.py brief <id> <n>` and launch `prompt-auditor-spot` (or `prompt-auditor`) with that brief, the spot model and effort.
9. **Fix.** `ciclo.py consolidar <id> <n>` merges lint + report. Each finding is data to check against frames, not truth: apply what is confirmed, record interpretation mistakes with `errores.py add`, ask the "points for the user" with the recommended option.
   **Low fidelity → offer one more audit.** If the last audit's fidelity (`tools/estado.py`) is below `audit.offer_extra_below` (default 80 %), apply the confirmed fixes and then **ask the user** whether to run ONE more audit; recommend a full audit when fidelity is under 60 % or the key action failed, otherwise a delta check of what was fixed. The status card prints the exact command (`CICLO_FORZAR=1` lets it exceed `max_audits`; in PowerShell set `$env:CICLO_FORZAR="1"` and `$env:CICLO_MODO="COMPLETA"` first). Offer it once per video: if it is still low afterwards, deliver with the open issues clearly listed and let the user decide.
10. **Deliver** in the chat, in the user's language, following `references/delivery-format.md`: the status card from `python3 tools/estado.py <id>` (stage, audits done/allowed, last verdict, fidelity, lint, open questions), the prompt in **one** fenced code block with only the text to paste into the video engine (plus its path `prompts/<id>.md` and clip length), the title, the risk table with plan B, editor notes (music, captions), what could not be verified, user orders versus observed, and which changes were **not re-audited**. For later edits show "before → now" and paste the full block again when the new version is final. Optional: `revision.py <id>` builds a review sheet (`evidencia/<id>/revision.html`) to compare the prompt with the video in a browser.

## The rules

- `references/engines.md`: Seedance 2.5 vs MAGI-2 (clip length, references, where to run them). Read it at setup.
- `references/reglas-compactas.md`: the summary applied from the first draft (literal formulas included). Read it once.
- `references/reglas-vigentes.md`: rules R1…R149 and lessons E1…E90. **Do not read it whole**: search it by ID (`grep -n "R89"`). If something conflicts, this file wins.
- `assets/project-template/metricas/errores-interpretacion.jsonl`: 600+ real mistakes (side, camera, depth, size, hands, expression; mostly in Spanish with the English phrases that caused them). The lint matches them against every prompt; `errores.py list` shows them.

The ones that matter most, given what it cost not to have them:

- **Separate FACT / INTERPRETATION / INFERENCE / AMBIGUOUS / USER ORDER.** What the user asks for even if it is not in the original is declared as their order; an auditor does not "correct" it.
- **Direction relative to the camera** only with a measurement (`trayectoria.py`) and two cues. Generator and auditor agreeing is not evidence.
- **Sides always "of the frame"** ("left of the frame"), never a bare "her left": the engine reads it reversed.
- **Hands and objects** (R122): which hand does what and where each object ends, checked with crops. A gap here almost always comes out wrong.
- **Cuts and slow motion exactly as the original**, measured; never invent a cut (check the background shift) and leave no traces of a removed one ("shot 1", "until the cut", "cameras").
- **Expressions** one notch below the original (R38/R51: the engine exaggerates) and never serious or deadpan; fluid movement, neither slow nor robotic (R115/R119).
- **Audio:** no cartoon sound effects or whooshes on quick gestures (R116); copyrighted songs are described without title or lyrics and the track is added in the editor.
- **No on-screen text** is generated: captions and POV text go in the editor.

## Usage limits

Defaults are tuned for a Claude Pro plan (one audit, one video at a time). How to choose models, effort and number of audits, and how to save usage: `references/usage-and-plans.md`. Large batches across several sessions (only with generous limits): `references/orchestration-guide.md`.

## Optional status panel

No panel is needed: the chat delivery shows everything. If the user wants a visual dashboard in Claude Desktop (every video's stage, fidelity bar, Copy button, open questions), offer to build one and follow `references/optional-panel.md` (reference implementation in `assets/optional-panel/`). Do not build it without their yes.

## Working with the user

`references/working-preferences.md`: get it right the first time (every generation costs credits and queue time), do not ask the user to judge measurements, give a clear recommendation with every question, keep going when they already said so, and never soften a detail they asked to keep "exactly".

## Files

| Path | Purpose |
|---|---|
| `scripts/tools/` | Python tools: evidence, measurement, lint, audit cycle, queue, status card (`estado.py`), Gemini, review sheet; `config.py` reads `project.json` |
| `scripts/tests/` | tests (`python3 -m unittest discover -s tests -t .`) |
| `agents/` | generator (Sonnet), main auditor (Opus), spot auditor (Opus recommended) |
| `references/` | rules, procedure, checklist, delivery format, engines (Seedance 2.5 / MAGI-2), install, model, usage, orchestration, optional panel and working guides |
| `assets/optional-panel/` | reference implementation of the optional Claude Desktop status panel |
| `assets/project-template/` | project CLAUDE.md, `model.example.json`, `project.example.json`, lint lists, mistake library and an example prompt (`prompts/lote2-v9.md`, format only) |
