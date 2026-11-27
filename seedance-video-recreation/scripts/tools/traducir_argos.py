#!/usr/bin/env python3
"""Traduce una lista JSON de frases inglesas al español con argostranslate (sin servicios externos en uso; el modelo en→es es local).

Se ejecuta con el Python del entorno aislado ~/.cache/seedance-tools/venv-translate (lo llama tools/revision.py):
  venv-translate/Scripts/python.exe -I tools/traducir_argos.py entrada.json   → imprime un JSON {frase_en: frase_es}
Instalación: ver tools/requirements-translate.txt.
"""
import json, sys


def main():
    frases = json.load(open(sys.argv[1], encoding="utf-8"))
    import argostranslate.translate as T
    idiomas = {l.code: l for l in T.get_installed_languages()}
    if "en" not in idiomas or "es" not in idiomas or idiomas["en"].get_translation(idiomas["es"]) is None:
        sys.exit("Falta el modelo en→es de argostranslate (ver tools/requirements-translate.txt)")
    tr = idiomas["en"].get_translation(idiomas["es"])
    out = {f: tr.translate(f) for f in frases}
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
