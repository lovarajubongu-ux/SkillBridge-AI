import os

from flask import Flask, jsonify, render_template
from flask_login import current_user
from flask_wtf.csrf import CSRFError

from config import Config, database_engine_options
from app.extensions import csrf, db, limiter, login_manager, migrate


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = database_engine_options(
        app.config["SQLALCHEMY_DATABASE_URI"],
        app.config.get("SQLALCHEMY_ENGINE_OPTIONS"),
    )
    if app.config.get("APP_ENV") == "production":
        secret_key = app.config["SECRET_KEY"]
        if not isinstance(secret_key, str) or len(secret_key) < 32 or secret_key.startswith("replace-with-"):
            raise RuntimeError("Set a unique, random SECRET_KEY of at least 32 characters.")
        if not app.config["SQLALCHEMY_DATABASE_URI"].startswith(("postgresql://", "postgresql+")):
            raise RuntimeError("Production deployments must use PostgreSQL.")
        if not app.config["SESSION_COOKIE_SECURE"]:
            raise RuntimeError("Production deployments must set SESSION_COOKIE_SECURE=true.")
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"

    from app import models  # noqa: F401
    from app.routes import register_blueprints

    register_blueprints(app)

    @app.cli.command("seed-career-data")
    def seed_career_data_command():
        from app.services.seed_data import seed_career_dataset

        with app.app_context():
            added = seed_career_dataset()
        print(f"Added {added['careers']} careers and {added['skills']} skills.")

    @app.context_processor
    def inject_template_globals():
        local_ai = app.config.get("AI_PROVIDER") == "ollama"
        ai_enabled = local_ai or bool(app.config.get("AI_API_KEY"))
        ai_label = "LOCAL AI" if local_ai else ("" if ai_enabled else "DEMO MODE")
        ai_consent_label = (
            "I agree to process the extracted resume text with Ollama locally on this computer for feedback."
            if local_ai else
            "I agree to send extracted resume text to the configured AI provider for feedback."
        )
        return {
            "student": current_user if current_user.is_authenticated else None,
            "ai_enabled": ai_enabled,
            "ai_label": ai_label,
            "ai_consent_label": ai_consent_label,
        }

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        if app.accept_mimetypes.best == "application/json":
            return jsonify(error="csrf_failed", message="Your session expired. Refresh and try again."), 400
        return render_template("error.html", message="Your session expired. Please refresh and try again."), 400

    @app.errorhandler(413)
    def file_too_large(_error):
        message = "The uploaded file exceeds the 5 MB limit."
        if app.accept_mimetypes.best == "application/json":
            return jsonify(error="file_too_large", message=message), 413
        return render_template("error.html", message=message), 413

    return app
