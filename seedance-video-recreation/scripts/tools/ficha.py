#!/usr/bin/env python3
"""Ficha de escena (R124): se rellena ANTES de escribir el primer prompt y el prompt se redacta a partir de ella.

Dos capas:
  A. PARA MÍ (medida): cámara física, plano cenital, inventario exacto, causa de cada acción, primer fotograma, emociones,
     ritmo, mediciones críticas con DOS métodos. El usuario no tiene que leerla.
  B. PARA EL USUARIO: español sencillo, SIN números ni porcentajes (el usuario compara a simple vista con el video).

Uso:
  py tools/ficha.py plantilla <id>   crea evidencia/<id>/ficha-escena.md (no sobrescribe)
  py tools/ficha.py validar <id>     comprueba que está completa y bien formada (código de salida 1 si no)
  py tools/ficha.py usuario <id>     imprime solo la capa B (la que se enseña al usuario)
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PLANTILLA = """# Ficha de escena — {pid}
Estado: BORRADOR   (cambia a LISTA cuando A y B estén completas y `py tools/ficha.py validar {pid}` pase)

## A. PARA MÍ (medida con herramientas; el usuario NO la lee)

### A1. Cámara (posición FÍSICA, no solo el encuadre)  [fuente: <fotogramas 0-1.5 s / camera.txt / T#>]
- Dónde está (a qué mueble/persona está pegada o a qué distancia): <…>
- Altura y ángulo del lente: <…>
- Qué cuelga o queda casi sobre el lente (primer plano): <…>
- Fija / en mano / movimiento y cuándo: <…>

### A2. Plano de la escena (vista desde arriba, ASCII; cámara, personas, muebles y objetos clave)  [fuente: <…>]
```
<dibujo>
```

### A3. Inventario EXACTO (cuántos de cada cosa; lo que debe ser único se marca ÚNICO)
| objeto | cantidad | ancla (dónde está/cuelga) | fuente |
|---|---|---|---|
| <…> | <…> | <…> | <…> |

### A4. Cada acción con su causa
| t (s) | quién | qué hace | mano | intención (ACCIDENTE / DELIBERADO / REACCIÓN) | qué la causa | fuente |
|---|---|---|---|---|---|---|
| <…> | <…> | <…> | <…> | <…> | <…> | <…> |

### A5. Primer fotograma (0.0 s): qué se ve y qué YA está en movimiento  [fuente: <…>]
- <…>

### A6. Emoción por persona y ventana (0 neutra · 1 sutil · 2 moderada · 3 amplia · 4 risa/exagerada)  [fuente: <…>]
- <…>

### A7. Ritmo y palabras de riesgo
- Ritmo del original (velocidad natural / rápida / lenta) y a qué segundo arranca la acción: <…>
- Palabras que Seedance puede leer mal (verbos de fuerza, «a few», «large», «beside», «side»…) y cómo las escribo: <…>

### A9. Acción límite (salto, agarre, remate, colgarse de un aro/barra; R130)  [escribe «no aplica» si no hay]
- Qué hace el cuerpo y dónde queda respecto al objeto, medido en el pico y en el momento de contacto/cuelgue (rejilla, % del alto del encuadre): altura del aro/objeto <…> · cabeza <…> · mano/agarre <…> · pies <…> · pies sobre el suelo en cuerpos <…> · alto del cuerpo en el encuadre <…>
- Contacto: ¿la mano AGARRA el aro / se cuelga de él, o solo lo toca / pasa la pelota por encima? <…>
- Tamaño de la persona y del aro en el encuadre del original frente al del prompt (distancia de cámara): <…>

### A8. Mediciones críticas con DOS métodos independientes (caja del detector + rejilla; trayectoria.py + muestras manuales; recorte ampliado)
| medida | método 1 | método 2 | concuerdan: SI / NO | resuelto (si NO) |
|---|---|---|---|---|
| <…> | <…> | <…> | <…> | <…> |

