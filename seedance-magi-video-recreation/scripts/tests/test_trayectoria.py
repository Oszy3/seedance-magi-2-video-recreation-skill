"""Pruebas de las REGLAS DE DECISIÓN de trayectoria (tools/trayectoria.py). Sintéticas: validan la lógica, no el video.

Casos pedidos: lateral mirando a cámara · acerca/aleja · diagonal · cámara se mueve con sujeto estable · perspectiva ambigua ·
pocos fotogramas. (El caso «generador y auditor coinciden en algo erróneo» está en test_registro.py.)
Ejecutar:  python3 -m unittest discover -s tests -v
"""
import math, os, sys, unittest, warnings

warnings.simplefilter("ignore", ResourceWarning)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import trayectoria as TJ  # noqa: E402


def muestras(n=7, t0=0.0, dt=0.25, cx=(0.5, 0.5), h=(0.40, 0.40), pies=(0.80, 0.80), recortado=False):
    """Interpolación lineal (h en escala geométrica) de cx, h, pies."""
    out = []
    for i in range(n):
        k = i / (n - 1)
        out.append({"t": round(t0 + i * dt, 3), "cx": cx[0] + (cx[1] - cx[0]) * k,
                    "h": h[0] * (h[1] / h[0]) ** k, "pies": pies[0] + (pies[1] - pies[0]) * k, "recortado": recortado})
    return out


def camara(pan=(0, 0), zoom=(1, 1), t1=1.5, n=4):
    return [(t1 * i / (n - 1), pan[0] + (pan[1] - pan[0]) * i / (n - 1), 0.0, zoom[0] * (zoom[1] / zoom[0]) ** (i / (n - 1)))
            for i in range(n)]


