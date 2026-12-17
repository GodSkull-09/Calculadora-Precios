"""Pruebas de fix.py (sin Streamlit, sin red): el panel se simula con una
carpeta temporal que trae un tipo_cambio.py de mentira, y la pagina de Banxico
se inyecta. urlopen esta parchado en todas: ninguna prueba sale a la red."""
import datetime
import os
import tempfile
import unittest
from unittest import mock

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
MODULO_QUE_TRUENA_AL_LEER = "def fix_del_momento():\n    raise OSError('el archivo del panel no se puede leer')\n"
# Cuenta cuantas veces se ejecuta: anota una linea en cargas.txt, junto a el.
MODULO_QUE_CUENTA = '''
import os
with open(os.path.join(os.path.dirname(__file__), "cargas.txt"), "a") as f:
    f.write("1\\n")

def fix_del_momento():
    return {"tasa": 19.966, "fecha": "2026-12-16", "origen": "fix", "aviso": "", "texto": "FIX 19.9660 del 16-dic"}
'''

HOY = datetime.date(2026, 12, 17)


def _pagina(renglones):
    """La pagina de Banxico con su forma de verdad: tablas anidadas, el
    encabezado con «FIX <sup>2/</sup>» y el «<!--td>» comentado."""
    filas = "".join(
        '<tr class="renglonNon" align="center"><td align="left">\n  %s\n</td>'
        '<td align="right">\n  %s\n</td><td align="right">19.8737</td>'
        '<td align="right">19.8735</td><!--td>&nbsp;</td--></tr>' % (f, valor)
        for f, valor in renglones)
    return ('<html><body><table><tr><td><table border="0">'
            '<tr><td height="8"></td></tr>'
            '<tr class="renglonTituloColumnas"><td align="left">Fecha</td>'
            '<td align="right">FIX <sup>2/</sup></td><td>Publicaci&oacute;n DOF <sup>3/</sup></td>'
            '<td>Para pagos <sup>4/</sup></td><!--td><input type="checkbox"></td--></tr>'
            + filas + '</table></td></tr></table></body></html>')


HTML = _pagina([("16/12/2026", "19.9660"), ("15/12/2026", "19.8737"),
                ("13/12/2026", "N/E"), ("11/12/2026", "19.9222")])


def _sin_red(*a, **k):
    raise AssertionError("una prueba quiso salir a la red")


class _Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        p = mock.patch.dict(os.environ, {"PANEL_UNIQUE": self.carpeta.name})
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(fix.urllib.request, "urlopen", _sin_red)
        p.start()
        self.addCleanup(p.stop)
        # Cada prueba empieza sin panel cargado ni FIX guardado en memoria.
        fix._PANELES.clear()
        fix._CACHE.clear()
        self.addCleanup(fix._PANELES.clear)
        self.addCleanup(fix._CACHE.clear)

    def _modulo(self, codigo):
        with open(os.path.join(self.carpeta.name, "tipo_cambio.py"), "w") as f:
            f.write(codigo)


class PruebasFix(_Base):

    def test_lee_el_fix_del_panel(self):
        self._modulo(MODULO_BUENO)
        r = fix.dolar_del_momento(leer_pagina=_sin_red)
        self.assertEqual(r["tasa"], 19.966)
        self.assertEqual(r["origen"], "fix")
        self.assertEqual(r["texto"], "FIX 19.9660 del 16-dic")

    def test_sin_panel_y_sin_banxico_es_falta(self):
        r = fix.dolar_del_momento(hoy=HOY)          # la red parchada truena: Banxico no contesta
        self.assertIsNone(r["tasa"])
        self.assertEqual(r["origen"], "falta")
        self.assertEqual(r["aviso"], fix.AVISO_SIN_FIX)

    def test_modulo_viejo_sin_fix_lee_banxico(self):
        self._modulo(MODULO_VIEJO)
        r = fix.dolar_del_momento(leer_pagina=lambda: HTML, hoy=HOY)
        self.assertEqual((r["tasa"], r["origen"]), (19.966, "fix"))

    def test_modulo_que_truena_lee_banxico(self):
        self._modulo(MODULO_ROTO)
        r = fix.dolar_del_momento(leer_pagina=lambda: HTML, hoy=HOY)
        self.assertEqual((r["tasa"], r["origen"]), (19.966, "fix"))

    def test_si_el_lector_del_panel_truena_lee_banxico(self):
        self._modulo(MODULO_QUE_TRUENA_AL_LEER)
        r = fix.dolar_del_momento(leer_pagina=lambda: HTML, hoy=HOY)
        self.assertEqual((r["tasa"], r["origen"]), (19.966, "fix"))

    def test_texto_a_mano_con_cuatro_decimales(self):
        self.assertEqual(fix.texto_a_mano(20.0), "Dólar a mano 20.0000")
        self.assertEqual(fix.texto_a_mano(20.2), "Dólar a mano 20.2000")


