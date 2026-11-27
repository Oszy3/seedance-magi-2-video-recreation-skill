"""Pruebas de tools/resultados.py: veredictos, intentos, descargas sin asignar y la comparación (esta última solo si hay ffmpeg)."""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import resultados as R  # noqa: E402

CAT = [
    {"codigo": "ROL-001", "categoria": "ROL", "id": "lote17-v1-r", "titulo": "Uno", "duracion_s": 8.0, "original": "", "estado": "entregado"},
    {"codigo": "DEP-002", "categoria": "DEP", "id": "lote19-v30-r", "titulo": "Dos", "duracion_s": 7.0, "original": "", "estado": "entregado"},
]


def video(ruta, color="red", dur=2):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=180x320:d={dur}:r=10", "-pix_fmt", "yuv420p", ruta],
                   check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root_previo = R.ROOT
        R.ROOT = self.tmp
        os.makedirs(R.p("catalogo"))
        os.makedirs(R.p("prompts"))
        self.descargas = os.path.join(self.tmp, "descargas")
        os.makedirs(self.descargas)
        R.escribir_json(R.p("catalogo", "catalogo.json"), CAT)
        for e in CAT:
            with open(R.p("prompts", e["id"] + ".md"), "w", encoding="utf-8") as f:
                f.write("prompt " + e["id"])
        R.escribir_json(R.p("catalogo", "resultados.json"),
                        {"carpetas": [self.descargas], "patrones": ["hf_*.mp4"], "desde": time.time() - 3600, "ignorados": [], "videos": {}})

    def tearDown(self):
        R.ROOT = self.root_previo
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, *args):
        salida = io.StringIO()
        previo = sys.argv
        sys.argv = ["resultados.py", *args]
        try:
            with contextlib.redirect_stdout(salida):
                R.main()
        finally:
            sys.argv = previo
        return salida.getvalue()

    def estado(self):
        return json.loads(self.run_cmd("estado"))

    def fila(self, vid):
        return next(v for v in self.estado()["videos"] if v["id"] == vid)

    def catalogo_estado(self, vid):
        return next(e["estado"] for e in R.catalogo() if e["id"] == vid)


class TestVeredictos(Base):
    def test_por_codigo_y_catalogo(self):
        self.run_cmd("veredicto", "rol-001", "bien")
        self.assertEqual(self.fila("lote17-v1-r")["veredicto"], "bien")
        self.assertEqual(self.catalogo_estado("lote17-v1-r"), "generado")
        r = self.estado()["resumen"]
        self.assertEqual((r["bien"], r["sin"], r["por_corregir"]), (1, 1, 0))

    def test_mal_con_etiquetas_y_nota(self):
        self.run_cmd("veredicto", "DEP-002", "mal", "--fallos", "camara,manos", "--nota", "la cámara gira al revés")
        f = self.fila("lote19-v30-r")
        self.assertEqual((f["veredicto"], f["fallos"], f["nota"]), ("mal", ["camara", "manos"], "la cámara gira al revés"))
        self.assertEqual(self.catalogo_estado("lote19-v30-r"), "rehacer")
        self.run_cmd("fallo", "DEP-002", "camara")  # la quita
        self.run_cmd("fallo", "DEP-002", "audio")   # la pone
        self.assertEqual(self.fila("lote19-v30-r")["fallos"], ["manos", "audio"])
        self.assertIn("Hands and objects", self.run_cmd("fallos"))

    def test_quitar_veredicto_restaura_el_catalogo(self):
        self.run_cmd("veredicto", "DEP-002", "mal")
        self.run_cmd("veredicto", "DEP-002", "ninguno")
        self.assertIsNone(self.fila("lote19-v30-r")["veredicto"])
        self.assertEqual(self.catalogo_estado("lote19-v30-r"), "entregado")
        self.assertEqual(R.cargar()["videos"], {})

    def test_cambiar_de_opinion_guarda_el_primer_veredicto(self):
        self.run_cmd("veredicto", "ROL-001", "mal", "--fallos", "cara")
        self.run_cmd("veredicto", "ROL-001", "bien")
        f = self.fila("lote17-v1-r")
        self.assertEqual((f["veredicto"], f["fallos"], f["intento"]), ("bien", [], 1))
        self.assertIn("Turned out well on the first attempt: 0 of 1", self.run_cmd("resumen"))

    def test_corregido_abre_un_intento_nuevo(self):
        self.run_cmd("veredicto", "ROL-001", "mal", "--fallos", "camara")
        self.assertEqual(self.estado()["resumen"]["por_corregir"], 1)
        with open(R.p("prompts", "lote17-v1-r.md"), "w", encoding="utf-8") as f:
            f.write("prompt corregido")
        self.assertTrue(self.fila("lote17-v1-r")["prompt_cambio"])
        self.run_cmd("corregido", "ROL-001", "--nota", "cámara fija")
        r = self.estado()["resumen"]
        self.assertEqual((r["por_corregir"], r["por_regenerar"]), (0, 1))
        self.assertIn("There are no generated videos", self.run_cmd("fallos"))
        self.run_cmd("veredicto", "ROL-001", "bien")
        f = self.fila("lote17-v1-r")
        self.assertEqual((f["veredicto"], f["intento"], f["corregido"]), ("bien", 2, False))

    def test_etiqueta_desconocida(self):
        with self.assertRaises(SystemExit):
            self.run_cmd("veredicto", "ROL-001", "mal", "--fallos", "luz")
        with self.assertRaises(SystemExit):
            self.run_cmd("veredicto", "ROL-999", "bien")


