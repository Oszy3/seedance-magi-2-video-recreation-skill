"""Pruebas del registro de evidencia visual, la comparación generador/auditor/medida y las afirmaciones de profundidad del prompt."""
import json, os, sys, tempfile, unittest, warnings

warnings.simplefilter("ignore", ResourceWarning)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import registro as RG  # noqa: E402
import afirmaciones as AF  # noqa: E402
import errores as ER  # noqa: E402
import lint_prompt as LP  # noqa: E402


def entrada(i="R1", t0=2.0, t1=4.0, sujeto="modelo", lateral="ninguno", prof="acerca", conf="media", med="T1", indicios=("escala x1.5", "pies +0.12"),
            nivel="INFERENCIA_ESPACIAL", ambiguo=()):
    return {"id": i, "t0": t0, "t1": t1, "sujeto": sujeto, "hechos": ["avanza en el encuadre"], "nivel": nivel,
            "trayectoria": {"lateral": lateral, "profundidad": prof, "indicios": list(indicios), "medicion": med, "confianza": conf},
            "ambiguo": list(ambiguo)}


def medida(i="T1", lateral="der", prof="estable", conf="alta", t0=None, t1=None):
    m = {"id": i, "lateral": lateral, "profundidad": prof, "confianza": conf, "avisos": []}
    if t0 is not None:
        m.update({"t0": t0, "t1": t1})
    return m


class Validacion(unittest.TestCase):
    def test_entrada_correcta(self):
        self.assertEqual(RG.validar_entrada(entrada(), {"T1": medida()}), [])

    def test_profundidad_categorica_exige_medicion_aunque_haya_dos_indicios(self):
        e = entrada(med=None, indicios=("escala x1.5", "pies +0.12"))
        self.assertTrue(any("requires a measurement" in x for x in RG.validar_entrada(e)))

    def test_lateral_categorico_con_un_solo_indicio_sin_medicion(self):
        e = entrada(prof="estable", lateral="der", med=None, indicios=("cx +0.3",))
        self.assertTrue(any("a single cue" in x for x in RG.validar_entrada(e)))

    def test_categorica_con_un_indicio_pero_medicion_vale(self):
        e = entrada(indicios=("escala x1.5",))
        self.assertEqual(RG.validar_entrada(e, {"T1": medida()}), [])

    def test_indeterminada_exige_ambiguo_y_nivel(self):
        e = entrada(prof="indeterminada", conf="insuficiente", med=None, nivel="INFERENCIA_ESPACIAL")
        errs = RG.validar_entrada(e)
        self.assertTrue(any("ambiguo" in x for x in errs))
        self.assertTrue(any("AMBIGUO" in x for x in errs))
        ok = entrada(prof="indeterminada", conf="insuficiente", med=None, nivel="AMBIGUO", ambiguo=("no se distingue zoom de paso",))
        self.assertEqual(RG.validar_entrada(ok), [])

    def test_direccion_respecto_a_camara_no_es_un_hecho(self):
        e = entrada(nivel="HECHO")
        self.assertTrue(any("INFERENCIA_ESPACIAL" in x for x in RG.validar_entrada(e, {"T1": medida()})))

    def test_medicion_inexistente(self):
        self.assertTrue(any("does not exist" in x for x in RG.validar_entrada(entrada(med="T9"), {"T1": medida()})))

    def test_medicion_de_ventana_estrecha_no_respalda_un_intervalo_largo(self):
        """El generador mide 4.9-5.4 s (hacia la cámara) y lo extiende a 4.3-5.4 s, donde en realidad va en diagonal."""
        e = entrada(t0=4.3, t1=5.4)
        errs = RG.validar_entrada(e, {"T1": medida("T1", "ninguno", "acerca", t0=4.9, t1=5.4)})
        self.assertTrue(any("covers only" in x for x in errs))
        self.assertEqual(RG.validar_entrada(entrada(t0=4.9, t1=5.4), {"T1": medida("T1", "ninguno", "acerca", t0=4.9, t1=5.4)}), [])

    def test_vocabulario(self):
        e = entrada(prof="hacia_delante")
        self.assertTrue(any("profundidad" in x for x in RG.validar_entrada(e)))


