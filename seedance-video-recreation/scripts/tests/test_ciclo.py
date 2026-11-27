"""Pruebas del ciclo (tools/ciclo.py) con una raíz temporal: fase A ciega, tabla de afirmaciones y condiciones del sello."""
import json, os, shutil, sys, tempfile, unittest, warnings
from unittest import mock

warnings.simplefilter("ignore", ResourceWarning)
HERE = os.path.dirname(__file__)
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(REPO, "tools"))
import ciclo as C  # noqa: E402
import registro as RG  # noqa: E402
import afirmaciones as AF  # noqa: E402
import errores as ER  # noqa: E402

PID = "t1"
PROMPT = open(os.path.join(REPO, "prompts", "lote2-v9.md"), encoding="utf-8").read()


def entrada(i, prof="acerca", lateral="ninguno", med="T1", conf="media", t0=2.0, t1=4.0, sujeto="modelo"):
    return {"id": i, "t0": t0, "t1": t1, "sujeto": sujeto, "hechos": ["h"], "nivel": "INFERENCIA_ESPACIAL",
            "trayectoria": {"lateral": lateral, "profundidad": prof, "indicios": ["a", "b"], "medicion": med, "confianza": conf}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = (C.ROOT, RG.ROOT, AF.ROOT, ER.RUTA)
        # the tests exercise multi-audit cycles and a one-video queue, independent of project.json
        self._cfg = (C.MAX_ITER, C.COLA_MAX)
        C.MAX_ITER, C.COLA_MAX = 2, 1
        self.addCleanup(lambda: setattr(C, "MAX_ITER", self._cfg[0]) or setattr(C, "COLA_MAX", self._cfg[1]))
        C.ROOT = RG.ROOT = AF.ROOT = self.tmp
        ER.RUTA = os.path.join(self.tmp, "metricas", "errores-interpretacion.jsonl")
        os.makedirs(os.path.join(self.tmp, "prompts"))
        os.makedirs(os.path.join(self.tmp, "metricas"))
        os.makedirs(os.path.join(self.tmp, "auditorias"))
        shutil.copy(os.path.join(REPO, "reglas-vigentes.md"), self.tmp)
        shutil.copy(os.path.join(REPO, "metricas", "errores-interpretacion.jsonl"), ER.RUTA)
        with open(os.path.join(self.tmp, "prompts", PID + ".md"), "w", encoding="utf-8") as f:
            f.write(PROMPT)
        self.ev = os.path.join(self.tmp, "evidencia", PID)
        os.makedirs(os.path.join(self.ev, "auditor"))
        os.makedirs(os.path.join(self.ev, "versiones"))
        os.makedirs(os.path.join(self.ev, "medidas"))
        json.dump({"duration_s": 6.13, "source": "/x/video.mp4"}, open(os.path.join(self.ev, "meta.json"), "w"))
        shutil.copy(os.path.join(REPO, "evidencia", "lote2-v9", "transcript.txt"), self.ev) if os.path.exists(os.path.join(REPO, "evidencia", "lote2-v9", "transcript.txt")) else None

    def tearDown(self):
        C.ROOT, RG.ROOT, AF.ROOT, ER.RUTA = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def informe(self, filas, veredicto="APROBADO", sha=None, evid="evidencia", uso="USO: herramientas=10 imagenes=3 limite_alcanzado=NO"):
        sha = sha or C.sha(C.block_of(PID))
        tabla = "\n".join(f"| {i} | {e} | {evid} | |" for i, e in filas.items())
        return (f"VEREDICTO: {veredicto}\nITERACIÓN: 1\n\nAFIRMACIONES\n| ID | ESTADO | EVIDENCIA | NOTA |\n{tabla}\n\nHALLAZGOS\n\nNO VERIFICABLE\n\n"
                f"SHA256_AUDITADO: {sha}\n{uso}\n")

    def criticas(self):
        return json.load(open(os.path.join(self.ev, "afirmaciones-1.json")))


class Fases(Base):
    def test_fase_a_no_filtra_el_prompt(self):
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 1)
        a = open(os.path.join(self.ev, "encargo-1a.txt"), encoding="utf-8").read()
        b = open(os.path.join(self.ev, "encargo-1.txt"), encoding="utf-8").read()
        self.assertIn("FASE A", a)
        for frase in ("oak", "golf", "No bro", "driver", "prompts/" + PID + ".md", "Critical blocking"):
            self.assertNotIn(frase, a, f"la fase A (ciega) filtra «{frase}»")
        self.assertIn("0-0.8 s", a.replace("0.0-0.8", "0-0.8"))  # ventanas de tiempo sí
        self.assertIn(os.path.join("prompts", PID + ".md"), b)
        self.assertIn("AFIRMACIONES", b)
        self.assertTrue(os.path.exists(os.path.join(self.ev, "afirmaciones-1.md")))

    def test_delta_solo_pide_ventanas_cambiadas_o_criticas_sin_medicion(self):
        block = C.block_of(PID)
        C.cmd_snapshot_quiet(PID)
        open(os.path.join(self.ev, "versiones", "auditado-v1"), "w").write("it 1")
        # registro previo del auditor: mide la ventana 4.2-5.2 (entrada/salida)
        wins = C.timeline_windows(block)
        w_med = wins[4]
        json.dump({"fuente": "auditor", "entradas": [entrada("R1", med="T1", conf="alta", t0=w_med[0], t1=w_med[1])]},
                  open(os.path.join(self.ev, "auditor", "registro-1.json"), "w"))
        open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write("VEREDICTO: RECHAZADO")
        nuevo = block.replace(wins[1][2], wins[1][2] + " Her hair swings.")
        obs, reus = C.ventanas_fase_a(PID, nuevo, "DELTA", 1)
        self.assertIn((wins[1][0], wins[1][1]), obs)          # cambiada
        self.assertNotIn((wins[2][0], wins[2][1]), obs)        # sin cambios y sin afirmación espacial crítica
        self.assertIn((wins[6][0], wins[6][1]), obs)           # entrada al encuadre sin medición previa: se re-mide
        self.assertLess(len(obs), len(wins))
        obs_c, _ = C.ventanas_fase_a(PID, block, "COMPLETA", 1)
        self.assertEqual(len(obs_c), len(wins))


