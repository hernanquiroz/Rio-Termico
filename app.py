# -*- coding: utf-8 -*-
"""
RÍO TÉRMICO — Óleo sobre lienzo generado desde datos horarios de temperatura.
Compatible con exportaciones tipo ERAS / ERA5 (metadatos arriba, timestamps abajo).
Cada hora de temperatura es una pincelada; la evolución del trimestre se lee
como un río térmico que va del frío invernal (izquierda) al calor primaveral (derecha).
"""
import io
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ============================================================
# PALETA TÉRMICA (óleo)
# ============================================================
THERMAL = [
    (-8.0, ( 25,  30,  70)),
    (-5.0, ( 50,  60, 110)),
    (-2.0, ( 80, 110, 150)),
    ( 0.0, (160, 195, 215)),
    ( 2.0, (200, 210, 180)),
    ( 5.0, (230, 220, 150)),
    ( 8.0, (235, 195, 100)),
    (12.0, (225, 150,  60)),
    (16.0, (210,  95,  40)),
    (20.0, (170,  45,  30)),
    (23.0, (120,  30,  25)),
]

def lerp(c1, c2, t):
    return tuple(int(a*(1-t) + b*t) for a, b in zip(c1, c2))

def color_thermal(t, tmin, tmax):
    """Mapea una temperatura a la paleta térmica, reescalada al rango real."""
    # Reescala THERMAL al rango observado
    lo = THERMAL[0][0]; hi = THERMAL[-1][0]
    tt = lo + (np.clip(t, tmin, tmax) - tmin) / max(tmax - tmin, 1e-6) * (hi - lo)
    if tt <= THERMAL[0][0]:  return THERMAL[0][1]
    if tt >= THERMAL[-1][0]: return THERMAL[-1][1]
    for i in range(len(THERMAL)-1):
        t0, c0 = THERMAL[i]
        t1, c1 = THERMAL[i+1]
        if t0 <= tt <= t1:
            return lerp(c0, c1, (tt - t0) / (t1 - t0))
    return THERMAL[-1][1]

def jitter(c, rng, d=12):
    return tuple(int(np.clip(v + rng.integers(-d, d+1), 0, 255)) for v in c)

# ============================================================
# PARSEO DE ERAS.XLSX
# ============================================================
def parse_eras(file_bytes):
    """Devuelve (df con 'timestamp' y 'temperature', dict de metadatos)."""
    df = pd.read_excel(io.BytesIO(file_bytes), header=None)

    def is_ts(v):
        s = str(v).strip()
        return len(s) == 13 and s[8] == 'T' and s[:8].isdigit() and s[9:].isdigit()

    first = None
    for i in range(min(len(df), 200)):
        if is_ts(df.iloc[i, 0]):
            first = i
            break
    if first is None:
        raise ValueError(
            "No encontré filas de datos. Se esperaba columna A con "
            "timestamps tipo 'YYYYMMDDTHHMM' (ej. 20250101T0000)."
        )

    meta = {}
    for i in range(first):
        k = str(df.iloc[i, 0]).strip().lower()
        v_raw = df.iloc[i, 1]
        v = '' if pd.isna(v_raw) else str(v_raw).strip()
        if k and k != 'nan':
            meta[k] = v

    ts, vals = [], []
    for i in range(first, len(df)):
        s = str(df.iloc[i, 0]).strip()
        if not is_ts(s):
            continue
        try:
            v = float(df.iloc[i, 1])
            if np.isnan(v):
                continue
        except (ValueError, TypeError):
            continue
        ts.append(s)
        vals.append(v)

    if not vals:
        raise ValueError("No quedaron valores numéricos válidos tras los timestamps.")

    return pd.DataFrame({'timestamp': ts, 'temperature': vals}), meta

