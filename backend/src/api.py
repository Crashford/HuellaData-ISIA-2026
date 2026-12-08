import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError

from .auditoria.rutas import router as auditorias
from .hallazgos.rutas import router as hallazgos
from .persistencia import transaccion
from .seguridad import Auditor, ErrorAcceso, responder_error_acceso


def crear_app() -> FastAPI:
    app = FastAPI(title="HuellaData")
    app.add_exception_handler(ErrorAcceso, responder_error_acceso)
    app.include_router(auditorias)
    app.include_router(hallazgos)

    @app.exception_handler(RequestValidationError)
    async def entrada_invalida(peticion: Request, _error: RequestValidationError):
        return await responder_error_acceso(
            peticion, ErrorAcceso(422, "ENTRADA_INVALIDA", "Los datos de la solicitud son inválidos."),
        )

    @app.exception_handler(psycopg.OperationalError)
    async def postgres_no_disponible(peticion: Request, _error: psycopg.OperationalError):
        return await responder_error_acceso(
            peticion, ErrorAcceso(503, "PERSISTENCIA_NO_DISPONIBLE", "La persistencia no está disponible."),
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        try:
            with transaccion(application_name="huelladata-api") as conexion:
                conexion.execute("SELECT 1")
        except psycopg.Error:
            raise HTTPException(status_code=503, detail="PostgreSQL no disponible") from None
        return {"status": "ok", "database": "ok"}

    @app.get("/sesion")
    def sesion(auditor: Auditor) -> dict[str, str]:
        return {"actorId": auditor.actor_id, "orgId": auditor.org_id, "rol": auditor.rol}

    return app


app = crear_app()
