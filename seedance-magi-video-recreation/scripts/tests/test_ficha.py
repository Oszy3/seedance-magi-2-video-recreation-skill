import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import ficha as FI  # noqa: E402

BUENA = """# Ficha
## A. PARA MÍ
### A1. Cámara  [fuente: fotogramas 0-1.5 s]
- pegada a la esquina de la mesa
### A2. Plano  [fuente: fotogramas 0-1.5 s]
```
C--M
```
### A3. Inventario
| objeto | cantidad | ancla | fuente |
|---|---|---|---|
| botella roja | ÚNICO | sobre la mesa | f0 |
### A4. Acciones
| t | quién | qué | mano | intención | causa | fuente |
|---|---|---|---|---|---|---|
| 0.4 | ella | la bota | izquierda | ACCIDENTE | roce | f1 |
### A5. Primer fotograma  [fuente: f0]
- ella ya trabaja
### A6. Emoción  [fuente: f0]
- ella 1
### A7. Ritmo
- natural
### A8. Mediciones
| medida | método 1 | método 2 | concuerdan | resuelto |
|---|---|---|---|---|
| mesa | caja | rejilla | SI | |
## B. PARA EL USUARIO
1. Una cocinera trabaja y se le cae una botella sin querer.
"""


class Ficha(unittest.TestCase):
    def _validar(self, txt):
        pid = "lote99-ficha-test"
        d = os.path.join(FI.ROOT, "evidencia", pid)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "ficha-escena.md"), "w", encoding="utf-8").write(txt)
        try:
            return FI.validar(pid)
        finally:
            os.remove(os.path.join(d, "ficha-escena.md"))
            os.rmdir(d)

    def test_completa(self):
        self.assertEqual(self._validar(BUENA), [])

    def test_plantilla_vacia_falla(self):
        self.assertTrue(self._validar(FI.PLANTILLA.format(pid="x")))

    def test_capa_b_sin_numeros(self):
        pr = self._validar(BUENA + "2. La mesa ocupa el 57 % del alto.\n")
        self.assertTrue(any("layer B" in x for x in pr))

    def test_medida_que_no_concuerda_sin_resolver(self):
        pr = self._validar(BUENA.replace("| mesa | caja | rejilla | SI | |", "| mesa | caja | rejilla | NO | |"))
        self.assertTrue(any("does NOT agree" in x for x in pr))


if __name__ == "__main__":
    unittest.main()
