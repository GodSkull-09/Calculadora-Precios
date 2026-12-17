"""El dolar de la calculadora: el FIX de Banxico del dia.

Usa el mismo lector que el panel (tipo_cambio.py de carga_odoo), cargado por
ruta desde la carpeta de la variable PANEL_UNIQUE (por omision
~/Desktop/UNIQUE ODOO/carga_odoo) UNA vez por proceso: asi hay una sola fuente
de verdad, un solo archivo de cache (el del panel) y un solo candado.

Si el panel no esta (la calculadora corre en otra computadora) o su lector
truena, la calculadora lee el FIX directo de la pagina de Banxico con la misma
regla: mismo URL, mismo User-Agent, 8 s de espera, la tabla leida por celdas y
el renglon mas reciente con FIX numerico de 15 a 30 pesos y de 3 dias habiles o
menos. Sin archivo: lo leido (o la falla) se guarda una hora en memoria, y un
dia nuevo vuelve a preguntar. Si eso tambien falla, no hay dolar (origen
'falta') y se teclea. Sin Streamlit: se prueba suelto.

En Streamlit Community Cloud (donde vive la calculadora) la carpeta del panel
nunca existe: el lector propio es el camino normal. Solo usa la biblioteca
estandar, no escribe a disco y nunca truena. El «hoy» es el de la Ciudad de
Mexico (UTC-6, sin horario de verano desde 2022): el servidor de Streamlit
corre en UTC y de noche ya seria manana.
"""
import datetime
import importlib.util
import os
import re
import threading
import time
import urllib.request
from html.parser import HTMLParser

CARPETA_PANEL = "~/Desktop/UNIQUE ODOO/carga_odoo"
URL_BANXICO = "https://www.banxico.org.mx/tipcamb/tipCamMIAction.do?idioma=sp"
AGENTE = "Mozilla/5.0 (compatible; PanelUnique-FIX/1.0)"
RANGO_FIX = (15.0, 30.0)          # pesos por dolar creibles (el mismo del panel)
DIAS_HABILES_MAX = 3              # un FIX mas viejo no cotiza
CACHE_SEG = 3600                  # a Banxico, a lo mas una vez por hora
HORA_MEXICO = datetime.timezone(datetime.timedelta(hours=-6), "America/Mexico_City")
AVISO_SIN_FIX = "No pude leer el FIX de Banxico: teclea el dólar."
T_SIN_FIX = "Sin FIX de Banxico: teclea el dólar en la tasa de cambio para ver el cálculo."
T_TECLEA = "Teclea el dólar en la tasa de cambio para ver el cálculo."
T_FUERA = "El dólar va de 15 a 30 pesos: %.4f no cotiza. Revisa la tasa de cambio."

_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_FECHA = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
_NUMERO = re.compile(r"^\d{1,2}\.\d{4}$")

_PANELES = {}                     # ruta de tipo_cambio.py -> el modulo ya cargado
_CANDADO_PANEL = threading.Lock()
_CACHE = {}                       # {"en": reloj, "dia": fecha, "dato": {...}}: la ultima lectura directa
_CANDADO_BANXICO = threading.Lock()


def _falta():
    return {"tasa": None, "fecha": "", "origen": "falta",
            "aviso": AVISO_SIN_FIX, "texto": ""}


def _cargar_panel():
    """Importa tipo_cambio.py del panel por ruta, una sola vez por proceso;
    None si no se puede (y se vuelve a intentar la siguiente vez)."""
    carpeta = os.path.expanduser(os.environ.get("PANEL_UNIQUE") or CARPETA_PANEL)
    ruta = os.path.join(carpeta, "tipo_cambio.py")
    with _CANDADO_PANEL:
        if ruta in _PANELES:
            return _PANELES[ruta]
        if not os.path.isfile(ruta):
            return None
        try:
            spec = importlib.util.spec_from_file_location("tipo_cambio_panel", ruta)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
        except Exception:
            return None
        _PANELES[ruta] = modulo
        return modulo


# --- El lector propio (Ruling 11): el mismo del panel, para cuando el panel no esta ---