## B. PARA EL USUARIO (español sencillo, SIN números ni porcentajes: solo lo que se ve a simple vista)
1. La historia en 3 líneas: <…>
2. Dónde está la cámara, en palabras de la vida real: <…>
3. Quién hace cada cosa y si es sin querer o a propósito: <…>
4. Cuántas cosas hay de cada tipo (lo único se dice «una sola»): <…>
5. Cómo se siente cada persona al empezar y al final: <…>
6. Lo que decidí yo por usted (puede cambiarlo): <…>
7. Preguntas (solo sí/no o A/B, con mi recomendación): <…>
"""


def ruta(pid):
    return os.path.join(ROOT, "evidencia", pid, "ficha-escena.md")


def partes(txt):
    m = re.search(r"(?m)^## B\. ", txt)
    return (txt[:m.start()], txt[m.start():]) if m else (txt, "")


def validar(pid):
    """Devuelve la lista de problemas (vacía = ficha completa)."""
    p = ruta(pid)
    if not os.path.exists(p):
        return [f"no existe {p}: py tools/ficha.py plantilla {pid}"]
    txt = open(p, encoding="utf-8").read()
    a, b = partes(txt)
    out = []
    if not b:
        out.append("falta la capa B (para el usuario)")
    for n in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"):
        if not re.search(rf"(?m)^### {n}\.", a):
            out.append(f"falta la sección {n}")
    pend = re.findall(r"<[^<>\n]{0,60}…[^<>\n]{0,60}>|<dibujo>", txt)
    if pend:
        out.append(f"{len(pend)} campo(s) sin rellenar (quedan marcadores «<…>»), p. ej. {pend[0][:40]}")
    for n in ("A1", "A2", "A5", "A6"):
        s = re.search(rf"(?ms)^### {n}\..*?(?=^### |\Z)", a)
        if s and not re.search(r"\[fuente:\s*[^<\]]{3,}", s.group(0)):
            out.append(f"{n} sin «[fuente: …]» (fotograma, T# o medida que la respalda)")
    inv = re.search(r"(?ms)^### A3\..*?(?=^### |\Z)", a)
    if inv and not re.search(r"\|\s*\d+\s*\||\|\s*ÚNICO", inv.group(0)):
        out.append("A3 sin cantidades exactas (un número o ÚNICO por objeto; nunca «varios»)")
    act = re.search(r"(?ms)^### A4\..*?(?=^### |\Z)", a)
    if act and not re.search(r"ACCIDENTE|DELIBERADO|REACCI[ÓO]N", act.group(0)):
        out.append("A4 sin intención de las acciones (ACCIDENTE / DELIBERADO / REACCIÓN)")
    med = re.search(r"(?ms)^### A8\..*?(?=^## |\Z)", a)
    if med:
        filas = [l for l in med.group(0).splitlines() if l.startswith("|") and not re.match(r"\|\s*(medida|-)", l)]
        if not filas:
            out.append("A8 sin mediciones críticas")
        for l in filas:
            c = [x.strip() for x in l.strip("|").split("|")]
            if len(c) >= 4 and c[3].upper().startswith("NO") and (len(c) < 5 or len(c[4]) < 4):
                out.append(f"A8: medida que NO concuerda sin resolver: {c[0][:50]}")
    if b:
        num = re.findall(r"\d+\s*%|\b\d+(?:[.,]\d+)?\s*(?:s|seg|segundos|m|cm)\b|\b\d{2,}\b", b)
        if num:
            out.append(f"la capa B no debe llevar porcentajes ni medidas (el usuario no puede juzgarlas): {num[:3]}")
        if len([l for l in b.splitlines() if l.strip()]) > 22:
            out.append("la capa B es demasiado larga (máx. ~22 líneas): resume")
    return out


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("plantilla", "validar", "usuario"):
        sys.exit(__doc__)
    cmd, pid = sys.argv[1], sys.argv[2]
    p = ruta(pid)
    if cmd == "plantilla":
        if os.path.exists(p):
            sys.exit(f"ya existe {p} (no se sobrescribe)")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(PLANTILLA.format(pid=pid))
        print(f"creada {p}")
    elif cmd == "validar":
        pr = validar(pid)
        for x in pr:
            print("FICHA ·", x)
        print("FICHA COMPLETA" if not pr else f"FICHA INCOMPLETA ({len(pr)} problema(s))")
        sys.exit(1 if pr else 0)
    else:
        if not os.path.exists(p):
            sys.exit("no existe la ficha")
        print(partes(open(p, encoding="utf-8").read())[1])


if __name__ == "__main__":
    main()
