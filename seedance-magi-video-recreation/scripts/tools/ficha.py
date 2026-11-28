#!/usr/bin/env python3
"""Scene sheet (R124): filled in BEFORE writing the first prompt; the prompt is then written from it.

Two layers:
  A. FOR ME (measured): physical camera, overhead plan, exact inventory, cause of each action, first frame, emotions,
     pace, critical measurements with TWO methods. The user does not have to read it.
  B. FOR THE USER: plain language (the user's own language), NO numbers or percentages (the user compares by eye with the video).

Usage:
  py tools/ficha.py plantilla <id>   creates evidencia/<id>/ficha-escena.md (does not overwrite)
  py tools/ficha.py validar <id>     checks it is complete and well formed (exit code 1 if not)
  py tools/ficha.py usuario <id>     prints only layer B (the one shown to the user)
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PLANTILLA = """# Scene sheet — {pid}
Status: DRAFT   (change to READY when A and B are complete and `py tools/ficha.py validar {pid}` passes)

## A. FOR ME (measured with tools; the user does NOT read it)

### A1. Camera (PHYSICAL position, not just the framing)  [source: <frames 0-1.5 s / camera.txt / T#>]
- Where it is (which piece of furniture/person it is attached to, or at what distance): <…>
- Lens height and angle: <…>
- What hangs or sits almost on top of the lens (foreground): <…>
- Fixed / handheld / movement and when: <…>

### A2. Scene plan (view from above, ASCII; camera, people, furniture and key objects)  [source: <…>]
```
<drawing>
```

### A3. EXACT inventory (how many of each thing; whatever must be unique is marked UNIQUE)
| object | quantity | anchor (where it is/hangs) | source |
|---|---|---|---|
| <…> | <…> | <…> | <…> |

### A4. Each action with its cause
| t (s) | who | what they do | hand | intent (ACCIDENTE accident / DELIBERADO deliberate / REACCIÓN reaction) | what causes it | source |
|---|---|---|---|---|---|---|
| <…> | <…> | <…> | <…> | <…> | <…> | <…> |

### A5. First frame (0.0 s): what is visible and what is ALREADY moving  [source: <…>]
- <…>

### A6. Emotion per person and window (0 neutral · 1 subtle · 2 moderate · 3 broad · 4 laughter/exaggerated)  [source: <…>]
- <…>

### A7. Pace and risk words
- Pace of the original (natural / fast / slow speed) and at which second the action starts: <…>
- Words the video engine may misread (force verbs, "a few", "large", "beside", "side"…) and how I write them: <…>

### A9. Limit action (jump, grab, dunk, hanging from a hoop/bar; R130)  [write "n/a" if there is none]
- What the body does and where it ends up relative to the object, measured at the peak and at the moment of contact/hanging (grid, % of frame height): hoop/object height <…> · head <…> · hand/grip <…> · feet <…> · feet above the floor in body heights <…> · body height in frame <…>
- Contact: does the hand GRAB the hoop / hang from it, or only touch it / does the ball pass over it? <…>
- Size of the person and of the hoop in the original frame versus the prompt's (camera distance): <…>

### A8. Critical measurements with TWO independent methods (detector box + grid; trayectoria.py + manual samples; enlarged crop)
| measurement | method 1 | method 2 | agree: YES / NO | resolved (if NO) |
|---|---|---|---|---|
| <…> | <…> | <…> | <…> | <…> |

