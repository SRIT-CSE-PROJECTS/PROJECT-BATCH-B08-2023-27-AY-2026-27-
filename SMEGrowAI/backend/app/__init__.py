from datetime import timedelta
from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import text
from .config import Config
from .extensions import db, migrate, jwt


def create_app(config_overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(config_overrides or {})
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=12)
    CORS(app, origins=[app.config["FRONTEND_URL"]])

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)

    from . import models  # noqa: F401  (so migrations can see the tables)
    from .routes.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    from .routes.records import bp as records_bp
    app.register_blueprint(records_bp, url_prefix="/api")   
    from .routes.reports import bp as reports_bp
    app.register_blueprint(reports_bp, url_prefix="/api") 

    @app.get("/api/health")
    def health():
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok", database="connected")

    return app