class SinElPanelLeeBanxico(_Base):
    """La calculadora puede correr en otra computadora: sin el panel, el FIX se
    lee directo de la pagina de Banxico, con la misma regla (Ruling 11)."""

    def test_carpeta_inexistente_lee_el_fix_de_la_pagina(self):
        os.environ["PANEL_UNIQUE"] = os.path.join(self.carpeta.name, "nada")
        r = fix.dolar_del_momento(leer_pagina=lambda: HTML, hoy=HOY)
        self.assertEqual(r, {"tasa": 19.966, "fecha": "2026-12-16", "origen": "fix", "aviso": "",
                             "texto": "FIX 19.9660 del 16-dic"})

    def test_salta_ne_coma_fuera_de_rango_y_celda_vacia(self):
        self.assertEqual(fix.fix_de_pagina(_pagina([("16/12/2026", "N/E"), ("15/12/2026", "19.8737")])),
                         (19.8737, datetime.date(2026, 12, 15)))
        # Con la celda del FIX vacia no se toma el 19.8737 de la DOF del mismo renglon.
        self.assertEqual(fix.fix_de_pagina(_pagina([("16/12/2026", ""), ("15/12/2026", "19.9000")])),
                         (19.9, datetime.date(2026, 12, 15)))
        for malo in ("19,9660", "45.0000", "N/E"):
            with self.subTest(malo=malo):
                self.assertIsNone(fix.fix_de_pagina(_pagina([("16/12/2026", malo)])))
        self.assertIsNone(fix.fix_de_pagina("<html>menu sin tabla</html>"))
        self.assertIsNone(fix.fix_de_pagina(None))

    def test_un_fix_de_mas_de_3_dias_habiles_es_falta(self):
        # Hoy es jueves 17; la pagina solo trae hasta el viernes 11: 4 dias habiles.
        r = fix.dolar_del_momento(leer_pagina=lambda: _pagina([("11/12/2026", "19.9222")]), hoy=HOY)
        self.assertEqual((r["tasa"], r["origen"], r["aviso"]), (None, "falta", fix.AVISO_SIN_FIX))
        # El viernes, visto el lunes antes de que Banxico publique, es 1 dia habil y vale.
        r = fix.dolar_del_momento(leer_pagina=lambda: _pagina([("11/12/2026", "19.9222")]),
                                  hoy=datetime.date(2026, 12, 14), reloj=lambda: 10 ** 6)
        self.assertEqual((r["tasa"], r["origen"]), (19.9222, "fix"))

    def test_a_banxico_se_le_pregunta_a_lo_mas_una_vez_por_hora(self):
        llamadas = []
        reloj = [1000.0]

        def pagina():
            llamadas.append(1)
            return HTML
        for t in (1000.0, 1000.0 + 1800, 1000.0 + 3599):
            reloj[0] = t
            r = fix.dolar_del_momento(leer_pagina=pagina, hoy=HOY, reloj=lambda: reloj[0])
            self.assertEqual(r["tasa"], 19.966)
        self.assertEqual(len(llamadas), 1)
        reloj[0] = 1000.0 + 3601
        fix.dolar_del_momento(leer_pagina=pagina, hoy=HOY, reloj=lambda: reloj[0])
        self.assertEqual(len(llamadas), 2)

    def test_un_dia_nuevo_vuelve_a_preguntar(self):
        llamadas = []

        def pagina():
            llamadas.append(1)
            return HTML
        fix.dolar_del_momento(leer_pagina=pagina, hoy=HOY, reloj=lambda: 0.0)
        fix.dolar_del_momento(leer_pagina=pagina, hoy=HOY + datetime.timedelta(days=1), reloj=lambda: 60.0)
        self.assertEqual(len(llamadas), 2)

    def test_hoy_es_el_de_la_ciudad_de_mexico(self):
        # A las 02:00 UTC del 18 todavia es el 17 en la Ciudad de Mexico (UTC-6).
        utc = datetime.datetime(2026, 12, 18, 2, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(utc.astimezone(fix.HORA_MEXICO).date(), datetime.date(2026, 12, 17))
        self.assertIsInstance(fix.hoy_en_mexico(), datetime.date)

    def test_nada_de_lo_que_truene_llega_a_la_pantalla(self):
        with mock.patch.object(fix, "_directo", side_effect=RuntimeError("raro")):
            r = fix.dolar_del_momento(hoy=HOY)
        self.assertEqual((r["tasa"], r["origen"], r["aviso"]), (None, "falta", fix.AVISO_SIN_FIX))

    def test_una_falla_tampoco_se_repite_en_la_hora(self):
        llamadas = []

        def truena():
            llamadas.append(1)
            raise OSError("sin red")
        for t in (0.0, 600.0):
            r = fix.dolar_del_momento(leer_pagina=truena, hoy=HOY, reloj=lambda: t)
            self.assertEqual(r["origen"], "falta")
        self.assertEqual(len(llamadas), 1)

    def test_lo_que_se_devuelve_es_copia(self):
        r = fix.dolar_del_momento(leer_pagina=lambda: HTML, hoy=HOY, reloj=lambda: 0.0)
        r["tasa"] = 1
        self.assertEqual(fix.dolar_del_momento(hoy=HOY, reloj=lambda: 1.0)["tasa"], 19.966)

    def test_la_peticion_lleva_el_user_agent_y_8_segundos(self):
        pedidas = []

        class _Respuesta:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return HTML.encode("latin-1")

        def urlopen(peticion, timeout=None):
            pedidas.append((peticion.full_url, peticion.get_header("User-agent"), timeout))
            return _Respuesta()
        with mock.patch.object(fix.urllib.request, "urlopen", urlopen):
            r = fix.dolar_del_momento(hoy=HOY)
        self.assertEqual(r["tasa"], 19.966)
        self.assertEqual(pedidas, [("https://www.banxico.org.mx/tipcamb/tipCamMIAction.do?idioma=sp",
                                    "Mozilla/5.0 (compatible; PanelUnique-FIX/1.0)", 8)])


class ElPanelSeCargaUnaVez(_Base):

    def test_el_modulo_del_panel_se_carga_una_vez_por_proceso(self):
        # Asi su candado es uno solo para todas las llamadas de la calculadora.
        self._modulo(MODULO_QUE_CUENTA)
        for _ in range(3):
            self.assertEqual(fix.dolar_del_momento(leer_pagina=_sin_red)["tasa"], 19.966)
        with open(os.path.join(self.carpeta.name, "cargas.txt")) as f:
            self.assertEqual(f.read().count("1"), 1)
        self.assertIs(fix._cargar_panel(), fix._cargar_panel())


class ElFrenoDelDolar(unittest.TestCase):
    """La casilla del dolar: fuera de 15 a 30 no cotiza y dice por que; con 0
    tecleado no dice «Sin FIX de Banxico» (si hay FIX, solo se borro)."""

    def test_cotiza_de_15_a_30(self):
        for tasa, origen in ((19.966, "fix"), (20.2, "a mano"), (15, "a mano"), (30, "a mano")):
            with self.subTest(tasa=tasa):
                self.assertIsNone(fix.freno_del_dolar(tasa, origen))

    def test_fuera_de_rango_no_cotiza_y_dice_por_que(self):
        for tasa in (185, 14.99, 30.01, 1.85):
            with self.subTest(tasa=tasa):
                texto = fix.freno_del_dolar(tasa, "a mano")
                self.assertIn("de 15 a 30 pesos", texto)
                self.assertNotIn("Sin FIX", texto)

    def test_sin_fix_y_sin_teclear(self):
        self.assertEqual(fix.freno_del_dolar(0, "falta"),
                         "Sin FIX de Banxico: teclea el dólar en la tasa de cambio para ver el cálculo.")

    def test_cero_tecleado_no_dice_sin_fix(self):
        texto = fix.freno_del_dolar(0, "a mano")
        self.assertNotIn("Sin FIX", texto)
        self.assertIn("Teclea el dólar", texto)



class LosPresetsDeFabrica(unittest.TestCase):
    """DEFAULT_PRESETS de app.py, leido sin importar Streamlit (ast)."""

    def _presets(self):
        import ast
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"), encoding="utf-8") as f:
            arbol = ast.parse(f.read())
        for nodo in arbol.body:
            if isinstance(nodo, ast.Assign) and any(getattr(t, "id", "") == "DEFAULT_PRESETS" for t in nodo.targets):
                return ast.literal_eval(nodo.value)
        self.fail("app.py no trae DEFAULT_PRESETS")

    def test_dfyne_va_con_margen_1_60(self):
        # Dueño, 2026-12-17 (antes 1.55). Breathe no cambia: no se cotiza con la fórmula.
        presets = self._presets()
        self.assertEqual(presets["Dfyne"]["margen_ganancia"], 1.60)
        self.assertEqual(presets["Breathedivinity"]["margen_ganancia"], 1.55)


if __name__ == "__main__":
    unittest.main()
