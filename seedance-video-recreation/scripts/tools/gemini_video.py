"""Segundo testigo de un video: Gemini lo VE y lo OYE entero y describe la escena (quién hace qué, por qué, qué se oye).

Uso:
  py -X utf8 tools/gemini_video.py modelos                 lista los modelos de Gemini que la clave puede usar
  py -X utf8 tools/gemini_video.py describir <id|ruta>     sube el video, pide la descripción y la guarda
        [--modelo NOMBRE] [--pregunta "texto extra"] [--salida ruta.md]
  py -X utf8 tools/gemini_video.py uso [--entrada USD --salida USD]   tokens gastados por video y total
        (metricas/gemini-uso.jsonl); con las tarifas por millón de tokens calcula el costo

Con un id (lote19-v40-r) usa el original de evidencia/<id>/meta.json y guarda evidencia/<id>/gemini.md.

Es un TESTIGO, no una medida (R18/R30): sirve para entender la escena (acción, causa, postura, audio); los tiempos exactos,
las posiciones en el encuadre y los detalles de manos y objetos se siguen midiendo con las herramientas del proyecto. Lo que
Gemini diga y no coincida con las mediciones se pregunta al usuario; no se copia al prompt.

La clave se lee de la variable de entorno GEMINI_API_KEY (también la de usuario de Windows, sin reiniciar nada) y nunca se
imprime ni se guarda. El video se sube a Google, se borra de allí al terminar y no lleva el nombre del usuario ni del proyecto.
Sin dependencias: solo la biblioteca estándar.
"""
import argparse
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
API = "https://generativelanguage.googleapis.com"
USO = os.path.join(RAIZ, "metricas", "gemini-uso.jsonl")  # una línea por video descrito: tokens de entrada, salida y pensamiento
PREFERIDO = "gemini-4-neon"  # orden del usuario (25-nov): modelo fijo para todos los videos
RECUERDO = os.path.join(RAIZ, "evidencia", ".gemini-modelo")  # el último modelo que respondió: se prueba primero

PREGUNTA = """Eres un observador minucioso. Mira y escucha este video completo y descríbelo en español, solo con lo que se ve y se oye.
No inventes nada: si algo no se distingue, di «no se distingue».

Responde con estas secciones, en este orden:

## Historia
3-5 frases: qué pasa de principio a fin y cuál es la gracia o la intención del video.

## Personas
Una línea por persona: quién es en la escena, ropa visible, dónde está en el encuadre (izquierda/centro/derecha, arriba/abajo, cerca/lejos de la cámara).

## Postura y acción principal
Para cada persona: qué está HACIENDO con el cuerpo (de pie, inclinada, tumbada…), dónde tiene cada mano y qué sostiene. Si la gracia depende de una postura, explícala con detalle: qué parte del cuerpo de quién queda junto a qué.

## Línea de tiempo
Una línea por momento, con el segundo aproximado (m:ss): acción visible. Incluye los cortes de plano si los hay.

## Cámara
Dónde está la cámara, a qué altura, si se mueve y cómo, y qué tan cerrado es el encuadre.

## Audio
Cada frase que se dice, con el segundo aproximado y QUIÉN la dice (por la boca y la voz). Risas, golpes, música y ruido de fondo. Di si hay texto o subtítulos sobreimpresos y qué dicen.

## Dudas
Lo que no pudiste distinguir con seguridad."""


def clave():
    v = os.environ.get("GEMINI_API_KEY", "").strip()
    if not v and os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = str(winreg.QueryValueEx(k, "GEMINI_API_KEY")[0]).strip()
        except OSError:
            v = ""
    if not v:
        sys.exit("Falta la clave: guarda GEMINI_API_KEY en las variables de entorno de tu usuario de Windows.")
    return v


def pedir(metodo, url, cabeceras=None, cuerpo=None, espera=120):
    """Devuelve (código, cabeceras, bytes). No lanza por códigos HTTP de error: los devuelve."""
    req = urllib.request.Request(url, data=cuerpo, method=metodo, headers={"x-goog-api-key": clave(), **(cabeceras or {})})
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
    except (TimeoutError, urllib.error.URLError, OSError) as e:  # sin respuesta a tiempo: se trata como un fallo más
        return 0, None, json.dumps({"error": {"message": f"sin respuesta ({type(e).__name__})"}}).encode()


def motivo(datos):
    """El mensaje de error de la API, sin nada sensible."""
    try:
        return json.loads(datos)["error"]["message"][:400]
    except Exception:  # noqa: BLE001
        return datos[:200].decode("utf-8", "replace")


