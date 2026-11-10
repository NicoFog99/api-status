# API Status

Monitor de disponibilidad de APIs públicas. Cada hora, **GitHub Actions** comprueba las APIs de
[`endpoints.json`](endpoints.json) (las del catálogo de [APIHub](https://github.com/NicoFog99/apihub)
y la propia demo de APIHub) y guarda en PostgreSQL (Neon) si respondieron, el código HTTP y el
tiempo de respuesta. Una página pública hecha con FastAPI muestra el estado y el historial.

## Cómo funciona

```
GitHub Actions (cada hora) ──► checker/comprobar.py ──► Neon (PostgreSQL)
                                                            │
                         Página de estado (FastAPI, Render) ◄┘
```

- Las comprobaciones no dependen de que la web esté despierta: Render gratis duerme los servicios
  sin visitas, así que el trabajo programado va en GitHub Actions.
- Las peticiones se hacen en paralelo y cada API tiene su propio timeout (APIHub tiene 90 s porque
  arranca en frío).
- Que una API falle no hace fallar el workflow; solo falla si no se puede guardar en la base de datos.
- Se guarda el historial de los últimos 90 días.

## En local

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows (en Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python -m pytest -q
python -m checker.comprobar       # sin DATABASE_URL guarda en status.db (SQLite)
uvicorn app.main:app --reload     # página de estado en http://localhost:8000
```

## Página de estado

- `/`: estado actual de cada API, barra de las últimas 24 comprobaciones, disponibilidad
  a 24 h, 7 y 30 días, y tiempo medio de respuesta.
- `/api/estado`: lo mismo en JSON (documentado automáticamente por FastAPI en `/docs`).
- `/health`: health check para Render.

## Producción

**Página (Render):** Web Service gratuito con Build Command `pip install -r requirements.txt`,
Start Command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, Health Check Path `/health`
y la variable de entorno `DATABASE_URL`.

**Comprobaciones (GitHub Actions):**
Secreto del repositorio `DATABASE_URL` (Settings → Secrets and variables → Actions) con la cadena
directa de Neon. El workflow está en [`.github/workflows/comprobar.yml`](.github/workflows/comprobar.yml)
y se puede lanzar a mano desde la pestaña *Actions → Comprobar APIs → Run workflow*.