class Casos(unittest.TestCase):
    def test_1_lateral_mirando_a_la_camara(self):
        """Se desplaza 40 % del ancho con el mismo tamaño y los pies a la misma altura; su orientación (de frente) no cuenta."""
        ms = muestras(cx=(0.25, 0.65))
        for m in ms:
            m["orientacion"] = "frente a la cámara"
        r = TJ.clasificar(ms, camara_estatica=True)
        self.assertEqual(r["lateral"], "der")
        self.assertEqual(r["profundidad"], "estable")
        self.assertEqual(r["clase"], "lateral_derecha")
        self.assertNotEqual(r["clase"], "hacia_camara")
        self.assertFalse(r["orientacion_usada"])

    def test_1b_lateral_izquierda(self):
        r = TJ.clasificar(muestras(cx=(0.7, 0.3)), camara_estatica=True)
        self.assertEqual(r["clase"], "lateral_izquierda")

    def test_2_se_acerca(self):
        """Escala x1.6 y pies bajan 12 % del alto, centrado: acerca (2 indicios)."""
        r = TJ.clasificar(muestras(h=(0.30, 0.48), pies=(0.70, 0.82)), camara_estatica=True)
        self.assertEqual(r["profundidad"], "acerca")
        self.assertEqual(r["lateral"], "ninguno")
        self.assertEqual(r["clase"], "hacia_camara")
        self.assertIn(r["confianza"], ("media", "alta"))

    def test_2b_se_aleja(self):
        r = TJ.clasificar(muestras(h=(0.48, 0.30), pies=(0.82, 0.70)), camara_estatica=True)
        self.assertEqual(r["clase"], "alejandose")

    def test_3_diagonal(self):
        """Avanza 25 % hacia la derecha del encuadre mientras crece x1.5 y baja los pies: diagonal, NO «directamente hacia la cámara»."""
        r = TJ.clasificar(muestras(cx=(0.35, 0.62), h=(0.30, 0.45), pies=(0.70, 0.84)), camara_estatica=True)
        self.assertEqual(r["clase"], "diagonal_acercandose_derecha")
        self.assertNotEqual(r["clase"], "hacia_camara")

    def test_3b_cerca_de_la_camara_en_paralelo(self):
        """El caso del usuario: pasa cerca de la cámara moviéndose sobre todo en el encuadre (tamaño casi igual): lateral, no hacia la cámara."""
        r = TJ.clasificar(muestras(cx=(0.15, 0.80), h=(0.55, 0.58), pies=(0.90, 0.91)), camara_estatica=True)
        self.assertEqual(r["clase"], "lateral_derecha")

    def test_4_camara_se_mueve_sujeto_estable(self):
        """La cámara gira (la escena se desplaza -30 %): el sujeto se ve mover -30 % en el encuadre pero NO se movió."""
        ms = muestras(cx=(0.60, 0.30))
        r = TJ.clasificar(ms, camara=camara(pan=(0, -30)))
        self.assertEqual(r["lateral"], "ninguno")
        self.assertEqual(r["clase"], "estacionario")
        self.assertAlmostEqual(r["encuadre"]["cx_fin"] - r["encuadre"]["cx_ini"], -0.30, places=2)
        self.assertEqual(r["compensacion"], "camera.txt")

    def test_4b_sin_info_de_camara_no_se_atribuye_el_movimiento(self):
        r = TJ.clasificar(muestras(cx=(0.60, 0.30)))
        self.assertEqual(r["lateral"], "indeterminado")
        self.assertEqual(r["profundidad"], "indeterminada")

    def test_4c_zoom_de_camara_no_es_acercamiento_del_sujeto(self):
        """La cámara hace zoom x1.5 y el sujeto crece x1.5: estable (sin movimiento propio demostrable)."""
        r = TJ.clasificar(muestras(h=(0.30, 0.45), pies=(0.70, 0.82)), camara=camara(zoom=(1, 1.5)))
        self.assertIn(r["profundidad"], ("estable",))
        self.assertNotEqual(r["clase"], "hacia_camara")

    def test_4d_avance_de_camara_con_paralaje_es_indeterminado(self):
        """Caso del video 9: la escena lejana crece x1.12 y el sujeto cercano x1.85: sin referencia a su profundidad, no se afirma nada."""
        r = TJ.clasificar(muestras(h=(0.30, 0.555), pies=(0.70, 0.90)), camara=camara(zoom=(1, 1.12)))
        self.assertEqual(r["profundidad"], "indeterminada")
        self.assertEqual(r["nivel"], "AMBIGUO")
        self.assertTrue(any("parallax" in a for a in r["avisos"]))

    def test_4e_referencia_a_profundidad_similar_resuelve_el_avance(self):
        """Con un objeto fijo sobre el mismo suelo que crece igual (x1.8), el sujeto no se acercó: estable."""
        sujeto = muestras(h=(0.30, 0.55), pies=(0.70, 0.88))
        ref = {"marcador": {"profundidad_similar": True, "muestras": muestras(h=(0.04, 0.072), pies=(0.74, 0.92), cx=(0.7, 0.7))}}
        r = TJ.clasificar(sujeto, refs=ref, camara=camara(zoom=(1, 1.12)))
        self.assertEqual(r["profundidad"], "estable")
        self.assertTrue(r["compensacion"].startswith("referencia"))

    def test_4f_video9_real_paralaje_con_marcador_y_horizonte(self):
        """Lecturas reales (rejilla de tools/fotogramas.py) del video 9: ella quieta, la cámara avanza un paso al final. El marcador
        del tee (otra profundidad) crece x1.34 y ella x1.76: el modelo de paralaje predice x1.89 si está quieta → no se acerca por sí misma."""
        suj = [{"t": 0.0, "cx": 0.45, "pies": 0.77, "h": 0.36}, {"t": 0.5, "cx": 0.45, "pies": 0.77, "h": 0.36},
               {"t": 5.5, "cx": 0.10, "pies": 0.84, "h": 0.55}, {"t": 5.75, "cx": 0.36, "pies": 0.90, "h": 0.60},
               {"t": 5.95, "cx": 0.32, "pies": 0.96, "h": 0.67}]
        marcador = {"profundidad_similar": False, "muestras": [
            {"t": 0.0, "cx": 0.68, "pies": 0.625, "h": 0.020}, {"t": 0.5, "cx": 0.68, "pies": 0.625, "h": 0.020},
            {"t": 5.5, "cx": 0.29, "pies": 0.60, "h": 0.026}, {"t": 5.75, "cx": 0.50, "pies": 0.605, "h": 0.0265},
            {"t": 5.95, "cx": 0.62, "pies": 0.61, "h": 0.026}]}
        cam = [(0.0, 0, 0, 1.0), (3.0, -13.9, 2.0, 0.99), (5.0, -72.9, -5.1, 1.05), (5.5, -50.0, -7.4, 1.12), (6.0, -45.0, -8.0, 1.15)]
        sin_ref = TJ.clasificar(suj, camara=cam)
        self.assertEqual(sin_ref["profundidad"], "indeterminada")          # honesto: paralaje no resoluble sin referencia
        con_ref = TJ.clasificar(suj, refs={"marcador": marcador}, camara=cam, horizonte=0.46)
        self.assertEqual(con_ref["profundidad"], "estable")
        self.assertEqual(con_ref["clase"], "estacionario")
        self.assertEqual(con_ref["confianza"], "media")                    # nunca «alta» con un modelo geométrico
        self.assertAlmostEqual(con_ref["indicios"]["escala_esperada_si_quieto"], 1.89, delta=0.05)

    def test_4g_paralaje_si_el_sujeto_ademas_se_acerca(self):
        suj = [{"t": i * 0.25, "cx": 0.5, "pies": 0.70 + 0.04 * i, "h": 0.30 * 1.2 ** i} for i in range(6)]  # x2.5: mucho más que la cámara
        ref = {"profundidad_similar": False, "muestras": [{"t": i * 0.25, "cx": 0.7, "pies": 0.62, "h": 0.02 * 1.06 ** i} for i in range(6)]}
        r = TJ.clasificar(suj, refs={"m": ref}, camara=[(0, 0, 0, 1.0), (1.25, 0, 0, 1.06)], horizonte=0.46)
        self.assertEqual(r["profundidad"], "acerca")
        self.assertEqual(r["confianza"], "baja")

    def test_5_perspectiva_ambigua_un_solo_indicio(self):
        """Solo crece el tamaño (p. ej. brazos levantados) y los pies no se mueven: un único indicio → indeterminada."""
        r = TJ.clasificar(muestras(h=(0.30, 0.45), pies=(0.80, 0.80)), camara_estatica=True)
        self.assertEqual(r["profundidad"], "indeterminada")
        self.assertEqual(r["clase"], "indeterminada")
        self.assertTrue(any("one depth cue" in a for a in r["avisos"]))
        self.assertTrue(any("Do not invent" in a for a in r["avisos"]))

    def test_5b_indicios_contradictorios(self):
        r = TJ.clasificar(muestras(h=(0.30, 0.45), pies=(0.80, 0.72)), camara_estatica=True)
        self.assertEqual(r["profundidad"], "indeterminada")

    def test_5c_solo_pies_pueden_ser_inclinacion_de_camara(self):
        r = TJ.clasificar(muestras(h=(0.40, 0.40), pies=(0.70, 0.85)), camara_estatica=True)
        self.assertEqual(r["profundidad"], "indeterminada")

    def test_5d_cambio_debil_baja_confianza(self):
        r = TJ.clasificar(muestras(h=(0.40, 0.45), pies=(0.80, 0.86)), camara_estatica=True)
        self.assertEqual(r["profundidad"], "acerca")
        self.assertEqual(r["confianza"], "baja")

    def test_5e_vaiven_no_es_desplazamiento(self):
        """El tamaño oscila con la postura (swing): no es una trayectoria."""
        ms = muestras(h=(0.40, 0.40), pies=(0.80, 0.80))
        for i, m in enumerate(ms):
            m["h"] *= 1.5 if i % 2 else 1.0
            m["cx"] = 0.5 + (0.2 if i % 2 else -0.2)
        r = TJ.clasificar(ms, camara_estatica=True)
        self.assertNotIn(r["profundidad"], ("acerca", "aleja"))
        self.assertIn(r["lateral"], ("ninguno", "indeterminado"))

    def test_6_pocos_fotogramas(self):
        r = TJ.clasificar(muestras(n=2), camara_estatica=True)
        self.assertEqual(r["confianza"], "insuficiente")
        self.assertEqual(r["clase"], "indeterminada")
        self.assertEqual(r["profundidad"], "indeterminada")

    def test_6b_recorrido_corto(self):
        r = TJ.clasificar(muestras(n=4, dt=0.05, cx=(0.2, 0.7)), camara_estatica=True)
        self.assertEqual(r["confianza"], "insuficiente")

    def test_6c_cajas_recortadas_por_el_borde_se_descartan(self):
        ms = muestras(cx=(0.15, 0.2), h=(0.3, 0.5), pies=(0.7, 0.95))
        for m in ms[2:]:
            m["recortado"] = True
        r = TJ.clasificar(ms, camara_estatica=True)
        self.assertEqual(r["confianza"], "insuficiente")  # solo quedan 2 muestras válidas
        self.assertTrue(any("edge" in a for a in r["avisos"]))

    def test_7_todas_recortadas(self):
        r = TJ.clasificar(muestras(recortado=True), camara_estatica=True)
        self.assertEqual(r["confianza"], "insuficiente")

    def test_orientacion_nunca_se_usa(self):
        r = TJ.clasificar(muestras(), camara_estatica=True)
        self.assertFalse(r["orientacion_usada"])


if __name__ == "__main__":
    unittest.main()
