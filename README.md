# Seedance video recreation — a Claude skill

[![tests](https://github.com/Oszy3/seedance-video-recreation-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/Oszy3/seedance-video-recreation-skill/actions/workflows/tests.yml)

A [Claude Code](https://claude.com/claude-code) skill that recreates short viral videos (TikTok, Reels, Shorts) with **Seedance**, starring **your own model or character** (defined by reference images), while keeping everything else exactly as in the original: camera, cuts, slow motion, who says each line, gestures and timing.

It works with Seedance on **any platform** (Higgsfield, Dreamina, CapCut, BytePlus, or any service that offers Seedance). It was built and refined over 20+ real batches and hundreds of videos.

Claude does not write the prompt "by ear". It extracts evidence from the original video, measures what matters, writes the prompt in English using rules learned from hundreds of failed generations, runs it through a linter, has an independent agent audit it against the video, and delivers it with a risk table.

## What it does

1. **Extracts evidence** from the original: frames, a timed transcript, camera motion, people, audio, and optionally a Gemini "witness" that tells the story and who says what.
2. **Summarizes the video** and asks only what cannot be measured (what is being held, who laughs, what you want changed).
3. **Writes the prompt** with the skill's rules: frame-relative sides, which hand does what, non-exaggerated expressions, no cartoon sound effects, clothes adapted to your model, no on-screen text.
4. **Checks it:** a deterministic linter, a blind reader that only sees the text, and an auditor (Opus by default) that compares the prompt with the video and reports a fidelity score.
5. **Fixes and delivers** the prompt in the chat, in a single code block you can copy and paste into your Seedance platform (it is also saved in `prompts/<id>.md`), together with what could not be verified and what to add in your editor (music, captions).

## Requirements

- **Claude Code** (CLI or desktop app). The skill runs Python tools and launches subagents. On claude.ai it works only as a rules guide.
- **A Claude plan.** Defaults are tuned for **Claude Pro**: one full audit per video with Opus at high effort, one video at a time. Everything is configurable (`project.json`); see [`usage-and-plans.md`](seedance-video-recreation/references/usage-and-plans.md).
- **Python 3.10+** and **ffmpeg** on your PATH, plus `python3 -m pip install -r tools/requirements.txt` (Pillow, numpy) once the project is set up. Optional extras (MediaPipe, Whisper, Demucs, YAMNet, YOLO) improve measurements; see `scripts/tools/requirements-vision.txt`.
- **Access to Seedance** on the platform of your choice, with your model loaded as a character or as reference images. The skill writes prompts; you generate the videos on your platform.
- **Optional:** a Gemini API key in the environment variable `GEMINI_API_KEY` for the Gemini witness. Never put a key in a file.

## Install

```bash
git clone https://github.com/Oszy3/seedance-video-recreation-skill.git
# for all your projects:
cp -r seedance-video-recreation-skill/seedance-video-recreation ~/.claude/skills/
# or only for one project:
cp -r seedance-video-recreation-skill/seedance-video-recreation <your-project>/.claude/skills/
```

On **claude.ai**, download `seedance-video-recreation.skill` from the [latest release](https://github.com/Oszy3/seedance-video-recreation-skill/releases/latest) and upload it in Settings → Capabilities → Skills (there it works as a rules guide; the tools need Claude Code).

Then open Claude Code in an empty folder for your project and ask, for example:

> "Set up the Seedance video recreation project in this folder. My model is called Ava, she looks about 26, and on Higgsfield her character is @ava."

Claude copies the tools, rules and agents ([install guide](seedance-video-recreation/references/install-guide.md)), creates your `model.json` ([model guide](seedance-video-recreation/references/model-guide.md)) and `project.json`, and asks whether you want to change the audit defaults.

## Usage

There are two ways to start it, both in Claude Code:

- **Just ask.** Once installed, the skill loads by itself when your message is about recreating a video with Seedance, so you don't need to name it.
- **Call it by name** with `/seedance-video-recreation` (useful the first time, or to make sure it is used).

If the folder you are in is not a project yet, Claude asks where to set it up before copying anything.

> "Recreate this video with my model: `videos/1.mp4`. She is the girl; everything else exactly as the original."

> "I have 12 videos in `videos/batch1/`. Do them one by one, decide with the recommended options and collect my questions."

> "Audit the prompt for video 4 again and tell me its real fidelity."

### What you get in the chat

For each video Claude shows ([delivery format](seedance-video-recreation/references/delivery-format.md)):

1. A **status card**: stage, audits done, last verdict, fidelity score, lint result, open questions (`tools/estado.py`). If the audit's fidelity was low, Claude also offers to run one more audit and recommends full or partial.
2. The **prompt in one code block**, ready to copy and paste into your Seedance platform, plus the clip length to choose.
3. The **title**, a **risk table with plan B**, **editor notes** (music, captions), what could not be verified, and which later changes were not re-audited.
4. Your **questions**, each with the recommended option.

The prompt is also saved in `prompts/<id>.md`; evidence goes to `evidencia/<id>/`.

### Optional status panel

If you use the Claude Desktop app and want a visual dashboard (every video's stage, a fidelity bar, a Copy button, your open questions), ask Claude to build it. Instructions and a reference implementation are in [`optional-panel.md`](seedance-video-recreation/references/optional-panel.md). It is not needed: the chat shows the same information.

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
| `seedance-video-recreation/SKILL.md` | the instructions Claude reads |
| `seedance-video-recreation/references/` | full and compact rules, procedure, checklist, delivery format, install / model / usage / orchestration / optional panel / working guides |
| `seedance-video-recreation/agents/` | generator (Sonnet), main auditor (Opus), spot auditor (Opus recommended) |
| `seedance-video-recreation/scripts/tools/` | Python tools: evidence, measurement, linter, audit cycle, queue, status card, review sheet |
| `seedance-video-recreation/scripts/tests/` | tests (`python3 -m unittest discover -s tests -t .` from a set-up project) |
| `seedance-video-recreation/assets/optional-panel/` | reference implementation of the optional Claude Desktop panel |
| `seedance-video-recreation/assets/project-template/` | project CLAUDE.md, example config files, lint lists, a library of 600+ real mistakes, an example prompt |

## Language

Documentation, rules and the tools' messages are in English. **You choose the working language** when you set up the project (`user_language`: English, Spanish — *puedes trabajar todo en español* — or any other): summaries, questions, status cards, delivery notes and risk tables come in that language. Only the prompt itself is always in English, because Seedance follows English best. A few file names and report keywords stay in Spanish (`evidencia/`, `solicitud.md`, `VEREDICTO`, `APROBADO`, `RESPALDADA`…) because the tools and agents parse them; the skill's glossary explains them. The mistake library is mostly in Spanish, quoting the English phrases that caused each mistake.

## Responsible use

Read the [usage policy](USAGE_POLICY.md) before using the skill: adult, consenting models only; no real people without consent; no sexualized content and no minors in any suggestive context; platform content filters are respected, never bypassed.

## Notes

- **Rights.** Recreating someone else's video can raise copyright and likeness issues. Use models and characters you have the rights to, respect the terms of your Seedance platform and of the platforms where you publish, and add music only if you hold a license.
- **Copyrighted songs are not generated:** the prompt describes the music and the original track is added in your editor.
- **Defaults from the original project.** Some rules were one user's preferences (wardrobe for certain roles, a US audience, a fixed body sentence). Claude asks before applying them.
- **Privacy.** The skill keeps everything local except the optional Gemini witness, which uploads the video to Google's API with your own key. See [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