class Consumo(Base):
    """Controles de consumo: límite de iteraciones, auditoría puntual y afirmaciones heredadas."""

    def test_limite_de_iteraciones(self):
        with mock.patch("builtins.print"):
            with self.assertRaises(SystemExit) as cm:
                C.cmd_brief(PID, C.MAX_ITER + 1)
        self.assertIn("LÍMITE", str(cm.exception))
        self.assertFalse(os.path.exists(os.path.join(self.ev, f"encargo-{C.MAX_ITER + 1}.txt")))

    def test_puntual_sin_fase_a_si_solo_cambia_redaccion_no_espacial(self):
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 1)
        C.cmd_snapshot_quiet(PID)
        open(os.path.join(self.ev, "versiones", "auditado-v1"), "w").write("it 1")
        open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write("VEREDICTO: RECHAZADO")
        json.dump({"fuente": "auditor", "entradas": [entrada("R1", med="T1", conf="alta", t0=0.0, t1=6.0)]}, open(os.path.join(self.ev, "auditor", "registro-1.json"), "w"))
        # cambio de tono/expresión en una ventana sin movimiento nuevo
        path = os.path.join(self.tmp, "prompts", PID + ".md")
        txt = open(path, encoding="utf-8").read()
        assert "Tone: comedic and sudden." in txt
        open(path, "w", encoding="utf-8").write(txt.replace("Tone: comedic and sudden.", "Tone: comedic, sudden and light."))
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 2)
        self.assertFalse(os.path.exists(os.path.join(self.ev, "encargo-2a.txt")))
        b = open(os.path.join(self.ev, "encargo-2.txt"), encoding="utf-8").read()
        self.assertIn("AUDITORÍA PUNTUAL", b)
        items = json.load(open(os.path.join(self.ev, "afirmaciones-2.json")))
        self.assertTrue(all(not it["critica"] for it in items if it.get("heredada")))
        self.assertTrue(any(it.get("heredada") for it in items))

    def test_puntual_exige_solo_la_tabla_de_lo_modificado(self):
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 1)
        C.cmd_snapshot_quiet(PID)
        open(os.path.join(self.ev, "versiones", "auditado-v1"), "w").write("it 1")
        crit1 = [i["id"] for i in json.load(open(os.path.join(self.ev, "afirmaciones-1.json"))) if i["critica"]]
        open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write(
            self.informe({i: "RESPALDADA" for i in crit1}, veredicto="RECHAZADO", evid="fotogramas 2.0-3.0 s, TA1"))
        json.dump({"fuente": "auditor", "entradas": [entrada("R1", med="T1", conf="alta", t0=0.0, t1=6.0)]}, open(os.path.join(self.ev, "auditor", "registro-1.json"), "w"))
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 2)  # sin cambios y con evidencia previa suficiente: nada que auditar, nada exigible
        errs, _ = C.comprobar_protocolo(PID, 2, "VEREDICTO: APROBADO\nUSO: herramientas=1 imagenes=0 limite_alcanzado=NO")
        self.assertEqual(errs, [])

    def test_texto_sin_cambios_pero_sin_evidencia_no_se_hereda(self):
        """Una afirmación crítica no se da por cubierta solo porque su texto no cambió: sin evidencia concreta se vuelve a exigir."""
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 1)
        C.cmd_snapshot_quiet(PID)
        open(os.path.join(self.ev, "versiones", "auditado-v1"), "w").write("it 1")
        crit1 = [i["id"] for i in json.load(open(os.path.join(self.ev, "afirmaciones-1.json"))) if i["critica"]]
        open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write(
            self.informe({i: "RESPALDADA" for i in crit1}, evid="ok"))  # RESPALDADA sin fotograma/tiempo/medición
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 2)
        items = json.load(open(os.path.join(self.ev, "afirmaciones-2.json")))
        pend = [i for i in items if i["critica"] and not i.get("heredada")]
        self.assertTrue(pend and all(i.get("sin_evidencia_previa") or i.get("fuera_de_alcance") for i in pend))
        self.assertLessEqual(sum(1 for i in pend if not i.get("fuera_de_alcance")), C.MAX_AFIRM_PUNTUAL)
        self.assertTrue(any(i.get("fuera_de_alcance") for i in pend))  # el tope de alcance deja el resto NO_AUDITADA
        b = open(os.path.join(self.ev, "encargo-2.txt"), encoding="utf-8").read()
        self.assertIn("PRESUPUESTO: herramientas=", b)

    def test_herencia_encadena_informes_anteriores(self):
        """Tras una auditoría puntual que solo cubrió lo cambiado, lo verificado en la anterior sigue valiendo si su texto no cambió."""
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 1)
        C.cmd_snapshot_quiet(PID)
        open(os.path.join(self.ev, "versiones", "auditado-v1"), "w").write("it 1")
        crit1 = [i["id"] for i in json.load(open(os.path.join(self.ev, "afirmaciones-1.json"))) if i["critica"]]
        open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write(
            self.informe({i: "RESPALDADA" for i in crit1}, evid="fotogramas 2.0-3.0 s, TA1"))
        path = os.path.join(self.tmp, "prompts", PID + ".md")
        txt = open(path, encoding="utf-8").read()
        open(path, "w", encoding="utf-8").write(txt.replace("Tone: comedic and sudden.", "Tone: comedic, sudden and light."))
        C.cmd_snapshot_quiet(PID)
        open(os.path.join(self.ev, "versiones", "auditado-v2"), "w").write("it 2")
        # informe 2 (puntual): solo una fila, de la afirmación modificada; las demás NO constan en su tabla
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 2)
        open(os.path.join(self.ev, "auditor", "informe-2.md"), "w").write(
            self.informe({crit1[0]: "RESPALDADA"}, evid="fotogramas 1.0-2.0 s, TA2", sha=C.sha(C.block_of(PID))))
        with mock.patch("builtins.print"), mock.patch.dict(os.environ, {"CICLO_FORZAR": "1"}):  # iteración 3 > MAX_ITER (R47)
            C.cmd_brief(PID, 3)
        items = json.load(open(os.path.join(self.ev, "afirmaciones-3.json")))
        pend = [i for i in items if i["critica"] and not i.get("heredada")]
        self.assertEqual(pend, [], "lo verificado en la iteración 1 (texto idéntico) debe heredarse")

    def test_evidencia_suficiente(self):
        self.assertTrue(C.evidencia_suficiente("RESPALDADA", "fotogramas 2.0-3.0 s, T1", ["MOVIMIENTO"]))
        self.assertFalse(C.evidencia_suficiente("RESPALDADA", "ok", ["MOVIMIENTO"]))
        self.assertFalse(C.evidencia_suficiente("INSUFICIENTE", "fotogramas 2.0-3.0 s, T1", ["MOVIMIENTO"]))
        self.assertFalse(C.evidencia_suficiente("RESPALDADA", "fotogramas 2.0-3.0 s en la tira", ["PROFUNDIDAD"]))  # profundidad exige medición
        self.assertTrue(C.evidencia_suficiente("RESPALDADA", "fotogramas 2.0-3.0 s, medición TA2", ["PROFUNDIDAD"]))
        self.assertTrue(C.evidencia_suficiente("RESPALDADA", "tira-c5 (rejilla) 4.0-4.5: ojo más alto", ["ORIENTACION"]))  # nombres de tira con letra y número
        self.assertFalse(C.evidencia_suficiente("RESPALDADA", "se ve bien en general, nada más", ["ORIENTACION"]))


