"""Paginación HTTP sobre resultados inmutables o secuencias de solo adición."""

from typing import Annotated

from fastapi import Depends, Query


class Pagina:
    def __init__(
        self,
        limite: Annotated[int, Query(ge=1, le=100)] = 50,
        cursor: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    ):
        self.limite = limite
        self.desde = cursor

    def respuesta(self, campo: str, filas: list) -> dict:
        return {
            campo: filas[:self.limite],
            "siguienteCursor": str(self.desde + self.limite) if len(filas) > self.limite else None,
        }


Paginacion = Annotated[Pagina, Depends()]
