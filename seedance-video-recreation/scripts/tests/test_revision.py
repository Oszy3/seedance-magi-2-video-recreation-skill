"""Pruebas de tools/revision.py: parseo de ventanas, partición por frases, reparto de afirmaciones y resaltado (sin ffmpeg ni traductor)."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import revision as RV  # noqa: E402

BLOCK = """Vertical 9:16 raw smartphone footage.

Presenter: the woman, a young woman of about {EDAD}.

Critical blocking:
Order: she walks left. She stops at about 2.0s, then laughs.

Timeline:
0.0-1.1s: she says, her lips moving in sync: "Word is penetration." ending at about 1.1s; he nods.
1.1-3.5s: boy number 6 speaks. He covers his mouth with his left hand.

Camera: handheld, pans left from the first frame until about 2.5s.

Audio: quiet room. No music.

Natural color grading, no filter.

Avoid: no text overlay"""


class TestVentanas(unittest.TestCase):
    def test_parse(self):
        w = RV.parse_windows(BLOCK)
        self.assertEqual([(a, b) for a, b, _ in w], [(0.0, 1.1), (1.1, 3.5)])
        self.assertTrue(w[0][2].startswith("she says"))

    def test_tiras(self):
        self.assertEqual(RV.split_strips(0.0, 1.0), [(0.0, 1.0)])
        t = RV.split_strips(2.24, 3.54)
        self.assertEqual(len(t), 2)
        self.assertAlmostEqual(t[0][0], 2.24); self.assertAlmostEqual(t[-1][1], 3.54)
        self.assertTrue(all(b - a <= 1.0 + 1e-9 for a, b in t))
        self.assertEqual(len(RV.split_strips(0, 3.2)), 4)

    def test_fotogramas_de(self):
        frames = {round(k * 0.125, 3): "x" for k in range(0, 49)}
        self.assertEqual(RV.fotogramas_de(frames, 2.24, 3.0, 0.125)[0], 2.25)
        self.assertEqual(RV.fotogramas_de(frames, 0.0, 0.5, 0.125), [0.0, 0.125, 0.25, 0.375, 0.5])


class TestFrases(unittest.TestCase):
    def test_punto_y_punto_y_coma(self):
        t = "she stops at about 2.0s, then laughs. He nods; she smiles"
        self.assertEqual(RV.split_sentences(t), ["she stops at about 2.0s, then laughs.", "He nods", "she smiles"])

    def test_comillas_no_se_rompen(self):
        t = 'he says: "Penetration? I could give you a demonstration." ending at about 3.5s; she holds the microphone.'
        r = RV.split_sentences(t)
        self.assertEqual(r[0], "he says:")
        self.assertEqual(r[1], '"Penetration? I could give you a demonstration." ending at about 3.5s')
        self.assertEqual(r[2], "she holds the microphone.")

    def test_decimales_y_minusculas(self):
        self.assertEqual(RV.split_sentences("at about 1.3s she looks. 6. She stops"), ["at about 1.3s she looks.", "6.", "She stops"])
        self.assertEqual(len(RV.split_sentences("approx. five steps away")), 1)

    def test_subcadenas_exactas(self):
        t = "boy number 6 comes in from the left edge. She stops at his right side (the right side of the frame), shoulder to shoulder."
        for f in RV.split_sentences(t):
            self.assertIn(f, t)

    def test_vacio(self):
        self.assertEqual(RV.split_sentences(""), [])


class TestSecciones(unittest.TestCase):
    def test_claves(self):
        claves = [k for k, _ in RV.parse_sections(BLOCK)]
        self.assertEqual(claves, ["apertura", "critical", "timeline", "camera", "audio", "avoid"])

    def test_etiqueta(self):
        self.assertEqual(RV.etiqueta_linea("Order: she walks"), ("Order", "she walks"))
        self.assertEqual(RV.etiqueta_linea("Critical blocking:"), ("Critical blocking", ""))
        self.assertEqual(RV.etiqueta_linea("Vertical 9:16 raw footage"), ("", "Vertical 9:16 raw footage"))


class TestAfirmaciones(unittest.TestCase):
    def setUp(self):
        self.wins = RV.parse_windows(BLOCK)

    def it(self, texto, ventana=None, seccion="Order", critica=True):
        return {"id": "A", "texto": texto, "ventana": ventana, "seccion": seccion, "critica": critica, "categorias": ["X"]}

    def test_reparto(self):
        items = [self.it("his left hand covers his mouth", (1.1, 3.5), "Timeline"),
                 self.it("she stops at about 2.0s beside him"),            # por tiempo → ventana 2
                 self.it("she laughs at about 0.5s"),                      # ventana 1
                 self.it("she walks toward the left"),                      # sin tiempo → sección
                 self.it("not critical at about 0.5s", critica=False)]
        v, s = RV.asignar_afirmaciones(items, self.wins)
        self.assertEqual({k: [x["texto"] for x in l] for k, l in v.items()},
                         {1: ["his left hand covers his mouth", "she stops at about 2.0s beside him"], 0: ["she laughs at about 0.5s"]})
        self.assertEqual([x["texto"] for x in s["Order"]], ["she walks toward the left"])

    def test_tiempo_fuera_de_ventanas(self):
        v, s = RV.asignar_afirmaciones([self.it("at about 9.0s he leaves")], self.wins)
        self.assertEqual(v, {}); self.assertEqual(len(s["Order"]), 1)

    def test_tiempos_en(self):
        self.assertEqual(RV.tiempos_en("from about 2.5s the camera, by 4s"), [2.5, 4.0])


class TestResaltado(unittest.TestCase):
    def test_no_cambia_texto(self):
        import html, re
        t = "he raises his left hand at about 2.5s to 40% of the frame while the camera pans left, holding the ball"
        h = RV.resaltar(t)
        self.assertEqual(html.unescape(re.sub(r"<[^>]+>", "", h)), t)
        for clase in ("h-hand", "h-time", "h-pct", "h-cam", "h-obj", "h-lr"):
            self.assertIn(clase, h)
        self.assertIn('<span class="h-hand">left hand</span>', h)

    def test_escapa(self):
        self.assertIn("&lt;b&gt;", RV.resaltar("<b> left"))

    def test_espanol(self):
        h = RV.resaltar("levanta la mano izquierda hacia el 40% a las 2,5 s", es=True)
        self.assertIn('<span class="h-lr">izquierda</span>', h)
        self.assertIn("h-pct", h); self.assertIn("h-time", h)


class TestTraduccion(unittest.TestCase):
    def test_trocear_comillas(self):
        self.assertEqual(RV.trocear_comillas('he says: "Hi there." ending'), [("he says: ", False), ('"Hi there."', True), (" ending", False)])

    def test_sin_traductor_no_falla(self):
        import tempfile
        old = RV.VENV_TR
        RV.VENV_TR = os.path.join(tempfile.gettempdir(), "no-existe-venv", "python.exe")
        try:
            with tempfile.TemporaryDirectory() as d:
                tr, aviso = RV.traducir(["she walks left."], os.path.join(d, "c.json"))
            self.assertEqual(tr, {}); self.assertIn("translator", aviso)
        finally:
            RV.VENV_TR = old

    def test_cache_se_usa(self):
        import tempfile, json
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "c.json")
            json.dump({"she walks left.": "ella camina a la izquierda."}, open(c, "w", encoding="utf-8"))
            tr, aviso = RV.traducir(["she walks left."], c)
            self.assertEqual(tr, {"she walks left.": "ella camina a la izquierda."}); self.assertIsNone(aviso)


if __name__ == "__main__":
    unittest.main()
