"""El dolar de la calculadora: el FIX de Banxico del dia.

Usa el mismo lector que el panel (tipo_cambio.py de carga_odoo), cargado por
ruta desde la carpeta de la variable PANEL_UNIQUE (por omision
~/Desktop/UNIQUE ODOO/carga_odoo). Asi hay una sola fuente de verdad y un solo
archivo de cache (el del panel). Sin Streamlit: se prueba suelto.
"""
import importlib.util
import os

CARPETA_PANEL = "~/Desktop/UNIQUE ODOO/carga_odoo"
AVISO_SIN_PANEL = "No encuentro el panel para leer el FIX: teclea el dólar."


def _falta():
    return {"tasa": None, "fecha": "", "origen": "falta",
            "aviso": AVISO_SIN_PANEL, "texto": ""}


def _cargar_panel():
    """Importa tipo_cambio.py del panel por ruta; None si no se puede."""
    carpeta = os.path.expanduser(os.environ.get("PANEL_UNIQUE") or CARPETA_PANEL)
    ruta = os.path.join(carpeta, "tipo_cambio.py")
    if not os.path.isfile(ruta):
        return None
    try:
        spec = importlib.util.spec_from_file_location("tipo_cambio_panel", ruta)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
    except Exception:
        return None
    return modulo


def dolar_del_momento():
    """FIX del momento con la forma de tipo_cambio.fix_del_momento(); si el
    panel no se puede leer, devuelve origen 'falta' (nunca truena)."""
    modulo = _cargar_panel()
    funcion = getattr(modulo, "fix_del_momento", None)
    if funcion is None:
        return _falta()
    try:
        return funcion()
    except Exception:
        return _falta()


def texto_a_mano(tasa):
    """Texto del dolar tecleado a mano, siempre a 4 decimales."""
    return f"Dólar a mano {float(tasa):.4f}"
