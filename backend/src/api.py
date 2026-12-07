import psycopg
from fastapi import FastAPI, HTTPException

app = FastAPI(title="HuellaData")


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with psycopg.connect(connect_timeout=3, application_name="huelladata-api") as connection:
            connection.execute("SELECT 1")
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="PostgreSQL no disponible") from None
    return {"status": "ok", "database": "ok"}