class Presupuesto(Base):
    def preparar(self):
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 1)
        self.crit = [i["id"] for i in json.load(open(os.path.join(self.ev, "afirmaciones-1.json"))) if i["critica"]]
        json.dump({"fuente": "auditor", "entradas": [entrada("R1")]}, open(os.path.join(self.ev, "auditor", "registro-1.json"), "w"))
        open(os.path.join(self.ev, "medidas", "trayectorias.jsonl"), "w").write(
            json.dumps({"id": "T1", "lateral": "ninguno", "profundidad": "acerca", "confianza": "alta", "avisos": []}) + "\n")

    def errs(self, **kw):
        return C.comprobar_protocolo(PID, 1, self.informe({i: "RESPALDADA" for i in self.crit}, **kw))[0]

    def test_sin_linea_de_uso_no_se_da_por_satisfactoria(self):
        self.preparar()
        self.assertTrue(any("[PRESUPUESTO]" in e for e in self.errs(uso="")))

    def test_uso_dentro_del_limite_pasa(self):
        self.preparar()
        self.assertEqual(self.errs(), [])

    def test_uso_excedido_bloquea(self):
        self.preparar()
        self.assertTrue(any("PRESUPUESTO EXCEDIDO" in e for e in self.errs(uso="USO: herramientas=99 imagenes=3 limite_alcanzado=NO")))
        self.assertTrue(any("PRESUPUESTO EXCEDIDO" in e for e in self.errs(uso="USO: herramientas=5 imagenes=99 limite_alcanzado=NO")))

    def test_limite_alcanzado_es_auditoria_incompleta(self):
        self.preparar()
        self.assertTrue(any("AUDITORÍA INCOMPLETA" in e for e in self.errs(uso="USO: herramientas=45 imagenes=12 limite_alcanzado=SI")))

    def test_afirmacion_no_auditada_bloquea_el_sello(self):
        self.preparar()
        filas = {i: "RESPALDADA" for i in self.crit}
        filas[self.crit[0]] = "NO_AUDITADA"
        errs, _ = C.comprobar_protocolo(PID, 1, self.informe(filas))
        self.assertTrue(any("NO_AUDITADA" in e for e in errs))

    def test_imagenes_reales_por_encima_del_limite(self):
        self.preparar()
        for k in range(C.PRESUPUESTO["COMPLETA"][1] + 1):
            open(os.path.join(self.ev, "auditor", f"tira-{k}.jpg"), "w").write("x")
        self.assertTrue(any("imágenes generadas" in e for e in self.errs()))

    def test_consolidar_separa_lo_no_verificado(self):
        self.preparar()
        open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write(self.informe({i: "RESPALDADA" for i in self.crit}, uso="USO: herramientas=45 imagenes=12 limite_alcanzado=SI"))
        with mock.patch("builtins.print"), mock.patch.object(C.LP, "lint", return_value=[]):
            C.cmd_consolidar(PID, 1)
        c = open(os.path.join(self.ev, "correcciones-1.md"), encoding="utf-8").read()
        self.assertIn("AUDITORÍA INCOMPLETA", c)
        self.assertIn("## NO VERIFICADO", c)


