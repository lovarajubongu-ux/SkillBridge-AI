from app.routes.auth import auth_bp
from app.routes.dashboard import dashboard_bp
from app.routes.learning import learning_bp
from app.routes.ai import ai_bp, agent_api_bp
from app.routes.activities import activities_bp
from app.routes.health import health_bp


def register_blueprints(app):
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(learning_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(agent_api_bp)
    app.register_blueprint(activities_bp)
    app.register_blueprint(health_bp)
