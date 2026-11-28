#!/usr/bin/env python3
"""Blind reader (R124): a cheap agent reads ONLY the prompt block (no video, no evidence, no notes) and answers a fixed
questionnaire about the scene it would draw. The answers are compared with layer A of the scene sheet: if it "draws a
different kitchen", the prompt is fixed before spending an Opus audit. It simulates how the video engine (Seedance/MAGI-2) will read the prompt
without spending Higgsfield credits.

Usage:
  py tools/lector.py brief <id>      writes evidencia/<id>/lector/encargo.txt (with the prompt inside) and shows how to launch it
  py tools/lector.py comparar <id>   reminds what to compare (sheet A vs lector/respuestas.md) and lists the reader's doubtful words
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import lint_prompt as LP  # noqa: E402

CUESTIONARIO = """You are a BLIND READER. You will read a video prompt (in English) and describe the scene you would draw from it, as a
video generator that has NOT seen the original would. Strict rules:
- You only have the text below. Do NOT open any file, do NOT look for the video or the project folder, do NOT use tools
  except Write to save your answer to: {salida}
- Do not correct or improve the prompt. Say what you would understand AS WRITTEN; where you have to invent something, say so.
- Answer in English, briefly (max ~70 lines), in exactly this format (keep the numbers; they are parsed):

1. CAMERA: where it is physically (attached to what? at what height? what is close to the lens? distance to the main person? fixed or handheld).
2. OVERHEAD PLAN: ASCII drawing seen from above with the camera, each person and the key furniture/objects.
3. INVENTORY: how many of each object you would draw (exact number). Mark with "?" anything that could be read as more or fewer units.
4. FIRST FRAME (0.0 s): what is visible and what is already moving.
5. PACE: per Timeline window, is the action already under way or is the person waiting still? Calm, normal or fast speed?
6. CAUSE: for each physical action, is it intentional, accidental or a reaction? Who causes it? With which hand? How does the object end up?
7. EMOTION: per person, at the start and at the end (0 neutral ... 4 exaggerated).
8. DOUBTFUL WORDS: phrases or words that allow two different readings (literal quote) and the two readings.
9. WHAT I HAD TO INVENT: what the text does not say and you had to fill in to be able to draw the scene.

===== PROMPT (the only thing you may use) =====
{prompt}
===== END OF PROMPT =====
"""


def carpeta(pid):
    return os.path.join(ROOT, "evidencia", pid, "lector")


def brief(pid):
    md = open(os.path.join(ROOT, "prompts", f"{pid}.md"), encoding="utf-8").read()
    block = LP.extract_block(md)
    d = carpeta(pid)
    os.makedirs(d, exist_ok=True)
    enc, sal = os.path.join(d, "encargo.txt"), os.path.join(d, "respuestas.md")
    open(enc, "w", encoding="utf-8").write(CUESTIONARIO.format(salida=sal, prompt=block))
    print(f"BRIEF → {enc}")
    print(f"Launch: Agent(subagent_type=general-purpose, model=sonnet, prompt=\"Your brief is in {enc}. Read it and follow its rules to the letter; open nothing else.\")")
    print(f"Then: py tools/lector.py comparar {pid}")


def comparar(pid):
    resp = os.path.join(carpeta(pid), "respuestas.md")
    ficha = os.path.join(ROOT, "evidencia", pid, "ficha-escena.md")
    if not os.path.exists(resp):
        sys.exit(f"{resp} is missing: launch the reader with the brief")
    t = open(resp, encoding="utf-8").read()
    print("COMPARE by hand (sheet A1/A2/A3/A4/A5/A7 against the reader's answers):")
    print(f"  sheet:     {ficha}\n  reader:    {resp}")
    for n, nombre in (("1", "camera"), ("2", "plan"), ("3", "inventory"), ("4", "first frame"), ("5", "pace"), ("6", "cause of each action")):
        print(f"  [{n}] {nombre}: does it match the sheet?  YES / NO -> if NO, fix the prompt (not the sheet) and repeat the reader")
    dudas = re.findall(r"(?ms)^8\..*?(?=^9\.|\Z)", t)
    if dudas:
        print("\nDOUBTFUL WORDS flagged by the reader:\n" + dudas[0].strip())
    inv = re.findall(r"(?ms)^9\..*", t)
    if inv:
        print("\nWHAT THE READER HAD TO INVENT:\n" + inv[0].strip())


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("brief", "comparar"):
        sys.exit(__doc__)
    (brief if sys.argv[1] == "brief" else comparar)(sys.argv[2])
