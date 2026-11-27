"""Second witness of a video: Gemini WATCHES and LISTENS to all of it and describes the scene (who does what, why, what is heard).

Usage:
  py -X utf8 tools/gemini_video.py modelos                 lists the Gemini models the key can use
  py -X utf8 tools/gemini_video.py describir <id|path>     uploads the video, asks for the description and saves it
        [--modelo NAME] [--pregunta "extra text"] [--salida path.md]
  py -X utf8 tools/gemini_video.py uso [--entrada USD --salida USD]   tokens spent per video and in total
        (metricas/gemini-uso.jsonl); with the per-million-token rates it computes the cost

With an id (lote19-v40-r) it uses the original from evidencia/<id>/meta.json and saves evidencia/<id>/gemini.md.

It is a WITNESS, not a measurement (R18/R30): it serves to understand the scene (action, cause, posture, audio); exact times,
positions in the frame and details of hands and objects are still measured with the project's tools. Anything Gemini says that
does not match the measurements is asked to the user; it is not copied into the prompt.

The key is read from the GEMINI_API_KEY environment variable (also the Windows user-level one, without restarting anything) and is
never printed or saved. The video is uploaded to Google, deleted from there when done, and carries neither the user's nor the
project's name. No dependencies: standard library only.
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
USO = os.path.join(RAIZ, "metricas", "gemini-uso.jsonl")  # one line per described video: input, output and thinking tokens
PREFERIDO = "gemini-4-neon"  # fixed model for all videos
RECUERDO = os.path.join(RAIZ, "evidencia", ".gemini-modelo")  # the last model that answered: tried first

PREGUNTA = """You are a meticulous observer. Watch and listen to this entire video and describe it in English, only from what is seen and heard.
Invent nothing: if something cannot be made out, say "cannot be made out".

Answer with these sections, in this order:

## Story
3-5 sentences: what happens from start to finish and what the joke or intent of the video is.

## People
One line per person: who they are in the scene, visible clothing, where they are in the frame (left/center/right, top/bottom, near/far from the camera).

## Posture and main action
For each person: what they are DOING with their body (standing, bent over, lying down...), where each hand is and what they hold. If the joke depends on a posture, explain it in detail: which part of whose body ends up next to what.

## Timeline
One line per moment, with the approximate second (m:ss): visible action. Include shot cuts if there are any.

## Camera
Where the camera is, at what height, whether it moves and how, and how tight the framing is.

## Audio
Every phrase that is said, with the approximate second and WHO says it (by the mouth and the voice). Laughs, impacts, music and background noise. Say whether there is overlaid text or subtitles and what they say.

