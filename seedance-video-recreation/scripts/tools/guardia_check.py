"""Quick check after editing a prompt (called by the seedance-guardia mod).

Usage:  py -X utf8 tools/guardia_check.py <id> [<id> ...]
For each prompt: lint (errors and warnings) and negated phrases inside the block that may be
reactions to an earlier result (R54). Prints a short summary; exit code 1 if any lint has errors.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lint_prompt as LP  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEG = re.compile(r"\b(not|never|no|without|nothing|nobody)\b", re.I)
# negations that are project template text, not reactions to an earlier result
OK = re.compile(r"no cuts|No music|No dialogue|no rings|no logos?|no letters|no readable|nothing exaggerated|not muscular|"
                r"no filter|No one speaks|no zoom|not frozen|never opening wide|never into empty space|never seen|"
                r"no stabilization|no cinematic", re.I)


def r54(block):
    out = []
    for i, line in enumerate(block.splitlines(), 1):
        if line.lstrip().startswith(("Avoid:", "Natural color grading")):
            continue
        rest = OK.sub("", line)
        for m in NEG.finditer(rest):
            frag = rest[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")
            out.append(f"  line {i}: …{frag.strip()}…")
    return out


FULL = "--completo" in sys.argv
CACHE_F = os.path.join(ROOT, "metricas", ".guardia-cache.json")
try:
    CACHE = json.load(open(CACHE_F, encoding="utf-8"))
except (OSError, ValueError):
    CACHE = {}


def main():
    ids = [a for a in sys.argv[1:] if a != "--completo"]
    bad = False
    for pid in ids:
        path = os.path.join(ROOT, "prompts", pid + ".md")
        if not os.path.exists(path):
            continue
        try:
            res = LP.lint(pid, root=ROOT)
        except Exception as ex:  # noqa: BLE001
            print(f"[{pid}] lint could not run: {ex}")
            continue
        errs = [r for r in res if r[1] == "ERROR"]
        warns = [r for r in res if r[1] != "ERROR"]
        bad |= bool(errs)
        seen = CACHE.get(pid, {})
        wkeys = [f"{c}|{m[:70]}" for c, lvl, m in warns]
        block = LP.extract_block(open(path, encoding="utf-8").read())
        neg = r54(block)
        news = [(c, m) for (c, lvl, m), k in zip(warns, wkeys) if k not in seen.get("w", [])]
        neg_changed = len(neg) != seen.get("neg", -1)
        CACHE[pid] = {"w": wkeys, "neg": len(neg)}
        if not (errs or news or neg_changed or FULL):  # token budget: nothing new = one line
            print(f"[{pid}] LINT: 0 errors, {len(warns)} warnings (nothing new)")
            continue
        print(f"[{pid}] LINT: {len(errs)} errors, {len(warns)} warnings ({len(news)} new)")
        for c, lvl, m in errs:
            print(f"  {c} · {lvl} · {m}")
        for c, m in (news if not FULL else [(c, m) for c, lvl, m in warns]):
            print(f"  {c} · {m if FULL else m[:90]}")
        if neg and (neg_changed or FULL):
            print(f"[{pid}] R54: {len(neg)} negation(s) in the block (check whether they react to an earlier result)")
            if FULL:
                print("\n".join(neg[:3]) + ("\n  …" if len(neg) > 3 else ""))
    try:
        json.dump(CACHE, open(CACHE_F, "w", encoding="utf-8"))
    except OSError:
        pass
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
