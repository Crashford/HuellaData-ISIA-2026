import psycopg
from fastapi import FastAPI, HTTPException

from .persistencia import transaccion
from .seguridad import Auditor, ErrorAcceso, responder_error_acceso


def crear_app() -> FastAPI:
    app = FastAPI(title="HuellaData")
    app.add_exception_handler(ErrorAcceso, responder_error_acceso)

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