def modelos():
    """Modelos de Gemini que aceptan generateContent, del más nuevo al más viejo; los «flash» normales primero."""
    cod, _, datos = pedir("GET", f"{API}/v1beta/models?pageSize=200")
    if cod != 200:
        sys.exit(f"La clave no pudo listar modelos (HTTP {cod}): {motivo(datos)}")
    fuera = ("lite", "tts", "image", "embedding", "live", "audio", "robotics", "computer", "gemma", "learnlm", "aqa")
    lista = []
    for m in json.loads(datos).get("models", []):
        nombre = m.get("name", "").split("/")[-1]
        if "generateContent" not in m.get("supportedGenerationMethods", []) or not nombre.startswith("gemini"):
            continue
        if any(x in nombre for x in fuera):
            continue
        lista.append(nombre)

    def orden(n):
        import re
        v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return (-(float(v[1]) if v else 0), 0 if "flash" in n else 1, 1 if ("preview" in n or "exp" in n or "latest" in n) else 0, len(n))
    return sorted(lista, key=orden)


def subir(ruta):
    """Sube el video con el protocolo reanudable y espera a que Google termine de procesarlo. Devuelve el recurso «file»."""
    tam = os.path.getsize(ruta)
    tipo = mimetypes.guess_type(ruta)[0] or "video/mp4"
    cod, cab, datos = pedir("POST", f"{API}/upload/v1beta/files", {
        "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
        "X-Goog-Upload-Header-Content-Length": str(tam), "X-Goog-Upload-Header-Content-Type": tipo,
        "Content-Type": "application/json"}, json.dumps({"file": {"display_name": "video"}}).encode())
    destino = cab.get("x-goog-upload-url") if cab else None
    if cod != 200 or not destino:
        sys.exit(f"No se pudo iniciar la subida (HTTP {cod}): {motivo(datos)}")
    with open(ruta, "rb") as f:
        cuerpo = f.read()
    cod, _, datos = pedir("POST", destino, {"Content-Length": str(tam), "X-Goog-Upload-Offset": "0",
                                            "X-Goog-Upload-Command": "upload, finalize"}, cuerpo, espera=600)
    if cod != 200:
        sys.exit(f"La subida falló (HTTP {cod}): {motivo(datos)}")
    archivo = json.loads(datos)["file"]
    for _ in range(90):
        if archivo.get("state") != "PROCESSING":
            break
        time.sleep(2)
        cod, _, datos = pedir("GET", f"{API}/v1beta/{archivo['name']}")
        if cod == 200:
            archivo = json.loads(datos)
    if archivo.get("state") != "ACTIVE":
        borrar(archivo)
        sys.exit(f"Google no terminó de procesar el video (estado {archivo.get('state')}).")
    return archivo


def borrar(archivo):
    try:
        pedir("DELETE", f"{API}/v1beta/{archivo['name']}")
    except Exception:  # noqa: BLE001
        pass


def describir(ruta, modelo=None, extra=""):
    """Devuelve (texto, modelo usado, uso en tokens). Prueba los modelos en orden hasta que uno responda."""
    candidatos = [modelo] if modelo else modelos()[:4]
    if not modelo:
        try:
            bueno = open(RECUERDO, encoding="utf-8").read().strip()
        except OSError:
            bueno = ""
        if bueno:
            candidatos = [bueno] + [c for c in candidatos if c != bueno]
        # Usuario, 25-nov: siempre Gemini 4 Neon primero (los demás solo si falla o se niega).
        candidatos = [PREFERIDO] + [c for c in candidatos if c != PREFERIDO]
    if not candidatos:
        sys.exit("La clave no tiene ningún modelo de Gemini disponible.")
    archivo = subir(ruta)
    try:
        pregunta = PREGUNTA + (f"\n\nAdemás, contesta al final en una sección «## Pregunta concreta»: {extra}" if extra else "")
        cuerpo = json.dumps({
            "contents": [{"parts": [{"file_data": {"mime_type": archivo.get("mimeType", "video/mp4"), "file_uri": archivo["uri"]}}, {"text": pregunta}]}],
            "generationConfig": {"temperature": 0.2},
        }).encode()
        fallos = []
        for m in candidatos:
            cod, _, datos = pedir("POST", f"{API}/v1beta/models/{m}:generateContent", {"Content-Type": "application/json"}, cuerpo, espera=240)
            if cod == 200:
                r = json.loads(datos)
                cands = r.get("candidates") or []
                partes = (cands[0].get("content") or {}).get("parts") or [] if cands else []
                texto = "".join(p.get("text", "") for p in partes if not p.get("thought")).strip()
                if texto:
                    try:
                        with open(RECUERDO, "w", encoding="utf-8") as f:
                            f.write(m)
                    except OSError:
                        pass
                    u = r.get("usageMetadata") or {}
                    return texto, m, {"entrada": u.get("promptTokenCount", 0), "salida": u.get("candidatesTokenCount", 0),
                                      "pensamiento": u.get("thoughtsTokenCount", 0), "total": u.get("totalTokenCount", 0)}
                bloqueo = (r.get("promptFeedback") or {}).get("blockReason") or (cands[0].get("finishReason") if cands else "sin respuesta")
                fallos.append(f"{m}: sin texto ({bloqueo})")
            else:
                fallos.append(f"{m}: HTTP {cod} {motivo(datos)[:160]}")
        sys.exit("Gemini no describió el video:\n  " + "\n  ".join(fallos))
    finally:
        borrar(archivo)