class Comparacion(unittest.TestCase):
    """Caso pedido: generador y auditor COINCIDEN en una interpretación que contradice la evidencia."""

    def test_coinciden_pero_la_medicion_los_contradice(self):
        gen = {"entradas": [entrada("R1", prof="acerca", med="T1")]}
        aud = {"entradas": [entrada("R7", prof="acerca", med="T1")]}
        med = {"T1": medida("T1", lateral="der", prof="estable")}  # la medición dice: lateral, no se acerca
        res = RG.comparar(gen, aud, med)
        tipos = [r["tipo"] for r in res]
        self.assertIn("CONFLICTO_MEDIDA", tipos)
        self.assertTrue(all(r["nivel"] == "BLOQUEANTE" for r in res if r["tipo"] == "CONFLICTO_MEDIDA"))
        self.assertNotIn("DESACUERDO", tipos)  # entre ellos no hay desacuerdo: justo el problema

    def test_ventanas_contiguas_no_son_desacuerdo(self):
        g = entrada("R1", prof="acerca", lateral="izq", med=None, indicios=("a", "b"))
        g["t0"], g["t1"] = 1.5, 2.7
        a = entrada("R7", prof="indeterminada", lateral="ninguno", med=None)
        a["t0"], a["t1"] = 0.0, 1.5  # contigua: el movimiento cambia justo en el límite
        self.assertEqual([r for r in RG.comparar({"entradas": [g]}, {"entradas": [a]}, {}) if r["tipo"] == "DESACUERDO"], [])
        a["t1"] = 1.9  # solape real de 0.4 s: sí se compara
        self.assertTrue([r for r in RG.comparar({"entradas": [g]}, {"entradas": [a]}, {}) if r["tipo"] == "DESACUERDO"])

    def test_coinciden_sin_medicion_independiente_no_es_evidencia(self):
        gen = {"entradas": [entrada("R1", prof="estable", lateral="der", med=None, indicios=("a", "b"))]}
        aud = {"entradas": [entrada("R7", prof="estable", lateral="der", med=None, indicios=("a", "b"))]}
        res = RG.comparar(gen, aud, {})
        self.assertTrue(res and all(r["tipo"] == "ACUERDO_SIN_MEDIDA" and r["nivel"] == "BLOQUEANTE" for r in res))

    def test_coinciden_con_medicion_que_los_respalda_pasa(self):
        gen = {"entradas": [entrada("R1", prof="acerca", med="T1")]}
        aud = {"entradas": [entrada("R7", prof="acerca", med="T1")]}
        med = {"T1": medida("T1", lateral="ninguno", prof="acerca")}
        self.assertEqual([r for r in RG.comparar(gen, aud, med) if r["nivel"] == "BLOQUEANTE"], [])

    def test_desacuerdo_categorico_bloquea(self):
        gen = {"entradas": [entrada("R1", prof="acerca", med="T1")]}
        aud = {"entradas": [entrada("R7", prof="estable", lateral="der", med="T1")]}
        res = RG.comparar(gen, aud, {"T1": medida("T1", "der", "estable")})
        self.assertTrue(any(r["tipo"] == "DESACUERDO" and r["nivel"] == "BLOQUEANTE" for r in res))

    def test_otro_sujeto_u_otra_ventana_no_se_compara(self):
        gen = {"entradas": [entrada("R1", sujeto="modelo")]}
        aud = {"entradas": [entrada("R2", sujeto="carrito", prof="aleja")]}
        self.assertEqual([r for r in RG.comparar(gen, aud, {"T1": medida("T1", "ninguno", "acerca")}) if r["tipo"] == "DESACUERDO"], [])


PROMPT_BLOQUE = """Timeline:
0.0-2.0s: she stands facing the camera at the center of the frame, looking into the camera.
2.0-4.0s: she walks toward the camera, drifting to the right of the frame; the ball sits closer to the camera than she does.
4.0-5.0s: she turns her head toward the camera and her seat panel faces toward the camera.
"""