# ============================================================
# DEMO SINTÉTICO (perfil Basilea ene–mar)
# ============================================================
def demo_dataframe(n_hours=24*60, seed=7):
    rng = np.random.default_rng(seed)
    t = np.arange(n_hours)
    base   = -1.0 + 0.16 * t / 24                 # calentamiento suave
    daily  = 3.0 * np.sin(2*np.pi*t/24 - np.pi/2) # ciclo diurno
    noise  = rng.normal(0, 1.4, n_hours)
    temps  = base + daily + noise
    start  = pd.Timestamp('2025-01-01')
    times  = [(start + pd.Timedelta(hours=int(h))).strftime('%Y%m%dT%H%M') for h in t]
    return pd.DataFrame({'timestamp': times, 'temperature': temps})

def demo_excel_bytes():
    df = demo_dataframe()
    meta_rows = [
        ['location',   'Basilea'],
        ['lat',        '47.75'],
        ['lon',        '7.5'],
        ['asl',        '363.653'],
        ['variable',   'Temperature'],
        ['unit',       '°C'],
        ['level',      '2 m elevation corrected'],
        ['resolution', 'hourly'],
        ['aggregation','None'],
        ['timestamp',  'Basilea Temperature [2 m elevation corrected]'],
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as w:
        pd.DataFrame(meta_rows).to_excel(w, sheet_name='Sheet1',
                                         index=False, header=False, startrow=0)
        df.to_excel(w, sheet_name='Sheet1',
                    index=False, header=False, startrow=len(meta_rows))
    return buf.getvalue()

# ============================================================
# PINCELADA CON IMPASTO
# ============================================================
def pincelada(dr, rng, x, y, ang, largo, ancho, color, alpha=255):
    n = max(3, int(largo/6))
    pts = []
    for i in range(n+1):
        tt = i/n
        px = x + np.cos(ang)*largo*(tt-0.5) + np.sin(tt*np.pi)*np.cos(ang+np.pi/2)*largo*0.08*rng.normal()
        py = y + np.sin(ang)*largo*(tt-0.5) + np.sin(tt*np.pi)*np.sin(ang+np.pi/2)*largo*0.08*rng.normal()
        pts.append((px, py))
    capas = [
        (lerp(color, (0,0,0), 0.50),   ( 3,  4), 130),
        (lerp(color, (255,255,255), 0.40), (-2,-3),  90),
        (color, (0, 0), alpha),
    ]
    for col, (dx, dy), al in capas:
        c = jitter(col, rng)
        for i in range(len(pts)-1):
            w = ancho*(0.55 + 0.9*np.sin(np.pi*(i+0.5)/len(pts)))
            dr.line([(pts[i][0]+dx, pts[i][1]+dy),
                     (pts[i+1][0]+dx, pts[i+1][1]+dy)],
                    fill=c+(al,), width=max(1, int(round(w))))
        for p in (pts[0], pts[-1]):
            r = max(1, ancho/2)
            dr.ellipse([p[0]+dx-r, p[1]+dy-r, p[0]+dx+r, p[1]+dy+r], fill=c+(al,))

# ============================================================
# LIENZO Y COMPOSICIÓN
# ============================================================
def fondo_base(W, H, rng):
    img = np.zeros((H, W, 3), dtype=float)
    y_hor = int(H * 0.36)
    top = np.array([18, 22, 48]);  mid = np.array([90, 100, 130]); hor = np.array([200, 195, 185])
    for y in range(y_hor):
        u = y / y_hor
        if u < 0.65:
            v = u / 0.65
            img[y, :, :] = top*(1-v) + mid*v
        else:
            v = (u-0.65) / 0.35
            img[y, :, :] = mid*(1-v) + hor*v
    bottom = np.array([30, 25, 22])
    for y in range(y_hor, H):
        u = (y - y_hor) / (H - y_hor)
        img[y, :, :] = hor*(1-u) + bottom*u
    # vetas de pigmento
    hh, ww = H, W
    acc, amp = np.zeros((hh, ww)), 1.0
    for o in range(4):
        sh, sw = max(2, hh//(90*2**o)), max(2, ww//(90*2**o))
        r = (rng.random((sh, sw))*255).astype(np.uint8)
        acc += amp * np.asarray(Image.fromarray(r).resize((ww, hh), Image.BICUBIC), float)/255
        amp *= 0.5
    acc -= acc.min(); acc /= max(acc.max(), 1e-6)
    img *= (0.85 + 0.30*acc)[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)

def pintar_oleo(temps, timestamps, meta,
                W=3200, H=2000, seed=7,
                waterline=0.72, reflection=0.50,
                blur=1.0, show_signature=True):
    rng = np.random.default_rng(seed)
    N = len(temps)
    tmin, tmax = float(temps.min()), float(temps.max())

    bg = fondo_base(W, H, rng)
    img = Image.fromarray(bg).convert("RGBA")

    x0 = int(W*0.04);  x1 = int(W*0.96)
    y_top = int(H*0.34);  y_bot = int(H*0.70)
    y_water = int(H*waterline)

    def y_of(t):
        u = (t - tmin) / max(tmax - tmin, 1e-9)
        return y_bot - u * (y_bot - y_top)

    xs_of = lambda i: x0 + (i/(N-1))*(x1-x0)

    # --- Capa principal: una pincelada vertical por hora ---
    capa = Image.new("RGBA", (W, H), (0,0,0,0))
    dr = ImageDraw.Draw(capa)
    for i, t in enumerate(temps):
        x = xs_of(i); y = y_of(t)
        col = color_thermal(t, tmin, tmax)
        pincelada(dr, rng, x, y + rng.normal(0, 3),
                  np.pi/2 + rng.normal(0, 0.08),
                  largo=45 + rng.uniform(-10, 15),
                  ancho=6 + rng.uniform(0, 4),
                  color=col, alpha=240)
        if i % 7 == 0:
            pincelada(dr, rng,
                      x + rng.normal(0, 4), y + rng.normal(0, 8),
                      rng.normal(0, 0.3),
                      largo=22 + rng.uniform(-6, 10),
                      ancho=4 + rng.uniform(0, 3),
                      color=col, alpha=200)
    img = Image.alpha_composite(img, capa.filter(ImageFilter.GaussianBlur(0.7*blur)))

    # --- Atmósfera difusa ---
    capa = Image.new("RGBA", (W, H), (0,0,0,0))
    dr = ImageDraw.Draw(capa)
    for i, t in enumerate(temps):
        x = xs_of(i); y = y_of(t)
        col = color_thermal(t, tmin, tmax)
        for d in (-1, 1):
            pincelada(dr, rng,
                      x + rng.normal(0, 6), y + d*(25 + rng.uniform(0, 35)),
                      rng.normal(0, 0.4),
                      largo=18 + rng.uniform(-6, 10),
                      ancho=5 + rng.uniform(0, 4),
                      color=lerp(col, (230,220,200), 0.5),
                      alpha=60)
    img = Image.alpha_composite(img, capa.filter(ImageFilter.GaussianBlur(2.2*blur)))

    # --- Rescoldo de horas cálidas ---
    q80 = float(np.percentile(temps, 80))
    capa = Image.new("RGBA", (W, H), (0,0,0,0))
    dr = ImageDraw.Draw(capa)
    for i, t in enumerate(temps):
        if t < q80: continue
        x = xs_of(i); y = y_of(t)
        col = color_thermal(t, tmin, tmax)
        pincelada(dr, rng,
                  x + rng.normal(0, 6), y - 60 - rng.uniform(0, 80),
                  np.pi/2 + rng.normal(0, 0.1),
                  largo=90 + rng.uniform(0, 120),
                  ancho=5 + rng.uniform(0, 4),
                  color=lerp(col, (240,200,130), 0.4),
                  alpha=45)
    img = Image.alpha_composite(img, capa.filter(ImageFilter.GaussianBlur(3.0*blur)))

    # --- Reflejo en el agua ---
    capa = Image.new("RGBA", (W, H), (0,0,0,0))
    dr = ImageDraw.Draw(capa)
    K = reflection
    for i, t in enumerate(temps):
        x = xs_of(i); y = y_of(t)
        y_ref = y_water + (y_water - y)*K
        if y_ref > H-10: continue
        col = color_thermal(t, tmin, tmax)
        col_ref = lerp(col, (25,20,18), 0.55)
        pincelada(dr, rng,
                  x + rng.normal(0, 8), y_ref + rng.normal(0, 6),
                  np.pi/2 + rng.normal(0, 0.15),
                  largo=18 + rng.uniform(-6, 12),
                  ancho=5 + rng.uniform(0, 3),
                  color=col_ref, alpha=110)
        if rng.random() < 0.35:
            pincelada(dr, rng,
                      x + rng.normal(0, 10), y_ref + rng.normal(0, 14),
                      rng.normal(0, 0.3),
                      largo=20 + rng.uniform(-6, 8),
                      ancho=3 + rng.uniform(0, 2),
                      color=lerp(col_ref, (200,180,160), 0.4),
                      alpha=80)
    img = Image.alpha_composite(img, capa.filter(ImageFilter.GaussianBlur(1.4*blur)))

    # --- Acabados: trama, craquelado, viñeta, grano ---
    arr = np.asarray(img.convert("RGB"), float)
    xs = np.arange(W); ys = np.arange(H)
    arr *= (1 + 0.030*np.sin(xs/2.0)[None,:]*np.sin(ys/2.0)[:,None])[..., None]

    cr = Image.new("L", (W, H), 0); dc = ImageDraw.Draw(cr)
    for _ in range(400):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        ang = rng.uniform(0, 2*np.pi); pts = [(x, y)]
        for _ in range(int(rng.integers(6, 24))):
            ang += rng.normal(0, 0.5)
            x += np.cos(ang)*rng.uniform(8, 26)
            y += np.sin(ang)*rng.uniform(8, 26)
            pts.append((x, y))
        dc.line(pts, fill=int(rng.uniform(20, 55)), width=1)
    cra = np.asarray(cr.filter(ImageFilter.GaussianBlur(0.7)), float)[..., None]/255.0
    arr *= (1 - 0.55*cra)

    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx-W/2)/(W/2))**2 + ((yy-H/2)/(H/2))**2)
    arr *= np.clip(1 - 0.40*np.clip(d-0.42, 0, None)/0.78, 0, 1)[..., None]
    arr += rng.normal(0, 3.2, arr.shape)

    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    if show_signature:
        d2 = ImageDraw.Draw(out)
        try:
            f1 = ImageFont.truetype("DejaVuSerif-Bold.ttf", 56)
            f2 = ImageFont.truetype("DejaVuSerif-Italic.ttf", 32)
            f3 = ImageFont.truetype("DejaVuSerif.ttf", 22)
        except Exception:
            f1 = f2 = f3 = ImageFont.load_default()
        loc = meta.get('location', '—')
        lat = meta.get('lat', '—'); lon = meta.get('lon', '—'); asl = meta.get('asl', '—')
        try:
            lat_s = f"{float(lat):.2f}°"
            lon_s = f"{float(lon):.2f}°"
            asl_s = f"{float(asl):.0f} m s.n.m."
        except Exception:
            lat_s, lon_s, asl_s = str(lat), str(lon), str(asl)
        d2.text((W*0.05, H*0.915), "RÍO TÉRMICO", font=f1, fill=(238, 224, 190))
        d2.text((W*0.05, H*0.955),
                f"{loc} · {lat_s}N · {lon_s}E · {asl_s}",
                font=f2, fill=(220, 205, 175))
        d2.text((W*0.72, H*0.915), f"{N} horas de temperatura", font=f3, fill=(230, 215, 180))
        d2.text((W*0.72, H*0.945), f"rango {tmin:.1f} °C a {tmax:.1f} °C", font=f3, fill=(230, 215, 180))
        first_ts = timestamps[0] if timestamps else ''
        last_ts  = timestamps[-1] if timestamps else ''
        d2.text((W*0.72, H*0.975), f"{first_ts} → {last_ts}", font=f3, fill=(230, 215, 180))

    return out, dict(tmin=tmin, tmax=tmax, n=N)