def _leer_banxico():
    peticion = urllib.request.Request(URL_BANXICO, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(peticion, timeout=8) as r:
        return r.read().decode("utf-8", "replace")


class _Celdas(HTMLParser):
    """Los renglones de las tablas de la pagina, cada uno con el texto de sus
    celdas <td>/<th>; los comentarios («<!--td>» de Banxico) no cuentan."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.renglones = []
        self._tablas = []          # por cada tabla abierta, su renglon en curso o None

    def _cerrar_renglon(self):
        if self._tablas and self._tablas[-1] is not None:
            self.renglones.append([" ".join("".join(c).split()) for c in self._tablas[-1]])
            self._tablas[-1] = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._tablas.append(None)
        elif tag == "tr" and self._tablas:
            self._cerrar_renglon()
            self._tablas[-1] = []
        elif tag in ("td", "th") and self._tablas and self._tablas[-1] is not None:
            self._tablas[-1].append([])

    def handle_endtag(self, tag):
        if tag == "tr":
            self._cerrar_renglon()
        elif tag == "table" and self._tablas:
            self._cerrar_renglon()
            self._tablas.pop()

    def handle_data(self, data):
        if self._tablas and self._tablas[-1]:
            self._tablas[-1][-1].append(data)


def fix_de_pagina(html):
    """(tasa, fecha) del FIX mas reciente de la pagina, o None. Se lee la celda
    de la columna «FIX» de cada renglon: una celda vacia, «N/E», un numero con
    coma o fuera de 15 a 30 se saltan (nunca se toma el numero de otra columna)."""
    lector = _Celdas()
    try:
        lector.feed(html or "")
        lector.close()
    except Exception:
        return None
    col_fecha = col_fix = None
    mejor = None
    for celdas in lector.renglones:
        primeras = [c.split(" ")[0] for c in celdas]
        if "Fecha" in primeras and "FIX" in primeras:
            col_fecha, col_fix = primeras.index("Fecha"), primeras.index("FIX")
            continue
        if col_fix is None or len(celdas) <= max(col_fecha, col_fix):
            continue
        f, valor = _FECHA.match(celdas[col_fecha]), celdas[col_fix]
        if not f or not _NUMERO.match(valor):
            continue
        try:
            fecha = datetime.date(int(f.group(3)), int(f.group(2)), int(f.group(1)))
        except ValueError:
            continue
        tasa = float(valor)
        if RANGO_FIX[0] <= tasa <= RANGO_FIX[1] and (mejor is None or fecha > mejor[1]):
            mejor = (tasa, fecha)
    return mejor


def dias_habiles_entre(desde, hasta):
    """Dias de lunes a viernes despues de `desde` y hasta `hasta`, inclusive."""
    n, d = 0, desde
    while d < hasta:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def texto_fix(tasa, fecha):
    # El mes sale de una tabla propia: strftime depende del idioma del sistema.
    return "FIX %.4f del %02d-%s" % (tasa, fecha.day, _MESES[fecha.month - 1])


def hoy_en_mexico():
    return datetime.datetime.now(HORA_MEXICO).date()


def _directo(leer_pagina=None, hoy=None, reloj=None):
    """El FIX leido directo de Banxico, con la forma de fix_del_momento(). Lo
    leido, o la falla, vale una hora en memoria, y solo el mismo dia."""
    reloj = reloj or time.monotonic
    hoy = hoy or hoy_en_mexico()
    with _CANDADO_BANXICO:
        ahora = reloj()
        if _CACHE and _CACHE["dia"] == hoy and 0 <= ahora - _CACHE["en"] < CACHE_SEG:
            return dict(_CACHE["dato"])
        try:
            leido = fix_de_pagina((leer_pagina or _leer_banxico)())
        except Exception:
            leido = None
        if leido and dias_habiles_entre(leido[1], hoy) <= DIAS_HABILES_MAX:
            tasa, fecha = leido
            dato = {"tasa": tasa, "fecha": fecha.isoformat(), "origen": "fix",
                    "aviso": "", "texto": texto_fix(tasa, fecha)}
        else:
            dato = _falta()
        _CACHE.clear()
        _CACHE.update(en=ahora, dia=hoy, dato=dato)
        return dict(dato)


def dolar_del_momento(leer_pagina=None, hoy=None, reloj=None):
    """FIX del momento con la forma de tipo_cambio.fix_del_momento(): el del
    panel si se puede cargar y leer; si no, el de la pagina de Banxico; si
    tampoco, origen 'falta' (nunca truena). `leer_pagina`, `hoy` y `reloj` son
    para las pruebas del lector propio."""
    try:
        modulo = _cargar_panel()
    except Exception:
        modulo = None
    funcion = getattr(modulo, "fix_del_momento", None)
    if funcion is not None:
        try:
            return funcion()
        except Exception:
            pass
    try:
        return _directo(leer_pagina, hoy, reloj)
    except Exception:
        return _falta()             # la casilla queda vacia y se pide el dolar: nunca truena


def freno_del_dolar(tasa, origen):
    """Por que el dolar de la casilla no cotiza, o None si cotiza: un dolar
    fuera de 15 a 30 pesos nunca cotiza (un 185 por 18.5). Con 0 en la casilla,
    «Sin FIX de Banxico» solo si de verdad no hay FIX; si el dueno lo borro, se
    le pide teclearlo."""
    try:
        t = float(tasa or 0)
    except (TypeError, ValueError):
        t = 0.0
    if t <= 0:
        return T_SIN_FIX if origen == "falta" else T_TECLEA
    if not RANGO_FIX[0] <= t <= RANGO_FIX[1]:
        return T_FUERA % t
    return None


def texto_a_mano(tasa):
    """Texto del dolar tecleado a mano, siempre a 4 decimales."""
    return f"Dólar a mano {float(tasa):.4f}"