class Cola(Base):
    def test_un_solo_video_activo(self):
        with mock.patch("builtins.print"):
            C.cmd_cola(["iniciar", "a"])
            with self.assertRaises(SystemExit) as cm:
                C.cmd_cola(["iniciar", "b"])
            self.assertIn("COLA LLENA", str(cm.exception))
            C.cmd_cola(["terminar", "a"])
            C.cmd_cola(["iniciar", "b"])
        self.assertEqual(C._cola()["activos"], ["b"])
        self.assertEqual(C._cola()["listos"], ["a"])

    def test_con_tres_listos_espera_al_ultimo(self):
        with mock.patch("builtins.print"):
            for v in ("a", "b", "c"):
                C.cmd_cola(["iniciar", v])
                C.cmd_cola(["terminar", v])
            self.assertEqual(C._cola()["espera_ultimo"], "c")
            with self.assertRaises(SystemExit) as cm:
                C.cmd_cola(["iniciar", "d"])
            self.assertIn("EN ESPERA", str(cm.exception))
            C.cmd_cola(["entregar", "a"])  # pedir uno que no es el último no libera la espera
            with self.assertRaises(SystemExit):
                C.cmd_cola(["iniciar", "d"])
            C.cmd_cola(["entregar", "c"])  # el último listo: se puede seguir con los siguientes
            C.cmd_cola(["iniciar", "d"])
        self.assertEqual(C._cola()["activos"], ["d"])
        self.assertEqual(C._cola()["listos"], ["b"])

    def test_video_listo_puede_re_auditarse_en_espera(self):
        with mock.patch("builtins.print"):
            for v in ("a", "b", "c"):
                C.cmd_cola(["iniciar", v])
                C.cmd_cola(["terminar", v])
            C.cmd_cola(["iniciar", "b"])  # ya está listo: no cuenta como video nuevo

    def test_primer_429_detiene_y_no_relanza(self):
        with mock.patch("builtins.print"):
            C.cmd_cola(["iniciar", "a"])
            C.cmd_cola(["fallo", "a", "429"])
            with self.assertRaises(SystemExit) as cm:
                C.cmd_cola(["iniciar", "b"])
            self.assertIn("429", str(cm.exception))
            with self.assertRaises(SystemExit):
                C.cmd_brief(PID, 1)  # tampoco se lanzan auditorías nuevas
            self.assertFalse(os.path.exists(os.path.join(self.ev, "encargo-1.txt")))
            C.cmd_cola(["reanudar"])
            C.cmd_cola(["iniciar", "b"])
        self.assertEqual(C._cola()["fallidos"], {"a": "429"})

    def test_brief_respeta_la_cola_llena(self):
        with mock.patch("builtins.print"):
            C.cmd_cola(["iniciar", "x"])
            with self.assertRaises(SystemExit) as cm:
                C.cmd_brief(PID, 1)
        self.assertIn("COLA LLENA", str(cm.exception))