# ============================================================
# CACHÉ DE STREAMLIT
# ============================================================
@st.cache_data(show_spinner="🎨 Pintando el río térmico...")
def generar_png(file_bytes, W, H, seed, waterline, reflection, blur, show_signature):
    if not file_bytes:
        df = demo_dataframe()
        meta = {'location':'Basilea','lat':'47.75','lon':'7.5','asl':'363.653'}
    else:
        df, meta = parse_eras(file_bytes)
    img, stats = pintar_oleo(
        df['temperature'].to_numpy(float),
        df['timestamp'].tolist(),
        meta,
        W=W, H=H, seed=seed,
        waterline=waterline, reflection=reflection,
        blur=blur, show_signature=show_signature,
    )
    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue(), stats, df, meta

# ============================================================
# UI STREAMLIT
# ============================================================
st.set_page_config(page_title="RÍO TÉRMICO · Óleo generativo",
                   page_icon="🌡️", layout="wide")

st.markdown("""
<style>
.block-container { padding-top: 2rem; }
[data-testid="stSidebar"] { background: #e9e2d2; }
h1 { letter-spacing: 0.02em; }
</style>
""", unsafe_allow_html=True)

st.title("🌡️ RÍO TÉRMICO — Óleo generativo")
st.caption("Cada hora de temperatura es una pincelada. "
           "La evolución del trimestre se lee como un río: frío invernal a la izquierda, "
           "calor primaveral a la derecha, reflejado en el agua.")

