# db.py
# Conexión a la base de datos y definición de la tabla de comprobaciones.
# Se usa SQLAlchemy Core: el mismo código funciona con SQLite (en local) y con PostgreSQL (Neon).
from decouple import config
from sqlalchemy import (Boolean, Column, DateTime, Index, Integer, MetaData, String, Table, Text,
                        create_engine)

metadata = MetaData()

# Una fila por cada vez que se comprueba una API
comprobaciones = Table(
    'comprobaciones', metadata,
    Column('id', Integer, primary_key=True),
    Column('api', String(100), nullable=False),           # nombre de la API, ej. "PokeAPI"
    Column('url', String(500), nullable=False),           # URL comprobada
    Column('momento', DateTime(timezone=True), nullable=False),  # cuándo (en UTC)
    Column('ok', Boolean, nullable=False),                # True si respondió con un código 2xx
    Column('codigo', Integer),                            # código HTTP (vacío si no hubo respuesta)
    Column('ms', Integer),                                # tiempo de respuesta en milisegundos
    Column('error', Text),                                # motivo del fallo, si lo hubo
    # La página de estado busca siempre "las comprobaciones de una API, ordenadas por fecha"
    Index('ix_comprobaciones_api_momento', 'api', 'momento'),
)


def url_bd():
    # Sin DATABASE_URL se usa un archivo SQLite local, cómodo para desarrollar
    url = config('DATABASE_URL', default='sqlite:///status.db')
    # Neon da la URL como postgresql://...; SQLAlchemy necesita saber que el driver es psycopg (versión 3)
    if url.startswith('postgres://'):
        url = 'postgresql://' + url[len('postgres://'):]
    if url.startswith('postgresql://'):
        url = 'postgresql+psycopg://' + url[len('postgresql://'):]
    return url


def crear_motor(url=None):
    # pool_pre_ping comprueba que la conexión sigue viva antes de usarla (Neon cierra las inactivas)
    motor = create_engine(url or url_bd(), pool_pre_ping=True)
    metadata.create_all(motor)  # crea la tabla y el índice si todavía no existen
    return motor