class Protocolo(Base):
    def preparar(self):
        with mock.patch("builtins.print"):
            C.cmd_brief(PID, 1)
        self.items = self.criticas()
        self.crit = [i["id"] for i in self.items if i["critica"]]
        json.dump({"fuente": "auditor", "entradas": [entrada("R1")]}, open(os.path.join(self.ev, "auditor", "registro-1.json"), "w"))
        open(os.path.join(self.ev, "medidas", "trayectorias.jsonl"), "w").write(
            json.dumps({"id": "T1", "lateral": "ninguno", "profundidad": "acerca", "confianza": "alta", "avisos": []}) + "\n")

    def test_tabla_incompleta(self):
        self.preparar()
        errs, _ = C.comprobar_protocolo(PID, 1, self.informe({self.crit[0]: "RESPALDADA"}))
        self.assertTrue(any("no asigna estado" in e for e in errs))

    def test_critica_contradicha_o_insuficiente_bloquea(self):
        self.preparar()
        filas = {i: "RESPALDADA" for i in self.crit}
        filas[self.crit[1]] = "CONTRADICHA"
        filas[self.crit[2]] = "INSUFICIENTE"
        errs, _ = C.comprobar_protocolo(PID, 1, self.informe(filas))
        self.assertTrue(any("CONTRADICHA" in e for e in errs))
        self.assertTrue(any("INSUFICIENTE" in e for e in errs))

    def test_sin_fase_a_no_hay_protocolo(self):
        self.preparar()
        os.remove(os.path.join(self.ev, "auditor", "registro-1.json"))
        errs, _ = C.comprobar_protocolo(PID, 1, self.informe({i: "RESPALDADA" for i in self.crit}))
        self.assertTrue(any("fase A no se hizo" in e for e in errs))

    def test_completo_pasa(self):
        self.preparar()
        errs, _ = C.comprobar_protocolo(PID, 1, self.informe({i: "RESPALDADA" for i in self.crit}))
        self.assertEqual(errs, [])

    def test_acuerdo_generador_auditor_sin_medicion_bloquea(self):
        """El caso del usuario: ambos dicen «acerca», nadie midió: el protocolo no deja sellar."""
        self.preparar()
        json.dump({"fuente": "generador", "entradas": [entrada("R1", prof="estable", lateral="der", med=None)]},
                  open(os.path.join(self.ev, "registro-visual.json"), "w"))
        json.dump({"fuente": "auditor", "entradas": [entrada("R1", prof="estable", lateral="der", med=None)]},
                  open(os.path.join(self.ev, "auditor", "registro-1.json"), "w"))
        errs, _ = C.comprobar_protocolo(PID, 1, self.informe({i: "RESPALDADA" for i in self.crit}))
        self.assertTrue(any("ACUERDO_SIN_MEDIDA" in e for e in errs))

    def test_acuerdo_que_la_medicion_contradice_bloquea(self):
        self.preparar()
        med = {"id": "T1", "lateral": "der", "profundidad": "estable", "confianza": "alta", "avisos": []}
        open(os.path.join(self.ev, "medidas", "trayectorias.jsonl"), "w").write(json.dumps(med) + "\n")
        json.dump({"fuente": "generador", "entradas": [entrada("R1", med="T1")]}, open(os.path.join(self.ev, "registro-visual.json"), "w"))
        json.dump({"fuente": "auditor", "entradas": [entrada("R1", med="T1")]}, open(os.path.join(self.ev, "auditor", "registro-1.json"), "w"))
        errs, _ = C.comprobar_protocolo(PID, 1, self.informe({i: "RESPALDADA" for i in self.crit}))
        self.assertTrue(any("CONFLICTO_MEDIDA" in e for e in errs))

    def test_sello_exige_el_protocolo(self):
        self.preparar()
        with mock.patch.object(C.LP, "lint", return_value=[]), mock.patch("builtins.print"):
            path = os.path.join(self.ev, "auditor", "informe-1.md")
            open(path, "w").write(self.informe({self.crit[0]: "RESPALDADA"}))
            with self.assertRaises(SystemExit) as cm:
                C.cmd_sello(PID, 1)
            self.assertIn("protocolo", str(cm.exception))
            self.assertFalse(os.path.exists(os.path.join(self.ev, "sello.json")))
            open(path, "w").write(self.informe({i: "RESPALDADA" for i in self.crit}))
            C.cmd_sello(PID, 1)
            self.assertTrue(os.path.exists(os.path.join(self.ev, "sello.json")))
            self.assertIn("protocolo v2", json.load(open(os.path.join(self.ev, "sello.json")))["protocolo"])

    def test_consolidar_lista_los_fallos_del_protocolo(self):
        self.preparar()
        filas = {i: "RESPALDADA" for i in self.crit}
        filas[self.crit[0]] = "CONTRADICHA"
        open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write(self.informe(filas, veredicto="RECHAZADO"))
        with mock.patch.object(C.LP, "lint", return_value=[]), mock.patch("builtins.print"):
            C.cmd_consolidar(PID, 1)
        txt = open(os.path.join(self.ev, "correcciones-1.md"), encoding="utf-8").read()
        self.assertIn("AFIRMACIÓN CONTRADICHA", txt)
        self.assertIn("errores.py", txt)

    def test_sello_con_protocolo_anterior_sigue_funcionando(self):
        """Compatibilidad: un ciclo sin afirmaciones-<n>.json (protocolo anterior) se sella como siempre."""
        with mock.patch.object(C.LP, "lint", return_value=[]), mock.patch("builtins.print"):
            open(os.path.join(self.ev, "auditor", "informe-1.md"), "w").write(self.informe({}))
            C.cmd_sello(PID, 1)
        self.assertIn("anterior", json.load(open(os.path.join(self.ev, "sello.json")))["protocolo"])


if __name__ == "__main__":
    unittest.main()
