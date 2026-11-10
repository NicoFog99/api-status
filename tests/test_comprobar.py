# test_comprobar.py
# Pruebas del comprobador sin salir a internet: requests.get se sustituye por respuestas falsas.
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import requests
from sqlalchemy import func, select

from checker import comprobar as mod
from checker.db import comprobaciones, crear_motor, url_bd


@pytest.fixture
def motor(tmp_path):
    return crear_motor(f'sqlite:///{tmp_path / "test.db"}')

def falso_get(respuestas):
    # Devuelve una función que imita a requests.get según la URL pedida
    def _get(url, **kwargs):
        r = respuestas[url]
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(status_code=r)
    return _get


def test_api_que_responde_200_es_ok(monkeypatch):
    monkeypatch.setattr(mod.requests, 'get', falso_get({'https://a.test': 200}))
    r = mod.comprobar({'nombre': 'A', 'url': 'https://a.test'})
    assert r['ok'] and r['codigo'] == 200 and r['error'] is None and r['ms'] >= 0

@pytest.mark.parametrize('codigo', [401, 404, 429, 500])
def test_codigos_de_error_no_son_ok(monkeypatch, codigo):
    monkeypatch.setattr(mod.requests, 'get', falso_get({'https://a.test': codigo}))
    r = mod.comprobar({'nombre': 'A', 'url': 'https://a.test'})
    assert not r['ok'] and r['codigo'] == codigo and r['error'] == f'HTTP {codigo}'

def test_timeout_y_error_de_conexion(monkeypatch):
    monkeypatch.setattr(mod.requests, 'get', falso_get({
        'https://lenta.test': requests.Timeout(),
        'https://caida.test': requests.ConnectionError(),
    }))
    lenta = mod.comprobar({'nombre': 'L', 'url': 'https://lenta.test'})
    caida = mod.comprobar({'nombre': 'C', 'url': 'https://caida.test'})
    assert not lenta['ok'] and lenta['codigo'] is None and 'espera' in lenta['error']
    assert not caida['ok'] and 'ConnectionError' in caida['error']

def test_usa_el_timeout_de_cada_endpoint(monkeypatch):
    usados = []
    def _get(url, timeout, **kwargs):
        usados.append(timeout)
        return SimpleNamespace(status_code=200)
    monkeypatch.setattr(mod.requests, 'get', _get)
    mod.comprobar({'nombre': 'A', 'url': 'https://a.test', 'timeout': 90})
    mod.comprobar({'nombre': 'B', 'url': 'https://b.test'})
    assert usados == [90, mod.TIMEOUT_POR_DEFECTO]

def test_ejecutar_guarda_una_fila_por_api(monkeypatch, motor):
    monkeypatch.setattr(mod.requests, 'get', falso_get({'https://a.test': 200, 'https://b.test': 503}))
    endpoints = [{'nombre': 'A', 'url': 'https://a.test'}, {'nombre': 'B', 'url': 'https://b.test'}]
    mod.ejecutar(motor=motor, endpoints=endpoints)
    with motor.connect() as conn:
        filas = conn.execute(select(comprobaciones.c.api, comprobaciones.c.ok)
                             .order_by(comprobaciones.c.api)).all()
    assert [tuple(f) for f in filas] == [('A', True), ('B', False)]

def test_borra_el_historial_antiguo(monkeypatch, motor):
    viejo = datetime.now(timezone.utc) - timedelta(days=mod.DIAS_DE_HISTORIAL + 1)
    with motor.begin() as conn:
        conn.execute(comprobaciones.insert(), [{'api': 'A', 'url': 'u', 'momento': viejo, 'ok': True}])
    monkeypatch.setattr(mod.requests, 'get', falso_get({'https://a.test': 200}))
    mod.ejecutar(motor=motor, endpoints=[{'nombre': 'A', 'url': 'https://a.test'}])
    with motor.connect() as conn:
        assert conn.execute(select(func.count()).select_from(comprobaciones)).scalar() == 1

def test_endpoints_json_es_valido():
    endpoints = mod.cargar_endpoints()
    nombres = [e['nombre'] for e in endpoints]
    assert len(nombres) == len(set(nombres)), 'Hay nombres repetidos'
    assert all(e['url'].startswith(('http://', 'https://')) for e in endpoints)

@pytest.mark.parametrize('entrada, esperada', [
    ('postgresql://u:p@host/db?sslmode=require', 'postgresql+psycopg://u:p@host/db?sslmode=require'),
    ('postgres://u:p@host/db', 'postgresql+psycopg://u:p@host/db'),
    ('sqlite:///status.db', 'sqlite:///status.db'),
])
def test_url_bd_usa_el_driver_psycopg(monkeypatch, entrada, esperada):
    monkeypatch.setenv('DATABASE_URL', entrada)
    assert url_bd() == esperada