## B. FOR THE USER (plain words in the user's language, NO numbers or percentages: only what is visible to the naked eye)
1. The story in 3 lines: <…>
2. Where the camera is, in real-life words: <…>
3. Who does each thing and whether it is accidental or on purpose: <…>
4. How many things of each kind there are (what is unique is called "just one"): <…>
5. How each person feels at the start and at the end: <…>
6. What I decided for you (you can change it): <…>
7. Questions (only yes/no or A/B, with my recommendation): <…>
"""


def ruta(pid):
    return os.path.join(ROOT, "evidencia", pid, "ficha-escena.md")


def partes(txt):
    m = re.search(r"(?m)^## B\. ", txt)
    return (txt[:m.start()], txt[m.start():]) if m else (txt, "")


def validar(pid):
    """Return the list of problems (empty = sheet complete)."""
    p = ruta(pid)
    if not os.path.exists(p):
        return [f"{p} does not exist: py tools/ficha.py plantilla {pid}"]
    txt = open(p, encoding="utf-8").read()
    a, b = partes(txt)
    out = []
    if not b:
        out.append("layer B (for the user) is missing")
    for n in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"):
        if not re.search(rf"(?m)^### {n}\.", a):
            out.append(f"section {n} is missing")
    pend = re.findall(r"<[^<>\n]{0,60}…[^<>\n]{0,60}>|<dibujo>|<drawing>", txt)
    if pend:
        out.append(f"{len(pend)} unfilled field(s) (\"<…>\" placeholders remain), e.g. {pend[0][:40]}")
    for n in ("A1", "A2", "A5", "A6"):
        s = re.search(rf"(?ms)^### {n}\..*?(?=^### |\Z)", a)
        if s and not re.search(r"\[(?:fuente|source):\s*[^<\]]{3,}", s.group(0)):
            out.append(f"{n} has no \"[source: …]\" (frame, T# or measurement that supports it)")
    inv = re.search(r"(?ms)^### A3\..*?(?=^### |\Z)", a)
    if inv and not re.search(r"\|\s*\d+\s*\||\|\s*(?:ÚNICO|UNIQUE)", inv.group(0)):
        out.append("A3 has no exact quantities (a number or UNIQUE per object; never \"several\")")
    act = re.search(r"(?ms)^### A4\..*?(?=^### |\Z)", a)
    if act and not re.search(r"ACCIDENT|DELIBERAT|REACCI[ÓO]N|REACTION", act.group(0)):
        out.append("A4 has no intent for the actions (ACCIDENTE / DELIBERADO / REACCIÓN: accident / deliberate / reaction)")
    med = re.search(r"(?ms)^### A8\..*?(?=^## |\Z)", a)
    if med:
        filas = [l for l in med.group(0).splitlines() if l.startswith("|") and not re.match(r"\|\s*(medida|measurement|-)", l)]
        if not filas:
            out.append("A8 has no critical measurements")
        for l in filas:
            c = [x.strip() for x in l.strip("|").split("|")]
            if len(c) >= 4 and c[3].upper().startswith("NO") and (len(c) < 5 or len(c[4]) < 4):
                out.append(f"A8: measurement that does NOT agree is unresolved: {c[0][:50]}")
    if b:
        num = re.findall(r"\d+\s*%|\b\d+(?:[.,]\d+)?\s*(?:s|sec|seg|seconds|segundos|m|cm)\b|\b\d{2,}\b", b)
        if num:
            out.append(f"layer B must not contain percentages or measurements (the user cannot judge them): {num[:3]}")
        if len([l for l in b.splitlines() if l.strip()]) > 22:
            out.append("layer B is too long (max ~22 lines): summarize")
    return out


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("plantilla", "validar", "usuario"):
        sys.exit(__doc__)
    cmd, pid = sys.argv[1], sys.argv[2]
    p = ruta(pid)
    if cmd == "plantilla":
        if os.path.exists(p):
            sys.exit(f"{p} already exists (not overwritten)")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(PLANTILLA.format(pid=pid))
        print(f"created {p}")
    elif cmd == "validar":
        pr = validar(pid)
        for x in pr:
            print("SHEET ·", x)
        print("SHEET COMPLETE" if not pr else f"SHEET INCOMPLETE ({len(pr)} problem(s))")
        sys.exit(1 if pr else 0)
    else:
        if not os.path.exists(p):
            sys.exit("the sheet does not exist")
        print(partes(open(p, encoding="utf-8").read())[1])


if __name__ == "__main__":
    main()