class AfirmacionesProfundidad(unittest.TestCase):
    def test_solo_el_desplazamiento_hacia_la_camara_se_marca(self):
        a = RG.afirmaciones_profundidad(PROMPT_BLOQUE)
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["tipo"], "acerca")
        self.assertEqual((a[0]["t0"], a[0]["t1"]), (2.0, 4.0))

    def test_mirada_y_posicion_relativa_no_cuentan(self):
        for t in ("she looks toward the camera", "closer to the camera than the golfer", "faces the camera", "her seat panel toward the camera",
                  "the camera pans toward her", "she turns toward the camera"):
            self.assertEqual(RG.profundidad_en_texto(t), [], t)

    def test_variantes_que_si_cuentan(self):
        for t in ("she walks directly toward the camera", "he steps slightly toward the camera", "she walks up to the camera",
                  "stepping slowly away from the camera", "she keeps walking, closer to the camera"):
            self.assertTrue(RG.profundidad_en_texto(t), t)

    def test_soporte_exige_medicion_y_confianza(self):
        af = RG.afirmaciones_profundidad(PROMPT_BLOQUE)[0]
        self.assertFalse(RG.soporte(af, None, {})[0])
        reg = {"entradas": [entrada(prof="acerca", conf="baja")]}
        self.assertFalse(RG.soporte(af, reg, {"T1": medida("T1", "ninguno", "acerca")})[0])
        reg = {"entradas": [entrada(prof="indeterminada", conf="insuficiente", med=None, nivel="AMBIGUO", ambiguo=("x",))]}
        ok, motivo = RG.soporte(af, reg, {})
        self.assertFalse(ok)
        self.assertIn("does not support", motivo)

    def test_soporte_rechaza_hacia_la_camara_si_hay_componente_lateral(self):
        af = RG.afirmaciones_profundidad(PROMPT_BLOQUE)[0]
        reg = {"entradas": [entrada(lateral="der", prof="acerca", conf="alta", med="T1")]}
        ok, motivo = RG.soporte(af, reg, {"T1": medida("T1", "der", "acerca")})
        self.assertFalse(ok)
        self.assertIn("diagonal", motivo)

    def test_soporte_sin_medicion_no_basta_aunque_haya_indicios(self):
        af = RG.afirmaciones_profundidad(PROMPT_BLOQUE)[0]
        reg = {"entradas": [entrada(lateral="ninguno", prof="acerca", conf="alta", med=None, indicios=("escala", "pies"))]}
        ok, motivo = RG.soporte(af, reg, {})
        self.assertFalse(ok)
        self.assertIn("requires a measurement", motivo)

    def test_soporte_exige_cubrir_la_ventana_de_la_afirmacion(self):
        af = RG.afirmaciones_profundidad(PROMPT_BLOQUE)[0]          # ventana 2.0-4.0 s
        reg = {"entradas": [entrada(t0=3.2, t1=4.0, lateral="ninguno", prof="acerca", conf="alta", med="T1")]}
        ok, motivo = RG.soporte(af, reg, {"T1": medida("T1", "ninguno", "acerca", t0=3.2, t1=4.0)})
        self.assertFalse(ok)
        self.assertIn("only supports", motivo)

    def test_soporte_acepta_con_medicion_confirmada(self):
        af = RG.afirmaciones_profundidad(PROMPT_BLOQUE)[0]
        reg = {"entradas": [entrada(lateral="ninguno", prof="acerca", conf="alta", med="T1")]}
        self.assertTrue(RG.soporte(af, reg, {"T1": medida("T1", "ninguno", "acerca")})[0])

    def test_soporte_rechaza_si_la_medicion_contradice_el_registro(self):
        af = RG.afirmaciones_profundidad(PROMPT_BLOQUE)[0]
        reg = {"entradas": [entrada(lateral="ninguno", prof="acerca", conf="alta", med="T1")]}
        ok, motivo = RG.soporte(af, reg, {"T1": medida("T1", "ninguno", "estable")})
        self.assertFalse(ok)
        self.assertIn("measurement", motivo)


class LintE11(unittest.TestCase):
    """El lint rechaza el prompt con «walks toward the camera» sin respaldo medido (integración con lint_prompt.py)."""

    def _raiz(self, registro=None, trays=None, legado=False):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "prompts"))
        ev = os.path.join(d, "evidencia", "x")
        os.makedirs(os.path.join(ev, "medidas"))
        open(os.path.join(d, "prompts", "x.md"), "w").write("# x\n\n## Prompt\n\n```\n" + PROMPT_BLOQUE + "```\n")
        json.dump({"duration_s": 5.0}, open(os.path.join(ev, "meta.json"), "w"))
        if registro is not None:
            json.dump(registro, open(os.path.join(ev, "registro-visual.json"), "w"))
        if trays:
            open(os.path.join(ev, "medidas", "trayectorias.jsonl"), "w").write("\n".join(json.dumps(t) for t in trays) + "\n")
        if legado:
            open(os.path.join(ev, "sin-registro.txt"), "w").write("anterior al registro visual")
        return d

    def _e11(self, d):
        return [r for r in LP.lint("x", root=d) if r[0] == "E11"]

    def test_sin_registro_es_error(self):
        r = self._e11(self._raiz())
        self.assertTrue(r and r[0][1] == "ERROR")
        self.assertIn("depth", r[0][2])

    def test_legado_es_aviso(self):
        r = self._e11(self._raiz(legado=True))
        self.assertTrue(r and r[0][1] == "AVISO")

    def test_con_registro_y_medicion_pasa(self):
        reg = {"fuente": "generador", "entradas": [entrada(lateral="ninguno", prof="acerca", conf="alta", med="T1")]}
        self.assertEqual(self._e11(self._raiz(reg, [medida("T1", "ninguno", "acerca")])), [])

    def test_registro_que_contradice_su_propia_medicion_es_error(self):
        reg = {"fuente": "generador", "entradas": [entrada(lateral="ninguno", prof="acerca", conf="alta", med="T1")]}
        r = [x for x in LP.lint("x", root=self._raiz(reg, [medida("T1", "der", "acerca")])) if x[0] == "E12"]
        self.assertTrue(r and "contradicts its own measurement" in r[0][2])

    def test_registro_indeterminado_obliga_a_redaccion_neutra(self):
        reg = {"fuente": "generador", "entradas": [entrada(prof="indeterminada", conf="insuficiente", med=None, nivel="AMBIGUO", ambiguo=("no se distingue",))]}
        r = self._e11(self._raiz(reg))
        self.assertTrue(r and r[0][1] == "ERROR")
        self.assertIn("neutral wording", r[0][2])


