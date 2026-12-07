"""Durable event storage. Each operation owns its database session."""

import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from sqlalchemy import DateTime, Float, Integer, String, create_engine, select, text
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.engine import URL

from backend.models import DeviceState, RiskEvent


class Base(DeclarativeBase):
    pass


class EventRow(Base):
    __tablename__ = "risk_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(String(64), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime().with_variant(DATETIME(fsp=6), "mysql"))
    risk_level: Mapped[str] = mapped_column(String(16))
    lat: Mapped[float] = mapped_column(Float(precision=53))
    lon: Mapped[float] = mapped_column(Float(precision=53))
    smoke: Mapped[float] = mapped_column(Float(precision=53))
    gas: Mapped[float] = mapped_column(Float(precision=53))
    temperature: Mapped[float] = mapped_column(Float(precision=53))
    uv: Mapped[float] = mapped_column(Float(precision=53))
    battery: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)


def configured_url() -> str | URL:
    load_dotenv()
    url = os.getenv("DATABASE_URL")
    if not url and os.getenv("MYSQL_HOST"):
        return URL.create("mysql+pymysql", username=os.environ["MYSQL_USER"],
                          password=os.environ["MYSQL_PASSWORD"],
                          host=os.environ["MYSQL_HOST"], port=3306,
                          database=os.environ["MYSQL_DATABASE"],
                          query={"charset": "utf8mb4"})
    if not url:
        raise RuntimeError("DATABASE_URL is required. Copy .env.example to .env and start MySQL.")
    return url


class EventRepository:
    def __init__(self, url: str | URL):
        is_sqlite = str(url).startswith("sqlite")
        options = {"connect_args": {"check_same_thread": False}} if is_sqlite else {}
        self.engine = create_engine(url, pool_pre_ping=True, **options)

    def initialize(self):
        # Initial schema only. Future schema changes require versioned migrations.
        Base.metadata.create_all(self.engine)

    def close(self):
        self.engine.dispose()

    def check(self):
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def save(self, state: DeviceState):
        values = state.model_dump(exclude={"id", "riskLevel", "received_at"})
        row = EventRow(
            device_id=state.id, risk_level=state.riskLevel.value,
            received_at=state.received_at.astimezone(timezone.utc).replace(tzinfo=None),
            **values,
        )
        with Session(self.engine) as session, session.begin():
            session.add(row)

    def list(self) -> list[RiskEvent]:
        with Session(self.engine) as session:
            rows = session.scalars(select(EventRow).order_by(EventRow.id)).all()
            return [RiskEvent(id=row.id, device=DeviceState(
                id=row.device_id, riskLevel=row.risk_level,
                received_at=row.received_at.replace(tzinfo=timezone.utc),
                **{name: getattr(row, name) for name in (
                    "lat", "lon", "smoke", "gas", "temperature", "uv", "battery"
                )},
            )) for row in rows]
