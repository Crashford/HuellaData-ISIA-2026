import os
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql


@contextmanager
def esquema_de_prueba():
    """Aísla los cambios en un esquema creado por la propia prueba."""
    nombre = "prueba_" + uuid4().hex
    with psycopg.connect(connect_timeout=5) as conexion:
        conexion.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(nombre)))
    try:
        with patch.dict(os.environ, {"PGOPTIONS": f"-c search_path={nombre}"}):
            yield
    finally:
        with psycopg.connect(connect_timeout=5) as conexion:
            conexion.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(nombre)))
