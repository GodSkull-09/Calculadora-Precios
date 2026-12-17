# Calculadora de Precios Unique

Calculadora de precios de reventa hecha con [Streamlit](https://streamlit.io/).
Convierte el precio de un producto en USD a un precio final sugerido en MXN
aplicando, en orden:

> descuento → impuesto → tasa de cambio → envío → margen de ganancia

Incluye **presets por marca** (YoungLA, Gymshark, Breathedivinity, Controlled
Insanity, Darc Sport, Dfyne) que precargan esos parámetros, con opción de
**guardar, crear y eliminar** presets propios.

## Requisitos

- Python 3.9 o superior
- Las dependencias de [`requirements.txt`](requirements.txt)

## Instalación y uso

```bash
# 1. crear y activar el entorno virtual
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. instalar dependencias
pip install -r requirements.txt

# 3. ejecutar la app
streamlit run app.py
```

La app se abre en el navegador (por defecto http://localhost:8501).

## Presets

- Elige una marca en el selector de la barra lateral para precargar sus parámetros.
- En **💾 Guardar / administrar presets** puedes guardar los valores actuales
  (sobrescribe si el nombre ya existe, o crea uno nuevo) y eliminar presets.
- Tus presets se guardan en `presets.json`, que es local y **no** se sube al
  repositorio. Los 6 presets por defecto están definidos en `app.py`, así que
  una copia nueva del proyecto siempre arranca con ellos.

## Fórmula

Para cada preset, partiendo del precio en USD:

| Paso | Operación |
|------|-----------|
| 1 | `precio − descuento%`  → X |
| 2 | `X × impuesto` (ej. 1.0825) → Y |
| 3 | `Y × dólar` (el FIX de Banxico del día, ej. 19.9660) → Z |
| 4 | `Z + envío` (ej. 80) → A |
| 5 | `A × margen` (ej. 1.70) → **Total final (MXN)** |

## De dónde sale el dólar

La casilla «Tasa de cambio» arranca con el FIX de Banxico del día (al abrir la
calculadora y al cambiar de marca):

- **En Streamlit Community Cloud** (donde vive la calculadora) lo lee directo
  de la página de Banxico: el renglón más reciente con FIX de 15 a 30 pesos y de
  3 días hábiles o menos. Le pregunta a lo más una vez por hora (y otra vez en
  un día nuevo, con la hora de la Ciudad de México); no guarda nada en disco.
- **En la Mac del panel** usa el mismo lector que el panel (`tipo_cambio.py` de
  `carga_odoo`), que guarda el último FIX bueno. El panel se busca en
  `~/Desktop/UNIQUE ODOO/carga_odoo`; para otra carpeta usa la variable de
  entorno `PANEL_UNIQUE`.

Puedes teclear otro dólar: el desglose dice «Dólar a mano 20.0000». Un dólar
fuera de 15 a 30 pesos no cotiza y la calculadora dice por qué. El botón «Usar
FIX de hoy» regresa al FIX. Si no hay FIX (Banxico no contesta), la casilla
queda en 0 con el aviso «No pude leer el FIX de Banxico: teclea el dólar.» y no
hay precio hasta que lo teclees. El dólar ya no se guarda en los presets.