def resumen_uso(entrada=None, salida=None):
    """Tokens por video y total; con las tarifas (USD por millón de tokens) calcula el costo."""
    try:
        filas = [json.loads(x) for x in open(USO, encoding="utf-8") if x.strip()]
    except OSError:
        filas = []
    if not filas:
        print("Todavía no hay consumo registrado.")
        return
    te = ts = 0
    for f in filas:
        sal = f.get("salida", 0) + f.get("pensamiento", 0)
        te, ts = te + f.get("entrada", 0), ts + sal
        print(f"{f.get('fecha', ''):16}  {f.get('video', '')[:24]:24}  {f.get('modelo', '')[:20]:20}  entrada {f.get('entrada', 0):>7}  salida {sal:>6}")
    print(f"TOTAL: {len(filas)} videos, {te} tokens de entrada y {ts} de salida (incluye pensamiento); media por video: {te // len(filas)} y {ts // len(filas)}")
    if entrada is not None and salida is not None:
        costo = te / 1e6 * entrada + ts / 1e6 * salida
        print(f"COSTO con {entrada} USD/M de entrada y {salida} USD/M de salida: {costo:.3f} USD en total, {costo / len(filas):.4f} USD por video")


def main():
    ap = argparse.ArgumentParser(description="Gemini como segundo testigo de un video (ve y oye el video entero).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("modelos")
    u = sub.add_parser("uso")
    u.add_argument("--entrada", type=float, help="USD por millón de tokens de entrada")
    u.add_argument("--salida", type=float, help="USD por millón de tokens de salida")
    d = sub.add_parser("describir")
    d.add_argument("video", help="id del proyecto (lote19-v40-r) o ruta de un video")
    d.add_argument("--modelo")
    d.add_argument("--pregunta", default="")
    d.add_argument("--salida")
    a = ap.parse_args()
    if a.cmd == "modelos":
        print("\n".join(modelos()))
        return
    if a.cmd == "uso":
        resumen_uso(a.entrada, a.salida)
        return
    ruta, salida = a.video, a.salida
    if not os.path.isfile(ruta):
        meta = os.path.join(RAIZ, "evidencia", a.video, "meta.json")
        try:
            ruta = json.load(open(meta, encoding="utf-8"))["source"]
        except (OSError, ValueError, KeyError):
            sys.exit(f"No encuentro el video «{a.video}» (ni como ruta ni en {meta}).")
        salida = salida or os.path.join(RAIZ, "evidencia", a.video, "gemini.md")
    if not os.path.isfile(ruta):
        sys.exit(f"El archivo de video no existe: {ruta}")
    texto, modelo, uso = describir(ruta, a.modelo, a.pregunta)
    try:
        os.makedirs(os.path.dirname(USO), exist_ok=True)
        with open(USO, "a", encoding="utf-8") as f:
            f.write(json.dumps({"fecha": time.strftime("%Y-%m-%d %H:%M"), "video": os.path.basename(a.video),
                                "modelo": modelo, **uso}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    cabecera = f"<!-- Testigo Gemini ({modelo}), {time.strftime('%Y-%m-%d %H:%M')}. No es una medida: contrastar con fotogramas y mediciones (R18). -->\n\n"
    if salida:
        with open(salida, "w", encoding="utf-8") as f:
            f.write(cabecera + texto + "\n")
        print(f"Guardado en {salida} (modelo {modelo}; {uso['entrada']} tokens de entrada, {uso['salida'] + uso['pensamiento']} de salida)")
    else:
        print(cabecera + texto)


if __name__ == "__main__":
    main()
