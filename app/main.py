# main.py
# Página pública de estado. Solo lee la base de datos: las comprobaciones las hace GitHub Actions.
# Uso en local: uvicorn app.main:app --reload
import os
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from checker.db import crear_motor
from .estado import calcular_estado

CARPETA = Path(__file__).resolve().parent
ZONA = ZoneInfo('Atlantic/Canary')   # las horas se muestran en hora de Canarias


@asynccontextmanager
async def lifespan(app):
    # El motor de la base de datos se crea una vez al arrancar y se comparte entre peticiones
    app.state.motor = crear_motor()
    yield
    app.state.motor.dispose()


app = FastAPI(title='API Status', lifespan=lifespan,
              description='Disponibilidad de las APIs del catálogo de APIHub, comprobadas cada hora.')
# Webs que pueden pedir datos a esta API desde el navegador (separadas por comas)
origenes = [o.strip() for o in os.environ.get('CORS_ORIGINS', '').split(',') if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origenes,
    allow_methods=['GET'],
)

app.mount('/static', StaticFiles(directory=CARPETA / 'static'), name='static')
plantillas = Jinja2Templates(directory=CARPETA / 'templates')


# Filtros para las plantillas, con formato español
def hora_local(momento):
    # {{ fecha | hora_local }} → "10/11 14:17"
    return momento.astimezone(ZONA).strftime('%d/%m %H:%M') if momento else '—'

def porcentaje(valor):
    # 100.0 → "100 %", 62.5 → "62,5 %"
    if valor is None:
        return '—'
    return f'{valor:.1f}'.rstrip('0').rstrip('.').replace('.', ',') + ' %'

def duracion(ms):
    # 557 → "557 ms", 31400 → "31,4 s"
    if ms is None:
        return '—'
    return f'{ms} ms' if ms < 1000 else f'{ms / 1000:.1f} s'.replace('.', ',')

plantillas.env.filters.update(hora_local=hora_local, porcentaje=porcentaje, duracion=duracion)


def _estado(request):
    with request.app.state.motor.connect() as conn:
        return calcular_estado(conn)


@app.get('/', response_class=HTMLResponse)
def pagina_estado(request: Request):
    return plantillas.TemplateResponse(request, 'estado.html', {'estado': _estado(request)})


@app.get('/api/estado')
def api_estado(request: Request):
    # El mismo estado en JSON, por si otra aplicación lo quiere consumir (FastAPI lo documenta en /docs)
    return _estado(request)


@app.get('/health')
def health():
    # Para el health check de Render
    return {'status': 'ok'}
