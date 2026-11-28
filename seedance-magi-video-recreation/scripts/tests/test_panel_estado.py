"""Pruebas de las funciones puras de tools/panel_estado.py que alimentan «Qué cambió» del panel (0.6.0)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import panel_estado as PE  # noqa: E402

ANTES = """Vertical 9:16 raw smartphone footage, 7 seconds long.

Timeline:
0-2s: she walks in from the left edge. She smiles widely; he nods.
2-7s: she says: "Hello there. How are you?" and waves.

Audio: quiet room. No music."""

AHORA = """Vertical 9:16 raw smartphone footage, 7 seconds long.

Timeline:
0-2s: she walks in from the left edge. She smiles slightly; he nods.
2-7s: she says: "Hello there. How are you?" and waves.

Audio: quiet room. No music. No cartoon sound effects."""


class TestComparar(unittest.TestCase):
    def test_sin_cambios(self):
        self.assertEqual(PE.comparar(ANTES, ANTES), [])

    def test_solo_las_frases_que_cambiaron(self):
        g = PE.comparar(ANTES, AHORA)
        self.assertEqual(len(g), 2)
        self.assertEqual(g[0], {"antes": ["She smiles widely"], "ahora": ["She smiles slightly"]})
        self.assertEqual(g[1], {"antes": [], "ahora": ["No cartoon sound effects."]})

    def test_las_comillas_no_se_parten(self):
        f = PE.frases(ANTES)
        self.assertIn('"Hello there. How are you?" and waves.', f)

    def test_frase_quitada(self):
        g = PE.comparar(AHORA, ANTES)
        self.assertEqual(g[1], {"antes": ["No cartoon sound effects."], "ahora": []})

    def test_norm_iguala_espacios_finales(self):
        self.assertEqual(PE._norm("a  \nb\n\n"), "a\nb")
        self.assertEqual(PE.comparar(PE._norm(ANTES + "  \n"), ANTES), [])


class TestTemaApp(unittest.TestCase):
    """El vidrio del panel elige la letra según el tema de la app Claude (config.json, clave userThemeMode)."""

    def test_claro_y_oscuro(self):
        self.assertEqual(PE.tema_de_config('{"userThemeMode": "light", "scale": 0}'), "claro")
        self.assertEqual(PE.tema_de_config('{"userThemeMode": "dark"}'), "oscuro")

    def test_sistema_o_sin_dato_no_decide(self):
        self.assertIsNone(PE.tema_de_config('{"userThemeMode": "system"}'))
        self.assertIsNone(PE.tema_de_config('{"scale": 0}'))
        self.assertIsNone(PE.tema_de_config('no es json'))
        self.assertIsNone(PE.tema_de_config('[1, 2]'))

    def test_tema_app_siempre_da_uno_de_los_dos(self):
        self.assertIn(PE.tema_app(), ("claro", "oscuro"))


class TestDuracion(unittest.TestCase):
    """La duración con la que el panel ordena los videos por generar sale de lo que declara el prompt."""

    def test_del_prompt(self):
        self.assertEqual(PE.duracion("lote0-v0-r", "Vertical 9:16 raw smartphone footage, 7 seconds long, one take"), 7.0)
        self.assertEqual(PE.duracion("lote0-v0-r", "footage, 12.5 seconds long, six cuts"), 12.5)

    def test_sin_dato_no_falla(self):
        self.assertEqual(PE.duracion("lote0-v0-r", "un prompt que no dice cuánto dura"), 0)


if __name__ == "__main__":
    unittest.main()