with st.sidebar:
    st.header("🎨 Parámetros")

    fuente = st.radio("Fuente de datos",
                      ["Dataset de ejemplo", "Subir mi Excel (Eras.xlsx)"])
    file_bytes = b""
    if fuente == "Subir mi Excel (Eras.xlsx)":
        up = st.file_uploader("Archivo .xlsx", type=["xlsx", "xls"])
        if up is not None:
            file_bytes = up.getvalue()
        else:
            st.info("Sube un Excel con metadatos arriba y, debajo, "
                    "columna A = timestamps `YYYYMMDDTHHMM` y "
                    "columna B = temperatura numérica.")
    st.download_button(
        "⬇️ Descargar dataset demo (.xlsx)",
        data=demo_excel_bytes(),
        file_name="eras_demo_basilea.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    st.divider()

    res = st.select_slider("Resolución",
        options=["Rápida (1600×1000)", "Recomendada (2400×1500)", "Alta (3200×2000)"],
        value="Recomendada (2400×1500)")
    W, H = {
        "Rápida (1600×1000)":      (1600, 1000),
        "Recomendada (2400×1500)": (2400, 1500),
        "Alta (3200×2000)":        (3200, 2000),
    }[res]

    seed       = st.number_input("Semilla (variación)", 0, 9999, 7, step=1)
    waterline  = st.slider("Línea de agua (proporción del alto)", 0.55, 0.85, 0.72, 0.01)
    reflection = st.slider("Factor de reflejo", 0.20, 0.80, 0.50, 0.05)
    blur       = st.slider("Difuminado del empaste", 0.4, 2.5, 1.0, 0.1)
    show_sig   = st.checkbox("Firma y pie de museo", value=True)

    st.divider()
    st.caption("Obra original: «RÍO TÉRMICO — Basilea 2025» "
               "· Python + Pillow + NumPy · CC0.")

tab_obra, tab_stats, tab_datos, tab_about = st.tabs(
    ["🖼️ Obra", "📊 Estadística", "📂 Datos", "ℹ️ Cómo leer la pintura"]
)

with tab_obra:
    if fuente == "Subir mi Excel (Eras.xlsx)" and not file_bytes:
        st.warning("Sube un Excel o cambia a «Dataset de ejemplo».")
    else:
        try:
            png, stats, df, meta = generar_png(
                file_bytes, W, H, int(seed),
                float(waterline), float(reflection), float(blur), bool(show_sig),
            )
            st.image(png, use_container_width=True)
            st.download_button(
                "⬇️ Descargar la obra (PNG)",
                data=png,
                file_name=f"rio_termico_seed{seed}.png",
                mime="image/png",
                use_container_width=True,
            )
        except Exception as e:
            st.error(f"No pude pintar: {e}")

with tab_stats:
    if fuente == "Subir mi Excel (Eras.xlsx)" and not file_bytes:
        st.info("Selecciona o sube un Excel para ver estadísticas.")
    else:
        try:
            _, stats, df, meta = generar_png(
                file_bytes, W, H, int(seed),
                float(waterline), float(reflection), float(blur), False,
            )
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Horas registradas", f"{stats['n']:,}")
            c2.metric("Temperatura mínima", f"{stats['tmin']:.2f} °C")
            c3.metric("Temperatura máxima", f"{stats['tmax']:.2f} °C")
            c4.metric("Rango", f"{stats['tmax'] - stats['tmin']:.2f} °C")

            media = float(df['temperature'].mean())
            mediana = float(df['temperature'].median())
            p80 = float(np.percentile(df['temperature'], 80))
            p20 = float(np.percentile(df['temperature'], 20))

            c5, c6, c7, c8 = st.columns(4)
            c5.metric("Media", f"{media:.2f} °C")
            c6.metric("Mediana", f"{mediana:.2f} °C")
            c7.metric("p20 (frío)", f"{p20:.2f} °C")
            c8.metric("p80 (calor)", f"{p80:.2f} °C")

            st.markdown("### Serie temporal completa")
            chart_df = df.copy()
            chart_df['índice_hora'] = np.arange(len(chart_df))
            st.line_chart(chart_df.set_index('índice_hora')['temperature'],
                          use_container_width=True, height=280)

            st.markdown("### Metadatos detectados")
            st.json(meta)
        except Exception as e:
            st.error(f"No pude analizar: {e}")

with tab_datos:
    if fuente == "Subir mi Excel (Eras.xlsx)" and not file_bytes:
        st.info("Sube un Excel o usa el demo.")
    else:
        try:
            _, _, df, _ = generar_png(
                file_bytes, W, H, int(seed),
                float(waterline), float(reflection), float(blur), False,
            )
            st.dataframe(df.head(200), use_container_width=True, hide_index=True)
            st.caption(f"Mostrando 200 de {len(df):,} filas.")
        except Exception as e:
            st.error(f"No pude cargar los datos: {e}")

with tab_about:
    st.markdown("""
    ### Cómo leer la pintura

    | Dato | Elemento pictórico |
    |---|---|
    | **Cada hora** | Una pincelada vertical con impasto |
    | **Temperatura** | Posición vertical (frío abajo, calor arriba) + paleta térmica |
    | **Tiempo** | Eje horizontal: enero a la izquierda, marzo a la derecha |
    | **Horas >p80** | Aura cálida que asciende al cielo |
    | **Reflejo** | Espejo del río térmico en el agua del Rin |
    | **Trama y craquelado** | El “paso del tiempo” pictórico del lienzo |

    ### Paleta térmica
    Azul noche (−8 °C) → azul acero (−2 °C) → hielo pálido (0 °C) →
    verde grisáceo (2 °C) → amarillo pálido (5 °C) → ámbar (8 °C) →
    naranja (12 °C) → rojo ladrillo (16 °C) → rojo profundo (20 °C).
    La paleta se **reescala automáticamente** al rango real de tus datos.

    ### Estructura de entrada
    El parser busca automáticamente la primera fila de datos con timestamp
    `YYYYMMDDTHHMM` en la columna A. Todo lo anterior se interpreta como
    metadatos clave-valor. La columna B es la temperatura numérica.

    ### Serie
    Cambia la semilla para obtener variantes de la misma obra. Perfecto
    para una exposición de 3 o 5 lienzos de la misma estación.

    ### Licencia
    CC0 — dominio público. Usa, modifica y comparte libremente.
    """)
