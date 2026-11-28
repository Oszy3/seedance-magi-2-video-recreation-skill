"""Pruebas de la parte pura de medir_personas.py (IoU, pistas, anclas) y de fotogramas.py (instantes). No requieren el detector."""
import os, sys, unittest, warnings

warnings.simplefilter("ignore", ResourceWarning)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import medir_personas as MP  # noqa: E402
import fotogramas as FG  # noqa: E402


def det(x1, y1, x2, y2, score=0.9):
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "score": score, "recortado": False}


class Pistas(unittest.TestCase):
    def test_iou(self):
        self.assertAlmostEqual(MP.iou((0, 0, 1, 1), (0, 0, 1, 1)), 1.0)
        self.assertEqual(MP.iou((0, 0, .2, .2), (.5, .5, .7, .7)), 0.0)
        self.assertAlmostEqual(MP.iou((0, 0, .2, .2), (.1, 0, .3, .2)), 1 / 3, places=5)

    def test_una_persona_que_se_mueve_es_una_pista(self):
        frames = [{"t": i * 0.125, "dets": [det(0.30 + 0.02 * i, 0.3, 0.55 + 0.02 * i, 0.8)]} for i in range(8)]
        MP.link_tracks(frames)
        self.assertEqual({d["pista"] for f in frames for d in f["dets"]}, {"p1"})

    def test_dos_personas_son_dos_pistas(self):
        frames = [{"t": i * 0.125, "dets": [det(0.05, 0.3, 0.30, 0.8), det(0.6, 0.35, 0.8, 0.75)]} for i in range(5)]
        MP.link_tracks(frames)
        self.assertEqual({d["pista"] for f in frames for d in f["dets"]}, {"p1", "p2"})

    def test_nms_elimina_duplicados(self):
        boxes = [(0.1, 0.1, 0.5, 0.9), (0.11, 0.1, 0.51, 0.9), (0.6, 0.2, 0.9, 0.8)]
        self.assertEqual(sorted(MP.nms(boxes, [0.9, 0.8, 0.7])), [0, 2])

    def test_anclas(self):
        self.assertEqual(len(MP.anchors()), 19206)


class Instantes(unittest.TestCase):
    def test_rango_y_lista(self):
        self.assertEqual(FG.instantes("2.0:3.0", 0.25), [2.0, 2.25, 2.5, 2.75, 3.0])
        self.assertEqual(FG.instantes("0.0,5.95", 0.25), [0.0, 5.95])


if __name__ == "__main__":
    unittest.main()
