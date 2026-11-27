# Security and privacy

## What this skill does on your machine

- Runs local Python scripts that read the videos you give it and write evidence files (frames, transcripts, measurements) inside your project folder.
- Calls `ffmpeg`/`ffprobe` with argument lists (no shell strings).
- Downloads open model files on first use from Google's public model storage (`storage.googleapis.com`, MediaPipe/EfficientDet/YAMNet) into `~/.cache/seedance-tools/`, and Python packages from PyPI if you install the optional extras.
- **Only network call with your data:** the optional Gemini witness (`tools/gemini_video.py`) uploads the original video to Google's Gemini API (`generativelanguage.googleapis.com`) using **your** key from the environment variable `GEMINI_API_KEY`. If the variable is not set, nothing is sent.

There is no telemetry, no server, no credentials and no keys in this repository.

## Keep your own data out of your project's git

The project folder you create holds your videos, your model's data and the evidence extracted from them. The install guide adds `evidencia/`, `model.json`, `project.json` and `*.mp4` to `.gitignore`; keep it that way if you publish your project. Never commit:

- API keys or tokens (keep them in environment variables),
- `model.json` if it identifies a real person,
- videos, frames or transcripts you do not have the rights to share.

## Reporting a problem

If you find a security issue (for example a script that could run untrusted input as code), please open an issue without including private data, or contact the maintainer through GitHub.
