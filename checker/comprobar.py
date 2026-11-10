# comprobar.py
# Comprueba todas las APIs de endpoints.json y guarda el resultado en la base de datos.
# Lo ejecuta GitHub Actions cada hora. Uso manual: python -m checker.comprobar
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from sqlalchemy import delete

from .db import comprobaciones, crear_motor

RUTA_ENDPOINTS = Path(__file__).resolve().parent.parent / 'endpoints.json'
TIMEOUT_POR_DEFECTO = 15   # segundos; APIHub tiene más en endpoints.json porque arranca en frío
DIAS_DE_HISTORIAL = 90     # las comprobaciones más antiguas se borran
CABECERAS = {
    # Identificarse con un User-Agent propio es de buena educación con las APIs públicas
    'User-Agent': 'api-status-monitor/1.0 (+https://github.com/NicoFog99/api-status)',
    'Accept': 'application/json',
}


def cargar_endpoints(ruta=RUTA_ENDPOINTS):
    return json.loads(Path(ruta).read_text(encoding='utf-8'))


def comprobar(endpoint):
    # Hace una petición a la API y devuelve un diccionario listo para guardar en la tabla
    resultado = {
        'api': endpoint['nombre'], 'url': endpoint['url'],
        'momento': datetime.now(timezone.utc),
        'ok': False, 'codigo': None, 'ms': None, 'error': None,
    }
    inicio = time.perf_counter()
    try:
        resp = requests.get(endpoint['url'], headers=CABECERAS,
                            timeout=endpoint.get('timeout', TIMEOUT_POR_DEFECTO))
        resultado['codigo'] = resp.status_code
        resultado['ok'] = 200 <= resp.status_code < 300
        if not resultado['ok']:
            resultado['error'] = f'HTTP {resp.status_code}'
    except requests.Timeout:
        resultado['error'] = 'Tiempo de espera agotado'
    except requests.RequestException as e:
        resultado['error'] = f'Error de conexión ({type(e).__name__})'
    resultado['ms'] = round((time.perf_counter() - inicio) * 1000)
    return resultado


def ejecutar(motor=None, endpoints=None):
    endpoints = endpoints if endpoints is not None else cargar_endpoints()
    # Las peticiones se hacen en paralelo: si una API tarda 15 s, las demás no esperan
    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(pool.map(comprobar, endpoints))

    motor = motor or crear_motor()
    limite = datetime.now(timezone.utc) - timedelta(days=DIAS_DE_HISTORIAL)
    # Una sola transacción: o se guarda todo, o nada
    with motor.begin() as conn:
        conn.execute(comprobaciones.insert(), resultados)
        conn.execute(delete(comprobaciones).where(comprobaciones.c.momento < limite))
    return resultados


def main():
    resultados = ejecutar()
    for r in resultados:
        estado = 'OK ' if r['ok'] else 'ERR'
        print(f"{estado} {r['api']:<20} {r['codigo'] or '-':>4} {r['ms']:>6} ms  {r['error'] or ''}")
    fallos = sum(not r['ok'] for r in resultados)
    # Que una API falle no es un error del script: GitHub Actions no debe marcarlo en rojo.
    # Solo falla (y avisa) si no se puede guardar en la base de datos.
    print(f'{len(resultados)} APIs comprobadas, {fallos} con fallos.')


if __name__ == '__main__':
    main()
