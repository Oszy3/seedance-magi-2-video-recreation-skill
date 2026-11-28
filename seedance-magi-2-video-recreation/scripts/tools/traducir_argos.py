#!/usr/bin/env python3
"""Translates a JSON list of English phrases into Spanish with argostranslate (no external services in use; the en->es model is local).

Run with the isolated environment's Python ~/.cache/seedance-tools/venv-translate (called by tools/revision.py):
  venv-translate/Scripts/python.exe -I tools/traducir_argos.py input.json   -> prints a JSON {english_phrase: spanish_phrase}
Installation: see tools/requirements-translate.txt.
"""
import json, sys


def main():
    frases = json.load(open(sys.argv[1], encoding="utf-8"))
    import argostranslate.translate as T
    idiomas = {l.code: l for l in T.get_installed_languages()}
    if "en" not in idiomas or "es" not in idiomas or idiomas["en"].get_translation(idiomas["es"]) is None:
        sys.exit("The argostranslate en->es model is missing (see tools/requirements-translate.txt)")
    tr = idiomas["en"].get_translation(idiomas["es"])
    out = {f: tr.translate(f) for f in frases}
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