## Doubts
What you could not make out with certainty."""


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
        sys.exit("Missing key: save GEMINI_API_KEY in your Windows user environment variables.")
    return v


def pedir(metodo, url, cabeceras=None, cuerpo=None, espera=120):
    """Returns (code, headers, bytes). Does not raise on HTTP error codes: it returns them."""
    req = urllib.request.Request(url, data=cuerpo, method=metodo, headers={"x-goog-api-key": clave(), **(cabeceras or {})})
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
    except (TimeoutError, urllib.error.URLError, OSError) as e:  # no answer in time: treated as one more failure
        return 0, None, json.dumps({"error": {"message": f"no response ({type(e).__name__})"}}).encode()


def motivo(datos):
    """The API error message, with nothing sensitive."""
    try:
        return json.loads(datos)["error"]["message"][:400]
    except Exception:  # noqa: BLE001
        return datos[:200].decode("utf-8", "replace")


def modelos():
    """Gemini models that accept generateContent, newest to oldest; plain "flash" ones first."""
    cod, _, datos = pedir("GET", f"{API}/v1beta/models?pageSize=200")
    if cod != 200:
        sys.exit(f"The key could not list models (HTTP {cod}): {motivo(datos)}")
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
    """Uploads the video with the resumable protocol and waits for Google to finish processing it. Returns the "file" resource."""
    tam = os.path.getsize(ruta)
    tipo = mimetypes.guess_type(ruta)[0] or "video/mp4"
    cod, cab, datos = pedir("POST", f"{API}/upload/v1beta/files", {
        "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
        "X-Goog-Upload-Header-Content-Length": str(tam), "X-Goog-Upload-Header-Content-Type": tipo,
        "Content-Type": "application/json"}, json.dumps({"file": {"display_name": "video"}}).encode())
    destino = cab.get("x-goog-upload-url") if cab else None
    if cod != 200 or not destino:
        sys.exit(f"Could not start the upload (HTTP {cod}): {motivo(datos)}")
    with open(ruta, "rb") as f:
        cuerpo = f.read()
    cod, _, datos = pedir("POST", destino, {"Content-Length": str(tam), "X-Goog-Upload-Offset": "0",
                                            "X-Goog-Upload-Command": "upload, finalize"}, cuerpo, espera=600)
    if cod != 200:
        sys.exit(f"The upload failed (HTTP {cod}): {motivo(datos)}")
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
        sys.exit(f"Google did not finish processing the video (state {archivo.get('state')}).")
    return archivo


def borrar(archivo):
    try:
        pedir("DELETE", f"{API}/v1beta/{archivo['name']}")
    except Exception:  # noqa: BLE001
        pass


def describir(ruta, modelo=None, extra=""):
    """Returns (text, model used, token usage). Tries the models in order until one answers."""
    candidatos = [modelo] if modelo else modelos()[:4]
    if not modelo:
        try:
            bueno = open(RECUERDO, encoding="utf-8").read().strip()
        except OSError:
            bueno = ""
        if bueno:
            candidatos = [bueno] + [c for c in candidatos if c != bueno]
        # Always the preferred model first (the others only if it fails or refuses).
        candidatos = [PREFERIDO] + [c for c in candidatos if c != PREFERIDO]
    if not candidatos:
        sys.exit("The key has no Gemini model available.")
    archivo = subir(ruta)
    try:
        pregunta = PREGUNTA + (f"\n\nAlso, answer at the end in a section \"## Specific question\": {extra}" if extra else "")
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
                bloqueo = (r.get("promptFeedback") or {}).get("blockReason") or (cands[0].get("finishReason") if cands else "no response")
                fallos.append(f"{m}: no text ({bloqueo})")
            else:
                fallos.append(f"{m}: HTTP {cod} {motivo(datos)[:160]}")
        sys.exit("Gemini did not describe the video:\n  " + "\n  ".join(fallos))
    finally:
        borrar(archivo)


def resumen_uso(entrada=None, salida=None):
    """Tokens per video and in total; with the rates (USD per million tokens) it computes the cost."""
    try:
        filas = [json.loads(x) for x in open(USO, encoding="utf-8") if x.strip()]
    except OSError:
        filas = []
    if not filas:
        print("No usage recorded yet.")
        return
    te = ts = 0
    for f in filas:
        sal = f.get("salida", 0) + f.get("pensamiento", 0)
        te, ts = te + f.get("entrada", 0), ts + sal
        print(f"{f.get('fecha', ''):16}  {f.get('video', '')[:24]:24}  {f.get('modelo', '')[:20]:20}  input {f.get('entrada', 0):>7}  output {sal:>6}")
    print(f"TOTAL: {len(filas)} videos, {te} input tokens and {ts} output tokens (thinking included); average per video: {te // len(filas)} and {ts // len(filas)}")
    if entrada is not None and salida is not None:
        costo = te / 1e6 * entrada + ts / 1e6 * salida
        print(f"COST at {entrada} USD/M input and {salida} USD/M output: {costo:.3f} USD in total, {costo / len(filas):.4f} USD per video")


def main():
    ap = argparse.ArgumentParser(description="Gemini as a second witness of a video (watches and listens to all of it).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("modelos")
    u = sub.add_parser("uso")
    u.add_argument("--entrada", type=float, help="USD per million input tokens")
    u.add_argument("--salida", type=float, help="USD per million output tokens")
    d = sub.add_parser("describir")
    d.add_argument("video", help="project id (lote19-v40-r) or path of a video")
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
            sys.exit(f"Cannot find the video \"{a.video}\" (neither as a path nor in {meta}).")
        salida = salida or os.path.join(RAIZ, "evidencia", a.video, "gemini.md")
    if not os.path.isfile(ruta):
        sys.exit(f"The video file does not exist: {ruta}")
    texto, modelo, uso = describir(ruta, a.modelo, a.pregunta)
    try:
        os.makedirs(os.path.dirname(USO), exist_ok=True)
        with open(USO, "a", encoding="utf-8") as f:
            f.write(json.dumps({"fecha": time.strftime("%Y-%m-%d %H:%M"), "video": os.path.basename(a.video),
                                "modelo": modelo, **uso}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    cabecera = f"<!-- Gemini witness ({modelo}), {time.strftime('%Y-%m-%d %H:%M')}. Not a measurement: check against frames and measurements (R18). -->\n\n"
    if salida:
        with open(salida, "w", encoding="utf-8") as f:
            f.write(cabecera + texto + "\n")
        print(f"Saved to {salida} (model {modelo}; {uso['entrada']} input tokens, {uso['salida'] + uso['pensamiento']} output tokens)")
    else:
        print(cabecera + texto)


if __name__ == "__main__":
    main()
