"""Pruebas de fix.py (sin Streamlit, sin red): el panel se simula con una
carpeta temporal que trae un tipo_cambio.py de mentira."""
import os
import tempfile
import unittest

import fix

MODULO_BUENO = '''
def fix_del_momento(ahora=None, leer_pagina=None, ruta=None):
    return {"tasa": 19.966, "fecha": "2026-12-16", "origen": "fix",
            "aviso": "", "texto": texto_fix(19.966, "2026-12-16")}

def texto_fix(tasa, fecha):
    return "FIX 19.9660 del 16-dic"
'''

MODULO_VIEJO = "def otra_cosa():\n    return 18\n"
MODULO_ROTO = "raise RuntimeError('no importa')\n"


class PruebasFix(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.previo = os.environ.get("PANEL_UNIQUE")
        os.environ["PANEL_UNIQUE"] = self.carpeta.name

    def tearDown(self):
        if self.previo is None:
            os.environ.pop("PANEL_UNIQUE", None)
        else:
            os.environ["PANEL_UNIQUE"] = self.previo
        self.carpeta.cleanup()

    def _modulo(self, codigo):
        with open(os.path.join(self.carpeta.name, "tipo_cambio.py"), "w") as f:
            f.write(codigo)

    def test_lee_el_fix_del_panel(self):
        self._modulo(MODULO_BUENO)
        r = fix.dolar_del_momento()
        self.assertEqual(r["tasa"], 19.966)
        self.assertEqual(r["origen"], "fix")
        self.assertEqual(r["texto"], "FIX 19.9660 del 16-dic")

    def test_carpeta_vacia_es_falta(self):
        r = fix.dolar_del_momento()
        self.assertIsNone(r["tasa"])
        self.assertEqual(r["origen"], "falta")
        self.assertIn("No encuentro el panel", r["aviso"])

    def test_modulo_viejo_sin_fix_es_falta(self):
        self._modulo(MODULO_VIEJO)
        r = fix.dolar_del_momento()
        self.assertEqual(r["origen"], "falta")
        self.assertIsNone(r["tasa"])

    def test_modulo_que_truena_es_falta(self):
        self._modulo(MODULO_ROTO)
        r = fix.dolar_del_momento()
        self.assertEqual(r["origen"], "falta")

    def test_carpeta_inexistente_es_falta(self):
        os.environ["PANEL_UNIQUE"] = os.path.join(self.carpeta.name, "nada")
        self.assertEqual(fix.dolar_del_momento()["origen"], "falta")

    def test_texto_a_mano_con_cuatro_decimales(self):
        self.assertEqual(fix.texto_a_mano(20.0), "Dólar a mano 20.0000")
        self.assertEqual(fix.texto_a_mano(20.2), "Dólar a mano 20.2000")


if __name__ == "__main__":
    unittest.main()
