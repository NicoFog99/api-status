# test_app.py
# Pruebas de la página de estado con una base de datos SQLite temporal.
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.estado import calcular_estado
from checker.db import comprobaciones, crear_motor

# Fecha relativa a hoy: la página y /api/estado leen los últimos 30 días contando desde la hora real,
# así que unos datos con fecha fija dejan de verse cuando pasan 30 días y los tests fallan.
AHORA = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=1)


@pytest.fixture
def motor(tmp_path):
    motor = crear_motor(f'sqlite:///{tmp_path / "test.db"}')
    filas = []
    for h in range(48):   # 48 horas de historial
        momento = AHORA - timedelta(hours=h)
        filas.append({'api': 'PokeAPI', 'url': 'https://pokeapi.co', 'momento': momento,
                      'ok': True, 'codigo': 200, 'ms': 300, 'error': None})
        # NASA falla en las 6 últimas horas
        falla = h < 6
        filas.append({'api': 'NASA APOD', 'url': 'https://api.nasa.gov', 'momento': momento,
                      'ok': not falla, 'codigo': 500 if falla else 200, 'ms': 900,
                      'error': 'HTTP 500' if falla else None})
    with motor.begin() as conn:
        conn.execute(comprobaciones.insert(), filas)
    return motor


def test_calcula_disponibilidad_y_orden(motor):
    with motor.connect() as conn:
        estado = calcular_estado(conn, ahora=AHORA)
    assert estado['total'] == 2 and estado['caidas'] == 1
    nasa, poke = estado['apis']           # las que fallan van primero
    assert nasa['nombre'] == 'NASA APOD' and not nasa['ok'] and nasa['error'] == 'HTTP 500'
    assert nasa['disponibilidad_24h'] == 75.0      # 18 de 24 bien
    assert poke['disponibilidad_24h'] == 100.0
    assert poke['ms_medio_24h'] == 300
    assert len(poke['barra']) == 24

def test_sin_datos(tmp_path):
    motor = crear_motor(f'sqlite:///{tmp_path / "vacia.db"}')
    with motor.connect() as conn:
        estado = calcular_estado(conn, ahora=AHORA)
    assert estado == {'apis': [], 'total': 0, 'caidas': 0, 'ultima_comprobacion': None}

@pytest.fixture
def cliente(motor, monkeypatch):
    # La app usa crear_motor() al arrancar: se sustituye por el motor de prueba
    monkeypatch.setattr('app.main.crear_motor', lambda: motor)
    from app.main import app
    with TestClient(app) as c:
        yield c

def test_pagina_html(cliente):
    res = cliente.get('/')
    assert res.status_code == 200
    assert 'Estado de las APIs' in res.text and 'PokeAPI' in res.text and 'NASA APOD' in res.text

def test_api_json_y_health(cliente):
    datos = cliente.get('/api/estado').json()
    assert datos['total'] == 2
    assert cliente.get('/health').json() == {'status': 'ok'}

def test_formatos():
    from app.main import duracion, porcentaje
    assert porcentaje(100.0) == '100 %' and porcentaje(62.5) == '62,5 %' and porcentaje(None) == '—'
    assert duracion(557) == '557 ms' and duracion(31400) == '31,4 s' and duracion(None) == '—'
