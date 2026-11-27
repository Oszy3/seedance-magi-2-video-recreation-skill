#!/usr/bin/env python3
"""Lector ciego (R124): un agente barato lee SOLO el bloque del prompt (sin video, sin evidencia, sin notas) y contesta un
cuestionario fijo sobre la escena que dibujaría. Se compara con la capa A de la ficha: si «dibuja otra cocina», el prompt se
corrige antes de gastar una auditoría de Opus. Simula cómo lo leerá Seedance sin gastar créditos de Higgsfield.

Uso:
  py tools/lector.py brief <id>      escribe evidencia/<id>/lector/encargo.txt (con el prompt dentro) y muestra cómo lanzarlo
  py tools/lector.py comparar <id>   recuerda qué comparar (ficha A vs lector/respuestas.md) y lista las palabras dudosas del lector
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import lint_prompt as LP  # noqa: E402

CUESTIONARIO = """Eres un LECTOR CIEGO. Vas a leer un prompt de video (en inglés) y a contar qué escena dibujarías con él, como lo haría un
generador de video que NO ha visto el original. Reglas estrictas:
- Solo cuentas con el texto de abajo. NO abras ningún archivo, NO busques el video ni la carpeta del proyecto, NO uses herramientas
  salvo Write para guardar tu respuesta en: {salida}
- No corrijas ni mejores el prompt. Di qué entenderías TAL CUAL; donde tengas que inventar algo, dilo.
- Responde en español, breve (máx. ~70 líneas), con este formato exacto:

1. CÁMARA: dónde está físicamente (¿pegada a qué?, ¿a qué altura?, ¿qué queda cerca del lente?, ¿distancia a la persona principal?, fija o en mano).
2. PLANO CENITAL: dibujo ASCII visto desde arriba con la cámara, cada persona y los muebles/objetos clave.
3. INVENTARIO: cuántos de cada objeto dibujarías (número exacto). Marca con «?» todo lo que pudiera leerse como más o menos unidades.
4. PRIMER FOTOGRAMA (0.0 s): qué se ve y qué ya está en movimiento.
5. RITMO: por ventana del Timeline, ¿la acción ya está en marcha o la persona espera quieta? ¿velocidad calmada, normal o rápida?
6. CAUSA: para cada acción física, ¿es intencional, accidental o reacción?, ¿quién la causa?, ¿con qué mano?, ¿cómo termina el objeto?
7. EMOCIÓN: por persona, al inicio y al final (0 neutra … 4 exagerada).
8. PALABRAS DUDOSAS: frases o palabras que admiten dos lecturas distintas (cita literal) y las dos lecturas.
9. TUVE QUE INVENTAR: lo que el texto no dice y tuviste que rellenar para poder dibujar la escena.

===== PROMPT (lo único que puedes usar) =====
{prompt}
===== FIN DEL PROMPT =====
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
    print(f"ENCARGO → {enc}")
    print(f"Lanzar: Agent(subagent_type=general-purpose, model=sonnet, prompt=«Tu encargo está en {enc}. Léelo y sigue sus reglas al pie de la letra; no abras nada más.»)")
    print(f"Después: py tools/lector.py comparar {pid}")


def comparar(pid):
    resp = os.path.join(carpeta(pid), "respuestas.md")
    ficha = os.path.join(ROOT, "evidencia", pid, "ficha-escena.md")
    if not os.path.exists(resp):
        sys.exit(f"falta {resp}: lanza al lector con el encargo")
    t = open(resp, encoding="utf-8").read()
    print("COMPARAR a mano (ficha A1/A2/A3/A4/A5/A7 contra las respuestas del lector):")
    print(f"  ficha:     {ficha}\n  lector:    {resp}")
    for n, nombre in (("1", "cámara"), ("2", "plano"), ("3", "inventario"), ("4", "primer fotograma"), ("5", "ritmo"), ("6", "causa de cada acción")):
        print(f"  [{n}] {nombre}: ¿coincide con la ficha?  SI / NO → si NO, corregir el prompt (no la ficha) y repetir el lector")
    dudas = re.findall(r"(?ms)^8\..*?(?=^9\.|\Z)", t)
    if dudas:
        print("\nPALABRAS DUDOSAS que marcó el lector:\n" + dudas[0].strip())
    inv = re.findall(r"(?ms)^9\..*", t)
    if inv:
        print("\nLO QUE TUVO QUE INVENTAR:\n" + inv[0].strip())


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("brief", "comparar"):
        sys.exit(__doc__)
    (brief if sys.argv[1] == "brief" else comparar)(sys.argv[2])
