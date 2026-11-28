"""SaltSense web app: serves the portal and the JSON API from one origin."""
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app import config

app = FastAPI(title="SaltSense", docs_url=None if config.IS_PROD else "/api/docs", redoc_url=None, openapi_url=None if config.IS_PROD else "/api/openapi.json")


@app.get("/api/health")
def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})
