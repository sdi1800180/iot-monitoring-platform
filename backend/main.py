from typing import Annotated
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path as FilePath

from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from backend.database import EventRepository, configured_url

from backend.models import DeviceState, Measurement, MobileState, Position, RiskEvent
from backend.service import MonitorService
from backend.mqtt import MQTTIngestor

DeviceID = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


def create_app(database_url: str | None = None, mqtt_enabled: bool | None = None,
               anomaly_model_path: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        repository = EventRepository(database_url or configured_url())
        ingestor = None
        try:
            repository.initialize()
            detector = None
            model_path = anomaly_model_path or (os.getenv("ANOMALY_MODEL_PATH") if database_url is None else None)
            if model_path:
                from ml.detector import Detector
                detector = Detector(model_path)
            app.state.service = MonitorService(repository, detector)
            enabled = mqtt_enabled if mqtt_enabled is not None else (
                database_url is None and os.getenv("MQTT_ENABLED", "true").lower() == "true"
            )
            if enabled:
                ingestor = MQTTIngestor(app.state.service)
                ingestor.start()
            app.state.mqtt = ingestor
            yield
        finally:
            if ingestor is not None:
                ingestor.stop()
            repository.close()

    app = FastAPI(title="skrFieldWatch", version="0.1.0", lifespan=lifespan)
    frontend_dist = FilePath(__file__).resolve().parent.parent / "frontend" / "dist"
    if frontend_dist.is_dir():
        app.mount("/dashboard", StaticFiles(directory=frontend_dist, html=True), name="dashboard")

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        logging.getLogger(__name__).error("Database operation failed (%s)", type(exc).__name__)
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

    @app.get("/health")
    def health() -> dict[str, str]:
        app.state.service.repository.check()
        ingestor = app.state.mqtt
        return {"status": "ok", "storage": app.state.service.repository.engine.dialect.name,
                "mqtt": "disabled" if ingestor is None else (
                    "ready" if ingestor.ready.is_set() else "connecting"
                )}

    @app.post("/iot/{device_id}/measurements", response_model=DeviceState, status_code=201)
    def ingest(device_id: DeviceID, reading: Measurement):
        try:
            return app.state.service.ingest(device_id, reading)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/iot", response_model=dict[str, DeviceState])
    def devices():
        return app.state.service.devices()

    @app.put("/mobiles/{device_id}", response_model=MobileState)
    def update_mobile(device_id: DeviceID, position: Position):
        return app.state.service.update_mobile(device_id, position)

    @app.get("/mobiles", response_model=dict[str, MobileState])
    def mobiles():
        return app.state.service.mobiles()

    @app.get("/events", response_model=list[RiskEvent])
    def events():
        return app.state.service.events()

    @app.get("/anomalies")
    def anomalies():
        return app.state.service.anomalies()

    return app


app = create_app()
