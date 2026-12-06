import re
from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import Business, User

bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def error(message, code=400):
    return jsonify(error=message), code


def user_json(user):
    return {"id": user.id, "email": user.email,
            "business": {"id": user.business.id, "name": user.business.name}}


@bp.post("/signup")
def signup():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    business_name = (data.get("business_name") or "").strip()

    if not EMAIL_RE.match(email):
        return error("Enter a valid email address")
    if len(password) < 8:
        return error("Password must be at least 8 characters")
    if not business_name:
        return error("Business name is required")
    if User.query.filter_by(email=email).first():
        return error("An account with this email already exists", 409)

    user = User(email=email, password_hash=generate_password_hash(password))
    user.business = Business(name=business_name, business_type=data.get("business_type"))
    db.session.add(user)
    db.session.commit()
    return jsonify(access_token=create_access_token(identity=str(user.id)),
                   user=user_json(user)), 201


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, data.get("password") or ""):
        return error("Incorrect email or password", 401)   # same message for both cases
    return jsonify(access_token=create_access_token(identity=str(user.id)), user=user_json(user))


@bp.get("/me")
@jwt_required()
def me():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return error("User not found", 404)
    return jsonify(user_json(user))