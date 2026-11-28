import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import lint_extra as LX  # noqa: E402


def wins(*items):
    return [(a, b, t, i) for i, (a, b, t) in enumerate(items)]


class Jerga(unittest.TestCase):
    def test_back_foot_y_pasos(self):
        b = "Timeline:\n1.5-2.0s: she turns on the toes of her back foot and takes a few small steps.\n"
        msgs = [m for c, l, m in LX.jerga(b, tempfile.gettempdir()) if c == "W6"]
        self.assertTrue(any("back foot" in m for m in msgs))
        self.assertTrue(any("few small steps" in m for m in msgs))

    def test_texto_limpio(self):
        b = "she turns on the toes of her right foot, the foot lower in the frame, and takes one short step."
        self.assertEqual(LX.jerga(b, tempfile.gettempdir()), [])


class Contradicciones(unittest.TestCase):
    def test_perfil_y_mirada_al_fondo(self):
        w = wins((4.5, 5.5, "her face in profile, looking down the range at the end"))
        # no coincide con el patrón (down the range): «looking down the range» sí
        self.assertTrue(LX.contradicciones("", w))

    def test_perfil_solo(self):
        w = wins((4.5, 5.5, "her face in profile toward the right of the frame"))
        self.assertEqual(LX.contradicciones("", w), [])


class Audio(unittest.TestCase):
    def _ev(self, etiquetas):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "medidas"))
        with open(os.path.join(d, "medidas", "audio-mejorado.md"), "w", encoding="utf-8") as f:
            f.write("## 3. Etiquetas\n" + etiquetas + "\n")
        return d

    def test_invento_sin_respaldo(self):
        ev = self._ev("0.00 s: Music 0.94")
        b = "Audio: quiet ambience, the far-off thud of other players' shots, a light whistle of the driver spinning through the air."
        msgs = [m for c, l, m in LX.audio(b, ev)]
        self.assertTrue(any("other players" in m for m in msgs))
        self.assertTrue(any("spinning" in m for m in msgs))

    def test_respaldado_o_negado(self):
        ev = self._ev("0.00 s: Applause 0.80")
        self.assertEqual(LX.audio("Audio: soft applause at the end. No crowd noise.", ev), [])

    def test_permitido_por_el_usuario(self):
        ev = self._ev("0.00 s: Music 0.9")
        with open(os.path.join(ev, "audio-permitido.txt"), "w", encoding="utf-8") as f:
            f.write("laugh\n")
        self.assertEqual(LX.audio("Audio: a soft laugh at 6s.", ev), [])


class Notas(unittest.TestCase):
    def test_version_y_cita_desactualizada(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "versiones"))
        for n in (1, 2):
            open(os.path.join(d, "versiones", f"v{n}.sha"), "w").write("x")
        block = "Timeline:\n0.0-1.0s: she lifts the driver."
        md = ("Versión 1 (borrador)\n\n## Decisiones del generador\n- Texto «she lifts the driver with both hands slowly» fue cambiado.\n\n## Prompt\n\n```\n"
              + block + "\n```\n\n## Notas\n")
        msgs = [m for c, l, m in LX.notas_ev(md, block, [], d)]
        self.assertTrue(any("Versión 1" in m for m in msgs))
        self.assertTrue(any("is no longer in the prompt block" in m for m in msgs))


class Pronombres(unittest.TestCase):
    BLOCK = ("Reference images: x.\n\nNurse: a woman of about 30 in blue scrubs. She is tall.\n\n"
             "Patient: an older woman lying in the bed. She wears a gown.\n\nMedic: a man in green. He is calm.\n\nCritical blocking:\n")

    def test_dos_mujeres_pronombre_suelto(self):
        w = wins((0.0, 1.0, "she looks at her and her hand moves"), (1.0, 2.0, "the Nurse takes her hand"))
        msgs = [m for c, l, m in LX.pronombres(self.BLOCK, w)]
        self.assertEqual(len(msgs), 1)
        self.assertIn("0-1s", msgs[0])

    def test_una_mujer_no_avisa(self):
        b = "Reference images: x.\n\nGolfer: a young woman. She holds a driver.\n\nMan: a man with a microphone. He talks to her.\n\nCritical blocking:\n"
        self.assertEqual(LX.pronombres(b, wins((0, 1, "she swings"))), [])


class Entorno(unittest.TestCase):
    def test_objeto_ausente_y_omitido(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "entorno.txt"), "w", encoding="utf-8").write("cuadro dorado => gold-framed\nreloj => wall clock\n")
        open(os.path.join(d, "omisiones.txt"), "w", encoding="utf-8").write("reloj: no se ve bien\n")
        b = "Setting: a library with shelves.\n\nCamera: handheld."
        msgs = [m for c, l, m in LX.entorno(b, d)]
        self.assertEqual(len(msgs), 1)
        self.assertIn("cuadro dorado", msgs[0])

    def test_sin_inventario(self):
        self.assertEqual(LX.entorno("Setting: x", tempfile.mkdtemp())[0][0], "W10")


