# Setting up a project

The tools expect this layout in the project root (all paths are relative to it). Several file names are in Spanish because the Python tools look for them by name; do not rename them.

```
my-project/
├── CLAUDE.md                ← assets/project-template/CLAUDE.md (session instructions)
├── model.json               ← from model.example.json (see model-guide.md)
├── project.json             ← from project.example.json (audits, clip length)
├── reglas-vigentes.md       ← references/reglas-vigentes.md   (full rules)
├── reglas-compactas.md      ← references/reglas-compactas.md  (rules summary for the generator)
├── procedimiento-completo.md, lista-comprobacion.md, referencia-historica.md   ← references/
├── forbid.txt, jerga.txt    ← global lint lists
├── traspaso-sesion.md       ← create empty; work status between sessions
├── metricas/errores-interpretacion.jsonl   ← library of past mistakes (the lint checks it)
├── prompts/                 ← one <id>.md per video (lote2-v9.md is a format example)
├── evidencia/               ← created by extract_evidence.py; add it to .gitignore
├── tools/                   ← scripts/tools/
├── tests/                   ← scripts/tests/
└── .claude/agents/          ← agents/*.md
```

## Steps

macOS / Linux (`$P` = your project folder; run from the skill folder):

```bash
cp -r scripts/tools scripts/tests "$P"/
cp -r assets/project-template/. "$P"/
cp references/reglas-vigentes.md references/reglas-compactas.md references/procedimiento-completo.md \
   references/lista-comprobacion.md references/referencia-historica.md "$P"/
mkdir -p "$P/.claude/agents" && cp agents/*.md "$P/.claude/agents/"
cp "$P/model.example.json" "$P/model.json"; cp "$P/project.example.json" "$P/project.json"
printf "evidencia/\nmodel.json\nproject.json\n*.mp4\n" >> "$P/.gitignore"
python3 -m pip install -r "$P/tools/requirements.txt"
```

Windows (PowerShell):

```powershell
Copy-Item scripts\tools, scripts\tests $P -Recurse
Copy-Item assets\project-template\* $P -Recurse
Copy-Item references\reglas-vigentes.md, references\reglas-compactas.md, references\procedimiento-completo.md, references\lista-comprobacion.md, references\referencia-historica.md $P
New-Item -ItemType Directory -Force "$P\.claude\agents" | Out-Null
Copy-Item agents\*.md "$P\.claude\agents"
Copy-Item "$P\model.example.json" "$P\model.json"; Copy-Item "$P\project.example.json" "$P\project.json"
py -m pip install -r "$P\tools\requirements.txt"
```

On Windows use `py` instead of `python3` and set `$env:PYTHONUTF8="1"`.

Check the setup: `python3 -m unittest discover -s tests -t .` (all tests should pass).

## Dependencies

- **Required:** Python 3.10+, `ffmpeg`/`ffprobe` on the PATH, Pillow and numpy.
- **Optional** (each one improves a measurement; without them the workflow continues with manual annotation): see `tools/requirements-vision.txt` (person detector, MediaPipe for the movement score, Whisper + Demucs + YAMNet for audio, YOLO for objects) and `tools/requirements-translate.txt`. Heavy environments are kept isolated in `~/.cache/seedance-tools/`. The first run downloads model files from Google's public model storage (`storage.googleapis.com`).
- **Gemini witness (optional):** `tools/gemini_video.py` uploads the original video to Google's Gemini API and asks it to describe the story, who says what, cuts and slow motion. It reads the key **only** from the environment variable `GEMINI_API_KEY`. Never write a key into any file. Without a key the step is skipped.

## Values to review

- `project.json`: video engine (`video.engine`: `seedance-2.5` or `magi-2`, see `engines.md`), working language (`user_language`: `en`, `es`…), number of audits, auditor model and effort, spot-audit model, videos in parallel, longest clip (see `usage-and-plans.md`).
- `tools/resultados.py`: folder where your generated videos are downloaded (default `~/Downloads`).
- `CLAUDE.md`: your language and how you commit.
