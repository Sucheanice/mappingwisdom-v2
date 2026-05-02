from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

_engine_kwargs = {}
if settings.mysql_url.startswith("sqlite"):
    _engine_kwargs = {"connect_args": {"check_same_thread": False}}
else:
    _engine_kwargs = {"pool_pre_ping": True}

engine = create_engine(settings.mysql_url, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    run_migrations()


def run_migrations():
    import logging
    log = logging.getLogger(__name__)
    from sqlalchemy import text
    with engine.connect() as conn:
        try:
            cols = [row[0] for row in conn.execute(text("SHOW COLUMNS FROM weather_alerts")).fetchall()]
        except Exception:
            cols = []
        if "alert_type" not in cols:
            conn.execute(text("ALTER TABLE weather_alerts ADD COLUMN alert_type VARCHAR(20) DEFAULT 'weather'"))
            conn.commit()
            log.info("Migration: added weather_alerts.alert_type")
        if "earthquake_event_id" not in cols:
            conn.execute(text("ALTER TABLE weather_alerts ADD COLUMN earthquake_event_id INTEGER NULL"))
            conn.commit()
            log.info("Migration: added weather_alerts.earthquake_event_id")
        if cols:
            conn.execute(text("ALTER TABLE weather_alerts MODIFY COLUMN personnel_id INTEGER NULL"))
            conn.execute(text("ALTER TABLE weather_alerts MODIFY COLUMN location_report_id INTEGER NULL"))
            conn.commit()
            log.info("Migration: weather_alerts nullable columns updated")
