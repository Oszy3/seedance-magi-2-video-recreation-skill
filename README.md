# Seedance 2.5 & MAGI-2 video recreation — a Claude skill

[![tests](https://github.com/Oszy3/seedance-magi-2-video-recreation-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/Oszy3/seedance-magi-2-video-recreation-skill/actions/workflows/tests.yml)

A [Claude Code](https://claude.com/claude-code) skill that recreates short viral videos (TikTok, Reels, Shorts) with **Seedance 2.5** or **MAGI-2**, starring **your own model or character** (defined by reference images), while keeping everything else exactly as in the original: camera, cuts, slow motion, who says each line, gestures and timing.

The same prompt works in **Seedance 2.5** (Higgsfield, Dreamina, CapCut, BytePlus or any service that offers it) and in **MAGI-2**, Sand.ai's open-weights audio-video model (Sand.ai, Hugging Face, ComfyUI or any API that hosts it): the method is the same, and only a few platform details change (clip length, how your model's images are given), see [`engines.md`](seedance-magi-2-video-recreation/references/engines.md). It was built and refined over 20+ real batches and hundreds of videos.

Claude does not write the prompt "by ear". It extracts evidence from the original video, measures what matters, writes the prompt in English using rules learned from hundreds of failed generations, runs it through a linter, has an independent agent audit it against the video, and delivers it with a risk table.

## What it does

1. **Extracts evidence** from the original: frames, a timed transcript, camera motion, people, audio, and optionally a Gemini "witness" that tells the story and who says what.
2. **Summarizes the video** and asks only what cannot be measured (what is being held, who laughs, what you want changed).
3. **Writes the prompt** with the skill's rules: frame-relative sides, which hand does what, non-exaggerated expressions, no cartoon sound effects, clothes adapted to your model, no on-screen text.
4. **Checks it:** a deterministic linter, a blind reader that only sees the text, and an auditor (Opus by default) that compares the prompt with the video and reports a fidelity score.
5. **Fixes and delivers** the prompt in the chat, in a single code block you can copy and paste into Seedance 2.5 or MAGI-2 (it is also saved in `prompts/<id>.md`), together with what could not be verified and what to add in your editor (music, captions).

## Requirements

- **Claude Code** (CLI or desktop app). The skill runs Python tools and launches subagents. On claude.ai it works only as a rules guide.
- **A Claude plan.** Defaults are tuned for **Claude Pro**: one full audit per video with Opus at high effort, one video at a time. Everything is configurable (`project.json`); see [`usage-and-plans.md`](seedance-magi-2-video-recreation/references/usage-and-plans.md).
- **Python 3.10+** and **ffmpeg** on your PATH, plus `python3 -m pip install -r tools/requirements.txt` (Pillow, numpy) once the project is set up. Optional extras (MediaPipe, Whisper, Demucs, YAMNet, YOLO) improve measurements; see `scripts/tools/requirements-vision.txt`.
- **Access to Seedance 2.5 or MAGI-2** on the platform of your choice, with your model loaded as a character, as reference images or (MAGI-2) as a start image. The skill writes prompts; you generate the videos on your platform.
- **Optional:** a Gemini API key in the environment variable `GEMINI_API_KEY` for the Gemini witness. Never put a key in a file.

## Install

```bash
git clone https://github.com/Oszy3/seedance-magi-2-video-recreation-skill.git
# for all your projects:
cp -r seedance-magi-2-video-recreation-skill/seedance-magi-2-video-recreation ~/.claude/skills/
# or only for one project:
cp -r seedance-magi-2-video-recreation-skill/seedance-magi-2-video-recreation <your-project>/.claude/skills/
```

On **claude.ai**, download `seedance-magi-2-video-recreation.skill` from the [latest release](https://github.com/Oszy3/seedance-magi-2-video-recreation-skill/releases/latest) and upload it in Settings → Capabilities → Skills (there it works as a rules guide; the tools need Claude Code).

Then open Claude Code in an empty folder for your project and ask, for example:

> "Set up the video recreation project in this folder. My model is called Ava, she looks about 26, and on Higgsfield her character is @ava."

or, for MAGI-2:

> "Set up the video recreation project in this folder for MAGI-2. My model is called Ava, she looks about 26; I'll give MAGI-2 a start image of her."

Claude copies the tools, rules and agents ([install guide](seedance-magi-2-video-recreation/references/install-guide.md)), creates your `model.json` ([model guide](seedance-magi-2-video-recreation/references/model-guide.md)) and `project.json`, and asks whether you want to change the audit defaults.

## Usage

There are two ways to start it, both in Claude Code:

- **Just ask.** Once installed, the skill loads by itself when your message is about recreating a video with Seedance or MAGI-2, so you don't need to name it.
- **Call it by name** with `/seedance-magi-2-video-recreation` (useful the first time, or to make sure it is used).

If the folder you are in is not a project yet, Claude asks where to set it up before copying anything.

> "Recreate this video with my model: `videos/1.mp4`. She is the girl; everything else exactly as the original."

> "I have 12 videos in `videos/batch1/`. Do them one by one, decide with the recommended options and collect my questions."

> "Audit the prompt for video 4 again and tell me its real fidelity."

### What you get in the chat

For each video Claude shows ([delivery format](seedance-magi-2-video-recreation/references/delivery-format.md)):

1. A **status card**: stage, audits done, last verdict, fidelity score, lint result, open questions (`tools/estado.py`). If the audit's fidelity was low, Claude also offers to run one more audit and recommends full or partial.
2. The **prompt in one code block**, ready to copy and paste into Seedance 2.5 or MAGI-2, plus the clip length to choose.
3. The **title**, a **risk table with plan B**, **editor notes** (music, captions), what could not be verified, and which later changes were not re-audited.
4. Your **questions**, each with the recommended option.

The prompt is also saved in `prompts/<id>.md`; evidence goes to `evidencia/<id>/`.

### Optional status panel

If you use the Claude Desktop app and want a visual dashboard (every video's stage, a fidelity bar, a Copy button, your open questions), ask Claude to build it. Instructions and a reference implementation are in [`optional-panel.md`](seedance-magi-2-video-recreation/references/optional-panel.md). It is not needed: the chat shows the same information.

## Configuration (`project.json`)

| Setting | Default | |
|---|---|---|
| `audit.max_audits` | `1` | audits per video |
| `audit.auditor_model` / `auditor_effort` | `opus` / `high` | main auditor |
| `audit.spot_model` / `spot_effort` | `opus` / `high` | optional targeted re-check of a few claims; any model works |
| `audit.max_parallel` | `1` | videos audited at the same time |
| `audit.offer_extra_below` | `80` | if the first audit's fidelity is below this %, Claude offers you one more audit (it never runs it without your yes) |
| `video.max_clip_seconds` | `30` | longest clip your platform accepts; longer originals are trimmed, never split |
| `user_language` | `en` | the language Claude works with you in: `en` (English), `es` (español) or any other; prompts are always English |

## Repository layout

| Path | Content |
|---|---|
| `seedance-magi-2-video-recreation/SKILL.md` | the instructions Claude reads |
| `seedance-magi-2-video-recreation/references/` | engines (Seedance 2.5 / MAGI-2), full and compact rules, procedure, checklist, delivery format, install / model / usage / orchestration / optional panel / working guides |
| `seedance-magi-2-video-recreation/agents/` | generator (Sonnet), main auditor (Opus), spot auditor (Opus recommended) |
| `seedance-magi-2-video-recreation/scripts/tools/` | Python tools: evidence, measurement, linter, audit cycle, queue, status card, review sheet |
| `seedance-magi-2-video-recreation/scripts/tests/` | tests (`python3 -m unittest discover -s tests -t .` from a set-up project) |
| `seedance-magi-2-video-recreation/assets/optional-panel/` | reference implementation of the optional Claude Desktop panel |
| `seedance-magi-2-video-recreation/assets/project-template/` | project CLAUDE.md, example config files, lint lists, a library of 600+ real mistakes, an example prompt |

## Language

Documentation, rules and the tools' messages are in English. **You choose the working language** when you set up the project (`user_language`: English, Spanish — *puedes trabajar todo en español* — or any other): summaries, questions, status cards, delivery notes and risk tables come in that language. Only the prompt itself is always in English, because Seedance follows English best. A few file names and report keywords stay in Spanish (`evidencia/`, `solicitud.md`, `VEREDICTO`, `APROBADO`, `RESPALDADA`…) because the tools and agents parse them; the skill's glossary explains them. The mistake library is mostly in Spanish, quoting the English phrases that caused each mistake.

## Responsible use

Read the [usage policy](USAGE_POLICY.md) before using the skill: adult, consenting models only; no real people without consent; no sexualized content and no minors in any suggestive context; platform content filters are respected, never bypassed.

## Notes

- **Rights.** Recreating someone else's video can raise copyright and likeness issues. Use models and characters you have the rights to, respect the terms of your video platform and of the platforms where you publish, and add music only if you hold a license.
- **Copyrighted songs are not generated:** the prompt describes the music and the original track is added in your editor.
- **Defaults from the original project.** Some rules were one user's preferences (wardrobe for certain roles, a US audience, a fixed body sentence). Claude asks before applying them.
- **Privacy.** The skill keeps everything local except the optional Gemini witness, which uploads the video to Google's API with your own key. See [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
