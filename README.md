# 🌡️ RÍO TÉRMICO — Óleo generativo

Convierte cualquier exportación horaria de temperatura (tipo ERAS/ERA5) en una
pintura al óleo generativa. Cada hora es una pincelada; el trimestre se lee como
un río que va del frío invernal al calor primaveral.

**[▶️ Demo en Streamlit Cloud](https://TU-USUARIO-rio-termico.streamlit.app)** ← reemplaza con tu URL

## 🎨 Cómo leer la pintura

| Dato | Elemento pictórico |
|---|---|
| Cada hora | Una pincelada vertical con impasto |
| Temperatura | Altura + paleta térmica (reescalada al rango real) |
| Tiempo | Eje horizontal |
| Horas >p80 | Aura cálida sobre el río |
| Reflejo | Espejo desaturado en el agua |
| Trama, craquelado, viñeta | El “paso del tiempo” del lienzo |

## 🚀 Ejecutar localmente

```bash
git clone https://github.com/TU-USUARIO/rio-termico.git
cd rio-termico
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