class Negaciones(unittest.TestCase):
    def test_negacion_reactiva_y_permitida(self):
        w = wins((0, 1, "she does not look sad; her eyes never look into the lens, no skin showing at the waist"))
        msgs = [m for c, l, m in LX.negaciones("", w)]
        self.assertEqual(len(msgs), 1)
        self.assertIn("does not look sad", msgs[0])


class ReglasLiterales(unittest.TestCase):
    def test_pelo_largo_y_capcut(self):
        block = "Woman: a young woman of about {EDAD}. Her long hair tucked inside the hood, a red cap."
        md = block + "\n\n**CapCut:** texto del recuadro blanco original, música a elección.\n"
        msgs = [m for c, l, m in LX.reglas_literales(block, md)]
        self.assertEqual(len(msgs), 2)

    def test_limpio(self):
        block = "Her hair is worn in a high ponytail, tucked inside the hood."
        md = block + "\n\n**CapCut:** nada que añadir.\n"
        self.assertEqual(LX.reglas_literales(block, md), [])


if __name__ == "__main__":
    unittest.main()


class Riesgo(unittest.TestCase):
    """R124: palabras que Seedance exagera o duplica."""

    def test_verbo_de_fuerza_y_cantidad_vaga(self):
        b = "Setting: a kitchen with a few red bottles.\nTimeline:\n0.0-1.0s: she shoves the bottle sideways.\n"
        msgs = [m for c, l, m in LX.riesgo(b) if c == "W13"]
        self.assertTrue(any("shoves" in m for m in msgs))
        self.assertTrue(any("a few" in m for m in msgs))

    def test_camera_sin_posicion_fisica(self):
        b = "Camera: steady, with no zoom.\n\nAudio: room tone."
        self.assertTrue(any("Camera without a physical position" in m for c, l, m in LX.riesgo(b)))

    def test_camera_con_posicion_fisica(self):
        b = "Camera: handheld at waist height, pressed against the near-left corner of the table.\n\nAudio: room tone."
        self.assertFalse(any("Camera without a physical" in m for c, l, m in LX.riesgo(b)))

    def test_texto_limpio(self):
        b = "Timeline:\n0.0-1.0s: her hand brushes the bottle by accident.\n"
        self.assertEqual(LX.riesgo(b), [])


class Efectos(unittest.TestCase):
    """R126: sonido y movimiento naturales."""

    def test_foley_y_whoosh(self):
        b = ("Audio: a tap at about 0.6s, a thump at about 2.0s, two pats at about 4.0s and at about 5.0s. no whooshes.\n\n"
             "Style: natural.")
        msgs = [m for c, l, m in LX.efectos(b) if c == "W15"]
        self.assertTrue(any("timed one-off sounds" in m for m in msgs))
        self.assertTrue(any("whoosh" in m for m in msgs))

    def test_limpio(self):
        b = ("Audio: Raw, unprocessed phone-microphone sound: only the real ambient sound of the place, with no added sound design and no music.\n\n"
             "Style: one continuous, unedited real-time phone take at natural speed.")
        self.assertEqual(LX.efectos(b), [])


class EfectosConCortes(unittest.TestCase):
    def _ev(self, scenes):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "scenes.txt"), "w", encoding="utf-8") as f:
            f.write(scenes)
        return d

    AUD = "Audio: Raw, unprocessed phone-microphone sound. No music.\n\n"

    def test_con_cortes_y_toma_continua_avisa(self):
        b = self.AUD + "Style: one continuous, unedited real-time phone take at natural speed."
        msgs = [m for c, l, m in LX.efectos(b, self._ev("Cortes de plano detectados (s): 2.5, 5.0"))]
        self.assertTrue(any("HAS cuts" in m for m in msgs))

    def test_con_cortes_y_variante_correcta(self):
        b = self.AUD + "Style: Unedited real-time phone footage at natural speed, with the cuts exactly where the timeline places them."
        self.assertEqual(LX.efectos(b, self._ev("Cortes de plano detectados (s): 2.5")), [])

    def test_sin_cortes_pide_toma_continua(self):
        b = self.AUD + "Style: natural."
        self.assertTrue(LX.efectos(b, self._ev("Cortes de plano detectados (s): ninguno")))


class AccionLimite(unittest.TestCase):
    def test_remate_sin_anclas_avisa_dos_veces(self):
        b = "At about 2.9s she pushes the ball down through the rim from above, then hangs for a moment at the rim."
        r = LX.accion_limite(b)
        self.assertEqual(len(r), 2)

    def test_con_anclas_y_contacto_no_avisa(self):
        b = ("At about 2.9s her hand grips the rim at about 26% down and her body hangs from it, her head at about 24% down "
             "and her feet at about 48% down.")
        self.assertEqual(LX.accion_limite(b), [])

    def test_sin_accion_limite_no_avisa(self):
        self.assertEqual(LX.accion_limite("She walks across the lawn and waves."), [])


if __name__ == "__main__":
    unittest.main()
