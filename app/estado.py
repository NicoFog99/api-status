# estado.py
# Calcula el estado de cada API a partir de las comprobaciones guardadas.
# Se lee el historial de los últimos 30 días y los cálculos se hacen en Python: son pocos miles
# de filas, y así el código se entiende mejor que con consultas SQL complicadas.
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from checker.db import comprobaciones

# Servicios propios: van siempre al principio de la lista
PROPIOS = {'APIHub (demo)', 'MYTHOS'}

HORAS_BARRA = 24   # cuántas comprobaciones se dibujan en la barra de historial


def _utc(momento):
    # SQLite devuelve las fechas sin zona horaria; se marcan como UTC para poder compararlas
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


def _disponibilidad(filas):
    # Porcentaje de comprobaciones correctas, o None si no hay datos
    return round(100 * sum(f['ok'] for f in filas) / len(filas), 2) if filas else None


def calcular_estado(conn, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    desde = ahora - timedelta(days=30)
    filas = conn.execute(
        select(comprobaciones)
        .where(comprobaciones.c.momento > desde)
        .order_by(comprobaciones.c.momento)
    ).mappings().all()

    # Agrupar por API, de la comprobación más antigua a la más reciente
    por_api = defaultdict(list)
    for f in filas:
        por_api[f['api']].append({**f, 'momento': _utc(f['momento'])})

    apis = []
    for nombre, historial in por_api.items():
        ultimas_24h = [f for f in historial if f['momento'] > ahora - timedelta(hours=24)]
        ultimos_7d = [f for f in historial if f['momento'] > ahora - timedelta(days=7)]
        tiempos_ok = [f['ms'] for f in ultimas_24h if f['ok'] and f['ms'] is not None]
        ultima = historial[-1]
        apis.append({
            'nombre': nombre,
            'url': ultima['url'],
            'ok': ultima['ok'],
            'codigo': ultima['codigo'],
            'error': ultima['error'],
            'ultima_comprobacion': ultima['momento'],
            'ms_ultima': ultima['ms'],
            'ms_medio_24h': round(sum(tiempos_ok) / len(tiempos_ok)) if tiempos_ok else None,
            'disponibilidad_24h': _disponibilidad(ultimas_24h),
            'disponibilidad_7d': _disponibilidad(ultimos_7d),
            'disponibilidad_30d': _disponibilidad(historial),
            'barra': [
                {'ok': f['ok'], 'momento': f['momento'], 'codigo': f['codigo'], 'ms': f['ms']}
                for f in historial[-HORAS_BARRA:]
            ],
        })

    # Primero las que fallan, luego por nombre
    apis.sort(key=lambda a: (a['nombre'] not in PROPIOS, a['ok'], a['nombre'].lower()))
    caidas = sum(not a['ok'] for a in apis)
    ultima_global = max((a['ultima_comprobacion'] for a in apis), default=None)
    return {'apis': apis, 'total': len(apis), 'caidas': caidas, 'ultima_comprobacion': ultima_global}
