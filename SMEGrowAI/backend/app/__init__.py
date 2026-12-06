from flask import Flask, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from .config import Config

db = SQLAlchemy()

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app, origins=[app.config["FRONTEND_URL"]])
    db.init_app(app)

    @app.get("/api/health")
    def health():
        db.session.execute(text("SELECT 1"))  # proves the DB connection works
        return jsonify(status="ok", database="connected")

    return app