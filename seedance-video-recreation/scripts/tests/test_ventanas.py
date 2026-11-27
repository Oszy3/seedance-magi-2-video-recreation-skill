import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import inicio  # noqa: E402
import lint_prompt as LP  # noqa: E402

REG = "# Registro\n\n## 0-1.5 s\n- Estado: %s\n- Qué se mueve:\n\n## 1.5-3 s\n- Estado: %s\n- Qué se mueve:\n"


class TestVentanas(unittest.TestCase):
    def _ev(self, texto):
        d = tempfile.mkdtemp()
        ev = os.path.join(d, "evidencia", "x")
        os.makedirs(os.path.join(ev, "verif"))
        if texto is not None:
            open(os.path.join(ev, "verif", "ventanas.md"), "w", encoding="utf-8").write(texto)
        return ev

    def test_sin_registro(self):
        self.assertIn("inicio.py x --todo", LP.aviso_ventanas(self._ev(None)))
        self.assertIsNone(inicio.pendientes(os.path.join(self._ev(None), "verif", "ventanas.md")))

    def test_pendientes(self):
        ev = self._ev(REG % ("LEÍDA", "PENDIENTE"))
        self.assertIn("1.5-3", LP.aviso_ventanas(ev))
        self.assertEqual(inicio.pendientes(os.path.join(ev, "verif", "ventanas.md")), ["1.5-3"])

    def test_completo(self):
        ev = self._ev(REG % ("LEÍDA", "LEÍDA"))
        self.assertIsNone(LP.aviso_ventanas(ev))


if __name__ == "__main__":
    unittest.main()