class TestDescargas(Base):
    def crear(self, nombre, edad=0):
        ruta = os.path.join(self.descargas, nombre)
        with open(ruta, "wb") as f:
            f.write(b"x")
        t = time.time() - edad
        os.utime(ruta, (t, t))
        return ruta

    def test_solo_las_de_higgsfield_y_recientes(self):
        self.crear("hf_20261114_100000_a.mp4", edad=20)
        self.crear("hf_20261114_110000_b.mp4", edad=10)
        self.crear("otro.mp4")
        self.crear("hf_viejo.mp4", edad=7200)
        nombres = [s["nombre"] for s in R.sin_asignar(R.cargar(), con_duracion=False)]
        self.assertEqual(nombres, ["hf_20261114_110000_b.mp4", "hf_20261114_100000_a.mp4"])

    def test_ignorar(self):
        a = self.crear("hf_a.mp4")
        self.crear("hf_b.mp4")
        self.run_cmd("ignorar", a)
        self.assertEqual([s["nombre"] for s in R.sin_asignar(R.cargar(), con_duracion=False)], ["hf_b.mp4"])
        self.run_cmd("ignorar", "--todos")
        self.assertEqual(R.sin_asignar(R.cargar(), con_duracion=False), [])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "sin ffmpeg")
class TestComparacion(Base):
    def test_adjuntar_arma_la_hoja_y_quitar_la_deshace(self):
        orig = os.path.join(self.tmp, "original.mp4")
        video(orig, "blue", 3)
        cat = R.catalogo()
        cat[0]["original"] = orig
        R.escribir_json(R.p("catalogo", "catalogo.json"), cat)
        gen = os.path.join(self.descargas, "hf_20261114_120000_c.mp4")
        video(gen, "red", 2)
        self.assertEqual(self.estado()["sin_asignar"][0]["dur"], 2.0)

        self.run_cmd("veredicto", "ROL-001", "mal")
        salida = self.run_cmd("adjuntar", "ROL-001", "--ultimo")
        carpeta = R.p("evidencia", "lote17-v1-r", "generado")
        for nombre in ("intento-1.mp4", "generado-1.jpg", "original-1.jpg", "comparacion-1.jpg", "comparacion.html"):
            self.assertTrue(os.path.exists(os.path.join(carpeta, nombre)), nombre)
        self.assertIn("comparacion.html", salida)
        f = self.fila("lote17-v1-r")
        self.assertEqual((f["archivo"], f["intento"], f["veredicto"]), (True, 1, "mal"))  # se une al intento con veredicto
        self.assertEqual(self.estado()["sin_asignar"], [])
        self.assertTrue(os.path.exists(gen))  # la descarga del usuario no se toca
        self.assertIn("comparacion-1.jpg", self.run_cmd("fallos"))
        with open(os.path.join(carpeta, "comparacion.html"), encoding="utf-8") as fh:
            pagina = fh.read()
        self.assertIn('src="intento-1.mp4"', pagina)
        self.assertIn("original.mp4", pagina)

        gen2 = os.path.join(self.descargas, "hf_20261114_130000_d.mp4")
        video(gen2, "green", 2)
        self.run_cmd("adjuntar", "ROL-001", gen2)  # otro generado = otro intento
        self.assertEqual(self.fila("lote17-v1-r")["intento"], 2)
        self.run_cmd("quitar", "ROL-001")
        self.assertEqual(self.fila("lote17-v1-r")["intento"], 1)
        self.assertEqual([s["nombre"] for s in self.estado()["sin_asignar"]], ["hf_20261114_130000_d.mp4"])

    def test_sin_original_solo_el_generado(self):
        gen = os.path.join(self.descargas, "hf_20261114_120000_e.mp4")
        video(gen)
        self.run_cmd("adjuntar", "DEP-002", gen)
        carpeta = R.p("evidencia", "lote19-v30-r", "generado")
        self.assertTrue(os.path.exists(os.path.join(carpeta, "generado-1.jpg")))
        self.assertFalse(os.path.exists(os.path.join(carpeta, "comparacion-1.jpg")))


if __name__ == "__main__":
    unittest.main()
