from flask import Blueprint, current_app, jsonify
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.services.ai_service import ai_provider_status

health_bp = Blueprint("health", __name__, url_prefix="/api")


@health_bp.get("/health")
def health():
    database_engine = db.engine.url.get_backend_name()
    try:
        db.session.execute(text("SELECT 1"))
        database_status = "connected"
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database health check failed")
        database_status = "unavailable"

    ai_status = ai_provider_status()
    payload = {
        "status": "ok" if database_status == "connected" else "degraded",
        "database": database_status,
        "database_engine": database_engine,
        "ai": ai_status,
    }
    return jsonify(payload), 200 if database_status == "connected" else 503