class Errores(unittest.TestCase):
    def setUp(self):
        self.ruta = os.path.join(tempfile.mkdtemp(), "e.jsonl")

    def e(self, **kw):
        d = dict(video="v", tipo="profundidad", afirmacion_incorrecta="a", interpretacion_equivocada="b", evidencia="c", correccion="d",
                 regla_preventiva="R31", detectado_por="usuario", compartido_generador_auditor=True, disparador=r"toward the camera")
        d.update(kw)
        return d

    def test_agregar_y_coincidir(self):
        ER.agregar(self.e(), self.ruta)
        ER.agregar(self.e(tipo="lado", disparador=r"zzz"), self.ruta)
        cs = ER.coincidencias("she walks toward the camera", self.ruta)
        self.assertEqual(len(cs), 1)
        self.assertEqual(cs[0][0]["id"], "ERR1")

    def test_validacion(self):
        with self.assertRaises(ValueError):
            ER.agregar(self.e(tipo="inventado"), self.ruta)
        with self.assertRaises(ValueError):
            ER.agregar({"video": "v"}, self.ruta)
        with self.assertRaises(ValueError):
            ER.agregar(self.e(disparador="(["), self.ruta)

    def test_registro_real_es_valido(self):
        for e in ER.cargar():
            self.assertEqual(ER.validar(e), [], e.get("id"))


class Extraccion(unittest.TestCase):
    def test_afirmaciones_criticas_y_profundidad(self):
        items = AF.extraer(PROMPT_BLOQUE)
        prof = [i for i in items if "PROFUNDIDAD" in i["categorias"]]
        self.assertEqual(len(prof), 1)
        self.assertTrue(prof[0]["critica"])
        self.assertIn("walks toward the camera", prof[0]["texto"])

    def test_leer_tabla_del_auditor(self):
        t = AF.leer_tabla_auditor("| A1 | RESPALDADA | f 2.0 | |\n| A2 | CONTRADICHA | T1 | x |\n| A+1 | NO VERIFICABLE | - | |\nbasura")
        self.assertEqual(t["A1"][0], "RESPALDADA")
        self.assertEqual(t["A2"][0], "CONTRADICHA")
        self.assertEqual(t["A+1"][0], "NO_VERIFICABLE")

    def test_leer_lineas_libres_del_auditor(self):
        t = AF.leer_tabla_auditor("A4 RESPALDADA — TA3 alta\nA21 CONTRADICHA/INSUFICIENTE — closer\nA3: RESPALDADA con reserva\n- A9 INSUFICIENTE x\nA12 texto sin estado")
        self.assertEqual({k: v[0] for k, v in t.items()}, {"A4": "RESPALDADA", "A21": "CONTRADICHA", "A3": "RESPALDADA", "A9": "INSUFICIENTE"})

    def test_comparar_identifica_al_sujeto_por_la_pista_medida(self):
        """El generador la llama «mujer» y el auditor «golfista»: se comparan porque ambos miden la pista p1."""
        gen = {"entradas": [entrada("R1", sujeto="mujer", lateral="ninguno", prof="acerca", med="T1", t0=4.875, t1=5.4)]}
        aud = {"entradas": [entrada("R7", sujeto="golfista", lateral="der", prof="acerca", med="TA1", t0=4.3, t1=5.4)]}
        med = {"T1": dict(medida("T1", "ninguno", "acerca", t0=4.875, t1=5.4), sujeto="p1"), "TA1": dict(medida("TA1", "der", "acerca", t0=4.3, t1=5.4), sujeto="p1")}
        res = RG.comparar(gen, aud, med)
        self.assertTrue(any(r["tipo"] == "DESACUERDO" and "lateral" in r["msg"] for r in res))


if __name__ == "__main__":
    unittest.main()
