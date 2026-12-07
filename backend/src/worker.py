"""Proceso servidor del worker y comprobación de su conexión con PostgreSQL."""

import logging
import signal
import threading

import psycopg

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stopping = threading.Event()

    def stop(_signal, _frame):
        stopping.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while not stopping.is_set():
        try:
            with psycopg.connect(
                connect_timeout=3, application_name="huelladata-worker", autocommit=True
            ) as connection:
                connection.execute("SELECT 1")
                logger.info("Worker conectado a PostgreSQL")
                while not stopping.wait(5):
                    connection.execute("SELECT 1")
        except psycopg.Error:
            logger.warning("Worker a la espera de PostgreSQL")
            stopping.wait(3)


if __name__ == "__main__":
    main()
