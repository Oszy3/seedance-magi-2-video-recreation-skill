# Seedance video recreation — a Claude skill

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
- **Python 3.10+** and **ffmpeg** on your PATH. Optional extras (MediaPipe, Whisper, Demucs, YAMNet, YOLO) improve measurements; see `scripts/tools/requirements-vision.txt`.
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

Then open Claude Code in an empty folder for your project and ask, for example:

> "Set up the Seedance video recreation project in this folder. My model is called Ava, she looks about 26, and on Higgsfield her character is @ava."

Claude copies the tools, rules and agents ([install guide](seedance-video-recreation/references/install-guide.md)), creates your `model.json` ([model guide](seedance-video-recreation/references/model-guide.md)) and `project.json`, and asks whether you want to change the audit defaults.

## Usage

> "Recreate this video with my model: `videos/1.mp4`. She is the girl; everything else exactly as the original."

> "I have 12 videos in `videos/batch1/`. Do them one by one, decide with the recommended options and collect my questions."

> "Audit the prompt for video 4 again and tell me its real fidelity."

Prompts end up in `prompts/<id>.md`; evidence in `evidencia/<id>/`.

## Configuration (`project.json`)

| Setting | Default | |
|---|---|---|
| `audit.max_audits` | `1` | audits per video |
| `audit.auditor_model` / `auditor_effort` | `opus` / `high` | main auditor |
| `audit.spot_model` / `spot_effort` | `opus` / `high` | optional targeted re-check of a few claims; any model works |
| `audit.max_parallel` | `1` | videos audited at the same time |
| `video.max_clip_seconds` | `30` | longest clip your platform accepts; longer originals are trimmed, never split |

## Repository layout

| Path | Content |
|---|---|
| `seedance-video-recreation/SKILL.md` | the instructions Claude reads |
| `seedance-video-recreation/references/` | full and compact rules, procedure, checklist, install / model / usage / orchestration / working guides |
| `seedance-video-recreation/agents/` | generator (Sonnet), main auditor (Opus), spot auditor (Opus recommended) |
| `seedance-video-recreation/scripts/tools/` | Python tools: evidence, measurement, linter, audit cycle, queue, review sheet |
| `seedance-video-recreation/scripts/tests/` | tests (`python3 -m unittest discover -s tests -t .` from a set-up project) |
| `seedance-video-recreation/assets/project-template/` | project CLAUDE.md, example config files, lint lists, a library of 600+ real mistakes, an example prompt |

## Language

All documentation and rules are in English. The Python tools print their messages in Spanish and use a few Spanish file names and report keywords (`VEREDICTO`, `APROBADO`, `RESPALDADA`…), because the tools parse them; Claude translates them for you. The mistake library is mostly in Spanish, quoting the English phrases that caused each mistake. Translating the tools' output is welcome as a contribution.

## Notes

- **Rights.** Recreating someone else's video can raise copyright and likeness issues. Use models and characters you have the rights to, respect the terms of your Seedance platform and of the platforms where you publish, and add music only if you hold a license.
- **Copyrighted songs are not generated:** the prompt describes the music and the original track is added in your editor.
- **Defaults from the original project.** Some rules were one user's preferences (wardrobe for certain roles, a US audience, a fixed body sentence). Claude asks before applying them.
- **Privacy.** The skill keeps everything local except the optional Gemini witness, which uploads the video to Google's API with your own key. See [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
