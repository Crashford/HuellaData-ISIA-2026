"""Proceso del agente servidor y consumidor de trabajos de auditoría."""

import logging
import os
from pathlib import Path
import signal
import threading

import psycopg

from .auditoria.agente import ejecutar_trabajo
from .auditoria.outbox import entregar_finalizacion
from .auditoria.trabajos import reclamar_trabajo
from .hallazgos.revision import proyectar_finalizacion

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stopping = threading.Event()
    ruta = os.environ.get("HUELLADATA_FUENTES_SINTETICAS")
    pausas = tuple(float(valor) for valor in os.environ.get("HUELLADATA_REINTENTOS_SEGUNDOS", "15,30").split(","))
    if len(pausas) != 2 or any(not 0 <= valor <= 120 for valor in pausas):
        raise ValueError("Se requieren dos pausas de reintento válidas.")

    def stop(_signal, _frame):
        stopping.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while not stopping.is_set():
        try:
            with psycopg.connect(
                connect_timeout=3, application_name="huelladata-worker", autocommit=True,
            ) as connection:
                connection.execute("SELECT 1")
                logger.info("Worker conectado a PostgreSQL")
                while not stopping.is_set():
                    entregado = entregar_finalizacion(proyectar_finalizacion)
                    trabajo = reclamar_trabajo() if ruta else None
                    if trabajo is None:
                        if not entregado:
                            connection.execute("SELECT 1")
                            stopping.wait(1)
                        continue
                    estado = ejecutar_trabajo(trabajo, Path(ruta), pausas=pausas)
                    logger.info("Ejecución de auditoría: %s", estado)
        except psycopg.Error:
            logger.warning("Worker a la espera de PostgreSQL")
            stopping.wait(3)


if __name__ == "__main__":
    main()
